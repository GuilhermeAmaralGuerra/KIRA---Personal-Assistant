"""Constantes e caminhos da aplicação (modo desenvolvimento e executável)."""

import os
import sys
from pathlib import Path

APP_NAME = "KIRA"
APP_VERSION = "1.2.0"
ASSISTANT_NAME = "KIRA"
WINDOW_TITLE = "KIRA"
SINGLE_INSTANCE_NAME = "KIRA-Assistente"
EXECUTABLE_NAME = "KIRA.exe"

IS_FROZEN = getattr(sys, "frozen", False)

if IS_FROZEN:
    # PyInstaller: arquivos empacotados ficam em _MEIPASS; dados ficam ao lado do .exe.
    BUNDLE_DIR = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    APP_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = APP_DIR = Path(__file__).resolve().parents[2]

FRONTEND_INDEX = BUNDLE_DIR / "frontend" / "dist" / "index.html"
# Ícone gerado a partir do mascote (scripts/generate_icon.py).
ICON_FILE = BUNDLE_DIR / ("assets" if IS_FROZEN else "backend/assets") / "icon.ico"
DATA_DIR = APP_DIR / "data"
SETTINGS_FILE = DATA_DIR / "settings.json"
NOTES_FILE = DATA_DIR / "notes.json"
CHAT_FILE = DATA_DIR / "conversa.json"  # formato antigo (migrado para data/conversas/)
CONVERSATIONS_DIR = DATA_DIR / "conversas"
REMINDERS_FILE = DATA_DIR / "lembretes.json"
ACTIONS_LOG_FILE = DATA_DIR / "acoes.jsonl"
# Memória da KIRA: arquivos .md e .json que ela (via Claude) lê e atualiza a cada conversa.
MEMORY_DIR = DATA_DIR / "memoria"
# Arquivos internos da integração com o Claude (fora da memória: o Claude não tem acesso).
CLAUDE_WORK_DIR = DATA_DIR / ".kira"
ATTACHMENTS_DIR = CLAUDE_WORK_DIR / "anexos"
BROWSER_PROFILE_DIR = CLAUDE_WORK_DIR / "navegador"

# Em desenvolvimento, aponte para o Vite (ex.: http://localhost:5173) para ter hot reload.
DEV_SERVER_URL = os.environ.get("KIRA_DEV_URL") or os.environ.get("ILHA_DEV_URL")

THEME_BACKGROUNDS = {"dark": "#0b0b0f", "graphite": "#1b1c22", "light": "#f6f6f8"}
