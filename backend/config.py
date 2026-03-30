from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bus_api_service_key: str = "YOUR_SERVICE_KEY"
    bus_api_base_url: str = (
        "http://apis.data.go.kr/1613000/ArvlInfoInqireService"
        "/getSttnAcctoArvlPrearngeInfoList"
    )
    bus_city_code: int = 24  # 광주광역시 (25=대전, 24=광주)

    backend_host: str = "localhost"
    backend_port: int = 8000
    frontend_port: int = 8501
    database_url: str = "./data/bus_arrival.db"

settings = Settings()
