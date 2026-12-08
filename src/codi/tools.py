"""Bounded workspace tools. Model-provided paths are always treated as untrusted."""

import difflib
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from langchain_core.tools import StructuredTool

from .privacy import Privacy, SensitiveAccessRequired, operation_id

BLOCKED = {".git", ".venv", "node_modules", ".codi", ".ssh", ".aws"}
LIMIT = 24000


class Workspace:
    def __init__(
        self,
        root: Path,
        protected_roots=(),
        control=None,
        runner_url="",
        runner_token="",
    ):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Workspace must be a directory")
        self.control = control
        self.runner_url, self.runner_token = runner_url, runner_token
        self.before_tests = None
        self.search_index = {}
        self.privacy = Privacy(self.root, protected_roots)
        self.consumed_reviews = set()

    def preview_content(self, path):
        return self.privacy.read(path).decode()

    def path(self, name: str) -> Path:
        return self.privacy.check(name)

    def fingerprint(self, name):
        return self.privacy.inspect(name)["fingerprint"]

    def review_call(self, name, args):
        """Prepare only metadata. Never preview protected file contents before consent."""
        records = []
        if name in {"read_file", "write_file", "replace_text"}:
            record = self.privacy.inspect(
                args["path"], args.get("content") if name == "write_file" else args.get("new")
            )
            if record["reason"]:
                records.append(record)
        elif name in {"list_files", "search"}:
            record = self.privacy.inspect(args.get("directory", "."))
            if record["reason"]:
                records.append(record)
        elif name == "run_tests":
            requested = args.get("sensitive_files") or []
            if (
                not isinstance(requested, list)
                or len(requested) > 20
                or not all(isinstance(p, str) for p in requested)
            ):
                raise ValueError("Specify at most 20 exact sensitive file paths")
            target = args.get("target", ".")
            target_record = self.privacy.inspect(target)
            if target_record["reason"] and self.privacy.resolve(target).is_file():
                records.append(target_record)
            for filename in requested:
                path = self.privacy.resolve(filename)
                if not path.is_file():
                    raise ValueError("Test access must name individual existing files, never a directory")
                record = self.privacy.inspect(filename)
                record["reason"] = record["reason"] or "Explicit file access for this test run"
                records.append(record)
        unique = {record["path"]: record for record in records}
        return {
            "review_id": uuid.uuid4().hex,
            "operation_id": operation_id(name, args),
            "access": list(unique.values()),
        }

    @contextmanager
    def operation(self, name, args, review, approved):
        if review["operation_id"] != operation_id(name, args):
            raise ValueError("Permission does not match this exact operation")
        review_id = review.get("review_id")
        if not review_id or review_id in self.consumed_reviews:
            raise ValueError("Permission was already consumed or is invalid")
        self.consumed_reviews.add(review_id)
        with self.privacy.operation(review, approved):
            yield

    def list_files(self, directory: str = ".") -> str:
        """List source files and folders. Protected entries are omitted without reading their contents."""
        result = []
        omitted = 0
        for p in sorted(self.path(directory).iterdir()):
            rel = str(p.relative_to(self.root))
            try:
                self.path(rel)
            except (ValueError, OSError):
                omitted += 1
                continue
            result.append(p.name + ("/" if p.is_dir() else ""))
            if len(result) == 200:
                break
        if omitted:
            result.append("[Protected entries omitted. Request a specific file only if required.]")
        return "\n".join(result)

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> str:
        """Read numbered UTF-8 lines. Sensitive content requires one-time user permission."""
        if start_line < 1 or end_line < start_line or end_line - start_line > 500:
            raise ValueError("Invalid line range (maximum 501 lines)")
        data = self.privacy.read(path).decode("utf-8")
        lines = data.splitlines(keepends=True)
        return "".join(f"{i}: {line}" for i, line in enumerate(lines, 1) if start_line <= i <= end_line)[
            :LIMIT
        ]

    def write_file(self, path: str, content: str) -> str:
        """Create/replace UTF-8 source. Edits require approval; sensitive files need one-time access."""
        if len(content.encode()) > 100000:
            raise ValueError("File exceeds 100KB limit")
        self.privacy.check(path, content)
        existing = self.privacy.resolve(path)
        mode = (existing.stat().st_mode & 0o777) if existing.exists() else 0o644
        # Open every parent relative to an anchored directory descriptor; no symlink traversal.
        with self.privacy.parent(path, create=True) as (parent, leaf):
            temporary = ".codi-write-" + uuid.uuid4().hex
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=parent)
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(content)
                os.replace(temporary, leaf, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                try:
                    os.unlink(temporary, dir_fd=parent)
                except FileNotFoundError:
                    pass
        return f"Wrote {path}"

    def delete_file(self, path: str) -> str:
        """Remove a file Codi created. Used only by Undo, never offered to the model."""
        self.privacy.check(path)
        with self.privacy.parent(path) as (parent, leaf):
            os.unlink(leaf, dir_fd=parent)
        return f"Deleted {path}"

    def replace_text(self, path: str, old: str, new: str) -> str:
        """Replace exactly one occurrence. Sensitive access is scoped to this single operation."""
        content = self.privacy.read(path).decode("utf-8")
        if len(content.encode()) > 100000:
            raise ValueError("File exceeds 100KB limit")
        if not old or content.count(old) != 1:
            raise ValueError("Old text must match exactly once")
        return self.write_file(path, content.replace(old, new, 1))

    def search(self, query: str, directory: str = ".") -> str:
        """Search safe source; excluded directories are pruned and unchanged files use a private in-memory index."""
        if not query or len(query) > 500:
            raise ValueError("Query must have 1–500 characters")
        hits, count = [], 0
        for current, folders, files in os.walk(self.path(directory), followlinks=False):
            safe = []
            for folder in folders:
                rel = str((Path(current) / folder).relative_to(self.root))
                try:
                    self.privacy.resolve(rel)
                    if not self.privacy.name_reason(rel, directory=True):
                        safe.append(folder)
                except (ValueError, OSError):
                    pass
            folders[:] = safe
            for filename in files:
                if self.control:
                    self.control.check()
                count += 1
                if count > 10000:
                    return "\n".join(hits) + "\n[Search scan limit reached]"
                rel = str((Path(current) / filename).relative_to(self.root))
                try:
                    p = self.privacy.resolve(rel)
                    if self.privacy.name_reason(rel) or not p.is_file():
                        continue
                    stamp = self.privacy.signature(p.stat())
                    cached = self.search_index.get(rel)
                    if cached and cached[0] == stamp:
                        lines = cached[1]
                    else:
                        lines = self.privacy.read(rel).decode("utf-8").splitlines()
                        if len(self.search_index) >= 256:
                            self.search_index.clear()
                        self.search_index[rel] = (stamp, lines)
                    for number, line in enumerate(lines, 1):
                        if query in line:
                            hits.append(f"{rel}:{number}:{line[:300]}")
                        if len(hits) >= 50:
                            return "\n".join(hits)
                except (ValueError, OSError, UnicodeError):
                    continue
        return "\n".join(hits)

    @contextmanager
    def execution_snapshot(self):
        """Never mount the original workspace. Copy only files permitted for this operation."""
        with tempfile.TemporaryDirectory(prefix="codi-safe-tests-") as directory:
            snapshot = Path(directory)
            count, size = 0, 0
            self.excluded_entries = 0
            for current, directories, files in os.walk(self.root, followlinks=False):
                if self.control:
                    self.control.check()
                parent = Path(current)
                # Prune inaccessible/system directories; sensitive directories may contain exact approved files.
                kept = []
                for folder in directories:
                    rel = str((parent / folder).relative_to(self.root))
                    try:
                        self.privacy.resolve(rel)
                        grants = self.privacy.grants or {}
                        if self.privacy.name_reason(rel, directory=True) and not any(
                            name.startswith(rel + "/") for name in grants
                        ):
                            self.excluded_entries += 1
                            continue
                        kept.append(folder)
                    except (ValueError, OSError):
                        self.excluded_entries += 1
                directories[:] = kept
                for filename in files:
                    if self.control:
                        self.control.check()
                    count += 1
                    if count > 10000:
                        raise ValueError("Workspace exceeds the 10,000-file sandbox scan limit")
                    rel = str((parent / filename).relative_to(self.root))
                    try:
                        data = self.privacy.read(rel)
                    except (ValueError, OSError):
                        self.excluded_entries += 1
                        continue
                    size += len(data)
                    if size > 32_000_000:
                        raise ValueError("Sandbox source snapshot exceeds 32MB")
                    dest = snapshot / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
            yield snapshot

    def run_tests(
        self, target: str = ".", sensitive_files: list[str] | None = None, framework: str = "pytest"
    ) -> str:
        """Verify code with pytest, Node tests, TypeScript or ESLint in the separate Docker runner. Protected inputs require exact one-operation consent via sensitive_files."""
        from .runner_client import run_snapshot

        if framework not in {"pytest", "node", "typescript", "eslint"}:
            raise ValueError("Unsupported framework")
        rel = str(self.privacy.resolve(target).relative_to(self.root))
        if rel.startswith("-"):
            raise ValueError("Invalid target")
        for filename in sensitive_files or []:
            record = self.privacy.inspect(filename)
            if not self.privacy.resolve(filename).is_file() or not self.privacy.authorized(record):
                raise SensitiveAccessRequired("Test input requires one-operation permission")
        if self.before_tests:
            self.before_tests()
        with self.execution_snapshot() as snapshot:
            if not (snapshot / rel).exists():
                raise ValueError("Test target is absent from the filtered snapshot")
            result = run_snapshot(snapshot, self.runner_url, self.runner_token, rel, framework, self.control)
            result["privacy_notice"] = (
                "Verification covered a filtered copy. Protected files were omitted except exact inputs approved for this operation."
            )
            return json.dumps(result)

    def diff(self, path: str, content: str) -> str:
        p = self.path(path)
        before = self.privacy.read(path).decode() if p.exists() else ""
        return "".join(
            difflib.unified_diff(
                before.splitlines(True), content.splitlines(True), fromfile=path, tofile=path
            )
        )[:LIMIT]

    def tree(self, directory=".", offset=0, limit=200):
        """Authenticated user-only metadata. Never a model tool; never returns file contents."""
        root = self.privacy.resolve(directory, metadata=True)
        if not root.is_dir():
            raise ValueError("Folder is unavailable")
        children = []
        with os.scandir(root) as listing:
            for entry in listing:
                path = str((root / entry.name).relative_to(self.root))
                kind = (
                    "symlink"
                    if entry.is_symlink()
                    else ("directory" if entry.is_dir(follow_symlinks=False) else "file")
                )
                reason = "Linked items cannot be accessed" if kind == "symlink" else None
                try:
                    self.privacy.resolve(path)
                except (ValueError, OSError) as error:
                    reason = str(error)
                reason = reason or self.privacy.name_reason(path, directory=kind == "directory")
                children.append(
                    {
                        "name": entry.name,
                        "path": path,
                        "kind": kind,
                        "protected": bool(reason),
                        "reason": reason or "Source is scanned before access",
                    }
                )
        children.sort(key=lambda entry: (entry["kind"] != "directory", entry["name"].casefold()))
        return {
            "directory": directory,
            "entries": children[offset : offset + limit],
            "total": len(children),
            "has_more": offset + limit < len(children),
        }

    def tools(self):
        return [
            StructuredTool.from_function(f)
            for f in [
                self.list_files,
                self.read_file,
                self.search,
                self.write_file,
                self.replace_text,
                self.run_tests,
            ]
        ]
