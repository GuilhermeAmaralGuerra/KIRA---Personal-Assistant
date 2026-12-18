"""Ponte JavaScript ↔ Python.

Cada método público fica disponível no frontend como `window.pywebview.api.<metodo>()`.
Aqui não há regra de negócio: apenas delegação aos services e respostas padronizadas.
Atributos privados (com "_") não são expostos ao JavaScript.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app import config
from app.services import quick_commands
from app.services.agenda_service import AgendaService
from app.services.board_service import BoardService
from app.services.browser_service import BrowserService
from app.services.chat_service import ChatService
from app.services.clipboard_service import ClipboardService
from app.services.files_service import FilesService
from app.services.integrations import protect_extra_servers
from app.services import memory_insights
from app.services.memory_history import MemoryHistory
from app.services.memory_service import MemoryService
from app.services.music_service import MusicService
from app.services.notes_service import NotesService
from app.services.now_playing_service import NowPlayingService
from app.services.reminder_service import ReminderService, parse_when
from app.services.notification_service import NotificationService
from app.services.scheduler_service import SchedulerService
from app.services.tray_service import TrayService
from app.services.settings_service import SettingsService
from app.services.startup_service import StartupService
from app.services.storage_service import StorageService
from app.services.system_service import SystemService
from app.services.tool_service import ToolService
from app.utils import logs, system_control, web, win32
from app.utils.attachments import save_attachment
from app.utils.credential_vault import Vault
from app.utils.responses import failure, success
from app.window.island import Island, display_options, island_sizes

logger = logging.getLogger(__name__)


@dataclass
class Assistant:
    """Peças do assistente com IA (chat, memória, ferramentas e o que elas usam)."""

    chat: ChatService
    memory: MemoryService
    memory_history: MemoryHistory  # o que mudou na memória, com restaurar
    tools: ToolService
    reminders: ReminderService
    clipboard: ClipboardService
    browser: BrowserService
    vault: Vault  # cofre do Windows (tokens dos conectores e, depois, Telegram, Google...)
    scheduler: SchedulerService  # rotinas no horário e heartbeat
    notifications: NotificationService  # avisos também pelo Windows (tela cheia, ilha escondida)
    tray: TrayService  # ícone na bandeja
    board: BoardService  # quadro do menu Tarefas
    agenda: AgendaService  # agenda local (menu Agenda)
    agenda_layers: Callable[[str, str], list[dict[str, Any]]]  # rotinas, lembretes, prazos, feriados, diário
    set_hotkey: Callable[[bool], bool]  # liga/desliga o atalho global; devolve se está ativo
    hotkey_active: Callable[[], bool]


class Api:
    def __init__(
        self,
        island: Island,
        settings: SettingsService,
        notes: NotesService,
        music: MusicService,
        now_playing: NowPlayingService,
        files: FilesService,
        storage: StorageService,
        system: SystemService,
        startup: StartupService,
        assistant: Assistant,
    ) -> None:
        self._island = island
        self._settings = settings
        self._notes = notes
        self._music = music
        self._now_playing = now_playing
        self._files = files
        self._storage = storage
        self._system = system
        self._startup = startup
        self._assistant = assistant
        self._chat = assistant.chat
        self._memory = assistant.memory
        self._tools = assistant.tools

    # ---- app / janela ---------------------------------------------------------------

    def get_bootstrap(self) -> dict[str, Any]:
        def load() -> dict[str, Any]:
            settings = self._settings.get()
            if self._startup.is_supported:  # o registro do Windows é a fonte da verdade
                settings["assistant"]["start_with_windows"] = self._startup.is_enabled()
            return {
                "settings": settings,
                "app": {
                    "name": config.APP_NAME,
                    "assistant_name": config.ASSISTANT_NAME,
                    "version": config.APP_VERSION,
                    "data_dir": str(config.DATA_DIR),
                    "memory_dir": str(config.MEMORY_DIR),
                    "executable_name": config.EXECUTABLE_NAME,
                    "startup_supported": self._startup.is_supported,
                    "island_sizes": island_sizes(),
                    "hotkey": "Ctrl+Alt+K",
                    "hotkey_active": self._assistant.hotkey_active(),
                },
            }

        return self._handle(load)

    def set_mode(self, mode: str, sequence: int | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._island.set_mode(mode, sequence if isinstance(sequence, int) else None))

    def sleep_drag(self) -> dict[str, Any]:
        """Modo dormir: botão do mouse apertado na pílula (arrastar ou, se não mexer, acordar)."""
        return self._handle(self._island.start_drag)

    def get_displays(self) -> dict[str, Any]:
        """Telas conectadas, para escolher onde a ilha fica."""
        return self._handle(lambda: display_options(win32.list_monitors(), self._settings.get()["assistant"]["display"]))

    def quit_app(self) -> dict[str, Any]:
        return self._handle(self._island.quit)

    def open_url(self, url: str) -> dict[str, Any]:
        return self._handle(lambda: web.open_url(url))

    # ---- diagnóstico (log) ---------------------------------------------------------------

    def diagnostics_copy(self) -> dict[str, Any]:
        """Monta o diagnóstico (versões + fim do log, sem segredos) e copia para a área de transferência."""
        def build() -> dict[str, Any]:
            try:
                claude = self._chat.connection()
            except Exception:  # noqa: BLE001 - o diagnóstico sai mesmo sem o Claude Code
                logger.exception("Falha ao consultar o Claude Code para o diagnóstico")
                claude = None
            text = logs.diagnostics_text(
                config.APP_NAME, config.APP_VERSION, config.DATA_DIR, config.LOGS_DIR,
                claude=claude, settings=self._settings.get(), frozen=config.IS_FROZEN,
            )
            system_control.write_clipboard_text(text)
            return {"text": text, "lines": text.count("\n") + 1}

        return self._handle(build)

    def logs_open_folder(self) -> dict[str, Any]:
        def open_folder() -> None:
            config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
            self._files.open(str(config.LOGS_DIR))

        return self._handle(open_folder)

    # ---- configurações ----------------------------------------------------------------

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        def update() -> dict[str, Any]:
            nonlocal patch
            ai_patch = patch.get("ai") if isinstance(patch, dict) else None
            if isinstance(ai_patch, dict) and "extra_mcp_servers" in ai_patch:
                # Recusa JSON inválido e troca os tokens (headers/env) pela marca do cofre antes de salvar.
                protected = protect_extra_servers(str(ai_patch["extra_mcp_servers"]), self._assistant.vault)
                patch = {**patch, "ai": {**ai_patch, "extra_mcp_servers": protected}}
            previous = self._settings.get()
            settings = self._settings.update(patch)
            self._apply_side_effects(previous, settings)
            return settings

        return self._handle(update)

    def reset_settings(self) -> dict[str, Any]:
        def reset() -> dict[str, Any]:
            previous = self._settings.get()
            settings = self._settings.reset()
            try:
                protect_extra_servers(settings["ai"]["extra_mcp_servers"], self._assistant.vault)  # tira do cofre os tokens antigos
            except (ValueError, OSError):
                logger.exception("Não consegui limpar os tokens dos conectores no cofre")
            self._apply_side_effects(previous, settings)
            return settings

        return self._handle(reset)

    def choose_music_folder(self) -> dict[str, Any]:
        def choose() -> dict[str, Any] | None:
            folder = self._island.choose_folder()
            return self._settings.update({"music": {"folder": folder}}) if folder else None

        return self._handle(choose)

    # ---- Claude (conexão com o Claude Code do usuário) -----------------------------------

    def get_claude_status(self, refresh: bool = False) -> dict[str, Any]:
        return self._handle(lambda: self._chat.connection(refresh=bool(refresh)))

    def open_claude_install(self) -> dict[str, Any]:
        return self._handle(self._chat.open_install)

    def open_claude_login(self, console: bool = False) -> dict[str, Any]:
        return self._handle(lambda: self._chat.open_login(console=bool(console)))

    def claude_logout(self) -> dict[str, Any]:
        return self._handle(self._chat.logout)

    # ---- chat ----------------------------------------------------------------------------

    def chat_state(self) -> dict[str, Any]:
        return self._handle(self._chat.state)

    def chat_send(self, text: str, attachments: list[str] | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._chat.send(text, attachments))

    def chat_stop(self) -> dict[str, Any]:
        return self._handle(self._chat.stop)

    def chat_new(self) -> dict[str, Any]:
        return self._handle(self._chat.new_conversation)

    def chat_conversations(self) -> dict[str, Any]:
        return self._handle(self._chat.conversations)

    def chat_open(self, conversation_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._chat.open_conversation(conversation_id))

    def chat_delete(self, conversation_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._chat.delete_conversation(conversation_id))

    def attach_choose(self) -> dict[str, Any]:
        return self._handle(self._island.choose_files)

    def attach_save(self, name: str, data_base64: str) -> dict[str, Any]:
        return self._handle(lambda: save_attachment(config.ATTACHMENTS_DIR, name, data_base64))

    # ---- ações das ferramentas (confirmações, permissões, registro) ------------------------

    def action_decide(self, action_id: str, decision: str) -> dict[str, Any]:
        return self._handle(lambda: self._tools.decide(action_id, decision))

    def tools_catalog(self) -> dict[str, Any]:
        return self._handle(self._tools.catalog)

    def actions_log(self) -> dict[str, Any]:
        return self._handle(self._tools.recent_log)

    def actions_log_clear(self) -> dict[str, Any]:
        return self._handle(self._tools.clear_log)

    def permission_revoke(self, tool: str) -> dict[str, Any]:
        def revoke() -> dict[str, Any]:
            current = self._settings.get()["ai"]["always_allow"]
            return self._settings.update({"ai": {"always_allow": [name for name in current if name != tool]}})

        return self._handle(revoke)

    # ---- comandos rápidos (sem passar pelo Claude) --------------------------------------------

    def quick_preview(self, text: str) -> dict[str, Any]:
        def preview() -> dict[str, Any] | None:
            command = quick_commands.parse(text)
            return {"tool": command.tool, "description": command.description} if command else None

        return self._handle(preview)

    def quick_run(self, text: str) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            command = quick_commands.parse(text)
            if command is None:
                raise ValueError("Não entendi esse comando rápido.")
            # O próprio usuário digitou o comando: não precisa de confirmação (e nada perigoso entra aqui).
            outcome = self._tools.run(command.tool, command.arguments, confirm=False)
            if outcome["status"] != "done":
                raise ValueError(outcome["text"].removeprefix("Não deu certo: "))
            action = outcome.get("action") or {}
            return {"description": command.description, "summary": action.get("detail") or "", "text": outcome["text"]}

        return self._handle(run)

    # ---- lembretes --------------------------------------------------------------------------

    def reminders_list(self) -> dict[str, Any]:
        return self._handle(self._assistant.reminders.list_all)

    def reminder_create(self, text: str, when: str, repeat: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.reminders.create(text, when=parse_when(when), repeat=repeat or None))

    def reminder_cancel(self, reminder_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.reminders.cancel(reminder_id))

    def reminder_dismiss(self, reminder_id: str) -> dict[str, Any]:
        def dismiss() -> dict[str, Any]:
            reminder = self._assistant.reminders.dismiss(reminder_id)
            self._assistant.notifications.resolved(reminder_id)  # tira a notificação dele da Central
            return reminder

        return self._handle(dismiss)

    def reminder_snooze(self, reminder_id: str, minutes: int = 5) -> dict[str, Any]:
        def snooze() -> dict[str, Any]:
            reminder = self._assistant.reminders.snooze(reminder_id, int(minutes))
            self._assistant.notifications.resolved(reminder_id)
            return reminder

        return self._handle(snooze)

    def notification_test(self) -> dict[str, Any]:
        """Configurações → Bandeja e notificações → Testar."""
        return self._handle(self._assistant.notifications.test)

    def notifications_status(self) -> dict[str, Any]:
        return self._handle(lambda: {"windows_available": self._assistant.notifications.available, "tray_running": self._assistant.tray.running})

    # ---- rotinas, navegador, área de transferência ---------------------------------------------

    def routines(self) -> dict[str, Any]:
        """Rotinas (atalhos e horários), com a próxima vez de cada uma que roda sozinha."""
        def load() -> list[dict[str, Any]]:
            upcoming = self._assistant.scheduler.next_runs()
            return [{**routine, "proxima": upcoming.get(routine["nome"])} for routine in self._memory.routines()]

        return self._handle(load)

    # ---- menu Tarefas (quadro) --------------------------------------------------------------

    def board_get(self) -> dict[str, Any]:
        return self._handle(self._assistant.board.board)

    def task_create(self, title: str, column: str | None = None, fields: dict[str, Any] | None = None) -> dict[str, Any]:
        def create() -> dict[str, Any]:
            extra = fields if isinstance(fields, dict) else {}
            return self._assistant.board.create_task(
                title, column=column or None, notes=extra.get("notes", ""), priority=extra.get("priority") or "media",
                due=extra.get("due"), tags=extra.get("tags"),
            )

        return self._handle(create)

    def task_update(self, task_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.board.update_task(task_id, changes))

    def task_move(self, task_id: str, column: str, index: int | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.board.move_task(task_id, column, index if isinstance(index, int) else None))

    def task_delete(self, task_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.board.delete_task(task_id))

    def board_columns_save(self, columns: list[dict[str, Any]], move_to: str | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.board.save_columns(columns, move_to))

    def board_clear_done(self) -> dict[str, Any]:
        return self._handle(self._assistant.board.clear_done)

    # ---- menu Rotinas ----------------------------------------------------------------------

    # ---- agenda ------------------------------------------------------------------------------

    def agenda_get(self, start: str, end: str) -> dict[str, Any]:
        """Tudo do período visível: agendas, preferências, ocorrências dos eventos e as outras camadas."""
        def load() -> dict[str, Any]:
            agenda = self._assistant.agenda
            return {**agenda.state(), "events": agenda.occurrences(start, end), "items": self._assistant.agenda_layers(start, end)}

        return self._handle(load)

    def agenda_search(self, query: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.search(query if isinstance(query, str) else ""))

    def event_get(self, event_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.get_event(str(event_id)))

    def event_create(self, fields: dict[str, Any]) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.create_event(fields if isinstance(fields, dict) else {}))

    def event_update(self, event_id: str, changes: dict[str, Any], scope: str = "all", occurrence: str | None = None) -> dict[str, Any]:
        return self._handle(
            lambda: self._assistant.agenda.update_event(str(event_id), changes if isinstance(changes, dict) else {}, str(scope or "all"), occurrence)
        )

    def event_delete(self, event_id: str, scope: str = "all", occurrence: str | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.delete_event(str(event_id), str(scope or "all"), occurrence))

    def event_duplicate(self, event_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.duplicate_event(str(event_id)))

    def calendars_save(self, calendars: list[dict[str, Any]], move_to: str | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.save_calendars(calendars, move_to if isinstance(move_to, str) else None))

    def agenda_prefs(self, patch: dict[str, Any]) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.agenda.save_prefs(patch))

    def routines_full(self) -> dict[str, Any]:
        """Rotinas completas (nome, frases, passos, horário) + próxima vez + histórico do agendador."""
        def load() -> dict[str, Any]:
            upcoming = self._assistant.scheduler.next_runs()
            routines = [{**routine, "proxima": upcoming.get(routine["nome"])} for routine in self._memory.routines_full()]
            return {"routines": routines, **self._assistant.scheduler.status()}

        return self._handle(load)

    def routine_save(self, original: str | None, routine: dict[str, Any]) -> dict[str, Any]:
        def save() -> dict[str, Any]:
            self._memory.save_routine(original if isinstance(original, str) else None, routine)
            return self.routines_full()["data"]

        return self._handle(save)

    def routine_delete(self, name: str) -> dict[str, Any]:
        def delete() -> dict[str, Any]:
            self._memory.delete_routine(str(name or ""))
            return self.routines_full()["data"]

        return self._handle(delete)

    def routine_schedule(self, name: str, agenda: dict[str, Any] | None = None) -> dict[str, Any]:
        """Liga/muda/tira o horário de uma rotina (Configurações → Rotinas e agendamentos)."""
        def update() -> list[dict[str, Any]]:
            self._memory.set_routine_schedule(str(name or ""), agenda if isinstance(agenda, dict) else None)
            return self.routines()["data"]

        return self._handle(update)

    def browser_status(self) -> dict[str, Any]:
        return self._handle(self._assistant.browser.status)

    def browser_close(self) -> dict[str, Any]:
        return self._handle(self._assistant.browser.close)

    def browser_clear(self) -> dict[str, Any]:
        """Apaga logins e cookies do navegador da KIRA (e, com eles, os sites com a conta do usuário)."""
        def clear() -> dict[str, Any]:
            self._assistant.browser.clear_profile()
            return self._settings.update({"ai": {"browser_account_sites": [], "browser_allowed_sites": []}})

        return self._handle(clear)

    def browser_login(self, url: str = "") -> dict[str, Any]:
        """Abre o navegador da KIRA como um navegador normal para o usuário entrar nas contas dele."""
        def open_login() -> None:
            self._assistant.browser.open_login(url if isinstance(url, str) else "")
            self._island.emit("browser", {"login_open": True})

        return self._handle(open_login)

    def clipboard_clear(self) -> dict[str, Any]:
        return self._handle(self._assistant.clipboard.clear)

    # ---- memória -------------------------------------------------------------------------

    def memory_summary(self) -> dict[str, Any]:
        return self._handle(self._memory.summary)

    def memory_search(self, query: str) -> dict[str, Any]:
        return self._handle(lambda: self._memory.search(query if isinstance(query, str) else ""))

    def memory_read(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._memory.read(path))

    def memory_write(self, path: str, content: str) -> dict[str, Any]:
        return self._handle(lambda: self._by_user(lambda: self._memory.write(path, content), f"Editou {path}"))

    def memory_create(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._by_user(lambda: self._memory.create(path), f"Criou {path}"))

    def memory_delete(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._by_user(lambda: self._memory.delete(path), f"Apagou {path}"))

    def memory_clear(self) -> dict[str, Any]:
        """Apaga toda a memória (fica no histórico: dá para restaurar arquivo por arquivo)."""
        return self._handle(lambda: self._by_user(self._memory.clear, "Apagou toda a memória"))

    def memory_graph(self) -> dict[str, Any]:
        return self._handle(lambda: memory_insights.graph(self._memory))

    def memory_health(self) -> dict[str, Any]:
        return self._handle(lambda: memory_insights.health(self._memory))

    def memory_fix(self, kind: str) -> dict[str, Any]:
        """Consertos automáticos (sem IA) da tela Saúde."""
        def fix() -> dict[str, Any]:
            if kind != "index_missing":
                raise ValueError("Conserto desconhecido.")
            count = self._by_user(lambda: memory_insights.index_missing(self._memory), "Completou o índice")
            return {"fixed": count, "health": memory_insights.health(self._memory)}

        return self._handle(fix)

    def memory_history(self, limit: int = 100, path: str | None = None) -> dict[str, Any]:
        return self._handle(
            lambda: self._assistant.memory_history.entries(limit if isinstance(limit, int) else 100, path if isinstance(path, str) else None)
        )

    def memory_diff(self, entry_id: str, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._assistant.memory_history.diff(str(entry_id), str(path)))

    def memory_restore(self, entry_id: str, path: str) -> dict[str, Any]:
        def restore() -> dict[str, Any] | None:
            if self._chat.state()["replying"]:
                raise ValueError("Espere a KIRA terminar de responder.")
            return self._assistant.memory_history.restore(str(entry_id), str(path))

        return self._handle(restore)

    def memory_history_clear(self) -> dict[str, Any]:
        return self._handle(self._assistant.memory_history.clear)

    def _by_user(self, action: Callable[[], Any], label: str) -> Any:
        """Mudança feita pelo usuário no menu Memória: entra no histórico (com restaurar)."""
        history = self._assistant.memory_history
        before = history.capture()
        result = action()
        history.record(before, "voce", label)
        return result

    def memory_open_folder(self) -> dict[str, Any]:
        def open_folder() -> None:
            self._memory.ensure_initialized()
            self._files.open(str(self._memory.root))

        return self._handle(open_folder)

    # ---- notas -------------------------------------------------------------------------

    def list_notes(self) -> dict[str, Any]:
        return self._handle(self._notes.list_all)

    def create_note(self, text: str) -> dict[str, Any]:
        return self._handle(lambda: self._notes.create(text))

    def update_note(self, note_id: str, text: str | None = None, pinned: bool | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._notes.update(note_id, text=text, pinned=pinned))

    def delete_note(self, note_id: str) -> dict[str, Any]:
        return self._handle(lambda: self._notes.delete(note_id))

    # ---- músicas ------------------------------------------------------------------------

    def list_tracks(self) -> dict[str, Any]:
        return self._handle(lambda: self._music.list_tracks(self._settings.get()["music"]["folder"]))

    # ---- tocando no PC (Spotify, YouTube Music, ...) -------------------------------------

    def get_now_playing(self) -> dict[str, Any]:
        return self._handle(
            lambda: {"available": self._now_playing.available, "media": self._now_playing.current()}
        )

    def control_now_playing(self, command: str, value: float | None = None) -> dict[str, Any]:
        return self._handle(lambda: self._now_playing.control(command, value))

    # ---- arquivos -----------------------------------------------------------------------

    def get_quick_folders(self) -> dict[str, Any]:
        return self._handle(self._files.quick_folders)

    def list_directory(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._files.list_directory(path))

    def search_files(self, path: str, query: str) -> dict[str, Any]:
        return self._handle(lambda: self._files.search(path, query))

    def open_path(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._files.open(path))

    def reveal_path(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._files.reveal(path))

    # ---- armazenamento (onde está o espaço ocupado) --------------------------------------

    def get_drives(self) -> dict[str, Any]:
        return self._handle(self._storage.drives)

    def start_storage_scan(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._storage.start_scan(path))

    def cancel_storage_scan(self) -> dict[str, Any]:
        return self._handle(self._storage.cancel_scan)

    def get_storage_status(self) -> dict[str, Any]:
        return self._handle(self._storage.status)

    def get_storage_folder(self, path: str) -> dict[str, Any]:
        return self._handle(lambda: self._storage.folder(path))

    # ---- sistema ------------------------------------------------------------------------

    def get_system_stats(self, include_processes: bool = False) -> dict[str, Any]:
        return self._handle(lambda: self._system.snapshot(include_processes=bool(include_processes)))

    # ---- internos -----------------------------------------------------------------------

    def _apply_side_effects(self, previous: dict[str, Any], current: dict[str, Any]) -> None:
        old, new = previous["assistant"], current["assistant"]
        if old["always_on_top"] != new["always_on_top"]:
            self._island.set_always_on_top(new["always_on_top"])
        if old["display"] != new["display"]:
            self._island.set_display(new["display"])
        if old["global_hotkey"] != new["global_hotkey"]:
            self._assistant.set_hotkey(new["global_hotkey"])
        if previous["ai"]["browser_visible"] != current["ai"]["browser_visible"]:
            self._assistant.browser.close()  # reabre no modo novo na próxima vez
        if previous["notifications"]["tray"] != current["notifications"]["tray"]:
            self._assistant.tray.set_enabled(current["notifications"]["tray"])
        if not current["ai"]["clipboard_history"]:
            self._assistant.clipboard.clear()
        if new["start_with_windows"] != self._startup.is_enabled() and self._startup.is_supported:
            self._startup.set_enabled(new["start_with_windows"])
        elif new["start_with_windows"] and not self._startup.is_supported:
            self._settings.update({"assistant": {"start_with_windows": False}})
            raise ValueError("Iniciar com o Windows está disponível apenas no executável.")

    @staticmethod
    def _handle(action: Callable[[], Any]) -> dict[str, Any]:
        try:
            return success(action())
        except ValueError as error:
            return failure(str(error))
        except Exception:  # noqa: BLE001 - o frontend sempre recebe uma resposta
            logger.exception("Erro na API")
            return failure("Algo deu errado. Tente novamente.")
