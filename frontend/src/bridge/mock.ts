/** Backend simulado, usado apenas ao abrir a interface direto no navegador. */
import type { BridgeResponse } from './api';
import { normalize } from '../island/normalize';
import { emitLocal } from './events';
import type {
  AgendaCalendar, AgendaEvent, AgendaItem, AgendaOccurrence, AgendaPrefs, EventFields,
  Board, BoardColumnDraft, BoardTask,
  ChatMessage, ChatState, MemoryFileContent, MemoryGraph, MemoryHealth, MemoryHistoryEntry, Note, Reminder, ReminderRepeat, Routine, RoutineAgenda, RoutineFull, RoutinesState, Settings,
  SettingsPatch,
} from './types';

let settings: Settings = {
  user: { name: 'Visitante', accent: '#7c5cff', theme: 'dark', collapsed_display: 'clock', show_seconds: false, sounds: true, onboarded: false },
  assistant: { auto_collapse: true, collapse_delay_ms: 1200, always_on_top: true, start_with_windows: false, global_hotkey: true, display: '' },
  sleep: { idle_enabled: true, idle_minutes: 15, schedule_enabled: false, start: '23:00', end: '07:00', wake_on_hover: false },
  schedule: { enabled: true, catchup_hours: 2, heartbeat_enabled: false, heartbeat_minutes: 60 },
  memory: { auto_review: true, review_idle_minutes: 20 },
  notifications: { windows: 'auto', tray: true },
  music: { folder: 'C:\\Users\\voce\\Music', volume: 0.7, shuffle: false, repeat: 'off' },
  ai: {
    model: 'default', effort: 'default', memory_enabled: true, privacy_acknowledged: false,
    always_allow: [], browser_visible: true, browser_account_sites: [], browser_allowed_sites: [],
    clipboard_history: true, extra_mcp_servers: '{}',
  },
};
let notes: Note[] = [];
const mockTask = (id: string, title: string, column: string, extra: Partial<BoardTask> = {}): BoardTask => ({
  // (nowIso é declarado mais abaixo: aqui a data vai direto)
  id, title, column, notes: '', priority: 'media', due: null, tags: [], created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
  done_at: null, ...extra,
});
let board: Board = {
  columns: [
    { id: 'planejamento', name: 'Planejamento', done: false },
    { id: 'andamento', name: 'Em andamento', done: false },
    { id: 'revisao', name: 'Em revisão', done: false },
    { id: 'concluidas', name: 'Concluídas', done: true },
  ],
  tasks: [
    mockTask('t1', 'Planejar a viagem de março', 'planejamento', { tags: ['pessoal'], due: '2027-01-15' }),
    mockTask('t2', 'Revisar contrato do cliente', 'planejamento', { priority: 'alta', due: '2026-12-10', tags: ['trabalho'], notes: 'Cláusulas 4 e 7' }),
    mockTask('t3', 'Atualizar o relatório mensal', 'andamento', { tags: ['trabalho'] }),
    mockTask('t4', 'Organizar a pasta Downloads', 'revisao', { priority: 'baixa' }),
    mockTask('t5', 'Pagar a conta de luz', 'concluidas', { done_at: new Date().toISOString() }),
  ],
};
const routineDetails: Record<string, { gatilhos: string[]; passos: string[] }> = {
  'Bom dia': { gatilhos: ['bom dia', 'começar o dia'], passos: ['Dizer bom dia e a data de hoje', 'Pesquisar a previsão do tempo', 'Listar os lembretes de hoje', 'Perguntar se quer ouvir música'] },
  'Modo foco': { gatilhos: ['modo foco'], passos: ['Abrir o não perturbe', 'Criar um timer de 50 minutos', 'Tocar música calma'] },
  'Resumo da noite': { gatilhos: ['resumo do dia'], passos: ['Resumir o dia', 'Listar os lembretes de amanhã', 'Escrever no diário'] },
};
const routinesState = (): RoutinesState => ({
  routines: routines.map((r) => ({ nome: r.nome, agenda: r.agenda, proxima: null, ...(routineDetails[r.nome] ?? { gatilhos: [], passos: [] }) })),
  history: [
    { nome: 'Resumo da noite', horario: '2026-12-17T22:00', em: '2026-12-17T22:00:12', status: 'rodou' },
    { nome: 'Bom dia', horario: '2026-12-17T08:00', em: '2026-12-17T11:20:00', status: 'perdida' },
  ],
  heartbeat_at: null,
});
let routines: Routine[] = [
  { nome: 'Bom dia', passos: 4, agenda: null },
  { nome: 'Modo foco', passos: 3, agenda: null },
  { nome: 'Resumo da noite', passos: 3, agenda: { hora: '22:00', dias: [1, 2, 3, 4, 5, 6, 7], ativa: true } },
];
let mockLoginOpen = false;

const nowIso = () => new Date().toISOString();
let chat: ChatState = { conversation_id: 'mock', messages: [], replying: false, live: null, rate_limit: null };
// ?alerta=1 simula um lembrete que acabou de disparar (só no navegador).
let reminders: Reminder[] = new URLSearchParams(window.location.search).has('alerta')
  ? [{ id: 'demo', text: 'Reunião com o time de suporte', kind: 'lembrete', due: nowIso(), created_at: nowIso(), status: 'fired' }]
  : [];
const memoryFiles: Record<string, string> = {
  'MEMORIA.md':
    '# Memória da KIRA\n\n## Arquivos\n- [perfil.md](perfil.md) — quem é o usuário\n- [pessoas.md](pessoas.md) — pessoas importantes\n- [projetos/viagem-japao.md](projetos/viagem-japao.md) — viagem\n\n## Fatos rápidos\n- Prefere respostas curtas\n',
  'perfil.md': '# Perfil\n\nDesenvolvedor, mora em Belo Horizonte. Gosta de café.\n',
  'pessoas.md': '# Pessoas\n\n## Ana\nIrmã, faz aniversário em 2027-03-14.\n\n## Marcos\nGerente no trabalho.\n',
  'projetos/viagem-japao.md': '# Viagem ao Japão\n\nIr com a Ana em abril. Orçamento definido com o Marcos fora do trabalho.\n',
  'projetos/kira.md': '# KIRA\n\nAssistente pessoal em desenvolvimento.\n',
  'diario/2026-12-17.md': 'Conversamos sobre a viagem japao e o projeto kira.\n',
  'diario/2026-12-18.md': 'Ana ligou. Revisamos a memória.\n',
  'dados/heartbeat.md': '# Checklist do heartbeat\n\n- Algum lembrete importante nas próximas 2 horas?\n',
  'dados/rotinas.json': '{\n  "rotinas": [{ "nome": "Bom dia", "passos": [] }, { "nome": "Modo foco", "passos": [] }]\n}\n',
};

/** Comandos rápidos simulados (o real fica no Python). */
function mockQuick(text: string): { tool: string; description: string } | null {
  const t = text.trim().toLowerCase();
  if (['pausar', 'play', 'próxima', 'proxima'].includes(t)) return { tool: 'musica_controlar', description: 'Controlar a música' };
  if (/^volume \d+$/.test(t)) return { tool: 'volume', description: `Volume em ${t.split(' ')[1]}%` };
  if (t.startsWith('abrir ')) return { tool: 'programa_abrir', description: `Abrir ${text.trim().slice(6)}` };
  if (t.startsWith('tocar ')) return { tool: 'musica_tocar', description: `Tocar no YouTube Music: ${text.trim().slice(6)}` };
  return null;
}

function memoryFile(path: string): MemoryFileContent {
  const content = memoryFiles[path] ?? '';
  return {
    path,
    name: path.split('/').pop() ?? path,
    kind: path.endsWith('.json') ? 'json' : 'md',
    size: content.length,
    modified: nowIso(),
    preview: content.replace(/^#.*$/gm, '').trim().slice(0, 120),
    valid: true,
    content,
  };
}

/** Simula a KIRA respondendo aos pedaços, como o Python faz. */
function simulateReply(text: string) {
  const reply =
    'Estou no **modo navegador** (dados simulados), então não falo com o Claude de verdade.\n\n' +
    `Você disse: _${text}_\n\nAbra a KIRA pelo app para usar o seu Claude.`;
  const parts = reply.match(/[\s\S]{1,12}/g) ?? [];
  let index = 0;
  const assistant: ChatMessage = { id: crypto.randomUUID(), role: 'assistant', content: '', created_at: nowIso(), status: 'ok', activity: [] };
  chat = { ...chat, replying: true, live: assistant };
  emitLocal('chat', { type: 'activity', label: 'Pensando' });
  const timer = window.setInterval(() => {
    if (index >= parts.length) {
      window.clearInterval(timer);
      const done = { ...assistant, content: reply };
      chat = { ...chat, replying: false, live: null, messages: [...chat.messages, done] };
      emitLocal('chat', { type: 'done', message: done, reconnect: false });
      return;
    }
    emitLocal('chat', { type: 'delta', text: parts[index++] });
  }, 60);
}

function merge<T>(base: T, patch: unknown): T {
  if (!patch || typeof patch !== 'object') return base;
  const result = { ...base } as Record<string, unknown>;
  for (const [key, value] of Object.entries(patch)) {
    const current = result[key];
    result[key] = value && typeof value === 'object' && current && typeof current === 'object' ? merge(current, value) : value;
  }
  return result as T;
}

const handlers: Record<string, (...args: unknown[]) => unknown> = {
  get_bootstrap: () => ({
    settings,
    app: {
      name: 'KIRA',
      assistant_name: 'KIRA',
      version: 'dev',
      data_dir: '(navegador)',
      memory_dir: '(navegador)/memoria',
      executable_name: 'KIRA.exe',
      hotkey: 'Ctrl+Alt+K',
      hotkey_active: false,
      startup_supported: false,
      island_sizes: { collapsed: [360, 48], peek: [760, 224], panel: [940, 600], sleep: [64, 30] },
    },
  }),
  update_settings: (patch) => (settings = merge(settings, patch as SettingsPatch)),
  diagnostics_copy: () => ({ text: 'Diagnóstico da KIRA (simulado)', lines: 1 }),
  logs_open_folder: () => null,
  notification_test: () => null,
  notifications_status: () => ({ windows_available: true, tray_running: settings.notifications.tray }),
  get_claude_status: () => ({
    installed: true,
    version: 'simulado',
    logged_in: true,
    auth_method: 'claude.ai',
    plan: 'pro',
    install_command: 'irm https://claude.ai/install.ps1 | iex',
    docs_url: 'https://code.claude.com/docs/en/setup',
    checked_at: nowIso(),
  }),
  chat_state: () => chat,
  chat_send: (text) => {
    const user: ChatMessage = { id: crypto.randomUUID(), role: 'user', content: String(text), created_at: nowIso() };
    chat = { ...chat, messages: [...chat.messages, user] };
    window.setTimeout(() => simulateReply(String(text)), 0);
    return { user, assistant: null };
  },
  chat_new: () => (chat = { conversation_id: 'mock', messages: [], replying: false, live: null, rate_limit: chat.rate_limit }),
  chat_conversations: () =>
    chat.messages.length ? [{ id: 'mock', title: chat.messages[0].content.slice(0, 60), updated_at: nowIso(), messages: chat.messages.length }] : [],
  chat_open: () => chat,
  chat_delete: () => (chat = { conversation_id: 'mock', messages: [], replying: false, live: null, rate_limit: null }),
  attach_choose: () => [],
  attach_save: (name) => `C:\\simulado\\anexos\\${String(name)}`,
  action_decide: () => null,
  tools_catalog: () => [
    { name: 'tela_capturar', title: 'Ver a tela', risk: 'confirm' },
    { name: 'area_transferencia', title: 'Área de transferência', risk: 'variable' },
  ],
  actions_log: () => [{ at: nowIso(), tool: 'programa_abrir', title: 'Abrir programa', label: 'Abrindo Spotify', status: 'done', detail: 'Spotify' }],
  actions_log_clear: () => null,
  permission_revoke: (tool) => {
    settings = { ...settings, ai: { ...settings.ai, always_allow: settings.ai.always_allow.filter((t) => t !== tool) } };
    return settings;
  },
  quick_preview: (text) => mockQuick(String(text)),
  quick_run: (text) => {
    const found = mockQuick(String(text));
    if (!found) throw new Error('Não entendi esse comando rápido.');
    return { description: found.description, summary: 'simulado', text: 'ok' };
  },
  reminders_list: () => reminders.filter((r) => r.status === 'pending' || r.status === 'fired'),
  reminder_create: (text, when, repeat) => {
    const labels: Record<string, string> = { day: 'todo dia', month: 'todo mês', week: 'toda semana' };
    const every = (repeat as ReminderRepeat | null)?.every;
    const reminder: Reminder = {
      id: crypto.randomUUID().slice(0, 8), text: String(text), kind: 'lembrete', due: String(when), created_at: nowIso(), status: 'pending',
      repeat: (repeat as ReminderRepeat | null) ?? undefined, repeat_label: every ? labels[every] : '',
    };
    reminders = [...reminders, reminder];
    return reminder;
  },
  reminder_cancel: (id) => (reminders = reminders.map((r) => (r.id === id ? { ...r, status: 'cancelled' } : r))).find((r) => r.id === id),
  reminder_dismiss: (id) => (reminders = reminders.map((r) => (r.id === id ? { ...r, status: 'done' } : r))).find((r) => r.id === id),
  reminder_snooze: (id) => reminders.find((r) => r.id === id),
  board_get: () => board,
  task_create: (title, column, fields) => {
    const now = nowIso();
    const columnId = (column as string | null) ?? board.columns[0].id;
    const task: BoardTask = {
      id: crypto.randomUUID().slice(0, 10), title: String(title).trim(), notes: '', priority: 'media', due: null, tags: [],
      ...(fields as Partial<BoardTask>), column: columnId, created_at: now, updated_at: now,
      done_at: board.columns.find((c) => c.id === columnId)?.done ? now : null,
    };
    if (!task.title) throw new Error('Dê um título para a tarefa.');
    board = { ...board, tasks: [...board.tasks, task] };
    return task;
  },
  task_update: (id, changes) => {
    board = { ...board, tasks: board.tasks.map((t) => (t.id === id ? { ...t, ...(changes as Partial<BoardTask>), updated_at: nowIso() } : t)) };
    return board.tasks.find((t) => t.id === id);
  },
  task_move: (id, column, index) => {
    const task = { ...board.tasks.find((t) => t.id === id)!, column: String(column) };
    task.done_at = board.columns.find((c) => c.id === task.column)?.done ? task.done_at ?? nowIso() : null;
    const others = board.tasks.filter((t) => t.id !== id);
    const inColumn = others.filter((t) => t.column === task.column);
    const position = index === null || index === undefined ? inColumn.length : Math.min(Number(index), inColumn.length);
    const at = position < inColumn.length ? others.indexOf(inColumn[position]) : inColumn.length ? others.indexOf(inColumn[inColumn.length - 1]) + 1 : others.length;
    others.splice(at, 0, task);
    board = { ...board, tasks: others };
    return task;
  },
  task_delete: (id) => {
    const task = board.tasks.find((t) => t.id === id);
    board = { ...board, tasks: board.tasks.filter((t) => t.id !== id) };
    return task;
  },
  board_columns_save: (columns, moveTo) => {
    const list = (columns as BoardColumnDraft[]).map((c, i) => ({ id: c.id ?? `col${Date.now()}${i}`, name: c.name, done: c.done }));
    const kept = new Set(list.map((c) => c.id));
    const target = typeof moveTo === 'string' && kept.has(moveTo) ? moveTo : list[0].id;
    board = { columns: list, tasks: board.tasks.map((t) => (kept.has(t.column) ? t : { ...t, column: target })) };
    return board;
  },
  board_clear_done: () => {
    const done = new Set(board.columns.filter((c) => c.done).map((c) => c.id));
    const before = board.tasks.length;
    board = { ...board, tasks: board.tasks.filter((t) => !done.has(t.column)) };
    return before - board.tasks.length;
  },
  routines: () => routines,
  routines_full: () => routinesState(),
  routine_save: (original, routine) => {
    const value = routine as RoutineFull;
    const entry = { nome: value.nome, passos: value.passos.length, agenda: value.agenda };
    routineDetails[value.nome] = { gatilhos: value.gatilhos, passos: value.passos };
    routines = original ? routines.map((r) => (r.nome === original ? entry : r)) : [...routines, entry];
    return routinesState();
  },
  routine_delete: (name) => {
    routines = routines.filter((r) => r.nome !== name);
    return routinesState();
  },
  routine_schedule: (name, agenda) => {
    routines = routines.map((r) => (r.nome === name ? { ...r, agenda: (agenda as RoutineAgenda | null) ?? null } : r));
    return routines;
  },
  browser_status: () => ({ available: true, browser: 'msedge', running: false, login_open: mockLoginOpen, profile_dir: '(navegador)/.kira/navegador' }),
  browser_close: () => null,
  browser_clear: () => {
    settings = { ...settings, ai: { ...settings.ai, browser_account_sites: [], browser_allowed_sites: [] } };
    return settings;
  },
  browser_login: () => {
    // Simula o usuário entrando no YouTube Music e fechando a janela 3 s depois.
    mockLoginOpen = true;
    window.setTimeout(() => {
      mockLoginOpen = false;
      const sites = [...new Set([...settings.ai.browser_account_sites, 'youtube.com', 'google.com'])].sort();
      settings = { ...settings, ai: { ...settings.ai, browser_account_sites: sites } };
      emitLocal('settings', { ai: { browser_account_sites: sites } });
      emitLocal('browser', { login_open: false, sites: ['google.com', 'youtube.com'] });
    }, 3000);
    return null;
  },
  clipboard_clear: () => null,
  memory_summary: () => {
    const files = Object.keys(memoryFiles).map((path) => {
      const { content: _content, ...info } = memoryFile(path);
      return info;
    });
    return { root: '(navegador)/memoria', files, total_size: files.reduce((sum, f) => sum + f.size, 0), updated_at: nowIso() };
  },
  memory_search: (query) => {
    // Versão simples da busca do Python: sem acentos, todas as palavras no arquivo, destaque por palavra.
    const terms = normalize(String(query)).split(/\s+/).filter(Boolean);
    if (terms.join('').length < 2) return { query, results: [], truncated: false };
    const results = Object.entries(memoryFiles)
      .filter(([, content]) => terms.every((term) => normalize(content).includes(term)))
      .map(([path, content]) => {
        const snippets = content
          .split('\n')
          .map((text, index) => ({ line: index + 1, text, folded: text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase() }))
          .filter(({ folded }) => terms.some((term) => folded.includes(term)))
          .slice(0, 3)
          .map(({ line, text, folded }) => ({
            line,
            text,
            highlights: terms.filter((term) => folded.includes(term)).map((term) => [folded.indexOf(term), folded.indexOf(term) + term.length]),
          }));
        return { path, name: path.split('/').pop() ?? path, kind: path.endsWith('.json') ? 'json' : 'md', matches: snippets.length, name_match: false, snippets };
      });
    return { query, results, truncated: false };
  },
  memory_read: (path) => memoryFile(String(path)),
  memory_write: (path, content) => {
    memoryFiles[String(path)] = String(content);
    return memoryFile(String(path));
  },
  memory_create: (path) => {
    memoryFiles[String(path)] = String(path).endsWith('.json') ? '{}\n' : '# Nova nota\n\n';
    return memoryFile(String(path));
  },
  memory_delete: (path) => {
    delete memoryFiles[String(path)];
    return null;
  },
  agenda_get: (start, end) => ({ calendars: agendaCalendars, prefs: agendaPrefs, events: mockOccurrences(String(start), String(end)), items: mockItems(String(start), String(end)) }),
  agenda_search: (query) => {
    const term = normalize(String(query));
    return agendaEvents
      .filter((e) => term && normalize(`${e.title} ${e.location} ${e.notes}`).includes(term))
      .map((e) => ({ ...e, color: colorOf(e.calendar), next: e.start, next_end: e.end }));
  },
  event_get: (id) => agendaEvents.find((e) => e.id === id),
  event_create: (fields) => {
    const event: AgendaEvent = { ...newEventDefaults(), ...(fields as Partial<EventFields>), id: crypto.randomUUID().slice(0, 12), recurrence_label: '' };
    if (!event.title.trim()) throw new Error('Dê um título para o evento.');
    agendaEvents = [...agendaEvents, event];
    return event;
  },
  event_update: (id, changes, scope, occurrence) => {
    const current = agendaEvents.find((e) => e.id === id)!;
    if (current.recurrence && scope === 'this') {
      current.exceptions = [...(current.exceptions ?? []), String(occurrence)];
      const single: AgendaEvent = { ...current, ...(changes as Partial<EventFields>), id: crypto.randomUUID().slice(0, 12), recurrence: null, exceptions: [], recurrence_label: '' };
      agendaEvents = [...agendaEvents, single];
      return single;
    }
    const next = { ...current, ...(changes as Partial<EventFields>) };
    if (current.recurrence && occurrence && (changes as Partial<EventFields>).start) {
      // "todos" a partir de uma ocorrência: só a hora muda na série
      next.start = current.start.slice(0, 10) + String((changes as EventFields).start).slice(10);
      next.end = current.end.slice(0, 10) + String((changes as EventFields).end).slice(10);
    }
    agendaEvents = agendaEvents.map((e) => (e.id === id ? next : e));
    return next;
  },
  event_delete: (id, scope, occurrence) => {
    const current = agendaEvents.find((e) => e.id === id)!;
    if (current.recurrence && scope === 'this') current.exceptions = [...(current.exceptions ?? []), String(occurrence)];
    else agendaEvents = agendaEvents.filter((e) => e.id !== id);
    return current;
  },
  event_duplicate: (id) => {
    const current = agendaEvents.find((e) => e.id === id)!;
    const copy = { ...current, id: crypto.randomUUID().slice(0, 12), title: `${current.title} (cópia)` };
    agendaEvents = [...agendaEvents, copy];
    return copy;
  },
  calendars_save: (calendars) => {
    agendaCalendars = (calendars as AgendaCalendar[]).map((c, index) => ({ ...c, id: c.id || `agenda-${index}`, visible: c.visible !== false }));
    return { calendars: agendaCalendars, prefs: agendaPrefs };
  },
  agenda_prefs: (patch) => {
    const update = patch as Partial<AgendaPrefs>;
    agendaPrefs = { ...agendaPrefs, ...update, layers: { ...agendaPrefs.layers, ...(update.layers ?? {}) } };
    return { calendars: agendaCalendars, prefs: agendaPrefs };
  },
  memory_graph: () => mockGraph(),
  memory_health: () => mockHealth,
  memory_fix: () => ({ fixed: 0, health: mockHealth }),
  memory_history: () => mockHistory,
  memory_diff: (_id, path) => ({
    path,
    change: 'alterado',
    can_restore: true,
    lines: [
      { kind: 'same', text: '# Pessoas' },
      { kind: 'gap', text: '3 linhas iguais' },
      { kind: 'del', text: 'Irmã.' },
      { kind: 'add', text: 'Irmã, faz aniversário em 2027-03-14.' },
      { kind: 'same', text: '' },
    ],
  }),
  memory_restore: () => null,
  memory_history_clear: () => {
    mockHistory = [];
    return null;
  },
  reset_settings: () => settings,
  list_notes: () => notes,
  create_note: (text) => {
    const now = new Date().toISOString();
    const note: Note = { id: crypto.randomUUID(), text: String(text), pinned: false, created_at: now, updated_at: now };
    notes = [note, ...notes];
    return note;
  },
  update_note: (id, text, pinned) => {
    notes = notes.map((n) =>
      n.id === id ? { ...n, text: (text as string) ?? n.text, pinned: (pinned as boolean) ?? n.pinned, updated_at: new Date().toISOString() } : n,
    );
    return notes.find((n) => n.id === id);
  },
  delete_note: (id) => {
    notes = notes.filter((n) => n.id !== id);
    return null;
  },
  list_tracks: () => ({ folder: settings.music.folder, exists: false, tracks: [] }),
  get_now_playing: () => ({
    available: true,
    media: {
      app_id: 'Spotify.exe',
      source: 'Spotify',
      title: 'Música de exemplo',
      artist: 'Artista simulado',
      album: '',
      status: 'playing',
      position: 42,
      duration: 215,
      can_play_pause: true,
      can_next: true,
      can_previous: true,
      can_seek: true,
      artwork: null,
    },
  }),
  get_quick_folders: () => [],
  get_drives: () => [{ path: 'C:\\', label: 'C:', total: 476e9, used: 290e9, free: 186e9, percent: 61 }],
  get_storage_status: () => ({ status: 'idle', root: null, files: 0, bytes: 0, skipped: 0, elapsed_seconds: 0, error: null }),
  list_directory: (path) => ({ path, parent: null, entries: [] }),
  // No navegador não dá para mover a janela: todo aperto vira clique (acorda).
  sleep_drag: () => {
    window.setTimeout(() => emitLocal('island', { drag_end: { moved: false } }), 50);
    return null;
  },
  get_displays: () => ({
    displays: [
      { id: '\\\\.\\DISPLAY1', label: 'Tela 1 (principal)', width: 1920, height: 1080, primary: true },
      { id: '\\\\.\\DISPLAY2', label: 'Tela 2', width: 2560, height: 1440, primary: false },
    ],
    current: settings.assistant.display || '\\\\.\\DISPLAY1',
    saved_missing: false,
  }),
  get_system_stats: () => ({
    cpu: { percent: Math.round(Math.random() * 40), cores: 8 },
    memory: { percent: 54, used: 8.6e9, total: 16e9 },
    disk: { percent: 61, used: 290e9, total: 476e9 },
    battery: { percent: 82, plugged: true },
    uptime_seconds: 3 * 3600 + 25 * 60,
    host: { name: 'navegador', os: 'Simulado' },
    processes: [{ name: 'msedge.exe', memory: 812e6 }],
  }),
};

export async function mockCall(method: string, args: unknown[]): Promise<BridgeResponse> {
  const handler = handlers[method];
  try {
    return handler ? { ok: true, data: handler(...args) } : { ok: true, data: null };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : 'Erro simulado.' };
  }
}

/* ---- memória: mapa, histórico e visão geral simulados ---- */

function mockGraph(): MemoryGraph {
  const nodes: MemoryGraph['nodes'] = [];
  const edges: MemoryGraph['edges'] = [];
  const group = (path: string) => (path === 'MEMORIA.md' ? 'indice' : path.includes('/') ? path.split('/')[0] : 'raiz');
  for (const [path, content] of Object.entries(memoryFiles)) {
    nodes.push({ id: path, kind: 'file', label: path.split('/').pop()!.replace(/\.(md|json)$/, ''), path, group: group(path), size: content.length, degree: 0 });
    for (const match of content.matchAll(/^## (.+)$/gm)) {
      if (['Arquivos', 'Fatos rápidos'].includes(match[1])) continue; // títulos genéricos (como no Python)
      const id = `${path}#${match[1].toLowerCase()}`;
      nodes.push({ id, kind: 'topic', label: match[1], path, group: group(path), size: 0, degree: 0 });
      edges.push({ source: path, target: id, kind: 'contem' });
    }
    for (const match of content.matchAll(/\]\(([^)]+)\)/g)) if (memoryFiles[match[1]]) edges.push({ source: path, target: match[1], kind: 'link' });
  }
  for (const topic of nodes.filter((n) => n.kind === 'topic')) {
    for (const [path, content] of Object.entries(memoryFiles)) {
      if (path !== topic.path && normalize(content).includes(normalize(topic.label))) edges.push({ source: path, target: topic.id, kind: 'mencao' });
    }
  }
  for (const node of nodes) node.degree = edges.filter((e) => e.source === node.id || e.target === node.id).length;
  return { nodes, edges, truncated: false };
}

const mockHealth: MemoryHealth = {
  score: 88,
  stats: {
    files: 9, words: 140, topics: 4, folders: { indice: 1, raiz: 3, projetos: 2, diario: 2, dados: 2 },
    index_chars: 260, index_limit: 6000, diary_days: 2, first_diary: '2026-12-17', last_diary: '2026-12-18',
  },
  issues: [
    { kind: 'not_indexed', severity: 'warn', message: 'Arquivos fora do índice: a KIRA pode não lembrar que eles existem.', paths: ['projetos/kira.md'], fix: 'index_missing' },
    { kind: 'empty', severity: 'info', message: 'Arquivos ainda vazios (normal no começo; a KIRA preenche conforme conversa).', paths: ['preferencias.md'], fix: null },
  ],
};

const minutesAgo = (minutes: number) => new Date(Date.now() - minutes * 60000).toISOString();
let mockHistory: MemoryHistoryEntry[] = [
  { id: 'h1', at: minutesAgo(12), source: 'revisao', source_label: 'Revisão automática', label: 'Revisão da memória',
    changes: [{ path: 'pessoas.md', change: 'alterado', added: 1, removed: 1 }, { path: 'diario/2026-12-18.md', change: 'criado', added: 1, removed: 0 }] },
  { id: 'h2', at: minutesAgo(50), source: 'conversa', source_label: 'Conversa', label: 'minha irmã Ana faz aniversário em março',
    changes: [{ path: 'pessoas.md', change: 'alterado', added: 2, removed: 0 }] },
  { id: 'h3', at: minutesAgo(60 * 26), source: 'voce', source_label: 'Você', label: 'Editou perfil.md',
    changes: [{ path: 'perfil.md', change: 'alterado', added: 1, removed: 1 }] },
  { id: 'h4', at: minutesAgo(60 * 30), source: 'rotina', source_label: 'Rotina', label: 'Rotina: Organizar memória',
    changes: [{ path: 'MEMORIA.md', change: 'alterado', added: 2, removed: 5 }, { path: 'projetos/antigo.md', change: 'apagado', added: 0, removed: 8 }] },
];

/* ---- agenda simulada ---- */

let agendaCalendars: AgendaCalendar[] = [
  { id: 'pessoal', name: 'Pessoal', color: '#7c5cff', visible: true },
  { id: 'trabalho', name: 'Trabalho', color: '#3b82f6', visible: true },
  { id: 'saude', name: 'Saúde', color: '#22c55e', visible: true },
  { id: 'aniversarios', name: 'Aniversários', color: '#ec4899', visible: true },
];
let agendaPrefs: AgendaPrefs = {
  week_start: 0, view: 'month', default_duration: 60, default_alert: 10, work_start: '08:00', work_end: '18:00',
  layers: { rotinas: true, lembretes: true, tarefas: true, feriados: true, diario: true },
};
const dayOffset = (days: number) => {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};
const newEventDefaults = (): EventFields => ({ title: '', calendar: 'pessoal', all_day: false, start: `${dayOffset(0)}T09:00`, end: `${dayOffset(0)}T10:00`, location: '', notes: '', alerts: [10], recurrence: null });
const ev = (id: string, title: string, calendar: string, start: string, end: string, extra: Partial<AgendaEvent> = {}): AgendaEvent => ({
  ...newEventDefaults(), id, title, calendar, start, end, recurrence_label: '', ...extra,
});
let agendaEvents: AgendaEvent[] = [
  ev('e1', 'Daily do time', 'trabalho', `${dayOffset(-3)}T09:30`, `${dayOffset(-3)}T09:45`, {
    recurrence: { freq: 'weekly', interval: 1, days: [1, 2, 3, 4, 5] }, recurrence_label: 'Toda semana (dias úteis)', location: 'Teams',
  }),
  ev('e2', 'Dentista', 'saude', `${dayOffset(1)}T15:00`, `${dayOffset(1)}T16:00`, { location: 'Clínica Sorriso', notes: 'Levar exames' }),
  ev('e3', 'Almoço com a Ana', 'pessoal', `${dayOffset(0)}T12:30`, `${dayOffset(0)}T13:30`),
  ev('e4', 'Planejamento da sprint', 'trabalho', `${dayOffset(0)}T10:00`, `${dayOffset(0)}T11:30`),
  ev('e5', 'Revisão de código', 'trabalho', `${dayOffset(0)}T11:00`, `${dayOffset(0)}T12:00`),
  ev('e6', 'Aniversário da Ana', 'aniversarios', dayOffset(4), dayOffset(4), { all_day: true, alerts: [1440], recurrence: { freq: 'yearly', interval: 1 }, recurrence_label: 'Todo ano' }),
  ev('e7', 'Viagem para BH', 'pessoal', dayOffset(9), dayOffset(12), { all_day: true, alerts: [] }),
  ev('e8', 'Academia', 'saude', `${dayOffset(-2)}T07:00`, `${dayOffset(-2)}T08:00`, {
    recurrence: { freq: 'weekly', interval: 1, days: [1, 3, 5] }, recurrence_label: 'Toda semana (seg, qua, sex)',
  }),
];
const colorOf = (calendar: string) => agendaCalendars.find((c) => c.id === calendar)?.color ?? '#7c5cff';
const addKey = (key: string, days: number) => {
  const date = new Date(`${key}T12:00:00`);
  date.setDate(date.getDate() + days);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
};

function mockOccurrences(start: string, end: string): AgendaOccurrence[] {
  const result: AgendaOccurrence[] = [];
  for (const event of agendaEvents) {
    const span = Math.round((new Date(`${event.end.slice(0, 10)}T12:00`).getTime() - new Date(`${event.start.slice(0, 10)}T12:00`).getTime()) / 86400000);
    for (let day = start; day <= end; day = addKey(day, 1)) {
      const first = event.start.slice(0, 10);
      const rule = event.recurrence;
      let hit = false;
      if (!rule) hit = day === first;
      else if (day >= first && !(event.exceptions ?? []).includes(day)) {
        const date = new Date(`${day}T12:00`);
        const origin = new Date(`${first}T12:00`);
        if (rule.freq === 'daily') hit = true;
        if (rule.freq === 'weekly') hit = (rule.days ?? []).includes(date.getDay() || 7);
        if (rule.freq === 'monthly') hit = date.getDate() === origin.getDate();
        if (rule.freq === 'yearly') hit = date.getDate() === origin.getDate() && date.getMonth() === origin.getMonth();
      }
      if (!hit && !(day === start && !rule && first < start && addKey(first, span) >= start)) continue;
      const base = hit ? day : first;
      result.push({
        ...event, id: rule ? `${event.id}@${base}` : event.id, event_id: event.id, occurrence: base, color: colorOf(event.calendar), recurring: Boolean(rule),
        start: base + event.start.slice(10), end: addKey(base, span) + event.end.slice(10),
      });
    }
  }
  return result.sort((a, b) => a.start.localeCompare(b.start));
}

function mockItems(start: string, end: string): AgendaItem[] {
  const items: AgendaItem[] = [];
  const layers = agendaPrefs.layers;
  for (let day = start; day <= end; day = addKey(day, 1)) {
    const weekday = new Date(`${day}T12:00`).getDay();
    if (layers.rotinas && weekday >= 1 && weekday <= 5) {
      items.push({ id: `rotina:Bom dia:${day}`, kind: 'rotina', title: 'Bom dia', start: `${day}T08:00`, end: `${day}T08:00`, all_day: false, status: 'ativa', detail: 'Rotina automática', ref: 'Bom dia' });
    }
    if (layers.rotinas) {
      items.push({ id: `rotina:Resumo:${day}`, kind: 'rotina', title: 'Resumo da noite', start: `${day}T22:00`, end: `${day}T22:00`, all_day: false, status: 'ativa', detail: 'Rotina automática', ref: 'Resumo da noite' });
    }
    if (layers.lembretes) {
      items.push({ id: `lembrete:agua:${day}`, kind: 'lembrete', title: 'Beber água', start: `${day}T15:00`, end: `${day}T15:00`, all_day: false, status: 'pending', detail: 'Lembrete · todo dia', ref: 'agua' });
    }
    if (layers.feriados && day.slice(5) === '12-25') items.push({ id: `feriado:${day}`, kind: 'feriado', title: 'Natal', start: day, end: day, all_day: true, status: 'feriado', detail: 'Feriado nacional' });
    if (layers.feriados && day.slice(5) === '12-24') items.push({ id: `feriado:${day}`, kind: 'feriado', title: 'Véspera de Natal', start: day, end: day, all_day: true, status: 'facultativo', detail: 'Ponto facultativo' });
    if (layers.feriados && day.slice(5) === '01-01') items.push({ id: `feriado:${day}`, kind: 'feriado', title: 'Confraternização Universal', start: day, end: day, all_day: true, status: 'feriado', detail: 'Feriado nacional' });
    if (layers.tarefas && day === dayOffset(2)) items.push({ id: 'tarefa:t1', kind: 'tarefa', title: 'Entregar relatório', start: day, end: day, all_day: true, status: 'pendente', detail: 'Prazo da tarefa · prioridade alta', ref: 't1' });
    if (layers.diario && (day === dayOffset(-1) || day === dayOffset(0))) items.push({ id: `diario:${day}`, kind: 'diario', title: 'Diário', start: day, end: day, all_day: true, status: '', detail: 'O que aconteceu neste dia (memória)', ref: `diario/${day}.md` });
  }
  return items;
}
