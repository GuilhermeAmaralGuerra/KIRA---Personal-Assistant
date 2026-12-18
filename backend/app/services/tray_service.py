"""Ícone da KIRA na bandeja do Windows (perto do relógio), com um menu rápido.

Clique: abre a KIRA. Menu: Abrir, Dormir, Acordar, Configurações, Sair. Usa o `pystray` (que usa o
Pillow, já presente) numa thread própria; a janela da ilha continua na thread principal.
"""

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

Action = Callable[[], None]


class TrayService:
    def __init__(
        self,
        icon_file: Path,
        title: str,
        actions: dict[str, Action],
        factory: Any = None,  # o módulo pystray (ou um falso, nos testes)
    ) -> None:
        self._icon_file = icon_file
        self._title = title
        self._actions = actions
        self._factory = factory
        self._icon: Any = None

    @property
    def running(self) -> bool:
        return self._icon is not None

    def start(self) -> bool:
        """Mostra o ícone. Devolve se deu certo (sem pystray/ícone, a KIRA segue sem bandeja)."""
        if self._icon is not None:
            return True
        try:
            pystray = self._factory or _import_pystray()
            from PIL import Image

            image = Image.open(self._icon_file)
            icon = pystray.Icon("kira", image, self._title, menu=self._menu(pystray))
            # Thread "daemon": se a KIRA fechar (ou cair) sem tirar o ícone, ele não segura o processo aberto.
            threading.Thread(target=icon.run, name="bandeja", daemon=True).start()
            self._icon = icon
            return True
        except Exception:  # noqa: BLE001 - a bandeja é um extra; nunca impede a KIRA de abrir
            logger.exception("Não consegui mostrar o ícone na bandeja")
            self._icon = None
            return False

    def stop(self) -> None:
        icon, self._icon = self._icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                logger.debug("Falha ao tirar o ícone da bandeja", exc_info=True)

    def set_enabled(self, enabled: bool) -> bool:
        if enabled:
            return self.start()
        self.stop()
        return False

    def _menu(self, pystray: Any) -> Any:
        item, separator = pystray.MenuItem, pystray.Menu.SEPARATOR
        return pystray.Menu(
            item("Abrir a KIRA", self._wrap("open"), default=True),
            item("Dormir", self._wrap("sleep")),
            item("Acordar", self._wrap("wake")),
            item("Configurações", self._wrap("settings")),
            separator,
            item("Sair", self._wrap("quit")),
        )

    def _wrap(self, name: str) -> Callable[..., None]:
        def run(*_args: Any) -> None:
            try:
                self._actions[name]()
            except Exception:  # noqa: BLE001 - erro numa ação não derruba o ícone
                logger.exception("Falha na ação '%s' da bandeja", name)

        return run


def _import_pystray() -> Any:
    import pystray

    return pystray
