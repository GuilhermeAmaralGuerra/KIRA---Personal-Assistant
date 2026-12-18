/** Regras do quadro de tarefas que não dependem de tela (testadas com node --test). */
import type { BoardColumn, BoardTask, TaskPriority } from '../../bridge/types';

export const PRIORITY_LABELS: Record<TaskPriority, string> = { alta: 'Alta', media: 'Média', baixa: 'Baixa' };

/** AAAA-MM-DD de hoje no fuso local. */
export function todayIso(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

/** Atrasada = tem prazo antes de hoje e não está numa coluna concluída. */
export function isOverdue(task: BoardTask, columns: BoardColumn[], today: string): boolean {
  if (!task.due) return false;
  const done = columns.find((c) => c.id === task.column)?.done ?? false;
  return !done && task.due < today;
}

/** "hoje", "amanhã", "ontem" ou "20/12". */
export function dueLabel(due: string, today: string): string {
  const day = (iso: string) => Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));
  const diff = Math.round((day(due) - day(today)) / 86400000);
  if (diff === 0) return 'hoje';
  if (diff === 1) return 'amanhã';
  if (diff === -1) return 'ontem';
  return `${due.slice(8, 10)}/${due.slice(5, 7)}`;
}

/** Texto sem acentos e minúsculo (busca "relatorio" acha "Relatório"). */
const fold = (text: string) => text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/** Filtra por texto (título, anotações e etiquetas) e prioridade ("" = todas). */
export function filterTasks(tasks: BoardTask[], query: string, priority: TaskPriority | ''): BoardTask[] {
  const terms = fold(query).split(/\s+/).filter(Boolean);
  return tasks.filter((task) => {
    if (priority && task.priority !== priority) return false;
    if (!terms.length) return true;
    const haystack = fold(`${task.title} ${task.notes} ${task.tags.join(' ')}`);
    return terms.every((term) => haystack.includes(term));
  });
}

/** Resumo do cabeçalho: pendentes e atrasadas. */
export function boardSummary(tasks: BoardTask[], columns: BoardColumn[], today: string): { pending: number; overdue: number } {
  const done = new Set(columns.filter((c) => c.done).map((c) => c.id));
  const pending = tasks.filter((t) => !done.has(t.column));
  return { pending: pending.length, overdue: pending.filter((t) => isOverdue(t, columns, today)).length };
}

/** Etiquetas digitadas ("trabalho, Urgente") → lista limpa, sem repetidas. */
export function parseTags(text: string): string[] {
  return [...new Set(text.split(',').map((tag) => tag.trim().toLowerCase()).filter(Boolean))].slice(0, 8);
}
