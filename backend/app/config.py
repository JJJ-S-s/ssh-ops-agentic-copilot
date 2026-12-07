from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """服务端配置，全部来自环境变量或 backend/.env。"""

    app_name: str = "SSH 运维 Agentic Copilot API"
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'copilot.db').as_posix()}"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # LLM 配置：兼容 OpenAI 协议的服务
    llm_api_key: str = "sk-a33ff74610a544e4b44fa4b08104ef57"
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.1

    # SSH 配置：凭据不经过前端，只由服务端受控执行器使用
    ssh_port: int = 22
    ssh_username: str = ""
    ssh_password: str = ""
    ssh_key_path: str = ""
    ssh_connect_timeout: int = 10
    ssh_command_timeout: int = 60

    max_plan_steps: int = 8

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
