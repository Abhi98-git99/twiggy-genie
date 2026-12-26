"""All settings come from the environment (or a local .env file)."""

from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    base_url: str = "http://localhost:8000"
    public_host: str = ""
    render_external_url: str = ""  # set by Render itself
    render_git_commit: str = ""
    port: int = 8000
    sim_speed: float = 1.0

    weather_url: str = "https://api.open-meteo.com/v1/forecast"  # empty turns it off
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-3.1-flash-lite"
    llm_fallback_api_key: str = ""
    llm_fallback_base_url: str = ""
    llm_fallback_model: str = ""

    chat_messages_per_minute: int = 20
    eval_tokens_per_minute: int = 60

    @property
    def sqlalchemy_url(self) -> str:
        """Neon gives a postgresql:// URL; SQLAlchemy needs to know the driver is psycopg 3."""
        scheme, separator, rest = self.database_url.strip().partition("://")
        if not separator or not scheme.startswith("postgres"):
            # Never print the value: it holds the password.
            raise ValueError(
                "DATABASE_URL must start with postgresql:// (no quotes, no 'psql', no 'NAME=')."
            )
        return f"postgresql+psycopg://{rest}"

    @property
    def public_origin(self) -> str:
        return (self.render_external_url or self.base_url).rstrip("/")

    @property
    def allowed_hosts(self) -> list[str]:
        """Hosts the MCP transport accepts (DNS rebinding protection)."""
        hosts = {urlsplit(self.public_origin).netloc, urlsplit(self.base_url).netloc}
        hosts.add(self.public_host)
        return sorted(h for h in hosts if h) + ["localhost:*", "127.0.0.1:*"]

    @property
    def secure_cookies(self) -> bool:
        return self.public_origin.startswith("https://")


settings = Settings()
