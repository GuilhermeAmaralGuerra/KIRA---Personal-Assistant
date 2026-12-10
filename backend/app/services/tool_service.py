"""Executa as ferramentas da KIRA com segurança.

Fluxo de uma chamada (vinda do Claude, pelo servidor MCP):
1. vira um "cartão de ação" no chat (status: running);
2. se o risco pedir, o cartão vira uma pergunta (awaiting) e a chamada espera o usuário
   clicar em Permitir / Sempre permitir / Negar (ou "Parar", que nega tudo);
3. executa e atualiza o cartão (done / error / denied);
4. registra tudo em data/acoes.jsonl (o usuário vê em Configurações → Ações da KIRA).
"""

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from app.services.settings_service import SettingsService
from app.services.tools.base import CONFIRM, DANGER, Tool, ToolContext, ToolResult, short

logger = logging.getLogger(__name__)

CONFIRM_TIMEOUT_SECONDS = 180
LOG_LIMIT_BYTES = 512 * 1024
DENIED_TEXT = "O usuário NEGOU esta ação. Não tente de novo nem contorne; pergunte o que ele prefere."

ActionListener = Callable[[dict[str, Any]], None]


class ToolService:
    def __init__(self, tools: list[Tool], context: ToolContext, settings: SettingsService, log_file: Path) -> None:
        self._tools = {tool.name: tool for tool in tools}
        self._context = context
        self._settings = settings
        self._log_file = log_file
        self._listener: ActionListener | None = None
        self._pending: dict[str, dict[str, Any]] = {}  # id -> {"event": Event, "decision": str}
        self._lock = threading.Lock()

    @property
    def context(self) -> ToolContext:
        return self._context

    def set_listener(self, listener: ActionListener) -> None:
        self._listener = listener

    def names(self) -> list[str]:
        return list(self._tools)

    def catalog(self) -> list[dict[str, Any]]:
        """Para a tela de permissões: nome, título e risco padrão."""
        return [
            {"name": t.name, "title": t.title, "risk": t.risk if isinstance(t.risk, str) else "variable"}
            for t in self._tools.values()
        ]

    def mcp_tools(self) -> list[dict[str, Any]]:
        return [tool.mcp_definition() for tool in self._tools.values()]

    # ---- chamada pelo Claude (MCP) -------------------------------------------------------

    def call_mcp(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        outcome = self.run(name, arguments)
        content: list[dict[str, Any]] = [{"type": "text", "text": outcome["text"]}]
        content += [{"type": "image", "data": data, "mimeType": mime} for mime, data in outcome.get("images", [])]
        return {"content": content, "isError": outcome["status"] == "error"}

    def run(self, name: str, arguments: dict[str, Any], confirm: bool = True) -> dict[str, Any]:
        """Executa uma ferramenta. `confirm=False` só para comandos rápidos digitados pelo usuário."""
        tool = self._tools.get(name)
        if tool is None:
            return {"status": "error", "text": f"Ferramenta desconhecida: {name}"}
        arguments = arguments if isinstance(arguments, dict) else {}
        try:
            risk = tool.risk_for(arguments)
            label = tool.label_for(arguments)
        except ValueError as error:
            return {"status": "error", "text": str(error)}

        action: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "tool": name,
            "title": tool.title,
            "label": label,
            "risk": risk,
            "status": "running",
            "detail": "",
            "items": [],
            "started_at": _now(),
        }

        if confirm and self._needs_confirmation(tool, risk):
            decision = self._ask(action, tool.confirm_for(arguments), allow_always=risk == CONFIRM, labels=tool.button_labels(arguments))
            if decision == "always":
                if tool.remember:
                    tool.remember(arguments)  # "sempre" só para estes argumentos (ex.: um site)
                else:
                    self._remember_always(name)
            elif decision != "allow":
                action.update(status="denied", detail="Você negou." if decision == "deny" else "Sem resposta: cancelada.")
                self._publish(action)
                self._log(action, arguments)
                return {"status": "denied", "text": DENIED_TEXT, "action": action}
            action["status"] = "running"
        self._publish(action)

        try:
            result = tool.handler(arguments, self._context)
            if not isinstance(result, ToolResult):
                result = ToolResult(text=str(result))
            action.update(status="done", detail=result.summary, items=result.items[:20])
            outcome = {"status": "done", "text": result.text, "images": result.images, "action": action}
        except ValueError as error:
            action.update(status="error", detail=str(error))
            outcome = {"status": "error", "text": f"Não deu certo: {error}", "action": action}
        except Exception:  # noqa: BLE001 - erro inesperado vira mensagem amigável
            logger.exception("Erro na ferramenta %s", name)
            action.update(status="error", detail="Erro inesperado.")
            outcome = {"status": "error", "text": "Erro inesperado ao executar a ação.", "action": action}
        action["finished_at"] = _now()
        self._publish(action)
        self._log(action, arguments)
        return outcome

    # ---- confirmações ----------------------------------------------------------------------

    def decide(self, action_id: str, decision: str) -> None:
        if decision not in ("allow", "always", "deny"):
            raise ValueError("Decisão inválida.")
        with self._lock:
            pending = self._pending.get(action_id)
        if not pending:
            raise ValueError("Essa confirmação já expirou.")
        pending["decision"] = decision
        pending["event"].set()

    def cancel_pending(self) -> None:
        """'Parar': nega tudo o que está esperando confirmação."""
        with self._lock:
            pending = list(self._pending.values())
        for item in pending:
            item["decision"] = "deny"
            item["event"].set()

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def _needs_confirmation(self, tool: Tool, risk: str) -> bool:
        if risk == DANGER:
            return True
        if risk == CONFIRM:
            # Com `remember`, o próprio risco já olha o que foi permitido (ex.: o site).
            return tool.remember is not None or tool.name not in self._settings.get()["ai"]["always_allow"]
        return False

    def _ask(self, action: dict[str, Any], question: str, allow_always: bool, labels: dict[str, str] | None = None) -> str:
        event = threading.Event()
        entry: dict[str, Any] = {"event": event, "decision": "timeout"}
        with self._lock:
            self._pending[action["id"]] = entry
        action.update(status="awaiting", question=question, allow_always=allow_always, **(labels or {}))
        self._publish(action)
        event.wait(CONFIRM_TIMEOUT_SECONDS)
        with self._lock:
            self._pending.pop(action["id"], None)
        for key in ("question", "allow_always", "allow_label", "always_label"):
            action.pop(key, None)
        return entry["decision"]

    def _remember_always(self, name: str) -> None:
        current = self._settings.get()["ai"]["always_allow"]
        if name not in current:
            self._settings.update({"ai": {"always_allow": [*current, name]}})

    # ---- registro -----------------------------------------------------------------------------

    def recent_log(self, limit: int = 60) -> list[dict[str, Any]]:
        if not self._log_file.exists():
            return []
        lines = self._log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
        entries = []
        for line in reversed(lines):
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries

    def clear_log(self) -> None:
        if self._log_file.exists():
            self._log_file.unlink()

    def _log(self, action: dict[str, Any], arguments: dict[str, Any]) -> None:
        entry = {
            "at": action.get("finished_at") or _now(),
            "tool": action["tool"],
            "title": action["title"],
            "label": action["label"],
            "status": action["status"],
            "detail": short(action.get("detail", ""), 160),
            "args": {k: short(json.dumps(v, ensure_ascii=False), 120) for k, v in arguments.items() if k != "texto_senha"},
        }
        try:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)
            if self._log_file.exists() and self._log_file.stat().st_size > LOG_LIMIT_BYTES:
                kept = self._log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
                self._log_file.write_text("\n".join(kept) + "\n", encoding="utf-8")
            with self._log_file.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            logger.warning("Não foi possível gravar o registro de ações", exc_info=True)

    def _publish(self, action: dict[str, Any]) -> None:
        if self._listener:
            try:
                self._listener(dict(action))
            except Exception:  # noqa: BLE001
                logger.debug("Falha ao publicar ação", exc_info=True)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def wait_until(predicate: Callable[[], bool], timeout: float, interval: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()
