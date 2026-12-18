/**
 * Ano: os 12 meses lado a lado. Cada dia fica mais forte conforme tem mais coisa; feriados em
 * vermelho; bolinhas com as cores das agendas. Clicar num dia abre o dia; no nome do mês, o mês.
 */
import { useMemo, type CSSProperties } from 'react';

import type { AgendaItem, AgendaOccurrence } from '../../bridge/types';
import { cn } from '../../utils/cn';
import { MONTHS, WEEKDAY_LETTER, monthGrid, todayKey, touchesDay } from './calendar';

interface DayInfo {
  count: number;
  colors: string[];
  holiday: string | null;
  titles: string[];
}

interface Props {
  year: string;
  weekStart: 0 | 1;
  events: AgendaOccurrence[];
  items: AgendaItem[];
  onOpenDay: (key: string) => void;
  onOpenMonth: (key: string) => void;
}

export function YearView({ year, weekStart, events, items, onOpenDay, onOpenMonth }: Props) {
  const today = todayKey();
  const info = useMemo(() => {
    const map = new Map<string, DayInfo>();
    const get = (key: string) => {
      if (!map.has(key)) map.set(key, { count: 0, colors: [], holiday: null, titles: [] });
      return map.get(key)!;
    };
    for (const event of events) {
      // Eventos de vários dias contam em cada dia.
      for (let n = 0, key = event.start.slice(0, 10); n < 62 && touchesDay(event, key); n += 1) {
        const day = get(key);
        day.count += 1;
        if (!day.colors.includes(event.color)) day.colors.push(event.color);
        day.titles.push(event.title);
        const next = new Date(`${key}T12:00:00`);
        next.setDate(next.getDate() + 1);
        key = `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, '0')}-${String(next.getDate()).padStart(2, '0')}`;
      }
    }
    for (const item of items) {
      const day = get(item.start.slice(0, 10));
      if (item.kind === 'feriado') {
        if (item.status === 'feriado') day.holiday = item.title;
        day.titles.push(item.title);
      } else if (item.kind === 'tarefa') {
        // Lembretes e rotinas que se repetem pintariam o ano todo: só eventos e prazos contam.
        day.count += 1;
        day.titles.push(item.title);
      }
    }
    return map;
  }, [events, items]);

  const letters = Array.from({ length: 7 }, (_, index) => WEEKDAY_LETTER[(index + weekStart) % 7]);

  return (
    <div className="agenda-year">
      {MONTHS.map((name, month) => {
        const first = `${year}-${String(month + 1).padStart(2, '0')}-01`;
        const grid = monthGrid(first, weekStart);
        const total = grid.filter((key) => key.slice(0, 7) === first.slice(0, 7)).reduce((sum, key) => sum + (info.get(key)?.count ?? 0), 0);
        return (
          <section key={name} className="agenda-year__month card">
            <button type="button" className="agenda-year__name" onClick={() => onOpenMonth(first)}>
              <span>{name}</span>
              {total > 0 && <span className="agenda-year__total">{total}</span>}
            </button>
            <div className="agenda-year__grid">
              {letters.map((letter, index) => (
                <span key={`h${index}`} className="agenda-year__letter">
                  {letter}
                </span>
              ))}
              {grid.map((key) => {
                if (key.slice(0, 7) !== first.slice(0, 7)) return <span key={key} className="agenda-year__blank" />;
                const day = info.get(key);
                const level = Math.min(4, day?.count ?? 0);
                return (
                  <button
                    key={key}
                    type="button"
                    className={cn('agenda-year__day', `agenda-year__day--l${level}`, key === today && 'agenda-year__day--today', day?.holiday && 'agenda-year__day--holiday')}
                    style={day?.colors.length ? ({ '--dot': day.colors[0] } as CSSProperties) : undefined}
                    title={day?.titles.length ? `${Number(key.slice(8))}/${month + 1}: ${day.titles.slice(0, 6).join(' · ')}${day.titles.length > 6 ? ' …' : ''}` : undefined}
                    onClick={() => onOpenDay(key)}
                  >
                    {Number(key.slice(8))}
                  </button>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
}
