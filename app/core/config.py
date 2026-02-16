from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    APP_NAME: str = "Novel Reader API"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # AI Provider
    GROQ_API_KEY: str = ""
    USE_GROQ: bool = False
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    
    # TTS
    GOOGLE_APPLICATION_CREDENTIALS: str = ""
    
    class Config:
        env_file = ".env"

@lru_cache()
def get_settings():
    return Settings()
