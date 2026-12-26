from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/groundproof.db"
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    jwt_expire_minutes: int = 600
    admin_email: str = "admin@example.com"
    admin_password: str = "change-me-admin"
    demo_seed: bool = True
    storage_dir: str = "./data/storage"
    # Adapters: "mock" is the default; "real" only works with credentials.
    cutoff_adapter: str = "mock"          # mock | hansen | whisp
    hansen_version: str = "GFC-2024-v1.12"   # Hansen/UMD Global Forest Change release (loss through 2024)
    hansen_base_url: str = "https://storage.googleapis.com/earthenginepartners-hansen"
    hansen_tree_cover_pct: int = 30       # tree-cover-2000 threshold that counts as forest baseline
    hansen_min_loss_ha: float = 0.09      # about one 30 m pixel
    pc_subscription_key: str = ""         # optional: higher Planetary Computer rate limits
    forest_gate: bool = True              # real imagery: only flag pixels that were forest at the cut-off (Hansen)
    imagery_workers: int = 8              # parallel scene reads in stac mode
    imagery_mode: str = "offline"         # offline | stac
    stac_url: str = "https://earth-search.aws.element84.com/v1"   # Sentinel-2 L2A COGs, public, no key
    stac_url_s1: str = "https://planetarycomputer.microsoft.com/api/stac/v1"   # Sentinel-1 RTC (anonymous SAS token)
    gee_service_account_json: str = ""
    firms_map_key: str = ""
    # Commercial tasking: off by default, budget capped, human approval required.
    iceye_enabled: bool = False
    iceye_api_key: str = ""
    tasking_monthly_budget_eur: float = 5000.0
    tasking_four_eyes: bool = True
    # Monitoring thresholds
    min_clearing_ha: float = 0.5
    ndvi_drop_threshold: float = 0.25
    sar_drop_db: float = 3.0
    # AI layer: 'offline' (templated, no network, default) or 'anthropic' (needs ANTHROPIC_API_KEY)
    ai_provider: str = "offline"
    anthropic_api_key: str = ""
    ai_model: str = "claude-sonnet-5-5"
    ai_base_url: str = "https://api.anthropic.com"
    ai_max_tokens: int = 1200
    # Pilot pricing (ASSUMPTIONS from the go-to-market pack; edit in .env, never hard-code in the UI)
    pilot_min_plots: int = 50
    pilot_max_plots: int = 100
    pilot_min_price_eur: float = 2500.0
    pilot_max_price_eur: float = 6000.0
    pilot_extra_plot_eur: float = 50.0   # assumption: not in the source document
    pilot_deposit_pct: int = 40          # document says 30-50 %
    field_plot_eur: float = 90.0
    sar_case_eur: float = 400.0
    tier_b_year_eur: float = 27000.0
    # Pre-audit
    preaudit_sla_hours: int = 48
    public_intake_enabled: bool = True
    public_intake_max_plots: int = 50
    public_base_url: str = ""            # e.g. https://app.example.com (used in emails/links)
    # Email (optional). Without SMTP_HOST nothing is sent; the UI shows the text to copy instead.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    # C2PA / signing
    c2pa_cert_path: str = ""
    c2pa_key_path: str = ""


    @field_validator("jwt_secret", "admin_password", mode="before")
    @classmethod
    def _empty_means_default(cls, v, info):
        return v if v else cls.model_fields[info.field_name].default

    @property
    def synthetic_allowed(self) -> bool:
        """Synthetic (mock) cut-off values and offline imagery are only for demos. Never on real client data."""
        return self.demo_seed

    @property
    def insecure_defaults(self) -> bool:
        return self.jwt_secret.startswith("dev-only") or self.admin_password == "change-me-admin"


@lru_cache
def get_settings() -> Settings:
    return Settings()
