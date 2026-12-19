"""Central settings. Edit here, or override with environment variables / a .env file."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:
    pass

# ---- Identity -------------------------------------------------------------
ASSISTANT_NAME = os.getenv("ASSISTANT_NAME", "Cosmos")   # the name you call her by
OWNER_NAME = os.getenv("OWNER_NAME", "Ayush")

# Extra spellings of her name, comma separated. Useful if speech-to-text writes it in
# Devanagari, e.g. WAKE_ALIASES=कॉसमॉस,कॉस्मोस
WAKE_ALIASES = [a.strip() for a in os.getenv("WAKE_ALIASES", "").split(",") if a.strip()]

# ---- Model backend ----------------------------------------------------------
BACKEND = os.getenv("BACKEND", "ollama")                  # "ollama" or "nvidia"
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")

# ---- Laptop access ------------------------------------------------------------
# Files the assistant may read live ONLY inside this folder.
WORKSPACE = Path(os.getenv("WORKSPACE", str(Path.home() / "Documents"))).resolve()

# Apps she may open: spoken name -> Windows command. Add your own here.
APPS = {
    "chrome": "chrome",
    "notepad": "notepad",
    "calculator": "calc",
    "vs code": "code",
    "visual studio code": "code",
    "file explorer": "explorer",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "terminal": "wt",
    "command prompt": "cmd",
}

# Tools in this set run WITHOUT a y/N prompt. Leave empty to be asked every time.
ALWAYS_ALLOW = set()
