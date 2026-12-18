"""Ponto de entrada: abre a KIRA (a ilha no topo da tela). Fechar a janela encerra o app."""

import logging
import sys
from datetime import datetime
from pathlib import Path

from app import config
from app.api import Api, Assistant
from app.services import agenda_layers as layers
from app.services.agenda_service import AgendaService, parse_range
from app.services.board_service import BoardService
from app.services.browser_service import BrowserService
from app.services.chat_service import ChatService
from app.services.clipboard_service import ClipboardService
from app.services.conversation_store import ConversationStore
from app.services.files_service import FilesService, QuickFolder
from app.services.integrations import KiraIntegrations, migrate_plain_secrets
from app.services.memory_history import MemoryHistory
from app.services.memory_service import MemoryService
from app.services.music_service import MusicService
from app.services.notes_service import NotesService
from app.services.notification_service import NotificationService
from app.services.now_playing_service import NowPlayingService
from app.services.reminder_service import ReminderService
from app.services.scheduler_service import SchedulerService, build_day_context
from app.services.settings_service import SettingsService
from app.services.startup_service import StartupService
from app.services.storage_service import StorageService
from app.services.system_service import SystemService
from app.services.tool_service import ToolService
from app.services.tools import build_tools
from app.services.tools.base import ToolContext
from app.services.tray_service import TrayService
from app.utils import logs, system_control, toast, win32
from app.utils.credential_vault import default_vault
from app.utils.data_migration import choose_data_dir
from app.utils.hotkey import GlobalHotkey
from app.utils.json_store import JsonStore
from app.utils.known_folders import get_known_folder
from app.utils.mcp_http import McpHttpServer
from app.utils.media_server import MediaServer
from app.utils.system_media import SystemMediaClient
from app.window.island import Island

QUICK_FOLDERS = [
    ("desktop", "Área de trabalho"),
    ("documents", "Documentos"),
    ("downloads", "Downloads"),
    ("pictures", "Imagens"),
    ("music", "Músicas"),
    ("videos", "Vídeos"),
]

MCP_INSTRUCTIONS = (
    "Ferramentas da KIRA para controlar o PC do usuário (Windows). Algumas ações pedem confirmação "
    "ao usuário na tela; respeite quando ele negar."
)


def resolve_frontend_url() -> str:
    if config.DEV_SERVER_URL:
        return config.DEV_SERVER_URL
    if not config.FRONTEND_INDEX.exists():
        sys.exit("Frontend não compilado. Rode 'npm run build' em frontend/ ou use scripts\\build.bat.")
    return str(config.FRONTEND_INDEX)


def main() -> None:
    # Uma só KIRA por vez: abrir o .exe de novo não cria uma segunda janela.
    if config.IS_FROZEN and not win32.acquire_single_instance(config.SINGLE_INSTANCE_NAME):
        sys.exit(0)
    # Dados em %LOCALAPPDATA%\KIRA (trazendo os da pasta antiga "data" ao lado do .exe na 1ª vez).
    if not config.DATA_DIR_OVERRIDDEN:
        config.set_data_dir(choose_data_dir(config.LEGACY_DATA_DIR, config.DATA_DIR))
    # Log em arquivo (logs/kira.log), com segredos escondidos; erros não tratados também vão para lá.
    logs.setup_logging(config.LOGS_DIR)
    logs.install_exception_hooks()
    logging.info("KIRA %s iniciando (%s)", config.APP_VERSION, "executável" if config.IS_FROZEN else "desenvolvimento")
    logging.info("Pasta de dados: %s", config.DATA_DIR)
    win32.enable_dpi_awareness()

    settings_service = SettingsService(
        JsonStore(config.SETTINGS_FILE, dict), default_music_folder=str(get_known_folder("music"))
    )
    # Cofre do Windows: tokens dos conectores que ainda estavam em texto puro vão para ele.
    vault = default_vault()
    migrate_plain_secrets(settings_service, vault)
    settings = settings_service.get()

    media_server = MediaServer()
    media_server.start()

    island = Island(
        title=config.WINDOW_TITLE,
        url=resolve_frontend_url(),
        background_color=config.THEME_BACKGROUNDS[settings["user"]["theme"]],
        always_on_top=settings["assistant"]["always_on_top"],
        icon=str(config.ICON_FILE) if config.ICON_FILE.exists() else None,
        display=settings["assistant"]["display"],
    )

    def remember_display(device: str) -> None:
        """A KIRA acordou em outra tela (foi arrastada dormindo): essa vira a tela da ilha."""
        saved = settings_service.update({"assistant": {"display": device}})
        island.emit("settings", {"assistant": {"display": saved["assistant"]["display"]}})

    island.set_display_listener(remember_display)

    notes = NotesService(JsonStore(config.NOTES_FILE, list))
    music = MusicService(media_server)
    now_playing = NowPlayingService(SystemMediaClient())
    files = FilesService(
        [QuickFolder(key, label, str(get_known_folder(key))) for key, label in QUICK_FOLDERS]
        + [QuickFolder("home", "Pasta pessoal", str(Path.home()))]
    )
    system = SystemService()

    # ---- assistente: memória, lembretes, área de transferência, navegador e ferramentas ----
    memory = MemoryService(config.MEMORY_DIR)
    memory.ensure_initialized()
    memory_history = MemoryHistory(memory, config.MEMORY_HISTORY_DIR)
    reminders = ReminderService(JsonStore(config.REMINDERS_FILE, list))
    board = BoardService(JsonStore(config.TASKS_FILE, dict))
    agenda = AgendaService(JsonStore(config.AGENDA_FILE, dict))

    def agenda_layers(start: str, end: str) -> list[dict]:
        """Rotinas, lembretes, prazos de tarefas, feriados e diário entre start e end (datas)."""
        first, last = parse_range(start, end)
        current = settings_service.get()
        board_data = board.board()
        return layers.build_layers(
            first, last, agenda.state()["prefs"]["layers"],
            memory.routines() if current["ai"]["memory_enabled"] else [], current["schedule"]["enabled"],
            reminders.list_all(), board_data["tasks"], {c["id"] for c in board_data["columns"] if c["done"]},
            layers.diary_days(memory.root),
        )
    clipboard = ClipboardService(
        read_text=system_control.read_clipboard_text,
        write_text=system_control.write_clipboard_text,
        sequence=system_control.clipboard_sequence,
        enabled=lambda: settings_service.get()["ai"]["clipboard_history"],
    )

    def remember_login_sites(sites: set[str]) -> None:
        """A janela de login do navegador da KIRA fechou: os sites onde o usuário entrou pedem permissão."""
        current = settings_service.get()["ai"]["browser_account_sites"]
        saved = settings_service.update({"ai": {"browser_account_sites": sorted(set(current) | sites)}})["ai"]
        island.emit("settings", {"ai": {"browser_account_sites": saved["browser_account_sites"]}})
        island.emit("browser", {"login_open": False, "sites": sorted(sites)})

    browser = BrowserService(
        config.BROWSER_PROFILE_DIR,
        visible=lambda: settings_service.get()["ai"]["browser_visible"],
        on_login_closed=remember_login_sites,
    )

    context = ToolContext(
        services={
            "settings": settings_service, "notes": notes, "files": files, "system": system, "now_playing": now_playing,
            "music": music, "reminders": reminders, "clipboard": clipboard, "browser": browser, "board": board, "agenda": agenda, "agenda_layers": agenda_layers,
        },
        emit_ui=island.emit,
    )
    tool_service = ToolService(build_tools(lambda: context), context, settings_service, config.ACTIONS_LOG_FILE)
    mcp_server = McpHttpServer("kira", config.APP_VERSION, tool_service.mcp_tools, tool_service.call_mcp, MCP_INSTRUCTIONS)
    mcp_server.start()
    logs.register_secret(mcp_server.token)  # o token do servidor MCP nunca aparece no log

    chat = ChatService(
        store=ConversationStore(config.CONVERSATIONS_DIR, legacy_file=config.CHAT_FILE),
        memory=memory,
        settings=settings_service,
        work_dir=config.CLAUDE_WORK_DIR,
        integrations=KiraIntegrations(mcp_server, tool_service, settings_service, vault),
        history=memory_history,
    )
    # Notificações do Windows (além da pílula): com tela cheia ou a ilha escondida, e sempre com botões.
    notifications = NotificationService(
        settings_service, reminders, emit_ui=island.emit, bring_to_front=island.bring_to_front, island_hidden=island.is_hidden
    )
    try:
        toast.register_app_id(config.APP_NAME, toast.icon_png_from_ico(config.ICON_FILE, config.CLAUDE_WORK_DIR / "kira-icone.png"))
        notifications.set_toaster(toast.WindowsToaster(notifications.on_activate))
    except Exception:  # noqa: BLE001 - sem notificações do Windows, a pílula continua avisando
        logging.exception("Notificações do Windows indisponíveis")

    def on_chat_event(event: dict) -> None:
        island.emit("chat", event)
        message = event.get("message") or {}
        if event.get("type") == "done" and message.get("origin") and not event.get("discarded"):
            notifications.kira_said(message, event.get("label", ""))  # rotina/heartbeat que a KIRA começou sozinha

    chat.set_listener(on_chat_event)
    tool_service.set_listener(chat.record_action)

    # Agendamentos: rotinas no horário (com execuções perdidas) e heartbeat. A KIRA começa a rodada sozinha.
    scheduler = SchedulerService(
        memory,
        settings_service,
        JsonStore(config.SCHEDULE_STATE_FILE, dict),
        run=lambda turn, wait: chat.run_automatic(turn, wait=wait),
        day_context=lambda: "\n".join(filter(None, [
            build_day_context(chat.conversations(), tool_service.recent_log(300), datetime.now().date().isoformat()),
            agenda.day_summary(),
        ])),
        review=chat.maybe_review,
    )
    def on_reminder(reminder: dict) -> None:
        island.emit("notify", {"kind": "reminder", "reminder": reminder})
        notifications.reminder(reminder)

    reminders.set_notifier(on_reminder)
    # Alertas da agenda ("10 min antes") viram lembretes "agora": pílula, Windows, Adiar e Concluir.
    agenda.set_alert_handler(
        lambda text, when: reminders.create(text, when=when), on_change=lambda: island.emit("agenda", {"action": "changed"})
    )

    # Ícone na bandeja (perto do relógio): abrir, dormir/acordar, configurações e sair.
    def open_island(menu: str | None = None) -> None:
        island.bring_to_front()
        island.emit("command", {"action": "open", "menu": menu})

    tray = TrayService(
        config.ICON_FILE,
        config.APP_NAME,
        actions={
            "open": open_island,
            "sleep": lambda: island.emit("command", {"action": "sleep"}),
            "wake": lambda: island.emit("command", {"action": "wake"}),
            "settings": lambda: open_island("settings"),
            "quit": island.quit,
        },
    )

    def on_hotkey() -> None:
        island.bring_to_front()
        island.emit("command", {"action": "palette"})

    hotkey = GlobalHotkey(on_hotkey)

    def set_hotkey(enabled: bool) -> bool:
        if enabled:
            hotkey.start()
        else:
            hotkey.stop()
        return hotkey.registered

    if settings["assistant"]["global_hotkey"]:
        hotkey.start()

    api = Api(
        island=island,
        settings=settings_service,
        notes=notes,
        music=music,
        now_playing=now_playing,
        files=files,
        storage=StorageService(),
        system=system,
        startup=StartupService(Path(sys.executable) if config.IS_FROZEN else None),
        assistant=Assistant(
            chat=chat, memory=memory, memory_history=memory_history, tools=tool_service, reminders=reminders, clipboard=clipboard, browser=browser, vault=vault, scheduler=scheduler,
            notifications=notifications, tray=tray, board=board, agenda=agenda, agenda_layers=agenda_layers, set_hotkey=set_hotkey, hotkey_active=lambda: hotkey.registered,
        ),
    )
    reminders.start()
    agenda.start()
    clipboard.start()
    scheduler.start()
    if settings["notifications"]["tray"]:
        tray.start()

    island.create(js_api=api)
    island.run(debug=bool(config.DEV_SERVER_URL))

    # ---- encerramento ----
    logging.info("KIRA encerrando")
    tray.stop()
    chat.stop()
    hotkey.stop()
    reminders.stop()
    agenda.stop()
    scheduler.stop()
    clipboard.stop()
    browser.shutdown()
    mcp_server.stop()
    media_server.stop()
    sys.exit(0)


if __name__ == "__main__":
    main()
