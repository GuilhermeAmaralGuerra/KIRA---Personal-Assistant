"""Constantes e caminhos da aplicação (modo desenvolvimento e executável)."""

import os
import sys
from collections.abc import Mapping
from pathlib import Path

APP_NAME = "KIRA"
APP_VERSION = "1.2.0"
ASSISTANT_NAME = "KIRA"
WINDOW_TITLE = "KIRA"
SINGLE_INSTANCE_NAME = "KIRA-Assistente"
EXECUTABLE_NAME = "KIRA.exe"

IS_FROZEN = getattr(sys, "frozen", False)

if IS_FROZEN:
    # PyInstaller: arquivos empacotados ficam em _MEIPASS.
    BUNDLE_DIR = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    APP_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = APP_DIR = Path(__file__).resolve().parents[2]

FRONTEND_INDEX = BUNDLE_DIR / "frontend" / "dist" / "index.html"
# Ícone gerado a partir do mascote (scripts/generate_icon.py).
ICON_FILE = BUNDLE_DIR / ("assets" if IS_FROZEN else "backend/assets") / "icon.ico"
# Pasta antiga dos dados (versões anteriores): "data" ao lado do executável.
LEGACY_DATA_DIR = APP_DIR / "data"


def resolve_data_dir(environ: Mapping[str, str], home: Path) -> Path:
    """Onde ficam os dados: KIRA_DATA_DIR (se definida) ou %LOCALAPPDATA%\\KIRA, o padrão de apps do Windows.

    Fora da pasta do .exe, os dados continuam lá ao mover, atualizar ou apagar o executável.
    """
    override = environ.get("KIRA_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    local = environ.get("LOCALAPPDATA", "").strip()
    return (Path(local) if local else home / "AppData" / "Local") / APP_NAME


# KIRA_DATA_DIR definida = pasta escolhida à mão (testes, desenvolvimento): usada como está, sem migração.
DATA_DIR_OVERRIDDEN = bool(os.environ.get("KIRA_DATA_DIR", "").strip())


def set_data_dir(data_dir: Path) -> None:
    """Define a pasta de dados e todos os caminhos dentro dela."""
    global DATA_DIR, SETTINGS_FILE, NOTES_FILE, CHAT_FILE, CONVERSATIONS_DIR, REMINDERS_FILE, ACTIONS_LOG_FILE, SCHEDULE_STATE_FILE, TASKS_FILE, AGENDA_FILE
    global MEMORY_DIR, CLAUDE_WORK_DIR, ATTACHMENTS_DIR, BROWSER_PROFILE_DIR, LOGS_DIR, MEMORY_HISTORY_DIR
    DATA_DIR = data_dir
    SETTINGS_FILE = DATA_DIR / "settings.json"
    NOTES_FILE = DATA_DIR / "notes.json"
    CHAT_FILE = DATA_DIR / "conversa.json"  # formato antigo (migrado para conversas/)
    CONVERSATIONS_DIR = DATA_DIR / "conversas"
    REMINDERS_FILE = DATA_DIR / "lembretes.json"
    # Quadro de tarefas (menu Tarefas): colunas e tarefas.
    TASKS_FILE = DATA_DIR / "tarefas.json"
    # Agenda local (menu Agenda): agendas coloridas, eventos e preferências.
    AGENDA_FILE = DATA_DIR / "agenda.json"
    # O que os agendamentos já rodaram (rotinas no horário, heartbeat), para não repetir ao reabrir.
    SCHEDULE_STATE_FILE = DATA_DIR / "agendamentos.json"
    ACTIONS_LOG_FILE = DATA_DIR / "acoes.jsonl"
    # Registro técnico (erros e avisos) para diagnóstico: logs/kira.log, até 5 arquivos de 1 MB.
    LOGS_DIR = DATA_DIR / "logs"
    # Memória da KIRA: arquivos .md e .json que ela (via Claude) lê e atualiza a cada conversa.
    MEMORY_DIR = DATA_DIR / "memoria"
    # Arquivos internos da integração com o Claude (fora da memória: o Claude não tem acesso).
    CLAUDE_WORK_DIR = DATA_DIR / ".kira"
    ATTACHMENTS_DIR = CLAUDE_WORK_DIR / "anexos"
    BROWSER_PROFILE_DIR = CLAUDE_WORK_DIR / "navegador"
    # Versões anteriores dos arquivos da memória (histórico com "restaurar"), fora do alcance do Claude.
    MEMORY_HISTORY_DIR = CLAUDE_WORK_DIR / "memoria-historico"


set_data_dir(resolve_data_dir(os.environ, Path.home()))

# Em desenvolvimento, aponte para o Vite (ex.: http://localhost:5173) para ter hot reload.
DEV_SERVER_URL = os.environ.get("KIRA_DEV_URL") or os.environ.get("ILHA_DEV_URL")

THEME_BACKGROUNDS = {"dark": "#0b0b0f", "graphite": "#1b1c22", "light": "#f6f6f8"}
