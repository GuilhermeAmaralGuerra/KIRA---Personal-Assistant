/** Peças comuns às visões da agenda: o que é cada coisa (evento ou camada), ícones, cores e o "chip". */
import { BellRing, BookOpen, CalendarClock, PartyPopper, Repeat, SquareCheckBig, type LucideIcon } from 'lucide-react';
import type { CSSProperties, DragEvent, MouseEvent } from 'react';

import type { AgendaItem, AgendaLayer, AgendaOccurrence } from '../../bridge/types';
import { cn } from '../../utils/cn';
import { formatSpan, timeOf } from './calendar';

/** Uma linha da agenda: um evento (ocorrência) ou algo de outra camada. */
export type Entry = { type: 'event'; data: AgendaOccurrence } | { type: 'item'; data: AgendaItem };

export const KINDS: Record<AgendaItem['kind'], { label: string; layer: AgendaLayer; icon: LucideIcon; color: string }> = {
  rotina: { label: 'Rotina', layer: 'rotinas', icon: CalendarClock, color: '#14b8a6' },
  lembrete: { label: 'Lembrete', layer: 'lembretes', icon: BellRing, color: '#f59e0b' },
  tarefa: { label: 'Prazo de tarefa', layer: 'tarefas', icon: SquareCheckBig, color: '#f97316' },
  feriado: { label: 'Feriado', layer: 'feriados', icon: PartyPopper, color: '#ef4444' },
  diario: { label: 'Diário', layer: 'diario', icon: BookOpen, color: '#94a3b8' },
};

export const LAYER_LABELS: Record<AgendaLayer, string> = {
  rotinas: 'Rotinas (automações)',
  lembretes: 'Lembretes',
  tarefas: 'Prazos de tarefas',
  feriados: 'Feriados e datas',
  diario: 'Diário da memória',
};

export const entryColor = (entry: Entry) => (entry.type === 'event' ? entry.data.color : KINDS[entry.data.kind].color);
export const entryKey = (entry: Entry) => `${entry.type}:${entry.data.id}`;

/** Junta eventos e camadas em ordem (dia inteiro primeiro, depois por horário). */
export function mergeEntries(events: AgendaOccurrence[], items: AgendaItem[]): Entry[] {
  const all: Entry[] = [...events.map((data) => ({ type: 'event' as const, data })), ...items.map((data) => ({ type: 'item' as const, data }))];
  return all.sort(
    (a, b) =>
      a.data.start.slice(0, 10).localeCompare(b.data.start.slice(0, 10)) ||
      Number(!a.data.all_day) - Number(!b.data.all_day) ||
      a.data.start.localeCompare(b.data.start) ||
      Number(a.type === 'item') - Number(b.type === 'item'),
  );
}

interface ChipProps {
  entry: Entry;
  /** Mostra o horário antes do título. */
  showTime?: boolean;
  /** Mostra horário completo (início – fim) e local. */
  detailed?: boolean;
  onClick: (entry: Entry, event: MouseEvent) => void;
  draggable?: boolean;
  onDragStart?: (event: DragEvent) => void;
  className?: string;
}

/** Linha compacta de um evento ou item (mês, ano, lista, dia inteiro). */
export function EntryChip({ entry, showTime = true, detailed = false, onClick, draggable, onDragStart, className }: ChipProps) {
  const isEvent = entry.type === 'event';
  const Icon = isEvent ? null : KINDS[entry.data.kind].icon;
  const done = !isEvent && (entry.data.status === 'feita' || entry.data.status === 'pausada' || entry.data.status === 'desligada');
  const time = entry.data.all_day ? '' : detailed ? formatSpan(entry.data) : timeOf(entry.data.start);
  return (
    <button
      type="button"
      className={cn('agenda-chip', isEvent ? 'agenda-chip--event' : `agenda-chip--${entry.data.kind}`, !isEvent && entry.data.id.startsWith('rotinas@') && 'agenda-chip--group', entry.data.all_day && isEvent && 'agenda-chip--filled', done && 'agenda-chip--muted', className)}
      style={{ '--chip': entryColor(entry) } as CSSProperties}
      title={`${entry.data.title}${time ? ` · ${time}` : ''}${!isEvent ? ` · ${entry.data.detail}` : ''}`}
      onClick={(event) => {
        event.stopPropagation();
        onClick(entry, event);
      }}
      draggable={draggable}
      onDragStart={onDragStart}
    >
      {Icon ? <Icon size={11} aria-hidden className="agenda-chip__icon" /> : !entry.data.all_day && <span className="agenda-chip__dot" aria-hidden />}
      {showTime && time && <span className="agenda-chip__time">{time}</span>}
      <span className="agenda-chip__title">{entry.data.title}</span>
      {isEvent && entry.data.recurring && <Repeat size={10} aria-label="Repete" className="agenda-chip__repeat" />}
      {detailed && isEvent && entry.data.location && <span className="agenda-chip__place">{entry.data.location}</span>}
    </button>
  );
}
