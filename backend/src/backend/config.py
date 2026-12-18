from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    llm_base_url: str
    llm_model: str
    llm_api_key: str = "not-needed"

    mcp_neo4j_url: str

    # Chat sessions as JSON files (#116); off by default, see README.
    session_log: bool = False
    session_log_dir: str = "logs/sessions"


    model_config = SettingsConfigDict(
        env_file=".env", 
        extra="ignore",
    )

settings = Settings()