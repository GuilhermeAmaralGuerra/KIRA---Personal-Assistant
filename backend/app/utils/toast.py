"""Notificações nativas do Windows (as que aparecem no canto da tela e ficam na Central de notificações).

Um app sem instalador (sem atalho no Menu Iniciar) precisa de um AppUserModelID registrado para o
Windows mostrar o nome e o ícone dele: `register_app_id` grava isso em
HKCU\\Software\\Classes\\AppUserModelId\\KIRA.Assistente (só para o usuário atual; o instalador
poderá fazer o mesmo depois). Os botões ("Adiar 5 min", "Concluir", "Abrir") chegam pelo evento
`activated` da própria notificação, enquanto a KIRA estiver aberta.
"""

import ctypes
import logging
import threading
import winreg
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

logger = logging.getLogger(__name__)

APP_ID = "KIRA.Assistente"
REGISTRY_KEY = rf"Software\Classes\AppUserModelId\{APP_ID}"
MAX_TITLE = 120
MAX_BODY = 300
MAX_KEPT = 30  # notificações guardadas (precisam ficar vivas para os botões funcionarem)

OnActivate = Callable[[str], None]


def register_app_id(display_name: str, icon_png: Path | None) -> None:
    """Registra o nome/ícone da KIRA para as notificações e liga o processo a esse AppUserModelID."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, display_name)
        if icon_png and icon_png.is_file():
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(icon_png))
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID))


def icon_png_from_ico(ico: Path, target: Path) -> Path | None:
    """O Windows quer o ícone das notificações em PNG: gera uma vez a partir do .ico do app."""
    if target.is_file():
        return target
    try:
        from PIL import Image

        with Image.open(ico) as image:
            sizes = getattr(image, "ico", None)
            if sizes is not None:
                image = sizes.getimage(max(sizes.sizes()))
            target.parent.mkdir(parents=True, exist_ok=True)
            image.save(target, format="PNG")
        return target
    except Exception:  # noqa: BLE001 - sem ícone a notificação aparece mesmo assim
        logger.warning("Não consegui gerar o ícone das notificações", exc_info=True)
        return None


def build_toast_xml(title: str, body: str, buttons: list[tuple[str, str]], launch: str = "open", reminder: bool = False) -> str:
    """XML da notificação (texto sempre escapado: vem do usuário ou do Claude)."""
    actions = "".join(
        f"<action content={quoteattr(label[:40])} arguments={quoteattr(argument)} activationType=\"foreground\"/>"
        for label, argument in buttons[:5]
    )
    # scenario="reminder" mantém o lembrete na tela até o usuário escolher um botão.
    scenario = ' scenario="reminder"' if reminder and buttons else ""
    return (
        f"<toast launch={quoteattr(launch)}{scenario}>"
        "<visual><binding template=\"ToastGeneric\">"
        f"<text>{escape(title[:MAX_TITLE])}</text>"
        f"<text>{escape(body[:MAX_BODY])}</text>"
        "</binding></visual>"
        + (f"<actions>{actions}</actions>" if actions else "")
        + "</toast>"
    )


class WindowsToaster:
    """Mostra notificações do Windows e repassa o botão clicado (o `arguments` dele) para `on_activate`."""

    def __init__(self, on_activate: OnActivate) -> None:
        from winrt.windows.ui.notifications import ToastNotificationManager

        self._on_activate = on_activate
        self._notifier = ToastNotificationManager.create_toast_notifier_with_id(APP_ID)
        self._kept: list[object] = []
        self._lock = threading.Lock()

    def show(self, title: str, body: str, buttons: list[tuple[str, str]], tag: str = "", reminder: bool = False) -> None:
        from winrt.windows.data.xml.dom import XmlDocument
        from winrt.windows.ui.notifications import ToastActivatedEventArgs, ToastNotification

        document = XmlDocument()
        document.load_xml(build_toast_xml(title, body, buttons, reminder=reminder))
        toast = ToastNotification(document)
        if tag:
            toast.tag = tag[:16]  # o Windows aceita até 16 caracteres; mesma tag substitui a anterior

        def activated(_sender: object, args: object) -> None:
            try:
                argument = args.as_(ToastActivatedEventArgs).arguments  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001 - clique no corpo da notificação, sem argumentos
                argument = "open"
            try:
                self._on_activate(argument or "open")
            except Exception:  # noqa: BLE001 - nunca derrubar a thread do Windows
                logger.exception("Falha ao tratar o clique na notificação")

        toast.add_activated(activated)
        with self._lock:
            self._kept = [*self._kept[-(MAX_KEPT - 1):], toast]
        self._notifier.show(toast)

    def hide(self, tag: str) -> None:
        """Tira da tela/Central a notificação com esta tag (ex.: lembrete resolvido pela ilha)."""
        from winrt.windows.ui.notifications import ToastNotificationManager

        try:
            ToastNotificationManager.history.remove_grouped_tag_with_id(tag[:16], "", APP_ID)
        except Exception:  # noqa: BLE001 - já sumiu
            logger.debug("Notificação %s já não estava lá", tag, exc_info=True)
