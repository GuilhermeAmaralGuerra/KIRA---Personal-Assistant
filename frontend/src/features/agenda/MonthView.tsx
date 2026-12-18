/**
 * Mês: grade de 6 semanas. Cada dia mostra feriado, eventos e o que mais tem data; o excesso vira
 * "+N". Clicar no dia vazio cria um evento; no número, abre o dia; arrastar um evento muda a data.
 */
import { BookOpen } from 'lucide-react';
import { useMemo, useState } from 'react';

import type { AgendaItem, AgendaOccurrence } from '../../bridge/types';
import { cn } from '../../utils/cn';
import { MONTHS_SHORT, WEEKDAY_SHORT, daysBetween, fromKey, monthGrid, todayKey, touchesDay } from './calendar';
import { EntryChip, KINDS, mergeEntries, type Entry } from './shared';

const MAX_VISIBLE = 3;
const ROUTINE_GROUP = 'rotinas@';

interface Props {
  cursor: string;
  weekStart: 0 | 1;
  events: AgendaOccurrence[];
  items: AgendaItem[];
  onOpenDay: (key: string) => void;
  onCreate: (key: string) => void;
  onSelect: (entry: Entry) => void;
  onMoveEvent: (event: AgendaOccurrence, toDay: string) => void;
}

export function MonthView({ cursor, weekStart, events, items, onOpenDay, onCreate, onSelect, onMoveEvent }: Props) {
  const grid = useMemo(() => monthGrid(cursor, weekStart), [cursor, weekStart]);
  const month = cursor.slice(0, 7);
  const today = todayKey();
  const [dragOver, setDragOver] = useState<string | null>(null);
  const [dragged, setDragged] = useState<AgendaOccurrence | null>(null);

  // Por dia: eventos primeiro, depois o resto (lembretes, prazos, datas); as rotinas viram um chip só
  // ("2 rotinas") e o diário vira um ícone ao lado do número, para o mês não ficar poluído.
  const byDay = useMemo(() => {
    const map = new Map<string, Entry[]>();
    for (const key of grid) {
      const dayItems = items.filter((item) => touchesDay(item, key));
      const routines = dayItems.filter((item) => item.kind === 'rotina');
      const others = dayItems.filter((item) => !['rotina', 'diario'].includes(item.kind) && !(item.kind === 'feriado' && item.status === 'feriado'));
      const entries: Entry[] = [...mergeEntries(events.filter((event) => touchesDay(event, key)), []), ...mergeEntries([], others)];
      if (routines.length) {
        entries.push({
          type: 'item',
          data: {
            id: `${ROUTINE_GROUP}${key}`, kind: 'rotina', title: routines.length === 1 ? routines[0].title : `${routines.length} rotinas`,
            start: key, end: key, all_day: true, status: routines.every((r) => r.status !== 'ativa') ? 'pausada' : 'ativa',
            detail: routines.map((r) => `${r.start.slice(11, 16)} ${r.title}`).join(' · '),
          },
        });
      }
      map.set(key, entries);
    }
    return map;
  }, [grid, events, items]);
  const diaryOf = useMemo(() => new Map(items.filter((i) => i.kind === 'diario').map((i) => [i.start, i])), [items]);
  const holidayOf = useMemo(() => new Map(items.filter((i) => i.kind === 'feriado' && i.status === 'feriado').map((i) => [i.start, i.title])), [items]);

  const weekdays = Array.from({ length: 7 }, (_, index) => WEEKDAY_SHORT[(index + weekStart) % 7]);

  return (
    <div className="agenda-month">
      <div className="agenda-month__head">
        {weekdays.map((name, index) => (
          <span key={index} className={cn('agenda-month__weekday', [0, 6].includes((index + weekStart) % 7) && 'agenda-month__weekday--weekend')}>
            {name}
          </span>
        ))}
      </div>
      <div className="agenda-month__grid">
        {grid.map((key) => {
          const entries = byDay.get(key) ?? [];
          const visible = entries.slice(0, MAX_VISIBLE);
          const hidden = entries.length - visible.length;
          const date = fromKey(key);
          const holiday = holidayOf.get(key);
          return (
            <div
              key={key}
              role="gridcell"
              tabIndex={-1}
              className={cn(
                'agenda-month__day',
                key.slice(0, 7) !== month && 'agenda-month__day--other',
                key === today && 'agenda-month__day--today',
                [0, 6].includes(date.getDay()) && 'agenda-month__day--weekend',
                holiday && 'agenda-month__day--holiday',
                dragOver === key && 'agenda-month__day--drop',
              )}
              onClick={() => onCreate(key)}
              onDragOver={(event) => {
                if (!dragged) return;
                event.preventDefault();
                setDragOver(key);
              }}
              onDragLeave={() => setDragOver((current) => (current === key ? null : current))}
              onDrop={(event) => {
                event.preventDefault();
                setDragOver(null);
                if (dragged && dragged.start.slice(0, 10) !== key) onMoveEvent(dragged, key);
                setDragged(null);
              }}
            >
              <div className="agenda-month__top">
                <button
                  type="button"
                  className="agenda-month__number"
                  aria-label={`Abrir o dia ${date.getDate()}`}
                  onClick={(event) => {
                    event.stopPropagation();
                    onOpenDay(key);
                  }}
                >
                  {date.getDate() === 1 ? `1 ${MONTHS_SHORT[date.getMonth()]}` : date.getDate()}
                </button>
                {diaryOf.get(key) && (
                  <button
                    type="button"
                    className="agenda-month__diary"
                    aria-label="Diário deste dia"
                    title="Diário deste dia (memória)"
                    onClick={(event) => {
                      event.stopPropagation();
                      onSelect({ type: 'item', data: diaryOf.get(key)! });
                    }}
                  >
                    <BookOpen size={11} />
                  </button>
                )}
                {holiday && (
                  <span className="agenda-month__holiday" title={holiday}>
                    {holiday}
                  </span>
                )}
              </div>
              <div className="agenda-month__entries">
                {visible.map((entry) => (
                  <EntryChip
                    key={`${entry.type}:${entry.data.id}`}
                    entry={entry}
                    onClick={(clicked) => (clicked.data.id.startsWith(ROUTINE_GROUP) ? onOpenDay(key) : onSelect(clicked))}
                    className={cn(entry.type === 'event' && entry.data.all_day && entry.data.start.slice(0, 10) !== key && 'agenda-chip--continued')}
                    draggable={entry.type === 'event' && daysBetween(entry.data.start.slice(0, 10), key) === 0}
                    onDragStart={(event) => {
                      if (entry.type !== 'event') return;
                      event.dataTransfer.effectAllowed = 'move';
                      event.dataTransfer.setData('text/plain', entry.data.id);
                      setDragged(entry.data);
                    }}
                  />
                ))}
                {hidden > 0 && (
                  <button
                    type="button"
                    className="agenda-month__more"
                    onClick={(event) => {
                      event.stopPropagation();
                      onOpenDay(key);
                    }}
                    title={entries.slice(MAX_VISIBLE).map((e) => (e.type === 'item' ? `${KINDS[e.data.kind].label}: ` : '') + e.data.title).join('\n')}
                  >
                    +{hidden} {hidden === 1 ? 'outro' : 'outros'}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
