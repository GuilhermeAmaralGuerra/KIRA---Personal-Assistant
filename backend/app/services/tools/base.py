"""Peças comuns das ferramentas da KIRA (usadas pelo Claude via MCP).

Cada ferramenta declara:
- `risk`: "free" (executa direto), "confirm" (pede confirmação; o usuário pode marcar
  "sempre permitir") ou "danger" (pede confirmação sempre). Pode depender dos argumentos.
- `label`: frase curta para o cartão de ação no chat ("Abrindo Spotify").
- `confirm`: texto da pergunta de confirmação.
- `remember` (opcional): o que o "sempre" grava, quando ele vale só para estes argumentos (ex.: um
  site). Sem isso, "sempre permitir" vale para a ferramenta inteira. `allow_label`/`always_label`
  trocam o texto dos botões ("Só agora", "Sempre no youtube.com").
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FREE, CONFIRM, DANGER = "free", "confirm", "danger"

# Pastas do sistema que a KIRA nunca altera.
_PROTECTED_ROOTS = [
    Path(os.environ.get("SystemRoot", r"C:\Windows")),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    Path(os.environ.get("ProgramData", r"C:\ProgramData")),
]
EXECUTABLE_SUFFIXES = {
    ".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp",
    ".scr", ".lnk", ".url", ".hta", ".cpl", ".reg", ".jar", ".appref-ms",
}


@dataclass
class ToolResult:
    """O que volta para o Claude (`text`) e o que aparece no cartão do chat."""

    text: str
    summary: str = ""
    items: list[dict[str, str]] = field(default_factory=list)  # {label, path?|url?}
    images: list[tuple[str, str]] = field(default_factory=list)  # (mime, base64) para o Claude ver


@dataclass
class ToolContext:
    """Serviços disponíveis para as ferramentas (preenchido no main.py)."""

    services: dict[str, Any]
    emit_ui: Callable[[str, dict[str, Any]], None] = lambda channel, payload: None
    # Arquivos que o usuário anexou: a KIRA pode lê-los sem pedir confirmação.
    attachments: set[str] = field(default_factory=set)

    def __getattr__(self, name: str) -> Any:
        services = self.__dict__.get("services", {})
        if name in services:
            return services[name]
        raise AttributeError(name)


Handler = Callable[[dict[str, Any], ToolContext], ToolResult]
Risk = str | Callable[[dict[str, Any]], str]
Text = str | Callable[[dict[str, Any]], str]


@dataclass
class Tool:
    name: str
    title: str
    description: str
    schema: dict[str, Any]
    handler: Handler
    risk: Risk = FREE
    label: Text = ""
    confirm: Text = ""
    remember: Callable[[dict[str, Any]], None] | None = None
    allow_label: Text = ""
    always_label: Text = ""

    def risk_for(self, arguments: dict[str, Any]) -> str:
        return self.risk(arguments) if callable(self.risk) else self.risk

    def label_for(self, arguments: dict[str, Any]) -> str:
        value = self.label(arguments) if callable(self.label) else self.label
        return value or self.title

    def confirm_for(self, arguments: dict[str, Any]) -> str:
        value = self.confirm(arguments) if callable(self.confirm) else self.confirm
        return value or f"Permitir: {self.label_for(arguments)}?"

    def button_labels(self, arguments: dict[str, Any]) -> dict[str, str]:
        labels = {
            "allow_label": self.allow_label(arguments) if callable(self.allow_label) else self.allow_label,
            "always_label": self.always_label(arguments) if callable(self.always_label) else self.always_label,
        }
        return {key: value for key, value in labels.items() if value}

    def mcp_definition(self) -> dict[str, Any]:
        return {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema}


def schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties or {}, "required": required or [], "additionalProperties": False}


def text_arg(arguments: dict[str, Any], key: str, required: bool = True, limit: int = 500) -> str:
    value = arguments.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"Informe '{key}'.")
        return ""
    if not isinstance(value, str):
        raise ValueError(f"'{key}' deve ser texto.")
    return value.strip()[:limit]


def int_arg(arguments: dict[str, Any], key: str, default: int, minimum: int, maximum: int) -> int:
    value = arguments.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"'{key}' deve ser um número.")
    return int(max(minimum, min(maximum, value)))


def user_path(raw: str) -> Path:
    """Caminho absoluto e completo informado pelo Claude (aceita ~ e variáveis como %USERPROFILE%)."""
    if not raw:
        raise ValueError("Informe o caminho.")
    path = Path(os.path.expandvars(os.path.expanduser(raw.strip().strip('"'))))
    if not path.is_absolute():
        path = Path.home() / path
    return path.resolve()


def is_protected(path: Path) -> bool:
    """Pastas do sistema e a raiz dos discos: nunca mover, apagar ou criar nada lá."""
    resolved = path.resolve()
    if resolved.parent == resolved:  # raiz (C:\)
        return True
    return any(resolved == root or root in resolved.parents for root in _PROTECTED_ROOTS if root)


def short(text: str, limit: int = 60) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
