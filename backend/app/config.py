from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Waypoint Concierge"
    member_id: str = "mem_demo_001"
    monitor_interval_seconds: float = 2.0
    mct_minutes: int = 60
    max_fare_delta: float = 850.0
    max_layover_hours: float = 6.0
    cabin_floor: str = "BUSINESS"
    auto_approve: bool = True
    amadeus_client_id: str = ""
    amadeus_client_secret: str = ""
    amadeus_base_url: str = "https://test.api.amadeus.com"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def amadeus_enabled(self) -> bool:
        return bool(self.amadeus_client_id and self.amadeus_client_secret)


settings = Settings()
