/**
 * Semana e Dia: faixa de "dia inteiro" no topo e a grade de horas embaixo. Eventos que se sobrepõem
 * dividem a largura; rotinas e lembretes aparecem como marcadores no horário. Clicar num horário vazio
 * cria um evento; arrastar move (de 15 em 15 min, inclusive para outro dia); a alça de baixo muda o fim.
 */
import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from 'react';

import type { AgendaItem, AgendaOccurrence, AgendaPrefs } from '../../bridge/types';
import { cn } from '../../utils/cn';
import { WEEKDAY_SHORT, addMinutes, atTime, formatSpan, fromKey, isAllDayLane, layoutDay, minutesOf, todayKey, touchesDay } from './calendar';
import { EntryChip, KINDS, entryColor, mergeEntries, type Entry } from './shared';

const HOUR_PX = 44;
const SNAP = 15;
const MAX_LANE = 3;

interface Props {
  days: string[];
  events: AgendaOccurrence[];
  items: AgendaItem[];
  prefs: AgendaPrefs;
  onSelect: (entry: Entry) => void;
  onCreate: (start: string) => void;
  onCreateAllDay: (day: string) => void;
  onChangeEvent: (event: AgendaOccurrence, start: string, end: string) => void;
  onOpenDay: (key: string) => void;
}

interface Drag {
  entry: AgendaOccurrence;
  mode: 'move' | 'resize';
  x: number;
  y: number;
  minutes: number;
  days: number;
  moved: boolean;
}

export function TimeGrid({ days, events, items, prefs, onSelect, onCreate, onCreateAllDay, onChangeEvent, onOpenDay }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const columnsRef = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [now, setNow] = useState(() => new Date());
  const today = todayKey(now);
  const workStart = minutesOf(`0000-00-00T${prefs.work_start}`);
  const workEnd = minutesOf(`0000-00-00T${prefs.work_end}`);

  // A linha do "agora" anda sozinha.
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  // Abre já no começo do expediente (ou perto de agora, se for hoje).
  useEffect(() => {
    const element = scroller.current;
    if (!element) return;
    const showsToday = days.includes(today);
    // Hoje: um pouco antes de agora (sem passar do começo do expediente); outros dias: o expediente.
    const focus = Math.max(0, showsToday ? Math.max(workStart - 60, now.getHours() * 60 + now.getMinutes() - 180) : workStart - 60);
    element.scrollTop = (focus / 60) * HOUR_PX;
    // Só ao trocar de período: não pular enquanto o usuário rola.
  }, [days.join(), prefs.work_start]);

  const lane = useMemo(() => {
    const laneEvents = events.filter(isAllDayLane);
    const laneItems = items.filter((item) => item.all_day);
    return days.map((key) => mergeEntries(laneEvents.filter((e) => touchesDay(e, key)), laneItems.filter((i) => touchesDay(i, key))));
  }, [days, events, items]);

  const timed = useMemo(() => {
    const timedEvents = events.filter((event) => !isAllDayLane(event));
    const timedItems = items.filter((item) => !item.all_day);
    return days.map((key) => {
      const entries = mergeEntries(timedEvents.filter((e) => touchesDay(e, key)), timedItems.filter((i) => touchesDay(i, key)));
      return layoutDay(entries.map((entry) => ({ ...entry, start: entry.data.start, end: entry.data.end })), key, 22);
    });
  }, [days, events, items]);

  const columnWidth = () => (columnsRef.current ? columnsRef.current.getBoundingClientRect().width / days.length : 1);

  const startDrag = (event: ReactPointerEvent, entry: AgendaOccurrence, mode: Drag['mode']) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    (event.currentTarget as Element).setPointerCapture(event.pointerId);
    setDrag({ entry, mode, x: event.clientX, y: event.clientY, minutes: 0, days: 0, moved: false });
  };

  const moveDrag = (event: ReactPointerEvent) => {
    if (!drag) return;
    const minutes = Math.round(((event.clientY - drag.y) / HOUR_PX) * 60 / SNAP) * SNAP;
    const dayShift = drag.mode === 'move' ? Math.round((event.clientX - drag.x) / columnWidth()) : 0;
    const moved = drag.moved || Math.abs(event.clientY - drag.y) > 4 || Math.abs(event.clientX - drag.x) > 6;
    if (minutes !== drag.minutes || dayShift !== drag.days || moved !== drag.moved) setDrag({ ...drag, minutes, days: dayShift, moved });
  };

  const endDrag = () => {
    if (!drag) return;
    const { entry, mode, minutes, days: dayShift, moved } = drag;
    setDrag(null);
    if (!moved) {
      onSelect({ type: 'event', data: entry });
      return;
    }
    const shiftMinutes = minutes + dayShift * 1440;
    if (mode === 'move' && shiftMinutes !== 0) onChangeEvent(entry, addMinutes(entry.start, shiftMinutes), addMinutes(entry.end, shiftMinutes));
    if (mode === 'resize' && minutes !== 0) {
      const end = addMinutes(entry.end, minutes);
      if (end > addMinutes(entry.start, SNAP - 1)) onChangeEvent(entry, entry.start, end);
    }
  };

  const nowMinutes = now.getHours() * 60 + now.getMinutes();
  const single = days.length === 1;

  return (
    <div className={cn('agenda-grid', single && 'agenda-grid--day')}>
      <div className="agenda-grid__head" style={{ '--days': days.length } as CSSProperties}>
        <span className="agenda-grid__gutter" />
        {days.map((key) => {
          const date = fromKey(key);
          return (
            <button key={key} type="button" className={cn('agenda-grid__day-head', key === today && 'agenda-grid__day-head--today')} onClick={() => onOpenDay(key)}>
              <span className="agenda-grid__weekday">{WEEKDAY_SHORT[date.getDay()]}</span>
              <span className="agenda-grid__date">{date.getDate()}</span>
            </button>
          );
        })}
      </div>

      <div className="agenda-grid__lane" style={{ '--days': days.length } as CSSProperties}>
        <span className="agenda-grid__gutter agenda-grid__lane-label">dia todo</span>
        {lane.map((entries, index) => (
          <div key={days[index]} className="agenda-grid__lane-day" onClick={() => onCreateAllDay(days[index])}>
            {entries.slice(0, single ? 8 : MAX_LANE).map((entry) => (
              <EntryChip key={`${entry.type}:${entry.data.id}`} entry={entry} onClick={onSelect} showTime={false} />
            ))}
            {!single && entries.length > MAX_LANE && (
              <button
                type="button"
                className="agenda-month__more"
                onClick={(event) => {
                  event.stopPropagation();
                  onOpenDay(days[index]);
                }}
              >
                +{entries.length - MAX_LANE}
              </button>
            )}
          </div>
        ))}
      </div>

      <div className="agenda-grid__scroll" ref={scroller}>
        <div className="agenda-grid__body" style={{ height: 24 * HOUR_PX, '--days': days.length, '--hour': `${HOUR_PX}px` } as CSSProperties}>
          <div className="agenda-grid__hours" aria-hidden>
            {Array.from({ length: 24 }, (_, hour) => (
              <span key={hour} style={{ top: hour * HOUR_PX }}>
                {hour === 0 ? '' : `${String(hour).padStart(2, '0')}:00`}
              </span>
            ))}
          </div>
          <div className="agenda-grid__columns" ref={columnsRef} onPointerMove={moveDrag} onPointerUp={endDrag} onPointerCancel={() => setDrag(null)}>
            {days.map((key, dayIndex) => (
              <div
                key={key}
                className={cn('agenda-grid__column', key === today && 'agenda-grid__column--today', [0, 6].includes(fromKey(key).getDay()) && 'agenda-grid__column--weekend')}
                onClick={(event) => {
                  const rect = event.currentTarget.getBoundingClientRect();
                  const minutes = Math.floor(((event.clientY - rect.top) / HOUR_PX) * 2) * 30;
                  onCreate(atTime(key, minutes));
                }}
              >
                <div className="agenda-grid__off" style={{ top: 0, height: (workStart / 60) * HOUR_PX }} />
                <div className="agenda-grid__off" style={{ top: (workEnd / 60) * HOUR_PX, bottom: 0 }} />
                {timed[dayIndex].map((placed) => {
                  const entry = placed.item as unknown as Entry;
                  const isEvent = entry.type === 'event';
                  const dragging = isEvent && drag?.entry.id === entry.data.id ? drag : null;
                  const top = placed.top + (dragging && dragging.mode === 'move' ? dragging.minutes : 0);
                  const height = placed.height + (dragging && dragging.mode === 'resize' ? dragging.minutes : 0);
                  const width = 100 / placed.columns;
                  const Icon = isEvent ? null : KINDS[entry.data.kind].icon;
                  const style = {
                    top: (top / 60) * HOUR_PX,
                    height: Math.max(16, (height / 60) * HOUR_PX - 2),
                    left: `calc(${placed.column * width}% + 2px)`,
                    width: `calc(${width}% - 4px)`,
                    transform: dragging && dragging.days ? `translateX(${dragging.days * 100 * placed.columns}%)` : undefined,
                    '--chip': entryColor(entry),
                  } as CSSProperties;
                  if (!isEvent) {
                    return (
                      <button
                        key={`item:${entry.data.id}`}
                        type="button"
                        className={cn('agenda-block agenda-block--item', `agenda-block--${entry.data.kind}`, ['pausada', 'desligada'].includes(entry.data.status) && 'agenda-block--muted')}
                        style={style}
                        title={`${KINDS[entry.data.kind].label}: ${entry.data.title} · ${formatSpan(entry.data)}`}
                        onClick={(event) => {
                          event.stopPropagation();
                          onSelect(entry);
                        }}
                      >
                        {Icon && <Icon size={11} aria-hidden />}
                        <span className="agenda-block__title">{entry.data.title}</span>
                        <span className="agenda-block__time">{formatSpan(entry.data)}</span>
                      </button>
                    );
                  }
                  const event = entry.data;
                  return (
                    <div
                      key={`event:${event.id}`}
                      role="button"
                      tabIndex={0}
                      className={cn('agenda-block agenda-block--event', dragging?.moved && 'agenda-block--dragging', placed.height <= 30 && 'agenda-block--short')}
                      style={style}
                      title={`${event.title} · ${formatSpan(event)}${event.location ? ` · ${event.location}` : ''}`}
                      onClick={(e) => e.stopPropagation()}
                      onKeyDown={(e) => e.key === 'Enter' && onSelect(entry)}
                      onPointerDown={(e) => startDrag(e, event, 'move')}
                    >
                      <span className="agenda-block__title">{event.title}</span>
                      <span className="agenda-block__time">
                        {dragging?.moved
                          ? formatSpan({
                              ...event,
                              start: dragging.mode === 'move' ? addMinutes(event.start, dragging.minutes + dragging.days * 1440) : event.start,
                              end: addMinutes(event.end, dragging.minutes + (dragging.mode === 'move' ? dragging.days * 1440 : 0)),
                            })
                          : formatSpan(event)}
                        {event.location ? ` · ${event.location}` : ''}
                      </span>
                      <span className="agenda-block__resize" aria-hidden onPointerDown={(e) => startDrag(e, event, 'resize')} />
                    </div>
                  );
                })}
                {key === today && <div className="agenda-grid__now" style={{ top: (nowMinutes / 60) * HOUR_PX }} aria-hidden />}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
