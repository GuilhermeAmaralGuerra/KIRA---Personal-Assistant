/**
 * Lista: os próximos 30 dias agrupados por dia (só os dias com algo), ou o resultado da busca.
 */
import { CalendarSearch, MapPin, Repeat } from 'lucide-react';
import { useMemo, type CSSProperties } from 'react';

import type { AgendaItem, AgendaOccurrence, AgendaSearchResult } from '../../bridge/types';
import { EmptyState } from '../../components/layout';
import { cn } from '../../utils/cn';
import { addDays, formatDayLong, formatSpan, todayKey, touchesDay } from './calendar';
import { KINDS, entryColor, mergeEntries, type Entry } from './shared';

interface Props {
  start: string;
  days: number;
  events: AgendaOccurrence[];
  items: AgendaItem[];
  onSelect: (entry: Entry) => void;
  onOpenDay: (key: string) => void;
}

export function ListView({ start, days, events, items, onSelect, onOpenDay }: Props) {
  const today = todayKey();
  const groups = useMemo(() => {
    const result: [string, Entry[]][] = [];
    for (let index = 0; index < days; index += 1) {
      const key = addDays(start, index);
      const entries = mergeEntries(
        events.filter((event) => touchesDay(event, key)),
        items.filter((item) => touchesDay(item, key)),
      );
      if (entries.length) result.push([key, entries]);
    }
    return result;
  }, [start, days, events, items]);

  if (groups.length === 0) {
    return <EmptyState icon={CalendarSearch} title="Nada nos próximos 30 dias" description="Crie um evento, ou peça para a KIRA: “marca dentista sexta às 15h”." />;
  }
  return (
    <div className="agenda-list">
      {groups.map(([key, entries]) => (
        <section key={key} className={cn('agenda-list__day', key === today && 'agenda-list__day--today')}>
          <button type="button" className="agenda-list__date" onClick={() => onOpenDay(key)}>
            <span className="agenda-list__number">{Number(key.slice(8))}</span>
            <span className="agenda-list__weekday">{key === today ? 'Hoje' : key === addDays(today, 1) ? 'Amanhã' : formatDayLong(key).split(',')[0]}</span>
          </button>
          <ul className="agenda-list__entries">
            {entries.map((entry) => (
              <li key={`${entry.type}:${entry.data.id}`}>
                <EntryRow entry={entry} onSelect={onSelect} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export function EntryRow({ entry, onSelect }: { entry: Entry; onSelect: (entry: Entry) => void }) {
  const isEvent = entry.type === 'event';
  const Icon = isEvent ? null : KINDS[entry.data.kind].icon;
  return (
    <button type="button" className="agenda-row" style={{ '--chip': entryColor(entry) } as CSSProperties} onClick={() => onSelect(entry)}>
      <span className="agenda-row__time">{formatSpan(entry.data)}</span>
      <span className="agenda-row__bar" aria-hidden>
        {Icon && <Icon size={12} />}
      </span>
      <span className="agenda-row__main">
        <span className="agenda-row__title">
          {entry.data.title}
          {isEvent && entry.data.recurring && <Repeat size={11} aria-label="Repete" />}
        </span>
        <span className="agenda-row__meta">
          {isEvent ? (
            <>
              {entry.data.location && (
                <>
                  <MapPin size={11} aria-hidden /> {entry.data.location}
                </>
              )}
              {entry.data.recurrence_label && <span>{entry.data.recurrence_label}</span>}
            </>
          ) : (
            entry.data.detail
          )}
        </span>
      </span>
    </button>
  );
}

/** Resultado da busca: cada evento com a próxima vez. */
export function SearchResults({ results, onSelect }: { results: AgendaSearchResult[] | null; onSelect: (result: AgendaSearchResult) => void }) {
  if (results === null) return <p className="muted">Buscando...</p>;
  if (results.length === 0) return <EmptyState icon={CalendarSearch} title="Nenhum evento encontrado" description="A busca olha o título, o local e as anotações." />;
  return (
    <ul className="agenda-list__entries agenda-search">
      {results.map((result) => (
        <li key={result.id}>
          <button type="button" className="agenda-row" style={{ '--chip': result.color } as CSSProperties} onClick={() => onSelect(result)}>
            <span className="agenda-row__time">{result.next ? `${formatDayLong(result.next.slice(0, 10))}` : 'já passou'}</span>
            <span className="agenda-row__bar" aria-hidden />
            <span className="agenda-row__main">
              <span className="agenda-row__title">{result.title}</span>
              <span className="agenda-row__meta">
                {result.next && !result.all_day ? result.next.slice(11, 16) : 'dia inteiro'}
                {result.location && ` · ${result.location}`}
                {result.recurrence_label && ` · ${result.recurrence_label}`}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
