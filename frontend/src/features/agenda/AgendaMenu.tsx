/**
 * Menu Agenda (local, sem integração com nada): visões Dia, Semana, Mês, Ano e Lista, com eventos das
 * agendas coloridas e as camadas do app (rotinas, lembretes, prazos de tarefas, feriados e diário).
 * Atalhos: ← → navegam, T volta para hoje, N cria um evento.
 */
import { CalendarDays, ChevronLeft, ChevronRight, Filter, Plus, Search, Settings2, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { onChannel } from '../../bridge/events';
import type { AgendaData, AgendaLayer, AgendaOccurrence, AgendaSearchResult, EventFields, EventScope } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented, Toggle } from '../../components/controls';
import { MenuHeader } from '../../components/layout';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';
import { useChat } from '../chat/ChatProvider';
import { CalendarsEditor } from './CalendarsEditor';
import { LIST_DAYS, addDays, addMinutes, atTime, daysBetween, formatDayLong, rangeFor, shift, titleFor, todayKey, touchesDay, type View } from './calendar';
import { EntryDetails } from './EntryDetails';
import { EventEditor, type EditorTarget } from './EventEditor';
import { EntryRow, ListView, SearchResults } from './ListView';
import { MiniMonth } from './MiniMonth';
import { MonthView } from './MonthView';
import { KINDS, LAYER_LABELS, mergeEntries, type Entry } from './shared';
import { TimeGrid } from './TimeGrid';
import { YearView } from './YearView';

const VIEWS: { value: View; label: string }[] = [
  { value: 'day', label: 'Dia' },
  { value: 'week', label: 'Semana' },
  { value: 'month', label: 'Mês' },
  { value: 'year', label: 'Ano' },
  { value: 'list', label: 'Lista' },
];

interface PendingMove {
  event: AgendaOccurrence;
  start: string;
  end: string;
}

export function AgendaMenu() {
  const notify = useNotify();
  const { openMenu } = useIsland();
  const { dataVersion, memoryVersion } = useChat();
  const [view, setView] = useState<View | null>(null);
  const [cursor, setCursor] = useState(todayKey());
  const [data, setData] = useState<AgendaData | null>(null);
  const [version, setVersion] = useState(0);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<AgendaSearchResult[] | null>(null);
  const [editor, setEditor] = useState<EditorTarget | null>(null);
  const [details, setDetails] = useState<Entry | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const [pendingMove, setPendingMove] = useState<PendingMove | null>(null);
  const filterRef = useRef<HTMLDivElement>(null);

  const weekStart = data?.prefs.week_start ?? 0;
  const currentView: View = view ?? data?.prefs.view ?? 'month';
  const range = useMemo(() => rangeFor(currentView, cursor, weekStart), [currentView, cursor, weekStart]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);
  useEffect(() => onChannel('agenda', reload), [reload]);

  useEffect(() => {
    let cancelled = false;
    bridge
      .agendaGet(range.start, range.end)
      .then((result) => !cancelled && setData(result))
      .catch((error) => !cancelled && notify.error(errorMessage(error)));
    return () => {
      cancelled = true;
    };
  }, [range.start, range.end, version, dataVersion, memoryVersion, notify]);

  // Busca (título, local, anotações), com uma pequena espera enquanto digita.
  const searching = query.trim().length >= 2;
  useEffect(() => {
    if (!searching) {
      setResults(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      bridge
        .agendaSearch(query.trim())
        .then((found) => !cancelled && setResults(found))
        .catch((error) => !cancelled && notify.error(errorMessage(error)));
    }, 200);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, searching, version, notify]);

  // Fecha o filtro ao clicar fora.
  useEffect(() => {
    if (!filterOpen) return;
    const close = (event: MouseEvent) => !filterRef.current?.contains(event.target as Node) && setFilterOpen(false);
    window.addEventListener('mousedown', close);
    return () => window.removeEventListener('mousedown', close);
  }, [filterOpen]);

  const visibleCalendars = useMemo(() => new Set((data?.calendars ?? []).filter((c) => c.visible).map((c) => c.id)), [data]);
  const events = useMemo(() => (data?.events ?? []).filter((event) => visibleCalendars.has(event.calendar)), [data, visibleCalendars]);
  const items = data?.items ?? [];

  const changeView = (next: View) => {
    setView(next);
    void bridge.agendaPrefs({ view: next }).catch(() => undefined);
  };
  const openDay = (key: string) => {
    setCursor(key);
    changeView('day');
  };

  const newEvent = (start: string, allDay = false) => {
    if (!data) return;
    const { prefs } = data;
    const fields: EventFields = {
      title: '',
      calendar: data.calendars.find((c) => c.visible)?.id ?? data.calendars[0].id,
      all_day: allDay,
      start: allDay ? start.slice(0, 10) : start,
      end: allDay ? start.slice(0, 10) : addMinutes(start, prefs.default_duration),
      location: '',
      notes: '',
      alerts: prefs.default_alert >= 0 && !allDay ? [prefs.default_alert] : [],
      recurrence: null,
    };
    setEditor({ eventId: null, occurrence: null, recurring: false, fields });
  };

  /** Hora padrão de um evento novo num dia: a próxima hora cheia se for hoje, senão 9h. */
  const createOnDay = (key: string) => {
    const now = new Date();
    const hour = key === todayKey() ? Math.min(23, now.getHours() + 1) : 9;
    newEvent(atTime(key, hour * 60));
  };

  const editEvent = async (eventId: string, occurrence: AgendaOccurrence | null) => {
    try {
      const event = await bridge.eventGet(eventId);
      setDetails(null);
      setEditor({
        eventId,
        occurrence: occurrence?.recurring ? occurrence.occurrence : null,
        recurring: Boolean(event.recurrence),
        fields: { ...event, start: occurrence?.start ?? event.start, end: occurrence?.end ?? event.end },
      });
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const done = (message: string) => {
    setEditor(null);
    setDetails(null);
    notify.info(message);
    reload();
  };

  const applyMove = async (move: PendingMove, scope: EventScope) => {
    setPendingMove(null);
    try {
      await bridge.eventUpdate(move.event.event_id, { start: move.start, end: move.end }, scope, move.event.recurring ? move.event.occurrence : null);
      reload();
    } catch (error) {
      notify.error(errorMessage(error));
      reload();
    }
  };

  const moveEvent = (event: AgendaOccurrence, start: string, end: string) => {
    const move = { event, start, end };
    if (event.recurring) setPendingMove(move);
    else void applyMove(move, 'all');
  };

  const moveToDay = (event: AgendaOccurrence, day: string) => {
    // Mesmo horário em outro dia (eventos de vários dias levam a duração junto).
    const endDay = addDays(day, daysBetween(event.start.slice(0, 10), event.end.slice(0, 10)));
    moveEvent(event, `${day}${event.start.slice(10)}`, `${endDay}${event.end.slice(10)}`);
  };

  const toggleCalendar = async (id: string, visible: boolean) => {
    if (!data) return;
    try {
      const state = await bridge.calendarsSave(data.calendars.map((c) => (c.id === id ? { ...c, visible } : c)));
      setData({ ...data, ...state });
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const toggleLayer = async (layer: AgendaLayer, on: boolean) => {
    try {
      await bridge.agendaPrefs({ layers: { ...data!.prefs.layers, [layer]: on } });
      reload();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const onKeyDown = (event: KeyboardEvent) => {
    const tag = (event.target as HTMLElement).tagName;
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) || editor || details || settingsOpen || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key === 'ArrowLeft') setCursor((c) => shift(currentView, c, -1));
    else if (event.key === 'ArrowRight') setCursor((c) => shift(currentView, c, 1));
    else if (event.key.toLowerCase() === 't') setCursor(todayKey());
    else if (event.key.toLowerCase() === 'n') createOnDay(currentView === 'day' ? cursor : todayKey());
    else return;
    event.preventDefault();
  };

  const today = todayKey();
  const todayCount = events.filter((e) => touchesDay(e, today)).length;
  const upcoming = events.find((e) => !e.all_day && e.start >= `${today}T${new Date().toTimeString().slice(0, 5)}`);
  const hiddenLayers = data ? (Object.keys(data.prefs.layers) as AgendaLayer[]).filter((l) => !data.prefs.layers[l]).length : 0;
  const hiddenCalendars = data ? data.calendars.filter((c) => !c.visible).length : 0;

  const dayEntries = useMemo(
    () => (currentView === 'day' ? mergeEntries(events.filter((e) => touchesDay(e, cursor)), items.filter((i) => touchesDay(i, cursor))) : []),
    [currentView, events, items, cursor],
  );
  const markedDays = useMemo(() => new Set(events.map((e) => e.start.slice(0, 10))), [events]);

  return (
    <div className="agenda" tabIndex={-1} onKeyDown={onKeyDown}>
      <MenuHeader
        title="Agenda"
        subtitle={
          data
            ? `${todayCount === 0 ? 'Nada marcado hoje' : todayCount === 1 ? '1 evento hoje' : `${todayCount} eventos hoje`}${upcoming ? ` · próximo: ${upcoming.title}, ${upcoming.start.slice(0, 10) === today ? 'hoje' : formatDayLong(upcoming.start.slice(0, 10))} às ${upcoming.start.slice(11, 16)}` : ''}`
            : 'Seus compromissos, rotinas e prazos'
        }
        actions={
          <>
            <IconButton icon={Settings2} label="Agendas e preferências" onClick={() => setSettingsOpen(true)} />
            <Button variant="primary" icon={Plus} onClick={() => createOnDay(currentView === 'day' ? cursor : today)}>
              Novo evento
            </Button>
          </>
        }
      />

      <div className="agenda__toolbar">
        <div className="agenda__nav">
          <Button onClick={() => setCursor(today)}>Hoje</Button>
          <IconButton icon={ChevronLeft} label="Anterior" onClick={() => setCursor(shift(currentView, cursor, -1))} />
          <IconButton icon={ChevronRight} label="Próximo" onClick={() => setCursor(shift(currentView, cursor, 1))} />
          <h3 className="agenda__title">{searching ? `Busca: “${query.trim()}”` : titleFor(currentView, cursor, weekStart)}</h3>
        </div>
        <div className="agenda__tools">
          <div className="tasks__search">
            <Search size={13} aria-hidden />
            <input
              value={query}
              placeholder="Buscar eventos"
              aria-label="Buscar eventos"
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Escape' && query) {
                  event.stopPropagation();
                  setQuery('');
                }
              }}
            />
            {query && <IconButton icon={X} label="Limpar" size={13} onClick={() => setQuery('')} />}
          </div>
          <div className="agenda__filter" ref={filterRef}>
            <Button icon={Filter} onClick={() => setFilterOpen((open) => !open)} aria-expanded={filterOpen}>
              Mostrar{hiddenLayers + hiddenCalendars > 0 ? ` (${hiddenLayers + hiddenCalendars} oculto${hiddenLayers + hiddenCalendars > 1 ? 's' : ''})` : ''}
            </Button>
            {filterOpen && data && (
              <div className="agenda__filter-panel card" role="dialog" aria-label="O que mostrar">
                <p className="memory__folder">Agendas</p>
                {data.calendars.map((calendar) => (
                  <label key={calendar.id} className="agenda__filter-row">
                    <span className="agenda__swatch" style={{ background: calendar.color }} aria-hidden />
                    <span>{calendar.name}</span>
                    <Toggle label={`Mostrar ${calendar.name}`} checked={calendar.visible} onChange={(on) => void toggleCalendar(calendar.id, on)} />
                  </label>
                ))}
                <p className="memory__folder">Do app</p>
                {(Object.keys(LAYER_LABELS) as AgendaLayer[]).map((layer) => {
                  const kind = Object.values(KINDS).find((k) => k.layer === layer)!;
                  const Icon = kind.icon;
                  return (
                    <label key={layer} className="agenda__filter-row">
                      <Icon size={13} aria-hidden style={{ color: kind.color }} />
                      <span>{LAYER_LABELS[layer]}</span>
                      <Toggle label={`Mostrar ${LAYER_LABELS[layer]}`} checked={data.prefs.layers[layer]} onChange={(on) => void toggleLayer(layer, on)} />
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          <Segmented label="Visão" value={currentView} options={VIEWS} onChange={changeView} />
        </div>
      </div>

      {!data ? (
        <p className="muted">Carregando...</p>
      ) : searching ? (
        <SearchResults
          results={results}
          onSelect={(result) => {
            setQuery('');
            if (result.next) {
              setCursor(result.next.slice(0, 10));
              changeView('day');
            }
            void editEvent(result.id, null);
          }}
        />
      ) : currentView === 'month' ? (
        <MonthView cursor={cursor} weekStart={weekStart} events={events} items={items} onOpenDay={openDay} onCreate={createOnDay} onSelect={setDetails} onMoveEvent={moveToDay} />
      ) : currentView === 'year' ? (
        <YearView year={cursor.slice(0, 4)} weekStart={weekStart} events={events} items={items} onOpenDay={openDay} onOpenMonth={(key) => (setCursor(key), changeView('month'))} />
      ) : currentView === 'list' ? (
        <ListView start={cursor} days={LIST_DAYS} events={events} items={items} onSelect={setDetails} onOpenDay={openDay} />
      ) : (
        <div className={cn('agenda__time', currentView === 'day' && 'agenda__time--day')}>
          <TimeGrid
            days={currentView === 'day' ? [cursor] : Array.from({ length: 7 }, (_, n) => addDays(range.start, n))}
            events={events}
            items={items}
            prefs={data.prefs}
            onSelect={setDetails}
            onCreate={(start) => newEvent(start)}
            onCreateAllDay={(day) => newEvent(day, true)}
            onChangeEvent={moveEvent}
            onOpenDay={openDay}
          />
          {currentView === 'day' && (
            <aside className="agenda__side">
              <MiniMonth selected={cursor} weekStart={weekStart} marked={markedDays} onPick={setCursor} />
              <p className="memory__folder">Neste dia</p>
              {dayEntries.length === 0 ? (
                <p className="hint agenda__side-empty">
                  <CalendarDays size={14} aria-hidden /> Nada marcado. Clique num horário para criar.
                </p>
              ) : (
                <ul className="agenda-list__entries">
                  {dayEntries.map((entry) => (
                    <li key={`${entry.type}:${entry.data.id}`}>
                      <EntryRow entry={entry} onSelect={setDetails} />
                    </li>
                  ))}
                </ul>
              )}
            </aside>
          )}
        </div>
      )}

      {details && data && (
        <EntryDetails
          entry={details}
          calendars={data.calendars}
          onClose={() => setDetails(null)}
          onEdit={() => details.type === 'event' && void editEvent(details.data.event_id, details.data)}
          onChanged={done}
          openMenu={openMenu}
        />
      )}
      {editor && data && <EventEditor target={editor} calendars={data.calendars} prefs={data.prefs} onClose={() => setEditor(null)} onSaved={done} />}
      {settingsOpen && data && (
        <CalendarsEditor
          calendars={data.calendars}
          prefs={data.prefs}
          onClose={() => setSettingsOpen(false)}
          onSaved={() => {
            setSettingsOpen(false);
            notify.info('Agenda atualizada.');
            reload();
          }}
        />
      )}
      {pendingMove && (
        <div className="sheet" role="dialog" aria-modal="true" aria-label="Mover evento que se repete" onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), setPendingMove(null), reload())}>
          <div className="sheet__body card event-editor__scope">
            <p>
              <strong>{pendingMove.event.title}</strong> se repete. Mover:
            </p>
            <div className="event-editor__scope-options">
              <Button autoFocus onClick={() => void applyMove(pendingMove, 'this')}>
                Só este
              </Button>
              <Button onClick={() => void applyMove(pendingMove, 'following')}>Este e os próximos</Button>
              <Button variant="primary" onClick={() => void applyMove(pendingMove, 'all')}>
                Todos
              </Button>
              <Button onClick={() => (setPendingMove(null), reload())}>Cancelar</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
