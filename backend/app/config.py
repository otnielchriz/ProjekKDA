class Settings:
    APP_NAME = "Secure Cloud Drive"
    SECRET_KEY = "secure_cloud_drive_secret_key_123"
    ALGORITHM = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES = 60
    POSTGRES_USER = "postgres"
    POSTGRES_PASSWORD = "postgres"
    POSTGRES_DB = "cloud_drive_db"
    POSTGRES_HOST = "localhost"
    POSTGRES_PORT = "5432"
    DATABASE_URL = (
        f"postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    )
    MINIO_ENDPOINT = "localhost:9000"
    MINIO_ACCESS_KEY = "admin"
    MINIO_SECRET_KEY = "password123"
    MINIO_BUCKET = "cloud-drive"
    MINIO_SECURE = False
    AES_KEY_FILE = "aes_key.bin"
settings = Settings()
