/**
 * Datas da agenda (funções puras, testadas em tests/agenda.test.mjs). Tudo em datas locais como texto:
 * "AAAA-MM-DD" (dia) e "AAAA-MM-DDTHH:MM" (momento), o mesmo formato do Python.
 */

export type View = 'day' | 'week' | 'month' | 'year' | 'list';

export const WEEKDAY_SHORT = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];
export const WEEKDAY_LETTER = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S'];
export const MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
export const MONTHS_SHORT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
export const LIST_DAYS = 30;

const pad = (value: number) => String(value).padStart(2, '0');

export function toKey(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Meio-dia local: somar dias nunca cai no dia errado por causa do horário de verão. */
export function fromKey(key: string): Date {
  const [year, month, day] = key.slice(0, 10).split('-').map(Number);
  return new Date(year, month - 1, day, 12);
}

export function todayKey(now: Date = new Date()): string {
  return toKey(now);
}

export function addDays(key: string, days: number): string {
  const date = fromKey(key);
  date.setDate(date.getDate() + days);
  return toKey(date);
}

/** Soma meses mantendo o dia quando dá (31/jan + 1 mês = 28 ou 29/fev). */
export function addMonths(key: string, months: number): string {
  const date = fromKey(key);
  const day = date.getDate();
  date.setDate(1);
  date.setMonth(date.getMonth() + months);
  const last = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  date.setDate(Math.min(day, last));
  return toKey(date);
}

/** 0 = domingo ... 6 = sábado. */
export function weekday(key: string): number {
  return fromKey(key).getDay();
}

export function startOfWeek(key: string, weekStart: 0 | 1): string {
  return addDays(key, -((weekday(key) - weekStart + 7) % 7));
}

export function startOfMonth(key: string): string {
  return `${key.slice(0, 7)}-01`;
}

export function daysBetween(from: string, to: string): number {
  return Math.round((fromKey(to).getTime() - fromKey(from).getTime()) / 86400000);
}

/** As 42 datas (6 semanas) da grade de um mês. */
export function monthGrid(key: string, weekStart: 0 | 1): string[] {
  const first = startOfWeek(startOfMonth(key), weekStart);
  return Array.from({ length: 42 }, (_, index) => addDays(first, index));
}

/** Período que cada visão mostra (o que pedir ao Python). */
export function rangeFor(view: View, cursor: string, weekStart: 0 | 1): { start: string; end: string } {
  switch (view) {
    case 'day':
      return { start: cursor, end: cursor };
    case 'week': {
      const start = startOfWeek(cursor, weekStart);
      return { start, end: addDays(start, 6) };
    }
    case 'month': {
      const grid = monthGrid(cursor, weekStart);
      return { start: grid[0], end: grid[41] };
    }
    case 'year':
      return { start: `${cursor.slice(0, 4)}-01-01`, end: `${cursor.slice(0, 4)}-12-31` };
    case 'list':
      return { start: cursor, end: addDays(cursor, LIST_DAYS - 1) };
  }
}

/** Avançar/voltar uma "página" na visão. */
export function shift(view: View, cursor: string, direction: 1 | -1): string {
  switch (view) {
    case 'day':
      return addDays(cursor, direction);
    case 'week':
      return addDays(cursor, 7 * direction);
    case 'month':
      return addMonths(cursor, direction);
    case 'year':
      return addMonths(cursor, 12 * direction);
    case 'list':
      return addDays(cursor, LIST_DAYS * direction);
  }
}

/** Título do topo: "dezembro de 2026", "14 – 20 de dez. de 2026", "sexta, 18 de dezembro"... */
export function titleFor(view: View, cursor: string, weekStart: 0 | 1): string {
  const date = fromKey(cursor);
  const monthName = MONTHS[date.getMonth()];
  const upper = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
  if (view === 'year') return String(date.getFullYear());
  if (view === 'month') return upper(`${monthName} de ${date.getFullYear()}`);
  if (view === 'day') return upper(`${WEEKDAY_SHORT[date.getDay()]}, ${date.getDate()} de ${monthName} de ${date.getFullYear()}`);
  const { start, end } = rangeFor(view, cursor, weekStart);
  const a = fromKey(start);
  const b = fromKey(end);
  if (a.getMonth() === b.getMonth()) return `${a.getDate()} – ${b.getDate()} de ${MONTHS_SHORT[b.getMonth()]}. de ${b.getFullYear()}`;
  if (a.getFullYear() === b.getFullYear()) return `${a.getDate()} de ${MONTHS_SHORT[a.getMonth()]}. – ${b.getDate()} de ${MONTHS_SHORT[b.getMonth()]}. de ${b.getFullYear()}`;
  return `${a.getDate()}/${pad(a.getMonth() + 1)}/${a.getFullYear()} – ${b.getDate()}/${pad(b.getMonth() + 1)}/${b.getFullYear()}`;
}

/** Minutos desde a meia-noite de "AAAA-MM-DDTHH:MM" (ou 0 para um dia). */
export function minutesOf(moment: string): number {
  if (moment.length < 16) return 0;
  return Number(moment.slice(11, 13)) * 60 + Number(moment.slice(14, 16));
}

export function timeOf(moment: string): string {
  return moment.length >= 16 ? moment.slice(11, 16) : '';
}

export function atTime(key: string, minutes: number): string {
  const clamped = Math.max(0, Math.min(24 * 60 - 1, Math.round(minutes)));
  return `${key}T${pad(Math.floor(clamped / 60))}:${pad(clamped % 60)}`;
}

/** Soma minutos a um momento (atravessa dias). */
export function addMinutes(moment: string, minutes: number): string {
  const total = minutesOf(moment) + minutes;
  const days = Math.floor(total / 1440);
  return atTime(addDays(moment.slice(0, 10), days), ((total % 1440) + 1440) % 1440);
}

export function diffMinutes(from: string, to: string): number {
  return daysBetween(from.slice(0, 10), to.slice(0, 10)) * 1440 + minutesOf(to) - minutesOf(from);
}

/** "15:00 – 16:30", "dia inteiro", "18/12 15:00 – 19/12 10:00". */
export function formatSpan(item: { start: string; end: string; all_day: boolean }): string {
  const sameDay = item.start.slice(0, 10) === item.end.slice(0, 10);
  if (item.all_day) {
    if (sameDay) return 'dia inteiro';
    const a = fromKey(item.start);
    const b = fromKey(item.end);
    return `${a.getDate()}/${pad(a.getMonth() + 1)} – ${b.getDate()}/${pad(b.getMonth() + 1)}`;
  }
  if (item.start === item.end) return timeOf(item.start);
  if (sameDay) return `${timeOf(item.start)} – ${timeOf(item.end)}`;
  const b = fromKey(item.end);
  return `${timeOf(item.start)} – ${b.getDate()}/${pad(b.getMonth() + 1)} ${timeOf(item.end)}`;
}

export function formatDayLong(key: string): string {
  const date = fromKey(key);
  return `${WEEKDAY_SHORT[date.getDay()]}, ${date.getDate()} de ${MONTHS[date.getMonth()]}`;
}

/** Algo (evento ou camada) aparece no dia `key`? Eventos de vários dias aparecem em todos. */
export function touchesDay(item: { start: string; end: string; all_day: boolean }, key: string): boolean {
  const first = item.start.slice(0, 10);
  let last = item.end.slice(0, 10);
  // Termina à meia-noite em ponto: não ocupa o dia seguinte.
  if (!item.all_day && last > first && item.end.slice(11, 16) === '00:00') last = addDays(last, -1);
  return first <= key && key <= last;
}

/** Fica na faixa de "dia inteiro" da semana/dia (dia inteiro ou vários dias). */
export function isAllDayLane(item: { start: string; end: string; all_day: boolean }): boolean {
  if (item.all_day) return true;
  return item.start.slice(0, 10) !== item.end.slice(0, 10) && diffMinutes(item.start, item.end) >= 24 * 60;
}

export interface Placed<T> {
  item: T;
  top: number; // minutos desde a meia-noite (no dia mostrado)
  height: number; // minutos
  column: number;
  columns: number;
}

/**
 * Posições na grade de horas de um dia: quem se sobrepõe divide a largura em colunas.
 * `minHeight` garante altura mínima (rotinas e lembretes são "pontuais").
 */
export function layoutDay<T extends { start: string; end: string }>(items: T[], key: string, minHeight = 20): Placed<T>[] {
  const boxes = items
    .map((item) => {
      const top = item.start.slice(0, 10) < key ? 0 : minutesOf(item.start);
      const bottom = item.end.slice(0, 10) > key ? 24 * 60 : minutesOf(item.end);
      return { item, top, height: Math.max(minHeight, bottom - top), column: 0, columns: 1 };
    })
    .sort((a, b) => a.top - b.top || b.height - a.height);
  const placed: Placed<T>[] = [];
  let cluster: Placed<T>[] = [];
  let clusterEnd = -1;
  const close = () => {
    const count = Math.max(0, ...cluster.map((box) => box.column + 1));
    cluster.forEach((box) => (box.columns = count));
    cluster = [];
  };
  for (const box of boxes) {
    if (box.top >= clusterEnd) {
      close();
      clusterEnd = -1;
    }
    const used = new Set(cluster.filter((other) => other.top + other.height > box.top).map((other) => other.column));
    let column = 0;
    while (used.has(column)) column += 1;
    box.column = column;
    cluster.push(box);
    placed.push(box);
    clusterEnd = Math.max(clusterEnd, box.top + box.height);
  }
  close();
  return placed;
}

/** Texto curto da repetição para o editor (o Python manda o texto oficial). */
export function describeRule(rule: { freq: string; interval: number; days?: number[] } | null): string {
  if (!rule) return 'Não repete';
  const every = rule.interval > 1;
  const names = (rule.days ?? []).map((day) => WEEKDAY_SHORT[day % 7]).join(', ');
  switch (rule.freq) {
    case 'daily':
      return every ? `A cada ${rule.interval} dias` : 'Todo dia';
    case 'weekly':
      if ((rule.days ?? []).join() === '1,2,3,4,5' && !every) return 'Dias úteis (seg a sex)';
      return every ? `A cada ${rule.interval} semanas (${names})` : `Toda semana (${names})`;
    case 'monthly':
      return every ? `A cada ${rule.interval} meses` : 'Todo mês';
    default:
      return every ? `A cada ${rule.interval} anos` : 'Todo ano';
  }
}

/** "10 min antes", "1 h antes", "1 dia antes", "Na hora". */
export function describeAlert(minutes: number): string {
  if (minutes === 0) return 'Na hora';
  if (minutes < 60) return `${minutes} min antes`;
  if (minutes % 1440 === 0) return minutes === 1440 ? '1 dia antes' : `${minutes / 1440} dias antes`;
  if (minutes % 60 === 0) return `${minutes / 60} h antes`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min antes`;
}
