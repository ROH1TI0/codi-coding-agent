from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["ollama", "gemini", "openai"]


def endpoint(value):
    if value is None or not value.strip():
        return None
    value = value.strip().rstrip("/")
    url = urlsplit(value)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ValueError("Use an http:// or https:// server URL without credentials, query, or fragment")
    return value


class ModelConnection(BaseModel):
    provider: Provider
    base_url: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    api_key: SecretStr | None = None

    @field_validator("base_url", "ollama_base_url")
    @classmethod
    def valid_url(cls, value, info):
        result = endpoint(value)
        if info.field_name == "ollama_base_url" and result is None:
            raise ValueError("Enter the Ollama server URL")
        return result


class Configuration(ModelConnection):
    model: str = Field(default="", max_length=200)
    workspace: str = Field(min_length=1, max_length=4096)

    @field_validator("model", "workspace")
    @classmethod
    def nonempty(cls, value, info):
        if info.field_name == "workspace" and not value.strip():
            raise ValueError("A value is required")
        return value.strip()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CODI_", env_file=".env", extra="ignore", populate_by_name=True
    )
    provider: Provider = "ollama"
    model: str = ""
    base_url: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    gemini_api_key: SecretStr | None = Field(None, validation_alias="GEMINI_API_KEY")
    openai_api_key: SecretStr | None = Field(None, validation_alias="OPENAI_API_KEY")
    workspace: Path = Path("Calculator")
    data_dir: Path = Path(".codi")
    ui_dir: Path = Path("ui/dist")
    api_token: str = ""
    local_access: bool = False
    desktop_token: str = ""
    desktop_url: str = "http://host.docker.internal:8765"
    max_steps: int = Field(20, ge=1, le=100)
    max_tokens: int = Field(50000, ge=1)
    run_timeout: int = Field(300, ge=1, le=3600)
    workspaces_root: Path | None = None
    host_project: str | None = None
    runner_url: str = "http://runner:9000"
    runner_token: str = ""
    context_tokens: int = Field(4096, ge=4096, le=200000)
    max_output_tokens: int = Field(1024, ge=256, le=16000)
    model_timeout: int = Field(180, ge=1, le=600)
    ollama_thinking: bool | None = False
    private_result_ttl: int = Field(900, ge=0, le=86400)


def make_model(s: Settings):
    if not s.model.strip():
        raise ValueError("Choose a model with the model selector or set CODI_MODEL before starting a task")
    from dotenv import load_dotenv

    load_dotenv(override=False)
    if s.provider == "ollama":
        from langchain_ollama import ChatOllama

        # Native Ollama API: never send a cloud API key or require a placeholder key.
        return ChatOllama(
            model=s.model,
            base_url=s.ollama_base_url,
            num_predict=s.max_output_tokens,
            num_ctx=s.context_tokens,
            reasoning=s.ollama_thinking,
            client_kwargs={"timeout": s.model_timeout},
        )
    if s.provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=s.model,
            google_api_key=s.gemini_api_key.get_secret_value() if s.gemini_api_key else None,
            timeout=s.model_timeout,
            max_retries=2,
            max_output_tokens=s.max_output_tokens,
        )
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=s.model,
        base_url=s.base_url or None,
        api_key=s.openai_api_key.get_secret_value()
        if s.openai_api_key
        else ("local" if s.base_url else None),
        timeout=s.model_timeout,
        max_retries=2,
        max_tokens=s.max_output_tokens,
    )
