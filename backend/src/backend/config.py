from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    llm_base_url: str
    llm_model: str
    llm_api_key: str = "not-needed"

    model_config = SettingsConfigDict(
        env_file=".env", 
        extra="ignore",
    )

settings = Settings()