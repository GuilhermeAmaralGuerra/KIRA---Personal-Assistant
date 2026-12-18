"""Liga o Claude Code às ferramentas da KIRA (servidor MCP local) e aos conectores do usuário."""

import hashlib
import json
import logging
import re
from typing import Any

from app.services.settings_service import SettingsService
from app.services.tool_service import ToolService
from app.utils.credential_vault import Vault
from app.utils.mcp_http import McpHttpServer

logger = logging.getLogger(__name__)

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


# ---- segredos dos conectores no cofre do Windows ------------------------------------------------
#
# Os valores de "headers" e "env" (tokens, chaves de API...) vão para o cofre ao salvar; no
# settings.json fica só a marca abaixo. Na hora de chamar o Claude Code, cada marca vira ${VARIAVEL}
# no mcp.json e o valor real vai só na memória do processo `claude` (o Claude Code expande ${...}).

SECRET_MARK = "(guardado no cofre)"
SECRET_FIELDS = ("headers", "env")
MCP_SECRET_PREFIX = "mcp/"
KIRA_TOKEN_ENV = "KIRA_MCP_TOKEN"


def _secret_key(server: str, field: str, name: str) -> str:
    return f"{MCP_SECRET_PREFIX}{server}/{field}/{name}"


def secret_env_name(key: str) -> str:
    """Nome de variável estável (e sem o nome do segredo) para uma chave do cofre."""
    return "KIRA_SECRET_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16].upper()


# "${VAR}" escrito pelo próprio usuário (variável do Windows dele) não é segredo: fica como está.
_ENV_REFERENCE = re.compile(r"^\$\{[A-Za-z_][A-Za-z0-9_]*(:-[^}]*)?\}$")


def _is_plain_secret(value: Any) -> bool:
    return value != SECRET_MARK and not (isinstance(value, str) and _ENV_REFERENCE.match(value.strip()))


def _server_map(data: Any) -> dict[str, Any]:
    if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict):
        return data["mcpServers"]
    return data if isinstance(data, dict) else {}


def has_plain_secrets(text: str) -> bool:
    """Ainda há tokens em texto puro nos conectores (fora do cofre)?"""
    try:
        servers = _server_map(json.loads(text or "{}"))
    except json.JSONDecodeError:
        return False
    return any(
        _is_plain_secret(value)
        for config in servers.values() if isinstance(config, dict)
        for field in SECRET_FIELDS if isinstance(config.get(field), dict)
        for value in config[field].values()
    )


def protect_extra_servers(text: str, vault: Vault) -> str:
    """Valida os conectores, guarda os valores de headers/env no cofre e devolve o JSON só com as marcas.

    Valores que já são a marca continuam no cofre; segredos de conectores (ou campos) que saíram
    do JSON são apagados do cofre.
    """
    try:
        return _protect(text, vault)
    except OSError as error:
        logger.exception("Falha no cofre do Windows")
        raise ValueError(f"Não consegui usar o cofre do Windows: {error.strerror or error}") from None


def _protect(text: str, vault: Vault) -> str:
    parse_extra_servers(text)  # recusa JSON inválido antes de tocar no cofre
    data = json.loads(text or "{}")
    servers = _server_map(data)
    referenced: set[str] = set()
    pending: dict[str, str] = {}
    for name, config in servers.items():
        for field in SECRET_FIELDS:
            values = config.get(field)
            if not isinstance(values, dict):
                continue
            for item, value in values.items():
                key = _secret_key(str(name), field, str(item))
                if not _is_plain_secret(value) and value != SECRET_MARK:
                    continue  # ${VAR} do próprio usuário
                if value == SECRET_MARK:
                    if vault.get(key) is None:
                        raise ValueError(
                            f"O valor de '{item}' do conector '{name}' não está no cofre (o nome mudou?). Cole o valor de novo."
                        )
                else:
                    pending[key] = str(value)
                values[item] = SECRET_MARK
                referenced.add(key)
    if pending and not getattr(vault, "persistent", False):
        raise ValueError("O cofre do Windows não está disponível agora, então não guardei os tokens. Tente de novo.")
    for key, value in pending.items():
        vault.set(key, value)
    for key in vault.keys(MCP_SECRET_PREFIX):
        if key not in referenced:
            vault.delete(key)
    return json.dumps(data, ensure_ascii=False, indent=2) if servers else "{}"


def resolve_secrets(servers: dict[str, Any], vault: Vault) -> tuple[dict[str, Any], dict[str, str]]:
    """Troca cada marca por ${VARIAVEL} e devolve também {VARIAVEL: valor} para o ambiente do `claude`."""
    env: dict[str, str] = {}
    for name, config in servers.items():
        for field in SECRET_FIELDS:
            values = config.get(field)
            if not isinstance(values, dict):
                continue
            for item, value in values.items():
                if value != SECRET_MARK:
                    continue
                key = _secret_key(name, field, item)
                try:
                    secret = vault.get(key)
                except OSError:
                    logger.exception("Falha ao ler o segredo de um conector no cofre")
                    secret = None
                if secret is None:
                    logger.warning("Segredo do conector %s (%s) não encontrado no cofre", name, item)
                    secret = ""
                variable = secret_env_name(key)
                env[variable] = secret
                values[item] = "${" + variable + "}"
    return servers, env


def migrate_plain_secrets(settings: SettingsService, vault: Vault) -> bool:
    """Ao abrir: tokens de conectores que ainda estão em texto puro no settings.json vão para o cofre."""
    text = settings.get()["ai"]["extra_mcp_servers"]
    if not has_plain_secrets(text) or not getattr(vault, "persistent", False):
        return False
    try:
        protected = protect_extra_servers(text, vault)
    except (ValueError, OSError):
        logger.exception("Não consegui mover os tokens dos conectores para o cofre (ficam como estão)")
        return False
    settings.update({"ai": {"extra_mcp_servers": protected}})
    logger.info("Tokens dos conectores MCP movidos para o cofre do Windows")
    return True


class KiraIntegrations:
    def __init__(self, mcp: McpHttpServer, tools: ToolService, settings: SettingsService, vault: Vault) -> None:
        self._mcp = mcp
        self._tools = tools
        self._settings = settings
        self._vault = vault

    def _extra(self) -> dict[str, Any]:
        try:
            return parse_extra_servers(self._settings.get()["ai"]["extra_mcp_servers"])
        except ValueError:
            return {}  # configuração inválida é recusada ao salvar; aqui só ignora

    def _resolved(self) -> tuple[dict[str, Any], dict[str, str]]:
        servers = {"kira": {"type": "http", "url": self._mcp.url, "headers": {"Authorization": "Bearer ${" + KIRA_TOKEN_ENV + "}"}}}
        extra, env = resolve_secrets(self._extra(), self._vault)
        servers.update(extra)
        return servers, {KIRA_TOKEN_ENV: self._mcp.token, **env}

    def mcp_servers(self) -> dict[str, Any]:
        """Configuração para o mcp.json: sem nenhum segredo (só ${VARIAVEL})."""
        return self._resolved()[0]

    def secret_env(self) -> dict[str, str]:
        """Os valores das ${VARIAVEIS}, que vão só no ambiente do processo `claude`."""
        return self._resolved()[1]

    def allowed_tools(self) -> list[str]:
        return ["mcp__kira", *(f"mcp__{name}" for name in self._extra())]

    def cancel_pending(self) -> None:
        self._tools.cancel_pending()

    def allow_attachments(self, paths: list[str]) -> None:
        self._tools.context.attachments.update(paths)
