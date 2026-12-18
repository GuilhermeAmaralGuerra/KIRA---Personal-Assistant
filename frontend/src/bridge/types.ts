/** Tipos dos dados trocados com o backend Python. */

export type Theme = 'dark' | 'graphite' | 'light';
export type CollapsedDisplay = 'clock' | 'greeting' | 'music';
export type RepeatMode = 'off' | 'all' | 'one';
export type IslandMode = 'collapsed' | 'peek' | 'panel' | 'fullscreen' | 'sleep';
/** Modelo do Claude que a KIRA usa ("default" = o padrão do plano do usuário). */
export type AiModel = 'default' | 'haiku' | 'sonnet' | 'opus' | 'fable';
export type AiEffort = 'default' | 'low' | 'medium' | 'high' | 'xhigh' | 'max';

export interface Settings {
  user: {
    name: string;
    accent: string;
    theme: Theme;
    collapsed_display: CollapsedDisplay;
    show_seconds: boolean;
    sounds: boolean;
    onboarded: boolean;
  };
  assistant: {
    auto_collapse: boolean;
    collapse_delay_ms: number;
    always_on_top: boolean;
    start_with_windows: boolean;
    global_hotkey: boolean;
    /** Tela onde a ilha fica (ex.: \\.\DISPLAY2); "" = a tela principal. */
    display: string;
  };
  /** Modo dormir: pílula mini com a KIRA cochilando, sem sons nem buscas em segundo plano. */
  sleep: {
    /** Dorme sozinha depois de `idle_minutes` sem o usuário mexer na KIRA. */
    idle_enabled: boolean;
    idle_minutes: number;
    /** Horário de dormir (HH:MM): nele, dorme logo que o usuário para de usar e acorda no fim. */
    schedule_enabled: boolean;
    start: string;
    end: string;
    /** Acorda só de passar o mouse (senão, só com clique ou Ctrl+Alt+K). */
    wake_on_hover: boolean;
  };
  /** Rotinas no horário (agenda em dados/rotinas.json) e verificação periódica (heartbeat). */
  schedule: {
    enabled: boolean;
    /** PC desligado no horário: roda uma vez ao abrir se passou no máximo isto (0 = só na hora). */
    catchup_hours: number;
    heartbeat_enabled: boolean;
    heartbeat_minutes: number;
  };
  /** Memória de longo prazo. */
  memory: {
    /** Conversa parada há `review_idle_minutes`: a KIRA relê e guarda o que for duradouro. */
    auto_review: boolean;
    review_idle_minutes: number;
  };
  notifications: {
    /** Notificação do Windows além da pílula: "auto" = com tela cheia ou a ilha escondida. */
    windows: 'auto' | 'always' | 'never';
    /** Ícone na bandeja (perto do relógio). */
    tray: boolean;
  };
  music: {
    folder: string;
    volume: number;
    shuffle: boolean;
    repeat: RepeatMode;
  };
  ai: {
    model: AiModel;
    effort: AiEffort;
    memory_enabled: boolean;
    /** O usuário viu o aviso de que a KIRA e o Claude acessam a memória. */
    privacy_acknowledged: boolean;
    /** Ferramentas marcadas como "sempre permitir". */
    always_allow: string[];
    browser_visible: boolean;
    /** Sites em que o usuário entrou pela janela de login do navegador da KIRA (ela pede permissão para usar). */
    browser_account_sites: string[];
    /** Sites com a conta do usuário que ele marcou "sempre neste site". */
    browser_allowed_sites: string[];
    clipboard_history: boolean;
    /** Conectores MCP extras (JSON). */
    extra_mcp_servers: string;
  };
}

/** Uma tela conectada ao PC. */
export interface DisplayInfo {
  id: string;
  label: string;
  width: number;
  height: number;
  primary: boolean;
}

export interface DisplayOptions {
  displays: DisplayInfo[];
  /** A tela onde a ilha está agora. */
  current: string;
  /** A tela escolhida foi desconectada (a ilha está na principal até ela voltar). */
  saved_missing: boolean;
}

export type DeepPartial<T> = { [K in keyof T]?: T[K] extends object ? DeepPartial<T[K]> : T[K] };
export type SettingsPatch = DeepPartial<Settings>;

/** Tamanho [largura, altura] em px de cada modo da ilha (definido no Python). */
export type IslandSizes = Record<Exclude<IslandMode, 'fullscreen'>, [number, number]>;

export interface AppInfo {
  name: string;
  assistant_name: string;
  version: string;
  data_dir: string;
  memory_dir: string;
  executable_name: string;
  startup_supported: boolean;
  island_sizes: IslandSizes;
  hotkey: string;
  hotkey_active: boolean;
}

export interface Bootstrap {
  settings: Settings;
  app: AppInfo;
}

export interface Note {
  id: string;
  text: string;
  pinned: boolean;
  created_at: string;
  updated_at: string;
}

export interface Track {
  id: string;
  title: string;
  artist: string;
  album: string;
  duration: number;
  path: string;
  url: string;
}

export interface MusicLibrary {
  folder: string;
  exists: boolean;
  tracks: Track[];
}

/** O que está tocando em outro app do PC (Spotify, YouTube Music no navegador...). */
export interface SystemMedia {
  app_id: string;
  source: string;
  title: string;
  artist: string;
  album: string;
  status: 'playing' | 'paused' | 'stopped' | 'changing';
  position: number;
  duration: number;
  can_play_pause: boolean;
  can_next: boolean;
  can_previous: boolean;
  can_seek: boolean;
  /** Capa em data URL, quando o app informa. */
  artwork: string | null;
}

export interface NowPlayingState {
  /** False quando o Windows não oferece o controle de mídia (ex.: pacotes ausentes). */
  available: boolean;
  media: SystemMedia | null;
}

export type MediaCommand = 'play_pause' | 'next' | 'previous' | 'seek';

export interface QuickFolder {
  id: string;
  label: string;
  path: string;
}

export interface FileEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size: number;
  modified: number;
  extension: string;
}

export interface DirectoryListing {
  path: string;
  parent: string | null;
  entries: FileEntry[];
}

export interface SearchResult {
  path: string;
  query: string;
  truncated: boolean;
  entries: FileEntry[];
}

export interface Drive {
  path: string;
  label: string;
  total: number;
  used: number;
  free: number;
  percent: number;
}

/** Estado da análise de espaço (roda em segundo plano no Python). */
export interface StorageStatus {
  status: 'idle' | 'scanning' | 'done' | 'cancelled' | 'error';
  root: string | null;
  files: number;
  bytes: number;
  skipped: number;
  elapsed_seconds: number;
  error: string | null;
}

export interface StorageFolder {
  root: string;
  path: string;
  size: number;
  files: number;
  /** Arquivos que estão direto nesta pasta (fora das subpastas). */
  loose_files_size: number;
  children: { name: string; path: string; size: number; files: number }[];
  largest_files: { name: string; path: string; size: number }[];
}

export interface SystemStats {
  cpu: { percent: number; cores: number };
  memory: { percent: number; used: number; total: number };
  disk: { percent: number; used: number; total: number };
  battery: { percent: number; plugged: boolean } | null;
  uptime_seconds: number;
  host: { name: string; os: string };
  processes: { name: string; memory: number }[];
}

/* ---- Claude (Claude Code do próprio usuário) ------------------------------------------ */

export interface ClaudeStatus {
  installed: boolean;
  version: string | null;
  logged_in: boolean;
  /** "claude.ai" (assinatura) ou outro método de login do Claude Code. */
  auth_method: string | null;
  /** Plano da assinatura (ex.: "pro", "max"). */
  plan: string | null;
  install_command: string;
  docs_url: string;
  checked_at: string;
}

export interface UsageWindow {
  /** De 0 a 1. */
  utilization: number | null;
  /** Segundos desde 1970 (Unix). */
  resets_at: number | null;
  status: string | null;
}

export interface RateLimit {
  status: string | null;
  type: string | null;
  resets_at: number | null;
  five_hour: UsageWindow | null;
  seven_day: UsageWindow | null;
  updated_at: string;
}

export type ActionStatus = 'running' | 'awaiting' | 'done' | 'error' | 'denied';

/** Uma ação da KIRA no PC (cartão no chat). */
export interface ChatAction {
  id: string;
  tool: string;
  title: string;
  label: string;
  risk: 'free' | 'confirm' | 'danger';
  status: ActionStatus;
  detail: string;
  items: { label: string; path?: string; url?: string }[];
  /** Pergunta de confirmação (quando status = awaiting). */
  question?: string;
  allow_always?: boolean;
  /** Textos próprios dos botões (ex.: "Só agora" e "Sempre no youtube.com"). */
  allow_label?: string;
  always_label?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  status?: 'ok' | 'error' | 'stopped';
  /** O que a KIRA fez para responder (pesquisas, páginas lidas, memória...). */
  activity?: string[];
  actions?: ChatAction[];
  attachments?: { name: string; path: string }[];
  memory_changed?: boolean;
  /** Arquivos da memória que esta resposta mudou. */
  memory_files?: string[];
  current_activity?: string | null;
  /** Rodada que a KIRA começou sozinha: rotina no horário ou verificação periódica. */
  origin?: 'schedule' | 'heartbeat' | 'review';
}

export interface ChatState {
  conversation_id: string;
  messages: ChatMessage[];
  replying: boolean;
  live: ChatMessage | null;
  rate_limit: RateLimit | null;
}

/** Eventos enviados pelo Python enquanto a KIRA responde. */
export type ChatEvent =
  | { type: 'delta'; text: string }
  | { type: 'activity'; label: string | null }
  | { type: 'usage'; rate_limit: RateLimit }
  | { type: 'action'; action: ChatAction; standalone: boolean }
  /** A KIRA começou uma rodada sozinha (rotina agendada): a linha "Rotina: ..." e a resposta ao vivo. */
  | { type: 'turn_start'; user: ChatMessage; assistant: ChatMessage }
  /** `user`: linha da verificação periódica que teve algo a dizer; `discarded`: ela não tinha nada (some). */
  | { type: 'done'; message: ChatMessage; reconnect: boolean; user?: ChatMessage; discarded?: boolean };

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string;
  messages: number;
}

export interface Reminder {
  id: string;
  text: string;
  kind: 'lembrete' | 'timer';
  due: string;
  created_at: string;
  status: 'pending' | 'fired' | 'done' | 'cancelled';
  late?: boolean;
  /** Repetição (só no próximo da série). */
  repeat?: ReminderRepeat;
  /** "todo dia", "dias úteis", "seg, qua", "todo mês" ("" = não repete). */
  repeat_label?: string;
  /** Este aviso faz parte de uma série (o próximo já está marcado). */
  repeated?: boolean;
}

/** 1 = segunda ... 7 = domingo. */
export type ReminderRepeat = { every: 'day' } | { every: 'month' } | { every: 'week'; days: number[] };

export interface ToolInfo {
  name: string;
  title: string;
  risk: 'free' | 'confirm' | 'danger' | 'variable';
}

export interface ActionLogEntry {
  at: string;
  tool: string;
  title: string;
  label: string;
  status: ActionStatus;
  detail: string;
}

export interface BrowserStatus {
  available: boolean;
  browser: string | null;
  running: boolean;
  /** A janela para o usuário fazer login (sem o controle da KIRA) está aberta. */
  login_open: boolean;
  profile_dir: string;
}

/** Canal 'browser': a janela de login abriu ou fechou (com os sites em que o usuário navegou nela). */
export interface BrowserEvent {
  login_open: boolean;
  sites?: string[];
}

export interface QuickPreview {
  tool: string;
  description: string;
}

export interface QuickResult {
  description: string;
  summary: string;
  text: string;
}

/** Horário de uma rotina (dados/rotinas.json → "agenda"). dias: 1 = segunda ... 7 = domingo. */
export interface RoutineAgenda {
  hora: string;
  dias: number[];
  ativa: boolean;
}

export interface Routine {
  nome: string;
  passos: number;
  agenda: RoutineAgenda | null;
  /** Próxima vez que roda sozinha (ISO), se tiver horário ligado. */
  proxima?: string | null;
}

/* ---- Quadro de tarefas (menu Tarefas) ------------------------------------------------------ */

export type TaskPriority = 'baixa' | 'media' | 'alta';

export interface BoardColumn {
  id: string;
  name: string;
  /** Coluna de tarefas terminadas (não contam como pendentes nem atrasadas). */
  done: boolean;
}

export interface BoardTask {
  id: string;
  title: string;
  notes: string;
  column: string;
  priority: TaskPriority;
  /** Prazo AAAA-MM-DD. */
  due: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
  done_at: string | null;
}

export interface Board {
  columns: BoardColumn[];
  /** Na ordem de cada coluna. */
  tasks: BoardTask[];
}

/** Coluna como a tela manda salvar (nova = sem id). */
export type BoardColumnDraft = { id?: string; name: string; done: boolean };

/** Rotina completa (menu Rotinas): o que fica em dados/rotinas.json. */
export interface RoutineFull {
  nome: string;
  /** Frases que ativam no chat ("bom dia"). */
  gatilhos: string[];
  /** Passos em português, que a KIRA executa com as ferramentas. */
  passos: string[];
  agenda: RoutineAgenda | null;
  proxima?: string | null;
}

/** Uma vez em que o agendador cuidou de uma rotina. */
export interface ScheduleRun {
  nome: string;
  /** Horário marcado (ISO). */
  horario: string;
  /** Quando o agendador cuidou dela (ISO). */
  em: string;
  status: 'rodou' | 'atrasada' | 'perdida' | 'memoria_desligada' | 'sem_claude';
}

export interface RoutinesState {
  routines: RoutineFull[];
  history: ScheduleRun[];
  heartbeat_at: string | null;
}

/* ---- Memória da KIRA -------------------------------------------------------------------- */

export interface MemoryFile {
  /** Caminho relativo à pasta de memória (ex.: "projetos/viagem.md"). */
  path: string;
  name: string;
  kind: 'md' | 'json';
  size: number;
  modified: string;
  preview: string;
  /** False quando um .json está inválido. */
  valid: boolean;
}

export interface MemorySummary {
  root: string;
  files: MemoryFile[];
  total_size: number;
  updated_at: string | null;
}

export interface MemoryFileContent extends MemoryFile {
  content: string;
}

/** Um trecho de uma linha que tem a busca; `highlights` = posições [início, fim) a destacar no texto. */
export interface MemorySnippet {
  line: number;
  text: string;
  highlights: [number, number][];
}

export interface MemorySearchResult {
  path: string;
  name: string;
  kind: 'md' | 'json';
  matches: number;
  /** A busca também aparece no nome/caminho do arquivo. */
  name_match: boolean;
  snippets: MemorySnippet[];
}

export interface MemorySearch {
  query: string;
  results: MemorySearchResult[];
  truncated: boolean;
}

/** Mapa da memória: arquivos e assuntos (títulos ##, rotinas) ligados por links e menções. */
export interface MemoryGraphNode {
  id: string;
  kind: 'file' | 'topic';
  label: string;
  /** Arquivo que abre ao clicar. */
  path: string;
  /** indice, raiz, projetos, diario, dados... (cor do nó). */
  group: string;
  size: number;
  degree: number;
}

export interface MemoryGraphEdge {
  source: string;
  target: string;
  kind: 'contem' | 'link' | 'mencao';
}

export interface MemoryGraph {
  nodes: MemoryGraphNode[];
  edges: MemoryGraphEdge[];
  truncated: boolean;
}

export type MemorySource = 'conversa' | 'revisao' | 'rotina' | 'heartbeat' | 'voce' | 'restaurar';

export interface MemoryChange {
  path: string;
  change: 'criado' | 'alterado' | 'apagado';
  added: number;
  removed: number;
}

/** Uma mudança na memória: quando, quem (conversa, revisão, você...) e quais arquivos. */
export interface MemoryHistoryEntry {
  id: string;
  at: string;
  source: MemorySource;
  source_label: string;
  label: string;
  changes: MemoryChange[];
}

export interface MemoryDiffLine {
  kind: 'same' | 'add' | 'del' | 'gap';
  text: string;
}

export interface MemoryDiff {
  path: string;
  change: MemoryChange['change'];
  lines: MemoryDiffLine[];
  can_restore: boolean;
}

export interface MemoryIssue {
  kind: 'index_size' | 'not_indexed' | 'broken_links' | 'invalid_json' | 'empty' | 'big' | 'old_diary';
  severity: 'danger' | 'warn' | 'info';
  message: string;
  paths: string[];
  /** Conserto automático disponível (sem IA). */
  fix: 'index_missing' | null;
}

export interface MemoryHealth {
  score: number;
  stats: {
    files: number;
    words: number;
    topics: number;
    folders: Record<string, number>;
    index_chars: number;
    index_limit: number;
    diary_days: number;
    first_diary: string | null;
    last_diary: string | null;
  };
  issues: MemoryIssue[];
}

/* ---- Agenda (local) ---------------------------------------------------------------------- */

export type AgendaView = 'day' | 'week' | 'month' | 'year' | 'list';
export type AgendaLayer = 'rotinas' | 'lembretes' | 'tarefas' | 'feriados' | 'diario';
export type EventScope = 'this' | 'following' | 'all';

export interface AgendaCalendar {
  id: string;
  name: string;
  color: string;
  visible: boolean;
}

export interface AgendaPrefs {
  /** 0 = domingo, 1 = segunda. */
  week_start: 0 | 1;
  view: AgendaView;
  default_duration: number;
  /** Minutos antes (-1 = sem alerta). */
  default_alert: number;
  work_start: string;
  work_end: string;
  layers: Record<AgendaLayer, boolean>;
}

export interface Recurrence {
  freq: 'daily' | 'weekly' | 'monthly' | 'yearly';
  interval: number;
  /** Semanal: 1 = segunda ... 7 = domingo. */
  days?: number[];
  until?: string;
  count?: number;
}

/** Datas locais: "AAAA-MM-DD" (dia inteiro) ou "AAAA-MM-DDTHH:MM". */
export interface EventFields {
  title: string;
  calendar: string;
  all_day: boolean;
  start: string;
  end: string;
  location: string;
  notes: string;
  alerts: number[];
  recurrence: Recurrence | null;
}

export interface AgendaEvent extends EventFields {
  id: string;
  exceptions?: string[];
  /** Ocorrência separada de uma série ("só este"). */
  series?: string;
  recurrence_label: string;
}

/** Uma vez de um evento dentro do período (eventos que se repetem têm várias). */
export interface AgendaOccurrence extends EventFields {
  id: string;
  event_id: string;
  occurrence: string;
  color: string;
  recurring: boolean;
  recurrence_label: string;
}

/** Outras coisas com data no app (camadas). */
export interface AgendaItem {
  id: string;
  kind: 'rotina' | 'lembrete' | 'tarefa' | 'feriado' | 'diario';
  title: string;
  start: string;
  end: string;
  all_day: boolean;
  status: string;
  detail: string;
  /** Nome da rotina, id do lembrete/tarefa ou caminho do diário. */
  ref?: string;
}

export interface AgendaState {
  calendars: AgendaCalendar[];
  prefs: AgendaPrefs;
}

export interface AgendaData extends AgendaState {
  events: AgendaOccurrence[];
  items: AgendaItem[];
}

export interface AgendaSearchResult extends AgendaEvent {
  color: string;
  next: string | null;
  next_end: string | null;
}
