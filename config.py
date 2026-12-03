import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")

    # SQLite works out of the box. For MySQL use e.g. mysql+pymysql://user:password@localhost:3306/minerva_db
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///minerva.db")

    # Folder of course material to index (searched recursively)
    DOCUMENT_DIRECTORY = os.getenv("DOCUMENT_DIRECTORY", "documents")

    LLM_MODEL = os.getenv("LLM_MODEL", "deepseek/deepseek-chat")
    EMBED_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-mpnet-base-v2")

    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5001"))
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
