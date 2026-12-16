from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    host: str = "127.0.0.1"
    port: int = 3001
    app_origin: str = "http://localhost:5173"
    cookie_secure: bool | None = None
    node_env: str = "development"
    rate_limit_enabled: bool = True
    enable_docs: bool = True
    # 32 random bytes, base64. Encrypts saved model keys and tool headers.
    master_encryption_key: str | None = None
    # Comma-separated hosts the http_request tool may call. Empty disables the tool.
    tool_http_allowed_hosts: str = ""
    # Limits per flow run; the number of runs at once is `tenants.max_concurrent_runs`.
    run_max_steps: int = 25
    run_timeout_seconds: int = 300
    run_max_tokens: int = 100_000
    # Runs one worker process executes at the same time.
    worker_concurrency: int = 4

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.node_env == "production"

    @property
    def http_allowed_hosts(self) -> frozenset[str]:
        hosts = (host.strip().lower() for host in self.tool_http_allowed_hosts.split(","))
        return frozenset(host for host in hosts if host)


@lru_cache
def get_settings() -> Settings:
    # Values come from environment variables at runtime; see doc/environment-variables.md.
    return Settings()  # type: ignore[call-arg]
