import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./bolao.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

SECRET_KEY = os.getenv("SECRET_KEY", "sua_chave_secreta_super_segura_aqui_12345")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

# CORS Configuration
cors_origins_str = os.getenv("CORS_ORIGINS", "")
if cors_origins_str:
    if cors_origins_str.strip() == "*":
        CORS_ORIGINS = ["*"]
    else:
        CORS_ORIGINS = [orig.strip() for orig in cors_origins_str.split(",") if orig.strip()]
else:
    CORS_ORIGINS = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]
