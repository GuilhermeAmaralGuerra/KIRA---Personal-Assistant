"""Quando a KIRA também avisa pela notificação do Windows (além da pílula no topo da tela).

Modo "auto" (padrão): só quando a pílula pode passar batido, ou seja, com um programa em tela
cheia (jogo, vídeo, apresentação) ou com a ilha escondida/minimizada. "always": sempre; "never":
nunca. Os botões da notificação agem direto: "Adiar 5 min" e "Concluir" resolvem o lembrete sem
abrir a ilha; "Abrir" traz a KIRA para a frente.
"""

import html
import logging
import re
from collections.abc import Callable
from typing import Any, Protocol

from app.utils import win32

logger = logging.getLogger(__name__)

MODES = ("auto", "always", "never")
SNOOZE_MINUTES = 5


class Toaster(Protocol):
    def show(self, title: str, body: str, buttons: list[tuple[str, str]], tag: str = "", reminder: bool = False) -> None: ...

    def hide(self, tag: str) -> None: ...


class NotificationService:
    def __init__(
        self,
        settings: Any,  # SettingsService
        reminders: Any,  # ReminderService
        emit_ui: Callable[[str, dict[str, Any]], None],
        bring_to_front: Callable[[], None],
        island_hidden: Callable[[], bool],
        user_state: Callable[[], int] = win32.user_notification_state,
    ) -> None:
        self._settings = settings
        self._reminders = reminders
        self._emit_ui = emit_ui
        self._bring_to_front = bring_to_front
        self._island_hidden = island_hidden
        self._user_state = user_state
        self._toaster: Toaster | None = None

    def set_toaster(self, toaster: Toaster | None) -> None:
        self._toaster = toaster

    @property
    def available(self) -> bool:
        return self._toaster is not None

    def should_use_windows(self) -> bool:
        mode = self._settings.get()["notifications"]["windows"]
        if self._toaster is None or mode == "never":
            return False
        if mode == "always":
            return True
        return self._user_state() in win32.FULLSCREEN_STATES or self._island_hidden()

    # ---- o que avisa ------------------------------------------------------------------------

    def reminder(self, reminder: dict[str, Any]) -> bool:
        """Um lembrete disparou (a pílula já avisa; aqui decide se o Windows também avisa)."""
        if not self.should_use_windows():
            return False
        title = "Timer" if reminder.get("kind") == "timer" else "Lembrete"
        if reminder.get("late"):
            title += " (atrasado)"
        reminder_id = str(reminder["id"])
        self._show(
            title=f"KIRA · {title}",
            body=str(reminder.get("text") or ""),
            buttons=[(f"Adiar {SNOOZE_MINUTES} min", f"snooze:{reminder_id}"), ("Concluir", f"done:{reminder_id}"), ("Abrir", "open")],
            tag=reminder_id,
            reminder=True,
        )
        return True

    def kira_said(self, message: dict[str, Any], label: str = "") -> bool:
        """Resposta de uma rodada que a KIRA começou sozinha (rotina no horário, heartbeat)."""
        if not self.should_use_windows():
            return False
        text = plain_text(str(message.get("content") or ""))
        if not text:
            return False
        self._show(title=f"KIRA · {label or 'Nova mensagem'}", body=text, buttons=[("Abrir", "open:chat")], tag="kira-chat")
        return True

    def test(self) -> None:
        """Botão "Testar" das configurações: mostra uma notificação mesmo no modo "auto"."""
        if self._toaster is None:
            raise ValueError("As notificações do Windows não estão disponíveis neste PC.")
        self._show(title="KIRA", body="Assim chegam os avisos quando a pílula pode passar batido. Au au!", buttons=[("Abrir", "open")])

    def resolved(self, reminder_id: str) -> None:
        """O lembrete foi resolvido pela ilha: tira a notificação dele da Central."""
        if self._toaster is not None:
            try:
                self._toaster.hide(reminder_id)
            except Exception:  # noqa: BLE001
                logger.debug("Falha ao esconder a notificação", exc_info=True)

    # ---- clique nos botões -----------------------------------------------------------------------

    def on_activate(self, argument: str) -> None:
        action, _, value = (argument or "open").partition(":")
        if action == "snooze" and value:
            self._reminders.snooze(value, SNOOZE_MINUTES)
            self._emit_ui("notify", {"kind": "reminder_resolved", "id": value, "action": "snooze"})
            self._emit_ui("reminders", {"action": "changed"})
        elif action == "done" and value:
            self._reminders.dismiss(value)
            self._emit_ui("notify", {"kind": "reminder_resolved", "id": value, "action": "done"})
            self._emit_ui("reminders", {"action": "changed"})
        else:
            self._bring_to_front()
            self._emit_ui("command", {"action": "open", "menu": value or None})

    def _show(self, **kwargs: Any) -> None:
        assert self._toaster is not None
        try:
            self._toaster.show(**kwargs)
        except Exception:  # noqa: BLE001 - a pílula já avisou; a notificação é um extra
            logger.exception("Falha ao mostrar a notificação do Windows")


def plain_text(content: str, limit: int = 240) -> str:
    """HTML da resposta → texto simples e curto para a notificação."""
    text = re.sub(r"<(br|/p|/li|/h\d|/div)\s*/?>", " ", content, flags=re.IGNORECASE)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
