/**
 * Ponte com o Python (pywebview). Dentro do app, chama `window.pywebview.api`;
 * no navegador (npm run dev), usa dados simulados para permitir desenvolver a interface.
 */
import { mockCall } from './mock';
import type {
  AgendaCalendar,
  AgendaData,
  AgendaEvent,
  AgendaPrefs,
  AgendaSearchResult,
  AgendaState,
  EventFields,
  EventScope,
  ActionLogEntry,
  Board,
  BoardColumnDraft,
  BoardTask,
  Bootstrap,
  BrowserStatus,
  ChatMessage,
  ChatState,
  ClaudeStatus,
  ConversationSummary,
  QuickPreview,
  QuickResult,
  Reminder,
  ReminderRepeat,
  Routine,
  RoutineAgenda,
  RoutineFull,
  RoutinesState,
  ToolInfo,
  DirectoryListing,
  DisplayOptions,
  Drive,
  IslandMode,
  MediaCommand,
  MemoryDiff,
  MemoryFileContent,
  MemoryGraph,
  MemoryHealth,
  MemoryHistoryEntry,
  MemorySearch,
  MemorySummary,
  MusicLibrary,
  Note,
  NowPlayingState,
  QuickFolder,
  SearchResult,
  Settings,
  SettingsPatch,
  StorageFolder,
  StorageStatus,
  SystemMedia,
  SystemStats,
} from './types';

export type BridgeResponse<T = unknown> = { ok: true; data: T } | { ok: false; error: string };
type PyApi = Record<string, (...args: unknown[]) => Promise<BridgeResponse>>;

declare global {
  interface Window {
    pywebview?: { api: PyApi };
  }
}

export class BridgeError extends Error {}

const BROWSER_FALLBACK_MS = 1500;

const pyApi: Promise<PyApi | null> = new Promise((resolve) => {
  if (window.pywebview?.api) return resolve(window.pywebview.api);
  window.addEventListener('pywebviewready', () => resolve(window.pywebview?.api ?? null), { once: true });
  setTimeout(() => resolve(window.pywebview?.api ?? null), BROWSER_FALLBACK_MS);
});

export const isDesktop = () => pyApi.then((api) => api !== null);

async function call<T>(method: string, ...args: unknown[]): Promise<T> {
  const api = await pyApi;
  const response = api ? await api[method](...args) : await mockCall(method, args);
  if (!response.ok) throw new BridgeError(response.error);
  return response.data as T;
}

export const bridge = {
  getBootstrap: () => call<Bootstrap>('get_bootstrap'),
  /** `sequence` crescente: o Python ignora um pedido que chegue depois de um mais novo. */
  setMode: (mode: IslandMode, sequence: number) => call<null>('set_mode', mode, sequence),
  /** Modo dormir: botão apertado na pílula. O Python move a janela com o mouse e avisa no canal "island" (drag_end). */
  sleepDrag: () => call<null>('sleep_drag'),
  quitApp: () => call<null>('quit_app'),
  getDisplays: () => call<DisplayOptions>('get_displays'),
  openUrl: (url: string) => call<null>('open_url', url),
  /** Copia para a área de transferência versões + fim do log (sem segredos), para pedir suporte. */
  diagnosticsCopy: () => call<{ text: string; lines: number }>('diagnostics_copy'),
  logsOpenFolder: () => call<null>('logs_open_folder'),
  notificationTest: () => call<null>('notification_test'),
  notificationsStatus: () => call<{ windows_available: boolean; tray_running: boolean }>('notifications_status'),

  getClaudeStatus: (refresh = false) => call<ClaudeStatus>('get_claude_status', refresh),
  openClaudeInstall: () => call<null>('open_claude_install'),
  openClaudeLogin: (console = false) => call<null>('open_claude_login', console),
  claudeLogout: () => call<ClaudeStatus>('claude_logout'),

  chatState: () => call<ChatState>('chat_state'),
  chatSend: (text: string, attachments: string[] = []) =>
    call<{ user: ChatMessage; assistant: ChatMessage | null }>('chat_send', text, attachments),
  chatStop: () => call<null>('chat_stop'),
  chatNew: () => call<ChatState>('chat_new'),
  chatConversations: () => call<ConversationSummary[]>('chat_conversations'),
  chatOpen: (id: string) => call<ChatState>('chat_open', id),
  chatDelete: (id: string) => call<ChatState>('chat_delete', id),
  attachChoose: () => call<string[]>('attach_choose'),
  attachSave: (name: string, dataBase64: string) => call<string>('attach_save', name, dataBase64),

  actionDecide: (id: string, decision: 'allow' | 'always' | 'deny') => call<null>('action_decide', id, decision),
  toolsCatalog: () => call<ToolInfo[]>('tools_catalog'),
  actionsLog: () => call<ActionLogEntry[]>('actions_log'),
  actionsLogClear: () => call<null>('actions_log_clear'),
  permissionRevoke: (tool: string) => call<Settings>('permission_revoke', tool),

  quickPreview: (text: string) => call<QuickPreview | null>('quick_preview', text),
  quickRun: (text: string) => call<QuickResult>('quick_run', text),

  remindersList: () => call<Reminder[]>('reminders_list'),
  reminderCreate: (text: string, when: string, repeat: ReminderRepeat | null = null) => call<Reminder>('reminder_create', text, when, repeat),
  reminderCancel: (id: string) => call<Reminder>('reminder_cancel', id),
  reminderDismiss: (id: string) => call<Reminder>('reminder_dismiss', id),
  reminderSnooze: (id: string, minutes = 5) => call<Reminder>('reminder_snooze', id, minutes),

  routines: () => call<Routine[]>('routines'),
  /** Liga/muda (agenda) ou tira (null) o horário de uma rotina. */
  routineSchedule: (name: string, agenda: RoutineAgenda | null) => call<Routine[]>('routine_schedule', name, agenda),
  boardGet: () => call<Board>('board_get'),
  taskCreate: (title: string, column: string | null, fields: Partial<Pick<BoardTask, 'notes' | 'priority' | 'due' | 'tags'>> = {}) =>
    call<BoardTask>('task_create', title, column, fields),
  taskUpdate: (id: string, changes: Partial<Pick<BoardTask, 'title' | 'notes' | 'priority' | 'due' | 'tags' | 'column'>>) =>
    call<BoardTask>('task_update', id, changes),
  /** Leva para a coluna, na posição `index` entre as tarefas dela (null = no fim). */
  taskMove: (id: string, column: string, index: number | null = null) => call<BoardTask>('task_move', id, column, index),
  taskDelete: (id: string) => call<BoardTask>('task_delete', id),
  /** Salva as colunas (ordem, nomes, concluída); tarefas de colunas apagadas vão para `moveTo`. */
  boardColumnsSave: (columns: BoardColumnDraft[], moveTo: string | null = null) => call<Board>('board_columns_save', columns, moveTo),
  boardClearDone: () => call<number>('board_clear_done'),

  routinesFull: () => call<RoutinesState>('routines_full'),
  /** Cria (original = null) ou altera uma rotina. */
  routineSave: (original: string | null, routine: Omit<RoutineFull, 'proxima'>) => call<RoutinesState>('routine_save', original, routine),
  routineDelete: (name: string) => call<RoutinesState>('routine_delete', name),
  browserStatus: () => call<BrowserStatus>('browser_status'),
  browserClose: () => call<null>('browser_close'),
  browserClear: () => call<Settings>('browser_clear'),
  /** Abre o navegador da KIRA como um navegador normal, para o usuário entrar nas contas dele. */
  browserLogin: (url = '') => call<null>('browser_login', url),
  clipboardClear: () => call<null>('clipboard_clear'),

  memorySummary: () => call<MemorySummary>('memory_summary'),
  memorySearch: (query: string) => call<MemorySearch>('memory_search', query),
  memoryRead: (path: string) => call<MemoryFileContent>('memory_read', path),
  memoryWrite: (path: string, content: string) => call<MemoryFileContent>('memory_write', path, content),
  memoryCreate: (path: string) => call<MemoryFileContent>('memory_create', path),
  memoryDelete: (path: string) => call<null>('memory_delete', path),
  memoryClear: () => call<null>('memory_clear'),
  memoryOpenFolder: () => call<null>('memory_open_folder'),
  agendaGet: (start: string, end: string) => call<AgendaData>('agenda_get', start, end),
  agendaSearch: (query: string) => call<AgendaSearchResult[]>('agenda_search', query),
  eventGet: (id: string) => call<AgendaEvent>('event_get', id),
  eventCreate: (fields: Partial<EventFields>) => call<AgendaEvent>('event_create', fields),
  eventUpdate: (id: string, changes: Partial<EventFields>, scope: EventScope = 'all', occurrence: string | null = null) =>
    call<AgendaEvent>('event_update', id, changes, scope, occurrence),
  eventDelete: (id: string, scope: EventScope = 'all', occurrence: string | null = null) => call<AgendaEvent>('event_delete', id, scope, occurrence),
  eventDuplicate: (id: string) => call<AgendaEvent>('event_duplicate', id),
  calendarsSave: (calendars: Partial<AgendaCalendar>[], moveTo: string | null = null) => call<AgendaState>('calendars_save', calendars, moveTo),
  agendaPrefs: (patch: Partial<AgendaPrefs>) => call<AgendaState>('agenda_prefs', patch),
  memoryGraph: () => call<MemoryGraph>('memory_graph'),
  memoryHealth: () => call<MemoryHealth>('memory_health'),
  memoryFix: (kind: string) => call<{ fixed: number; health: MemoryHealth }>('memory_fix', kind),
  memoryHistory: (limit = 100, path: string | null = null) => call<MemoryHistoryEntry[]>('memory_history', limit, path),
  memoryDiff: (entryId: string, path: string) => call<MemoryDiff>('memory_diff', entryId, path),
  memoryRestore: (entryId: string, path: string) => call<MemoryHistoryEntry | null>('memory_restore', entryId, path),
  memoryHistoryClear: () => call<null>('memory_history_clear'),

  updateSettings: (patch: SettingsPatch) => call<Settings>('update_settings', patch),
  resetSettings: () => call<Settings>('reset_settings'),
  chooseMusicFolder: () => call<Settings | null>('choose_music_folder'),

  listNotes: () => call<Note[]>('list_notes'),
  createNote: (text: string) => call<Note>('create_note', text),
  updateNote: (id: string, changes: { text?: string; pinned?: boolean }) =>
    call<Note>('update_note', id, changes.text ?? null, changes.pinned ?? null),
  deleteNote: (id: string) => call<null>('delete_note', id),

  listTracks: () => call<MusicLibrary>('list_tracks'),
  getNowPlaying: () => call<NowPlayingState>('get_now_playing'),
  controlNowPlaying: (command: MediaCommand, value?: number) =>
    call<SystemMedia | null>('control_now_playing', command, value ?? null),

  getQuickFolders: () => call<QuickFolder[]>('get_quick_folders'),
  listDirectory: (path: string) => call<DirectoryListing>('list_directory', path),
  searchFiles: (path: string, query: string) => call<SearchResult>('search_files', path, query),
  openPath: (path: string) => call<null>('open_path', path),
  revealPath: (path: string) => call<null>('reveal_path', path),

  getDrives: () => call<Drive[]>('get_drives'),
  startStorageScan: (path: string) => call<StorageStatus>('start_storage_scan', path),
  cancelStorageScan: () => call<StorageStatus>('cancel_storage_scan'),
  getStorageStatus: () => call<StorageStatus>('get_storage_status'),
  getStorageFolder: (path: string) => call<StorageFolder>('get_storage_folder', path),

  getSystemStats: (includeProcesses = false) => call<SystemStats>('get_system_stats', includeProcesses),
};

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Algo deu errado.';
}
