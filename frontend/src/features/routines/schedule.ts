/** Dias da semana e textos dos horários das rotinas (1 = segunda ... 7 = domingo, como no Python). */
import type { RoutineAgenda, ScheduleRun } from '../../bridge/types';

export const WEEKDAYS = [
  { day: 1, short: 'S', name: 'segunda', abbr: 'seg' },
  { day: 2, short: 'T', name: 'terça', abbr: 'ter' },
  { day: 3, short: 'Q', name: 'quarta', abbr: 'qua' },
  { day: 4, short: 'Q', name: 'quinta', abbr: 'qui' },
  { day: 5, short: 'S', name: 'sexta', abbr: 'sex' },
  { day: 6, short: 'S', name: 'sábado', abbr: 'sáb' },
  { day: 7, short: 'D', name: 'domingo', abbr: 'dom' },
];

export const EVERY_DAY = [1, 2, 3, 4, 5, 6, 7];
export const WORKDAYS = [1, 2, 3, 4, 5];

/** "todo dia", "dias úteis", "fim de semana" ou "seg, qua, sex". */
export function describeDays(days: number[]): string {
  const sorted = [...days].sort((a, b) => a - b).join(',');
  if (sorted === EVERY_DAY.join(',')) return 'todo dia';
  if (sorted === WORKDAYS.join(',')) return 'dias úteis';
  if (sorted === '6,7') return 'fim de semana';
  return WEEKDAYS.filter((w) => days.includes(w.day))
    .map((w) => w.abbr)
    .join(', ');
}

export function describeAgenda(agenda: RoutineAgenda | null): string {
  if (!agenda) return 'Sem horário';
  return `${agenda.hora} · ${describeDays(agenda.dias)}${agenda.ativa ? '' : ' (desligado)'}`;
}

export const RUN_STATUS: Record<ScheduleRun['status'], { label: string; tone: 'ok' | 'warn' | 'danger' | 'muted' }> = {
  rodou: { label: 'Rodou', tone: 'ok' },
  atrasada: { label: 'Rodou atrasada', tone: 'warn' },
  perdida: { label: 'Perdida (PC desligado)', tone: 'danger' },
  memoria_desligada: { label: 'Não rodou (memória desligada)', tone: 'muted' },
  sem_claude: { label: 'Não rodou (Claude indisponível)', tone: 'muted' },
};
