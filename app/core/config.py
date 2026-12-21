from base64 import urlsafe_b64encode
from functools import lru_cache
from cryptography.fernet import Fernet
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    vercel_env: str = ""
    app_name: str = "Meridin Instagram Automation"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "meridin_instagram"
    public_base_url: str = "https://instagram-automation-kx8n.onrender.com"

    # Shared Instagram Business Login app used for merchant self-onboarding.
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    instagram_login_embed_url: str = ""
    instagram_oauth_redirect_uri: str = ""
    instagram_webhook_verify_token: str = ""
    instagram_oauth_dashboard_url: str = "https://ig-app.meridin.in/dashboard/"
    instagram_recovery_enabled: bool = False
    instagram_graph_version: str = "v24.0"

    jwt_secret: str = "change-me-in-production"
    token_encryption_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    admin_email: str = ""
    admin_password: str = ""

    cors_origins: str = "http://localhost:8000,http://localhost:5173"


    llm_enabled: bool = False
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_style: str = "responses"
    llm_api_key: str = ""
    llm_model: str = "gpt-4.1-mini"
    llm_timeout_seconds: int = 20
    llm_max_output_tokens: int = 700
    llm_input_cost_per_million_usd: float = 0.0
    llm_output_cost_per_million_usd: float = 0.0
    tier1_confidence_threshold: float = 0.65
    tier2_confidence_threshold: float = 0.72

    # Optional CLIP image-to-catalogue retrieval; heavyweight dependencies are separate.
    visual_search_enabled: bool = False
    clip_model_name: str = "openai/clip-vit-base-patch32"
    visual_similarity_threshold: float = 0.72
    visual_match_margin: float = 0.035
    visual_image_max_bytes: int = 8 * 1024 * 1024

    # Cloudflare R2 public product-image storage. Use a custom public domain for R2_PUBLIC_BASE_URL.
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_public_base_url: str = ""
    product_image_max_bytes: int = 4 * 1024 * 1024

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if "production" not in {self.app_env.strip().casefold(), self.vercel_env.strip().casefold()}:
            return self
        if "*" in self.cors_list:
            raise RuntimeError("Production CORS_ORIGINS must contain explicit origins.")
        # Do not include a configured secret in startup error messages.
        if len(self.jwt_secret.strip().encode()) < 32 or self.jwt_secret == "test-only-jwt-secret-not-for-production":
            raise RuntimeError("Production JWT_SECRET must be a unique secret of at least 32 bytes.")
        configured_key = self.token_encryption_key.strip().encode()
        if configured_key == urlsafe_b64encode(b"0123456789abcdef" * 2):
            raise RuntimeError("Production TOKEN_ENCRYPTION_KEY cannot use the historical CI fixture.")
        try:
            Fernet(configured_key)
        except ValueError:
            raise RuntimeError("Production TOKEN_ENCRYPTION_KEY must be a valid Fernet key.") from None
        return self

    @property
    def cors_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
