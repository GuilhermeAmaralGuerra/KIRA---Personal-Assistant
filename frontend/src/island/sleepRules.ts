/**
 * Regras do modo dormir (funções puras, sem React).
 *
 * - Sem uso por `idle_minutes` (com a pílula recolhida) → dorme.
 * - No horário de dormir → dorme 1 minuto depois do último uso e acorda sozinha no fim do horário.
 * - Nunca dorme enquanto responde, espera uma confirmação ou mostra um lembrete; esses dois últimos a acordam.
 */
import type { IslandMode, Settings } from '../bridge/types';
import type { SleepReason } from './IslandProvider';

/** No horário de dormir, ela cochila logo: 1 minuto sem uso basta. */
export const SCHEDULE_IDLE_MS = 60_000;

/** "HH:MM" → minutos desde a meia-noite (null se inválido). */
export function minutesOf(time: string): number | null {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(time);
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

/** Se `now` está no horário de dormir. Aceita horários que passam da meia-noite (ex.: 23:00 → 07:00). */
export function inSleepSchedule(now: Date, start: string, end: string): boolean {
  const from = minutesOf(start);
  const to = minutesOf(end);
  if (from === null || to === null || from === to) return false;
  const current = now.getHours() * 60 + now.getMinutes();
  return from < to ? current >= from && current < to : current >= from || current < to;
}

export interface SleepCheck {
  mode: IslandMode;
  reason: SleepReason | null;
  /** Há quanto tempo o usuário não mexe na KIRA. */
  idleMs: number;
  /** Respondendo no chat. */
  busy: boolean;
  /** Confirmação pendente ou lembrete na tela: precisa do usuário. */
  needsUser: boolean;
  now: Date;
  settings: Settings['sleep'];
}

export type SleepDecision = { action: 'sleep'; reason: Exclude<SleepReason, 'manual'> } | { action: 'wake' } | null;

export function decideSleep({ mode, reason, idleMs, busy, needsUser, now, settings }: SleepCheck): SleepDecision {
  const scheduled = settings.schedule_enabled && inSleepSchedule(now, settings.start, settings.end);

  if (mode === 'sleep') {
    if (needsUser) return { action: 'wake' };
    if (reason === 'schedule' && !scheduled) return { action: 'wake' }; // fim do horário de dormir: bom dia!
    if (reason === 'idle' && scheduled) return { action: 'sleep', reason: 'schedule' }; // passa a acordar no fim do horário
    return null;
  }

  // Só cochila com a pílula recolhida: painel aberto é uso.
  if (mode !== 'collapsed' || busy || needsUser) return null;
  if (scheduled && idleMs >= SCHEDULE_IDLE_MS) return { action: 'sleep', reason: 'schedule' };
  if (settings.idle_enabled && idleMs >= settings.idle_minutes * 60_000) return { action: 'sleep', reason: 'idle' };
  return null;
}
