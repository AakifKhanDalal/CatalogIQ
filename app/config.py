from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://catalogiq_user:catalogiq_pass@localhost:5432/catalogiq_db"
    app_env: str = "development"
    log_level: str = "INFO"

    # Configurable Matching Thresholds (Initial heuristics, not probabilities)
    threshold_very_high: float = 95.0
    threshold_high: float = 80.0
    threshold_manual_review: float = 60.0
    auto_merge_enabled: bool = False

    # Configurable Component Weights
    weight_name: float = 0.45
    weight_brand: float = 0.20
    weight_attributes: float = 0.25
    weight_description: float = 0.10

    class Config:
        env_file = ".env"


settings = Settings()