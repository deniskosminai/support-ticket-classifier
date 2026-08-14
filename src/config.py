"""Конфигурация проекта: пути, категории, приоритеты, пороги."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

CATEGORIES = ["вопрос", "заявка", "жалоба", "техпроблема", "спам", "другое"]
PRIORITIES = ["critical", "high", "normal", "low"]
PRIORITY_ORDER = {"critical": 0, "high": 1, "normal": 2, "low": 3}
STATUSES = ["новая", "в работе", "решена"]

DEFAULT_CONFIDENCE_THRESHOLD = 0.78
MAX_TEXT_LEN = 5000
LLM_RETRIES = 1
LLM_TIMEOUT_SEC = 45
LLM_MODEL = "gemini-3.1-flash-lite-preview"

STORE_FILE = BASE_DIR / "data" / "store.json"
LOG_FILE = BASE_DIR / "data" / "app.log"
ETALON_FILE = BASE_DIR / "etalon" / "golden.csv"


def load_env() -> dict:
    """Чтение .env без сторонних зависимостей (python-dotenv не обязателен)."""
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


ENV = load_env()
API_KEY = ENV.get("GEMINI_API_KEY", "") or ""