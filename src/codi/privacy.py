"""Local, fail-closed workspace access policy. Classification never sends file bytes to a model."""

import fnmatch
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

MAX_FILE = 1_000_000
SCAN_LIMIT = 256_000
SYSTEM_DIRS = {".git", ".codi", ".venv", "venv", "node_modules", "__pycache__"}
POLICY_FILE = ".codi-protect"
CODE_EXTENSIONS = {
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".html",
    ".htm",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".scala",
    ".sh",
    ".bash",
    ".zsh",
    ".sql",
    ".r",
    ".jl",
    ".vue",
    ".svelte",
    ".ex",
    ".exs",
    ".erl",
    ".hs",
    ".lua",
    ".dart",
    ".gradle",
}
MANIFESTS = {
    "package.json",
    "package-lock.json",
    "npm-shrinkwrap.json",
    "pyproject.toml",
    "uv.lock",
    "poetry.lock",
    "cargo.toml",
    "cargo.lock",
    "go.mod",
    "go.sum",
    "gemfile",
    "gemfile.lock",
    "composer.json",
    "composer.lock",
    "dockerfile",
    "makefile",
    "cmakelists.txt",
    "pytest.ini",
    "tox.ini",
    "setup.cfg",
    "ruff.toml",
    ".gitignore",
    ".dockerignore",
    ".editorconfig",
    ".prettierrc",
    ".prettierrc.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
}
SENSITIVE_NAMES = re.compile(
    r"(^|[._\-/ ])(?:secrets?|credentials?|passwords?|private|confidential|personal|payroll|salary|tax(?:es)?|medical|patients?|bank|invoices?|customers?|employees?|passports?|ssn|backups?)(?=$|[._\-/ ])",
    re.I,
)
PATTERNS = [
    (re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"), "Private key material"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "Cloud access credential"),
    (
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,})"
        ),
        "API credential",
    ),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "Authentication token"),
    (
        re.compile(
            r"(?i)(?:api[_-]?(?:key|token)|access[_-]?token|auth[_-]?token|client[_-]?secret|password|passwd|secret(?:[_-]?key)?|token)\s*[=:]\s*[\"\x27]([^\"\x27\n]{8,})[\"\x27]"
        ),
        "Credential-like value",
    ),
    (re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"), "Personal identifier"),
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|net)\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "Personal contact data",
    ),
]


class SensitiveAccessRequired(ValueError):
    pass


def content_reason(data: bytes) -> str | None:
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return "Non-text data"
    if "\x00" in text:
        return "Binary data"
    for pattern, label in PATTERNS:
        if pattern.search(text):
            return label
    # Luhn-validated payment card candidates, avoiding generic numeric source constants.
    for match in re.finditer(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)", text):
        digits = [int(c) for c in match.group() if c.isdigit()]
        if len(set(digits)) < 3:
            continue
        checksum = sum(
            (d * 2 - 9 if d * 2 > 9 else d * 2) if i % 2 == len(digits) % 2 else d
            for i, d in enumerate(digits)
        )
        if checksum % 10 == 0:
            return "Payment card-like data"
    return None


def operation_id(name, args):
    return hashlib.sha256(json.dumps({"name": name, "args": args}, sort_keys=True).encode()).hexdigest()


class Privacy:
    def __init__(self, root: Path, protected_roots=()):
        self.root = root.resolve(strict=True)
        self.identity = (self.root.stat().st_dev, self.root.stat().st_ino)
        self.protected_roots = tuple(Path(p).resolve() for p in protected_roots)
        self.parent_policy = None
        self.analysis_cache = {}
        self.pattern_cache = None
        self.grants = None

    def resolve(self, name: str, *, metadata=False):
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Absolute paths and traversal are not allowed")
        if not metadata and (
            self.root.name in SYSTEM_DIRS or any(p in SYSTEM_DIRS or p == POLICY_FILE for p in rel.parts)
        ):
            raise ValueError("Codi internals and dependency directories are not accessible")
        current = self.root
        for part in rel.parts:
            current /= part
            if current.is_symlink():
                raise ValueError("Symlinks are not accessible")
        target = (self.root / rel).resolve()
        if not metadata and any(target.is_relative_to(p) for p in self.protected_roots):
            raise ValueError("Codi application storage is never accessible to the agent")
        if not target.is_relative_to(self.root):
            raise ValueError("Path escapes workspace")
        if target.exists() and target.is_file() and target.stat().st_nlink != 1:
            raise ValueError("Hard-linked files are not accessible")
        return target

    @contextmanager
    def parent(self, name, create=False):
        self.resolve(name)
        parts = Path(name).parts
        if not parts:
            raise ValueError("A file path is required")
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != self.identity:
                raise ValueError("Workspace directory changed")
            for part in parts[:-1]:
                if create:
                    try:
                        os.mkdir(part, dir_fd=fd)
                    except FileExistsError:
                        pass
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd, parts[-1]
        finally:
            os.close(fd)

    @staticmethod
    def signature(info):
        return hashlib.sha256(
            str((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)).encode()
        ).hexdigest()

    def raw(self, name, limit=MAX_FILE, with_fingerprint=False):
        with self.parent(name) as (parent, leaf):
            fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("Only regular, non-linked files are accessible")
                if info.st_size > limit:
                    raise ValueError("File exceeds the access size limit")
                with os.fdopen(fd, "rb", closefd=False) as f:
                    data = f.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("File exceeds the access size limit")
                after = os.fstat(fd)
                if self.signature(info) != self.signature(after):
                    raise ValueError("File changed while reading")
                return (data, self.signature(info)) if with_fingerprint else data
            finally:
                os.close(fd)

    def extra_patterns(self):
        policy = self.root / POLICY_FILE
        if not policy.exists():
            self.pattern_cache = None
            return []
        if (
            policy.is_symlink()
            or not policy.is_file()
            or policy.stat().st_nlink != 1
            or policy.stat().st_size > 64000
        ):
            raise ValueError("Privacy policy must be a regular file of at most 64KB")
        stamp = self.signature(policy.stat())
        if self.pattern_cache and self.pattern_cache[0] == stamp:
            return self.pattern_cache[1]
        patterns = [
            line.strip()
            for line in policy.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.pattern_cache = (stamp, patterns)
        return patterns

    def classify(self, name, data, stamp):
        key = (name, stamp)
        if key not in self.analysis_cache:
            if len(self.analysis_cache) >= 1024:
                self.analysis_cache.clear()
            self.analysis_cache[key] = "Large source file" if len(data) > SCAN_LIMIT else content_reason(data)
        return self.analysis_cache[key]

    def name_reason(self, name, directory=False):
        if self.parent_policy:
            inherited = self.parent_policy.name_reason(name, directory)
            if inherited:
                return inherited
        rel = Path(name)
        normal = rel.as_posix().lower()
        if any(
            fnmatch.fnmatchcase(rel.as_posix(), pattern) or fnmatch.fnmatchcase(rel.name, pattern)
            for pattern in self.extra_patterns()
        ):
            return "Protected by your workspace privacy policy"
        if any(
            p.lower().startswith(".env")
            or p.lower() in {".ssh", ".aws", ".azure", ".kube", ".gnupg", ".config"}
            for p in rel.parts
        ):
            return "Credentials or private configuration"
        if SENSITIVE_NAMES.search(normal) or self.root.name.lower() in {
            ".ssh",
            ".aws",
            ".azure",
            ".kube",
            ".config",
            ".gnupg",
            "documents",
            "personal",
            "private",
            "confidential",
            "finance",
            "medical",
        }:
            return "Potentially sensitive filename or folder"
        if directory:
            return None
        basename = rel.name.lower()
        suffix = rel.suffix.lower()
        if (
            basename in MANIFESTS
            or basename.startswith(("requirements", "tsconfig", "dockerfile."))
            or (normal.startswith(".github/workflows/") and suffix in {".yml", ".yaml"})
        ):
            return None
        if suffix not in CODE_EXTENSIONS:
            return "Document, data, or non-source file"
        return None

    def inspect(self, name, proposed=None):
        path = self.resolve(name)
        exists = path.exists()
        directory = exists and path.is_dir()
        reason = self.name_reason(name, directory=directory)
        if directory:
            digest = hashlib.sha256("\n".join(sorted(p.name for p in path.iterdir())).encode()).hexdigest()
        elif exists:
            if reason:
                # Filename/document rules need no content read before permission.
                digest = self.signature(path.stat())
            else:
                data, digest = self.raw(name, with_fingerprint=True)
                reason = self.classify(name, data, digest)
        else:
            digest = "missing"
        if proposed is not None:
            reason = reason or content_reason(proposed.encode())
        return {"path": Path(name).as_posix(), "fingerprint": digest, "reason": reason}

    def authorized(self, record):
        return self.grants is not None and self.grants.get(record["path"]) == record["fingerprint"]

    def check(self, name, proposed=None):
        record = self.inspect(name, proposed)
        if record["reason"] and not self.authorized(record):
            raise SensitiveAccessRequired(
                "Protected content requires one-time user permission for this operation"
            )
        return self.resolve(name)

    def read(self, name):
        # Classify the exact bytes returned, rather than a second unverified filesystem read.
        reason = self.name_reason(name)
        if reason and (self.grants is None or Path(name).as_posix() not in self.grants):
            raise SensitiveAccessRequired(
                "Protected content requires one-time user permission for this operation"
            )
        data, digest = self.raw(name, with_fingerprint=True)
        record = {
            "path": Path(name).as_posix(),
            "fingerprint": digest,
            "reason": reason or (self.classify(name, data, digest)),
        }
        if record["reason"] and not self.authorized(record):
            raise SensitiveAccessRequired(
                "Protected content requires one-time user permission for this operation"
            )
        return data

    @contextmanager
    def operation(self, review, approved):
        if self.grants is not None:
            raise ValueError("Nested grants are not allowed")
        resources = review.get("access", [])
        if resources and not approved:
            raise SensitiveAccessRequired("User denied access to protected content")
        for record in resources:
            current = self.inspect(record["path"])
            if current["fingerprint"] != record["fingerprint"]:
                raise ValueError("Protected file changed since review; request fresh permission")
        self.grants = {r["path"]: r["fingerprint"] for r in resources} if approved else {}
        try:
            yield
        finally:
            # One tool invocation, not a file/session/workspace allowlist.
            self.grants = None
