"""Configuration de l'API, lue exclusivement depuis les variables d'environnement.

Aucun secret n'a de valeur par défaut exploitable : en production, les valeurs
proviennent de Secrets Kubernetes (ou du fichier .env en local).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    log_level: str = "INFO"

    # Base de données
    database_url: str = "sqlite:///./local.db"

    # Authentification (JWT signé HS256)
    jwt_secret: str
    jwt_ttl_minutes: int = 60

    # Stockage objet (API S3 - Garage)
    s3_endpoint: str = "http://localhost:3900"
    s3_region: str = "garage"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket_images: str = "pcb-images"
    s3_bucket_reports: str = "pcb-reports"
    # Clé de chiffrement côté serveur fournie par le client (SSE-C), 32 octets en base64
    s3_sse_key: str = ""

    # File de messages
    amqp_url: str = "amqp://guest:guest@localhost:5672/"
    amqp_queue: str = "pcb.tasks"

    # Taille maximale d'une image téléversée (octets)
    max_upload_bytes: int = 10 * 1024 * 1024

    # Comptes initiaux (créés au démarrage s'ils n'existent pas)
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
