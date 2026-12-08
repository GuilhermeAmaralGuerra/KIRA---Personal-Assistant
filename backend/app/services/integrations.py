"""Liga o Claude Code às ferramentas da KIRA (servidor MCP local) e aos conectores do usuário."""

import json
import re
from typing import Any

from app.services.settings_service import SettingsService
from app.services.tool_service import ToolService
from app.utils.mcp_http import McpHttpServer

_SERVER_NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
RESERVED = {"kira"}


def parse_extra_servers(text: str) -> dict[str, Any]:
    """Valida os conectores MCP extras (agenda, e-mail...) colados pelo usuário em JSON.

    Aceita {"nome": {...}} ou {"mcpServers": {"nome": {...}}}. Cada servidor precisa de
    "command" (programa local, com "args"/"env" opcionais) ou "url" http(s) (com "type").
    """
    try:
        data = json.loads(text or "{}")
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON inválido (linha {error.lineno}, coluna {error.colno}).") from None
    if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict):
        data = data["mcpServers"]
    if not isinstance(data, dict):
        raise ValueError('Use um objeto JSON: {"nome": {"command": "...", "args": [...]}}.')
    servers: dict[str, Any] = {}
    for name, config in data.items():
        if not _SERVER_NAME.match(str(name)) or name.lower() in RESERVED:
            raise ValueError(f"Nome de conector inválido: {name} (use letras, números, - ou _; 'kira' é reservado).")
        if not isinstance(config, dict):
            raise ValueError(f"O conector '{name}' precisa ser um objeto.")
        if isinstance(config.get("url"), str):
            if not config["url"].lower().startswith(("https://", "http://")):
                raise ValueError(f"O conector '{name}' precisa de uma URL http(s).")
            kind = config.get("type", "http")
            if kind not in ("http", "sse"):
                raise ValueError(f"Tipo do conector '{name}' deve ser http ou sse.")
            entry: dict[str, Any] = {"type": kind, "url": config["url"]}
            if isinstance(config.get("headers"), dict):
                entry["headers"] = {str(k): str(v) for k, v in config["headers"].items()}
        elif isinstance(config.get("command"), str) and config["command"].strip():
            args = config.get("args", [])
            env = config.get("env", {})
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                raise ValueError(f"'args' do conector '{name}' deve ser uma lista de textos.")
            if not isinstance(env, dict):
                raise ValueError(f"'env' do conector '{name}' deve ser um objeto.")
            entry = {"type": "stdio", "command": config["command"], "args": args, "env": {str(k): str(v) for k, v in env.items()}}
        else:
            raise ValueError(f"O conector '{name}' precisa de 'command' ou 'url'.")
        servers[str(name)] = entry
    return servers


class KiraIntegrations:
    def __init__(self, mcp: McpHttpServer, tools: ToolService, settings: SettingsService) -> None:
        self._mcp = mcp
        self._tools = tools
        self._settings = settings

    def _extra(self) -> dict[str, Any]:
        try:
            return parse_extra_servers(self._settings.get()["ai"]["extra_mcp_servers"])
        except ValueError:
            return {}  # configuração inválida é recusada ao salvar; aqui só ignora

    def mcp_servers(self) -> dict[str, Any]:
        servers = {"kira": {"type": "http", "url": self._mcp.url, "headers": {"Authorization": f"Bearer {self._mcp.token}"}}}
        servers.update(self._extra())
        return servers

    def allowed_tools(self) -> list[str]:
        return ["mcp__kira", *(f"mcp__{name}" for name in self._extra())]

    def cancel_pending(self) -> None:
        self._tools.cancel_pending()

    def allow_attachments(self, paths: list[str]) -> None:
        self._tools.context.attachments.update(paths)
