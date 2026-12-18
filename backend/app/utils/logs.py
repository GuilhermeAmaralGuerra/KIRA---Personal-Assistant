"""Registro (log) da KIRA em arquivo, com segredos escondidos, e o texto de diagnóstico para o suporte.

No executável (sem console), o log em arquivo é o único lugar onde os erros ficam guardados:
`logs/kira.log` na pasta de dados, até 5 arquivos de 1 MB (os mais antigos são apagados).
Tokens e cabeçalhos `Authorization` viram `***` antes de chegar ao arquivo.
"""

import logging
import platform
import re
import sys
import threading
from collections import deque
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

LOG_FILE_NAME = "kira.log"
MAX_BYTES = 1024 * 1024
BACKUP_COUNT = 4  # kira.log + 4 antigos = 5 arquivos
FORMAT = "%(asctime)s %(levelname)-7s [%(threadName)s] %(name)s: %(message)s"
MASK = "***"
MIN_SECRET_LENGTH = 6

# Segredos conhecidos (ex.: o token do servidor MCP da KIRA), escondidos onde aparecerem.
_secrets: set[str] = set()
_secrets_lock = threading.Lock()

# Padrões genéricos: o grupo 1 (o "nome") fica, o valor vira ***.
_PATTERNS = [
    # Authorization: Bearer xxx / "Authorization": "Basic xxx"
    re.compile(r"""(authorization["']?\s*[:=]\s*["']?)(?:(?:bearer|basic|token)\s+)?[^\s"',}]+""", re.IGNORECASE),
    re.compile(r"(bearer\s+)[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE),
    # "token": "xxx", api_key=xxx, password: xxx, x-api-key: xxx, ?token=xxx
    re.compile(
        r"""((?:[a-z_-]*token|api[_-]?key|secret|password|senha|x-api-key)["']?\s*[:=]\s*["']?)[^\s"'&,}]+""",
        re.IGNORECASE,
    ),
    # Chaves com cara de chave (Anthropic, OpenAI, GitHub, Slack...)
    re.compile(r"()\b(?:sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|xox[abpr]-[A-Za-z0-9-]{10,})"),
]


def register_secret(value: str | None) -> None:
    """Passa a esconder este valor exato em todo o log (ignora valores curtos demais)."""
    if isinstance(value, str) and len(value.strip()) >= MIN_SECRET_LENGTH:
        with _secrets_lock:
            _secrets.add(value.strip())


def redact(text: str) -> str:
    """Esconde segredos conhecidos e trechos com cara de token."""
    with _secrets_lock:
        known = sorted(_secrets, key=len, reverse=True)
    for secret in known:
        text = text.replace(secret, MASK)
    for pattern in _PATTERNS:
        text = pattern.sub(lambda match: match.group(1) + MASK, text)
    return text


class RedactingFormatter(logging.Formatter):
    """Formata normalmente (inclusive o traceback) e depois esconde os segredos."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


def setup_logging(log_dir: Path, logger: logging.Logger | None = None, console: bool = True) -> RotatingFileHandler:
    """Liga o log em arquivo (e no console, se houver um). Devolve o handler do arquivo."""
    target = logger or logging.getLogger()
    target.setLevel(logging.INFO)
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = RedactingFormatter(FORMAT)

    file_handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8", delay=True
    )
    file_handler.setFormatter(formatter)
    target.addHandler(file_handler)

    # No .exe sem janela de console, sys.stderr é None: aí só o arquivo.
    if console and sys.stderr is not None:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(formatter)
        target.addHandler(stream)
    return file_handler


def install_exception_hooks(logger: logging.Logger | None = None) -> None:
    """Erros não tratados (na thread principal ou em outras) vão para o log em vez de sumirem."""
    log = logger or logging.getLogger("kira")

    def on_main(kind: type[BaseException], error: BaseException, trace: TracebackType | None) -> None:
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, error, trace)
            return
        log.critical("Erro não tratado", exc_info=(kind, error, trace))

    def on_thread(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit or args.exc_value is None:
            return
        name = args.thread.name if args.thread else "?"
        log.error("Erro não tratado na thread %s", name, exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = on_main
    threading.excepthook = on_thread


def tail(log_dir: Path, lines: int = 80) -> list[str]:
    """As últimas linhas do log atual (já sem segredos)."""
    path = log_dir / LOG_FILE_NAME
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            last = deque(file, maxlen=max(1, lines))
    except OSError:
        return []
    return [redact(line.rstrip("\n")) for line in last]


def diagnostics_text(
    app_name: str,
    version: str,
    data_dir: Path,
    log_dir: Path,
    claude: dict | None,
    settings: dict | None,
    frozen: bool,
    lines: int = 80,
) -> str:
    """Texto para o usuário colar num pedido de suporte: versões, ambiente e o fim do log."""
    claude = claude or {}
    ai = (settings or {}).get("ai", {})
    if not claude.get("installed"):
        claude_line = "não instalado"
    else:
        login = "logado" if claude.get("logged_in") else "sem login"
        plan = f", plano {claude['plan']}" if claude.get("plan") else ""
        claude_line = f"{claude.get('version') or 'versão ?'} ({login}{plan})"
    report = [
        f"Diagnóstico da {app_name}",
        f"- Versão: {version} ({'executável' if frozen else 'desenvolvimento'})",
        f"- Windows: {platform.platform()} ({platform.machine()})",
        f"- Python: {platform.python_version()}",
        f"- Claude Code: {claude_line}",
        f"- Modelo: {ai.get('model', '?')} · esforço: {ai.get('effort', '?')} · memória: {'ligada' if ai.get('memory_enabled') else 'desligada'}",
        f"- Pasta de dados: {data_dir}",
        "",
        f"Últimas linhas do log ({log_dir / LOG_FILE_NAME}):",
    ]
    recent = tail(log_dir, lines)
    report += recent or ["(log vazio)"]
    return redact("\n".join(report))
