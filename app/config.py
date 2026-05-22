from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Scrape Task Estimator"
    app_env: str = "development"
    log_level: str = "INFO"

    # Unified deep-debug switch for probe-style logs.
    pipeline_debug: bool = False
    pipeline_debug_sample_limit: int = 5

    request_timeout: int = 40
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/145.0.0.0 Safari/537.36"
    )
    user_agent_rotation_enabled: bool = True
    user_agent_pool: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36||"
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36||"
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
    )
    http_retry_max_attempts: int = 3
    http_retry_base_delay_seconds: float = 1.0
    http_retry_max_delay_seconds: float = 8.0
    http_retry_on_statuses: str = "403,429,500,502,503,504"

    pipeline_timeout_seconds: int = 300
    stage_timeout_evaluate: int = 45
    stage_timeout_api_enrich: int = 60
    stage_timeout_api_enrich_quick: int = 12
    stage_timeout_strategy_validate: int = 120
    stage_timeout_run: int = 180
    stage_timeout_adaptive_switch: int = 180

    openai_api_key: str = ""

    # Proxy rotation
    proxy_rotation_enabled: bool = False
    proxy_list: str = ""  # ||‑separated proxy URLs, e.g. http://user:pass@host:port

    # D0.3 Runtime budgets
    runtime_budget_max_api_pages: int = 30
    runtime_budget_max_listing_pages: int = 50
    runtime_budget_max_detail_pages: int = 200
    runtime_budget_max_output_records: int = 500

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()