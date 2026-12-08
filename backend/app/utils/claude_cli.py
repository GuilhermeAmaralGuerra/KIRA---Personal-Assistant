"""Acesso ao Claude Code (CLI oficial da Anthropic) instalado no PC do usuário.

A KIRA nunca faz login nem toca em credenciais: o próprio usuário instala o Claude Code e
entra com a conta dele pelo fluxo oficial (`claude auth login`). Aqui só:

- localizamos o executável `claude`;
- perguntamos o status do login (`claude auth status --json`), guardando apenas se está
  conectado, o tipo de login e o plano (nunca e-mail, organização ou tokens);
- abrimos terminais para o usuário instalar/entrar/sair por conta própria;
- iniciamos `claude -p` com saída em streaming e traduzimos os eventos para algo simples.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

INSTALL_COMMAND = "irm https://claude.ai/install.ps1 | iex"
INSTALL_DOCS_URL = "https://code.claude.com/docs/en/setup"
STATUS_TIMEOUT_SECONDS = 20

# Sem janela de console piscando (a KIRA é um app de janela).
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)


def find_executable() -> str | None:
    """Procura o `claude` no PATH e nos locais padrão de instalação no Windows."""
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    candidates = [
        home / ".local" / "bin" / "claude.exe",
        appdata / "npm" / "claude.cmd",
        home / ".claude" / "local" / "claude.exe",
    ]
    return next((str(path) for path in candidates if path.exists()), None)


def auth_status(executable: str) -> dict[str, Any]:
    """Status do login, só com os campos que a KIRA precisa mostrar."""
    completed = subprocess.run(
        [executable, "auth", "status", "--json"],
        capture_output=True,
        timeout=STATUS_TIMEOUT_SECONDS,
        creationflags=_NO_WINDOW,
    )
    try:
        data = json.loads(completed.stdout.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    return {
        "logged_in": bool(data.get("loggedIn")),
        "auth_method": data.get("authMethod") if isinstance(data.get("authMethod"), str) else None,
        "plan": data.get("subscriptionType") if isinstance(data.get("subscriptionType"), str) else None,
    }


def version(executable: str) -> str | None:
    try:
        completed = subprocess.run(
            [executable, "--version"], capture_output=True, timeout=STATUS_TIMEOUT_SECONDS, creationflags=_NO_WINDOW
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = completed.stdout.decode("utf-8", errors="replace").strip()
    return text.split(" ")[0] if text else None


def open_terminal(arguments: list[str]) -> None:
    """Abre uma janela de terminal própria (o usuário vê e conclui o fluxo oficial)."""
    subprocess.Popen(arguments, creationflags=_NEW_CONSOLE)


def open_login_terminal(executable: str, console: bool = False) -> None:
    """Login oficial: assinatura Claude (padrão) ou chave de API do Console (cobrada por uso)."""
    open_terminal([executable, "auth", "login", "--console" if console else "--claudeai"])


def open_install_terminal() -> None:
    script = (
        "Write-Host 'Instalando o Claude Code (instalador oficial da Anthropic)...' -ForegroundColor Cyan; "
        f"{INSTALL_COMMAND}; "
        "Write-Host ''; Write-Host 'Pronto! Volte para a KIRA e clique em Verificar.' -ForegroundColor Green; "
        "Read-Host 'Pressione Enter para fechar'"
    )
    open_terminal(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script])


def logout(executable: str) -> None:
    subprocess.run(
        [executable, "auth", "logout"], capture_output=True, timeout=STATUS_TIMEOUT_SECONDS, creationflags=_NO_WINDOW
    )


def start_print_process(executable: str, arguments: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen:
    """Inicia `claude -p ...` com stdin/stdout em pipes (o prompt vai pelo stdin)."""
    return subprocess.Popen(
        [executable, *arguments],
        cwd=str(cwd),
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_NO_WINDOW,
    )


# ---- eventos do stream-json ------------------------------------------------------------


@dataclass
class StreamEvent:
    """Evento simplificado. kind: session | text | text_break | thinking | tool_start |
    tool_input | rate_limit | result."""

    kind: str
    data: dict[str, Any] = field(default_factory=dict)


def parse_stream_line(line: str) -> Iterator[StreamEvent]:
    """Traduz uma linha do `--output-format stream-json` em eventos simples.

    Linhas desconhecidas ou inválidas são ignoradas: o formato pode ganhar campos novos.
    """
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        return
    if not isinstance(message, dict):
        return
    kind = message.get("type")

    if kind == "system" and message.get("subtype") == "init":
        yield StreamEvent("session", {"session_id": message.get("session_id")})

    elif kind == "stream_event":
        event = message.get("event") or {}
        if message.get("parent_tool_use_id"):
            return  # texto de subagentes não aparece no chat
        if event.get("type") == "content_block_start":
            block = event.get("content_block") or {}
            if block.get("type") == "text":
                yield StreamEvent("text_break")
            elif block.get("type") == "thinking":
                yield StreamEvent("thinking")
            elif block.get("type") in ("tool_use", "server_tool_use"):
                yield StreamEvent("tool_start", {"name": block.get("name", "")})
        elif event.get("type") == "content_block_delta":
            delta = event.get("delta") or {}
            if delta.get("type") == "text_delta" and delta.get("text"):
                yield StreamEvent("text", {"text": delta["text"]})

    elif kind == "assistant":
        if message.get("parent_tool_use_id"):
            return
        for block in (message.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") in ("tool_use", "server_tool_use"):
                yield StreamEvent("tool_input", {"name": block.get("name", ""), "input": block.get("input") or {}})

    elif kind == "rate_limit_event":
        info = message.get("rate_limit_info")
        if isinstance(info, dict):
            yield StreamEvent("rate_limit", info)

    elif kind == "result":
        yield StreamEvent(
            "result",
            {
                "is_error": bool(message.get("is_error")),
                "subtype": message.get("subtype"),
                "result": message.get("result") if isinstance(message.get("result"), str) else "",
                "session_id": message.get("session_id"),
            },
        )
