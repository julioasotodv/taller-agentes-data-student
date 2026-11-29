from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = DATA_DIR / "chatbot.db"

MODEL_NAME = os.getenv("PYDANTIC_AI_MODEL", "google:gemini-3.1-flash-lite")
INSECURE_SSL = os.getenv("PYDANTIC_AI_INSECURE_SSL", "").lower() in {"1", "true", "yes"}
