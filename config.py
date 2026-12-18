"""Centralised configuration. Values can be overridden with environment variables."""
import os
from pathlib import Path

try:  # optional .env support
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
SCREENSHOT_DIR = STORAGE_DIR / "screenshots"
DB_PATH = Path(os.getenv("SHIPCHECK_DB", STORAGE_DIR / "shipcheck.db"))
CHROMA_DIR = STORAGE_DIR / "chroma"
KNOWLEDGE_DIR = BASE_DIR / "rag" / "knowledge"
_AXE_CANDIDATES = [BASE_DIR / "node_modules" / "axe-core" / "axe.min.js", BASE_DIR / "vendor" / "axe.min.js"]
AXE_JS_PATH = next((c for c in _AXE_CANDIDATES if c.exists()), _AXE_CANDIDATES[-1])


def _find_chrome():
    """CHROME_PATH, else a system Chromium (used on Streamlit Cloud via packages.txt), else None (Playwright's own)."""
    import shutil
    explicit = os.getenv("CHROME_PATH")
    if explicit:
        return explicit
    for name in ("chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


CHROME_EXECUTABLE = _find_chrome()
BROWSER_ARGS = ["--no-sandbox", "--disable-dev-shm-usage"]

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "90"))
MAX_AI_ISSUES = int(os.getenv("MAX_AI_ISSUES", "6"))

# SECURITY: only enable for the bundled demo site / local development.
ALLOW_PRIVATE = os.getenv("SHIPCHECK_ALLOW_PRIVATE", "0") == "1"
ALLOWED_PORTS = {80, 443, 8080, 8443}

VIEWPORTS = {
    "mobile": {"width": 390, "height": 844},
    "desktop": {"width": 1440, "height": 900},
}

NAV_TIMEOUT_MS = 30_000
HTTP_TIMEOUT_S = 8.0
LIGHTHOUSE_TIMEOUT_S = 150
MAX_LINKS_CHECKED = 40
MAX_SCRIPTS_SCANNED = 5
MAX_RESPONSE_BYTES = 500_000
MAX_REDIRECTS = 5
LINK_CONCURRENCY = 8


# --- Hosted services (all optional; set as env vars or Streamlit secrets) ---
PAGESPEED_API_KEY = os.getenv("PAGESPEED_API_KEY", "")
PSI_TIMEOUT_S = float(os.getenv("PSI_TIMEOUT_S", "100"))

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto")  # auto | groq | ollama | none
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
GROQ_URL = os.getenv("GROQ_URL", "https://api.groq.com/openai/v1")
GROQ_TIMEOUT_S = float(os.getenv("GROQ_TIMEOUT_S", "30"))

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")  # service_role key; keep server-side only
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "screenshots")
