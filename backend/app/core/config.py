import json
from typing import Annotated, List, Optional, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Mio API"
    ENVIRONMENT: str = "development"
    API_V1_STR: str = "/api/v1"
    VERSION: str = "0.1.0"

    # NoDecode: evita que pydantic-settings intente json.loads("") y tire SettingsError
    # cuando la env viene vacía desde Render/Vercel.
    BACKEND_CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:8000",
        "http://localhost:8080",
        "http://127.0.0.1",
        "http://127.0.0.1:8000",
    ]
    BACKEND_CORS_ORIGIN_REGEX: Optional[str] = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str], None]) -> List[str]:
        """
        Valida y normaliza la lista de orígenes permitidos.
        Soporta:
          - None / string vacío → lista vacía (CORS solo por regex si está seteado)
          - Listas nativas de Python
          - Strings con formato JSON: '["https://mio.vercel.app"]'
          - Strings delimitados por comas: 'https://a.com, https://b.com'
        Elimina espacios en blanco, remueve trailing slashes y descarta el comodín '*'
        para mantener compatibilidad estricta con allow_credentials=True.
        """
        if v is None:
            return []
        if isinstance(v, str):
            v_trimmed = v.strip()
            if not v_trimmed:
                return []
            if v_trimmed.startswith("[") and v_trimmed.endswith("]"):
                try:
                    parsed = json.loads(v_trimmed)
                    raw_origins = parsed if isinstance(parsed, list) else [str(parsed)]
                except Exception:
                    raw_origins = [item.strip() for item in v_trimmed.strip("[]").split(",") if item.strip()]
            else:
                raw_origins = [item.strip() for item in v_trimmed.split(",") if item.strip()]
        elif isinstance(v, (list, tuple, set)):
            raw_origins = list(v)
        else:
            raw_origins = []

        cleaned_origins: List[str] = []
        for origin in raw_origins:
            if not isinstance(origin, str):
                origin = str(origin)
            origin = origin.strip().rstrip("/")
            if origin and origin != "*":
                cleaned_origins.append(origin)

        return cleaned_origins

    # Supabase Configuration
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_AVATARS_BUCKET: str = "profiles"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    FRONTEND_AUTH_CALLBACK_URL: str = ""

    # Mock Auth for local development when Supabase is paused or unavailable
    USE_MOCK_AUTH: bool = False

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()