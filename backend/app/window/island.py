"""A janela-ilha: fica no topo da tela, muda de tamanho com animação e avisa o
frontend quando o mouse entra ou sai dela.

O frontend decide QUAL modo exibir (regras de interface); esta classe só cuida da
geometria nativa da janela.

Por que a animação fica suave
-----------------------------
- O conteúdo de cada modo tem TAMANHO FIXO e fica ancorado no topo central (CSS).
  Assim, enquanto a janela cresce/encolhe, o WebView não precisa reorganizar nada:
  a janela apenas revela ou esconde a ilha a partir do centro.
- O tempo da animação segue o relógio (não o número de passos) e usa o timer de
  alta resolução do Windows, para os quadros saírem com intervalos regulares.
- O frontend adia buscas pesadas até a animação terminar.
"""

import json
import threading
import time
from collections.abc import Callable
from enum import Enum
from typing import Any

import webview

from app.utils import win32
from app.utils.win32 import Monitor, Rect


class IslandMode(str, Enum):
    COLLAPSED = "collapsed"  # pílula compacta
    PEEK = "peek"  # expandida ao passar o mouse
    PANEL = "panel"  # painel com menus
    FULLSCREEN = "fullscreen"  # ocupa a área útil da tela
    SLEEP = "sleep"  # modo dormir: pílula mini com a KIRA cochilando


# Tamanhos em pixels lógicos (= pixels CSS). O frontend recebe estes valores no bootstrap.
MODE_SIZES = {
    IslandMode.COLLAPSED: (360, 48),
    IslandMode.PEEK: (760, 224),
    IslandMode.PANEL: (940, 600),
    IslandMode.SLEEP: (64, 30),
}
TOP_MARGIN = 10
ANIMATION_SECONDS = 0.22
FRAME_SECONDS = 1 / 120
HOVER_POLL_SECONDS = 0.06
# Modo dormir: até quanto o mouse pode andar (px físicos) com o botão apertado e ainda ser um clique.
DRAG_THRESHOLD_PX = 4


def island_sizes() -> dict[str, list[int]]:
    return {mode.value: list(size) for mode, size in MODE_SIZES.items()}


def pick_monitor(monitors: list[Monitor], device: str) -> Monitor | None:
    """A tela escolhida pelo usuário; se ela não estiver conectada (ou nenhuma foi escolhida), a principal."""
    chosen = next((monitor for monitor in monitors if device and monitor.device == device), None)
    return chosen or next((monitor for monitor in monitors if monitor.primary), None) or next(iter(monitors), None)


def display_options(monitors: list[Monitor], device: str) -> dict[str, Any]:
    """Telas para o menu de configurações, numeradas da esquerda para a direita."""
    current = pick_monitor(monitors, device)
    displays = [
        {
            "id": monitor.device,
            "label": f"Tela {number}" + (" (principal)" if monitor.primary else ""),
            "width": monitor.bounds.width,
            "height": monitor.bounds.height,
            "primary": monitor.primary,
        }
        for number, monitor in enumerate(monitors, start=1)
    ]
    return {
        "displays": displays,
        "current": current.device if current else "",
        # A tela salva foi desconectada: a KIRA está na principal até ela voltar.
        "saved_missing": bool(device) and all(monitor.device != device for monitor in monitors),
    }


def monitor_at(monitors: list[Monitor], x: int, y: int) -> Monitor | None:
    """A tela que contém o ponto; fora de todas (entre telas de tamanhos diferentes), a mais próxima."""
    def distance(monitor: Monitor) -> int:
        bounds = monitor.bounds
        dx = max(bounds.left - x, 0, x - (bounds.right - 1))
        dy = max(bounds.top - y, 0, y - (bounds.bottom - 1))
        return dx * dx + dy * dy

    return min(monitors, key=distance, default=None)


def keep_inside(rect: Rect, area: Rect) -> Rect:
    """Empurra o retângulo para dentro da área (a pílula nunca some para fora da tela)."""
    left = max(area.left, min(rect.left, area.right - rect.width))
    top = max(area.top, min(rect.top, area.bottom - rect.height))
    return Rect(left, top, left + rect.width, top + rect.height)


class Island:
    def __init__(
        self, title: str, url: str, background_color: str, always_on_top: bool, icon: str | None = None, display: str = ""
    ) -> None:
        self._title = title
        self._url = url
        self._icon = icon
        self._background_color = background_color
        self._always_on_top = always_on_top
        self._display = display  # tela escolhida ("" = a principal)
        self._mode = IslandMode.COLLAPSED
        self._hwnd = 0
        self._window: webview.Window | None = None
        self._animation_id = 0
        self._animation_lock = threading.Lock()
        self._hovering = False
        self._running = False
        self._display_listener: Callable[[str], None] | None = None
        self._mode_lock = threading.Lock()
        self._mode_sequence = 0
        self._on_top_applied = always_on_top  # o que a janela nasceu tendo (on_top do create_window)

    # ---- ciclo de vida -------------------------------------------------------

    def create(self, js_api: Any) -> None:
        width, height = MODE_SIZES[IslandMode.COLLAPSED]
        self._window = webview.create_window(
            self._title,
            url=self._url,
            js_api=js_api,
            width=width,
            height=height,
            frameless=True,
            resizable=False,
            min_size=(40, 24),  # o padrão (200x100) impediria as pílulas (a do modo dormir é bem pequena)
            easy_drag=False,
            text_select=True,
            on_top=self._always_on_top,
            background_color=self._background_color,
            hidden=True,  # aparece só depois de posicionada no topo
        )

    def run(self, debug: bool = False) -> None:
        """Bloqueia até a janela ser fechada."""
        webview.start(self._on_started, http_server=True, debug=debug, icon=self._icon)
        self._running = False

    def quit(self) -> None:
        if self._window:
            self._window.destroy()

    # ---- comandos vindos do frontend ----------------------------------------

    def set_mode(self, mode: str, sequence: int | None = None) -> None:
        """Muda o modo da janela. `sequence` (crescente, vem do frontend) descarta pedidos atrasados:
        o pywebview atende cada chamada numa thread, então "peek" pode chegar depois de "fullscreen"."""
        new_mode = IslandMode(mode)
        with self._mode_lock:
            if sequence is not None:
                if sequence <= self._mode_sequence:
                    return
                self._mode_sequence = sequence
            if self._mode == IslandMode.SLEEP and new_mode != IslandMode.SLEEP:
                self._adopt_current_screen()  # acordou: fica na tela para onde foi arrastada
            self._mode = new_mode
            win32.set_rounded_corners(self._hwnd, self._mode != IslandMode.FULLSCREEN)
            self._apply_on_top()
            self._animate_to(self._target_rect(self._mode))

    def set_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = enabled
        self._apply_on_top()

    def set_display(self, display: str) -> None:
        """Leva a ilha para outra tela, mantendo o modo atual."""
        self._display = display
        if self._running:
            # Antes de mover: o painel em tela cheia precisa já ter o tamanho da tela nova,
            # senão continua com o da anterior e fica cortado (ou sobra espaço).
            self.emit("island", {"fullscreen_size": self.fullscreen_size()})
            self._animate_to(self._target_rect(self._mode))

    def set_display_listener(self, listener: Callable[[str], None]) -> None:
        """Avisado quando a própria ilha muda de tela (arrastada dormindo), para salvar a escolha."""
        self._display_listener = listener

    def start_drag(self) -> None:
        """Modo dormir: a pílula segue o mouse enquanto o botão estiver apertado.

        O WebView não vê o arraste (a janela anda junto com o cursor), então quem decide é o Python:
        no fim avisa o frontend se foi um arraste ou só um clique (que acorda a KIRA).
        """
        if self._mode != IslandMode.SLEEP or not self._hwnd:
            return
        with self._animation_lock:
            self._animation_id += 1  # o arraste assume a janela (cancela uma animação em andamento)
            drag_id = self._animation_id
        start_cursor = win32.get_cursor_position()
        start_rect = win32.get_window_rect(self._hwnd)
        final = self._target_rect(IslandMode.SLEEP)
        if (start_rect.width, start_rect.height) != (final.width, final.height):
            start_rect = final  # ainda encolhendo para dormir: arrasta a pílula já no tamanho final
        threading.Thread(target=self._run_drag, args=(drag_id, start_cursor, start_rect), daemon=True).start()

    def fullscreen_size(self) -> list[int]:
        """Tamanho da área útil da tela escolhida, em pixels CSS (o que o painel em tela cheia ocupa)."""
        work_area = self._work_area()
        scale = win32.get_dpi_scale(self._hwnd) or 1.0
        return [round(work_area.width / scale), round(work_area.height / scale)]

    def emit(self, channel: str, payload: Any) -> None:
        """Envia um evento ao frontend (ex.: pedaços da resposta da KIRA chegando)."""
        if not self._window or not self._running:
            return
        data = json.dumps(payload, ensure_ascii=False)
        self._window.evaluate_js(f"window.__kira && window.__kira.onEvent({json.dumps(channel)}, {data})")

    def is_hidden(self) -> bool:
        """A ilha não está aparecendo (minimizada/escondida)? Aí os avisos vão também para o Windows."""
        return self._running and win32.is_window_hidden(self._hwnd)

    def bring_to_front(self) -> None:
        """Traz a KIRA para o primeiro plano (ex.: atalho global), para já poder digitar."""
        if not self._hwnd:
            return
        win32.user32.keybd_event(0x12, 0, 0, 0)  # o Windows só troca o foco após um evento de teclado
        win32.user32.keybd_event(0x12, 0, 0x0002, 0)
        win32.user32.SetForegroundWindow(self._hwnd)

    def choose_files(self) -> list[str]:
        if not self._window:
            return []
        result = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        return list(result or [])

    def choose_folder(self) -> str | None:
        if not self._window:
            return None
        result = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return result[0] if result else None

    # ---- internos ----------------------------------------------------------------

    def _apply_on_top(self) -> None:
        """Em tela cheia a KIRA vira uma janela comum: se ficasse "sempre visível", tudo o que
        o usuário abrisse pela barra de tarefas ficaria escondido atrás dela.

        Vai direto no Windows (sem esperar a janela): o `window.on_top` do pywebview, chamado
        junto com uma animação, travava a janela no tamanho antigo."""
        on_top = self._always_on_top and self._mode != IslandMode.FULLSCREEN
        if self._hwnd and on_top != self._on_top_applied:
            win32.set_topmost(self._hwnd, on_top)
            self._on_top_applied = on_top

    def _on_started(self) -> None:
        self._hwnd = self._wait_for_handle()
        win32.set_rounded_corners(self._hwnd, True)
        win32.set_window_bounds(self._hwnd, self._target_rect(IslandMode.COLLAPSED))
        if self._window:
            self._window.show()
        self._running = True
        threading.Thread(target=self._poll_hover, daemon=True).start()

    def _wait_for_handle(self, timeout_seconds: float = 10.0) -> int:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if hwnd := win32.find_process_window(self._title):
                return hwnd
            time.sleep(0.05)
        raise RuntimeError("Não foi possível localizar a janela da ilha.")

    def _run_drag(self, drag_id: int, start_cursor: tuple[int, int], start_rect: Rect) -> None:
        moved = False
        monitors = win32.list_monitors()  # as telas não mudam durante o arraste
        with win32.high_resolution_timer():
            while win32.is_primary_button_down():
                x, y = win32.get_cursor_position()
                dx, dy = x - start_cursor[0], y - start_cursor[1]
                if moved or abs(dx) + abs(dy) > DRAG_THRESHOLD_PX:
                    moved = True
                    target = Rect(start_rect.left + dx, start_rect.top + dy, start_rect.right + dx, start_rect.bottom + dy)
                    screen = monitor_at(monitors, x, y)
                    if screen:
                        target = keep_inside(target, screen.bounds)
                    if not self._apply_frame(drag_id, target):
                        return  # acordou no meio do arraste (ex.: lembrete): a animação nova manda
                time.sleep(FRAME_SECONDS)
        self.emit("island", {"drag_end": {"moved": moved}})

    def _adopt_current_screen(self) -> None:
        """Se a pílula foi arrastada para outra tela, aquela passa a ser a tela da ilha (e é salva)."""
        if not self._hwnd:
            return
        monitors = win32.list_monitors()
        rect = win32.get_window_rect(self._hwnd)
        here = monitor_at(monitors, (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        current = pick_monitor(monitors, self._display)
        if not here or not current or here.device == current.device:
            return
        self._display = here.device
        self.emit("island", {"fullscreen_size": self.fullscreen_size()})
        if self._display_listener:
            self._display_listener(here.device)

    def _work_area(self) -> Rect:
        monitor = pick_monitor(win32.list_monitors(), self._display)
        return monitor.work_area if monitor else win32.get_work_area()

    def _target_rect(self, mode: IslandMode) -> Rect:
        work_area = self._work_area()
        if mode == IslandMode.FULLSCREEN:
            return work_area
        scale = win32.get_dpi_scale(self._hwnd)
        width, height = (round(size * scale) for size in MODE_SIZES[mode])
        left = work_area.left + (work_area.width - width) // 2
        top = work_area.top + round(TOP_MARGIN * scale)
        return Rect(left, top, left + width, top + height)

    def _animate_to(self, target: Rect) -> None:
        with self._animation_lock:
            self._animation_id += 1  # uma animação nova cancela a anterior
            animation_id = self._animation_id
        start = win32.get_window_rect(self._hwnd)
        threading.Thread(target=self._run_animation, args=(animation_id, start, target), daemon=True).start()

    def _run_animation(self, animation_id: int, start: Rect, target: Rect) -> None:
        with win32.high_resolution_timer():
            began = time.perf_counter()
            progress = 0.0
            while progress < 1.0:
                # O progresso segue o relógio: um quadro atrasado é compensado no próximo.
                progress = min((time.perf_counter() - began) / ANIMATION_SECONDS, 1.0)
                if not self._apply_frame(animation_id, interpolate(start, target, ease_out_quint(progress))):
                    return
                time.sleep(FRAME_SECONDS)

    def _apply_frame(self, animation_id: int, rect: Rect) -> bool:
        """Aplica um quadro. Retorna False se uma animação mais nova assumiu."""
        with self._animation_lock:
            if animation_id != self._animation_id:
                return False
            win32.set_window_bounds(self._hwnd, rect)
            return True

    def _poll_hover(self) -> None:
        """Verifica o cursor no Python: mais confiável que mouseleave no WebView."""
        while self._running:
            inside = win32.get_window_rect(self._hwnd).contains(*win32.get_cursor_position())
            if inside != self._hovering and self._window:
                self._hovering = inside
                self._window.evaluate_js(f"window.__kira && window.__kira.onHover({json.dumps(inside)})")
            time.sleep(HOVER_POLL_SECONDS)


def ease_out_quint(t: float) -> float:
    return 1 - (1 - t) ** 5


def interpolate(start: Rect, end: Rect, t: float) -> Rect:
    def lerp(a: int, b: int) -> int:
        return round(a + (b - a) * t)

    return Rect(lerp(start.left, end.left), lerp(start.top, end.top), lerp(start.right, end.right), lerp(start.bottom, end.bottom))
