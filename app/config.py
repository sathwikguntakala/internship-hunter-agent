"""Settings, read from environment variables or a .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DB_PATH = os.getenv("DB_PATH", str(ROOT / "data" / "hunter.db"))
CHECKPOINT_PATH = os.getenv("CHECKPOINT_PATH", str(ROOT / "data" / "checkpoints.db"))
SAMPLE_JOBS = ROOT / "data" / "sample_jobs.json"

# Any OpenAI-compatible API works. The defaults are for Groq.
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

# Optional. When set, the whole app asks for this password (HTTP Basic, any username).
APP_PASSWORD = os.getenv("APP_PASSWORD", "")

CACHE_HOURS = 6  # Remotive asks for at most about 4 fetches a day
MAX_AGENT_STEPS = 4
