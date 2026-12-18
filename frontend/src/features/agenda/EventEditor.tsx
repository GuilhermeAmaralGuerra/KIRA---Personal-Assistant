/**
 * Criar ou editar um evento: título, agenda (cor), dia inteiro, início e fim, repetição (com fim),
 * local, anotações e alertas. Em eventos que se repetem, salvar e apagar perguntam o alcance.
 */
import { Bell, Copy, MapPin, Save, Trash2, X } from 'lucide-react';
import { useMemo, useState, type CSSProperties, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { AgendaCalendar, AgendaPrefs, EventFields, EventScope, Recurrence } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { useNotify } from '../../state/NotifyProvider';
import { WeekdayPicker } from '../routines/WeekdayPicker';
import { addDays, addMinutes, daysBetween, describeAlert, diffMinutes, weekday } from './calendar';

type Preset = 'none' | 'daily' | 'weekdays' | 'weekly' | 'monthly' | 'yearly' | 'custom';
type Ending = 'never' | 'until' | 'count';

const ALERT_OPTIONS = [0, 5, 10, 15, 30, 60, 120, 1440, 2880, 10080];
const UNIT_LABELS: Record<Recurrence['freq'], string> = { daily: 'dia(s)', weekly: 'semana(s)', monthly: 'mês(es)', yearly: 'ano(s)' };

export interface EditorTarget {
  /** Evento (série) sendo editado; null = novo. */
  eventId: string | null;
  /** Data da ocorrência clicada (eventos que se repetem). */
  occurrence: string | null;
  recurring: boolean;
  fields: EventFields;
}

function presetOf(rule: Recurrence | null): Preset {
  if (!rule) return 'none';
  if (rule.until || rule.count || rule.interval > 1) return 'custom';
  if (rule.freq === 'weekly') return (rule.days ?? []).join() === '1,2,3,4,5' ? 'weekdays' : (rule.days ?? []).length === 1 ? 'weekly' : 'custom';
  return rule.freq;
}

export function EventEditor({
  target,
  calendars,
  prefs,
  onClose,
  onSaved,
}: {
  target: EditorTarget;
  calendars: AgendaCalendar[];
  prefs: AgendaPrefs;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const notify = useNotify();
  const initial = target.fields;
  const [title, setTitle] = useState(initial.title);
  const [calendar, setCalendar] = useState(initial.calendar || calendars[0]?.id || '');
  const [allDay, setAllDay] = useState(initial.all_day);
  const [startDay, setStartDay] = useState(initial.start.slice(0, 10));
  const [startTime, setStartTime] = useState(initial.start.slice(11, 16) || '09:00');
  const [endDay, setEndDay] = useState(initial.end.slice(0, 10));
  const [endTime, setEndTime] = useState(initial.end.slice(11, 16) || '10:00');
  const [location, setLocation] = useState(initial.location);
  const [notes, setNotes] = useState(initial.notes);
  const [alerts, setAlerts] = useState<number[]>(initial.alerts);
  const [preset, setPreset] = useState<Preset>(presetOf(initial.recurrence));
  const [freq, setFreq] = useState<Recurrence['freq']>(initial.recurrence?.freq ?? 'weekly');
  const [interval, setInterval] = useState(initial.recurrence?.interval ?? 1);
  const [days, setDays] = useState<number[]>(initial.recurrence?.days ?? [weekday(initial.start) || 7]);
  const [ending, setEnding] = useState<Ending>(initial.recurrence?.until ? 'until' : initial.recurrence?.count ? 'count' : 'never');
  const [until, setUntil] = useState(initial.recurrence?.until ?? addDays(initial.start.slice(0, 10), 90));
  const [count, setCount] = useState(initial.recurrence?.count ?? 10);
  const [askScope, setAskScope] = useState<'save' | 'delete' | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [saving, setSaving] = useState(false);
  const isNew = target.eventId === null;

  const recurrence = useMemo((): Recurrence | null => {
    const startWeekday = weekday(startDay) || 7;
    switch (preset) {
      case 'none':
        return null;
      case 'daily':
      case 'monthly':
      case 'yearly':
        return { freq: preset, interval: 1 };
      case 'weekdays':
        return { freq: 'weekly', interval: 1, days: [1, 2, 3, 4, 5] };
      case 'weekly':
        return { freq: 'weekly', interval: 1, days: [startWeekday] };
      case 'custom': {
        const rule: Recurrence = { freq, interval: Math.max(1, Math.min(99, interval)) };
        if (freq === 'weekly') rule.days = days.length ? days : [startWeekday];
        if (ending === 'until') rule.until = until;
        if (ending === 'count') rule.count = Math.max(1, Math.min(999, count));
        return rule;
      }
    }
  }, [preset, freq, interval, days, ending, until, count, startDay]);

  const fields = (): EventFields => ({
    title: title.trim(),
    calendar,
    all_day: allDay,
    start: allDay ? startDay : `${startDay}T${startTime}`,
    end: allDay ? (endDay < startDay ? startDay : endDay) : `${endDay}T${endTime}`,
    location: location.trim(),
    notes: notes.trim(),
    alerts,
    recurrence,
  });

  /** Mudou o início: o fim anda junto (mesma duração). */
  const moveStart = (day: string, time: string) => {
    if (allDay) {
      const span = daysBetween(startDay, endDay);
      setEndDay(addDays(day, Math.max(0, span)));
    } else {
      const duration = Math.max(15, diffMinutes(`${startDay}T${startTime}`, `${endDay}T${endTime}`));
      const end = addMinutes(`${day}T${time}`, duration);
      setEndDay(end.slice(0, 10));
      setEndTime(end.slice(11, 16));
    }
    setStartDay(day);
    setStartTime(time);
  };

  const run = async (scope: EventScope) => {
    setSaving(true);
    try {
      if (isNew) {
        await bridge.eventCreate(fields());
        onSaved('Evento criado.');
      } else {
        await bridge.eventUpdate(target.eventId!, fields(), scope, target.occurrence);
        onSaved(scope === 'this' ? 'Só esta vez foi alterada.' : 'Evento salvo.');
      }
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
      setAskScope(null);
    }
  };

  const remove = async (scope: EventScope) => {
    try {
      await bridge.eventDelete(target.eventId!, scope, target.occurrence);
      onSaved(scope === 'this' ? 'Esta vez foi apagada.' : scope === 'following' ? 'Esta e as próximas vezes foram apagadas.' : 'Evento apagado.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    if (!isNew && target.recurring) setAskScope('save');
    else void run('all');
  };

  const duplicate = async () => {
    if (!target.eventId) return;
    try {
      await bridge.eventDuplicate(target.eventId);
      onSaved('Evento duplicado.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const color = calendars.find((c) => c.id === calendar)?.color ?? '#7c5cff';

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label={isNew ? 'Novo evento' : 'Editar evento'} onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), onClose())}>
      <form className="sheet__body card event-editor" onSubmit={submit} style={{ '--chip': color } as CSSProperties}>
        <header className="sheet__header">
          <h3>{isNew ? 'Novo evento' : 'Editar evento'}</h3>
          <IconButton icon={X} label="Fechar" onClick={onClose} />
        </header>

        <input className="input event-editor__title" value={title} maxLength={200} autoFocus placeholder="Título (ex.: Dentista)" aria-label="Título" onChange={(e) => setTitle(e.target.value)} />

        <div className="event-editor__row">
          <label className="field event-editor__calendar">
            <span className="field__label">Agenda</span>
            <select className="input input--compact" value={calendar} onChange={(e) => setCalendar(e.target.value)}>
              {calendars.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="event-editor__allday">
            <span>Dia inteiro</span>
            <Toggle label="Dia inteiro" checked={allDay} onChange={setAllDay} />
          </label>
        </div>

        <div className="event-editor__when">
          <label className="field">
            <span className="field__label">Início</span>
            <span className="event-editor__pair">
              <input className="input input--compact" type="date" value={startDay} required onChange={(e) => e.target.value && moveStart(e.target.value, startTime)} />
              {!allDay && <input className="input input--compact" type="time" value={startTime} required onChange={(e) => e.target.value && moveStart(startDay, e.target.value)} />}
            </span>
          </label>
          <label className="field">
            <span className="field__label">Fim</span>
            <span className="event-editor__pair">
              <input className="input input--compact" type="date" value={endDay} min={startDay} required onChange={(e) => e.target.value && setEndDay(e.target.value)} />
              {!allDay && <input className="input input--compact" type="time" value={endTime} required onChange={(e) => e.target.value && setEndTime(e.target.value)} />}
            </span>
          </label>
        </div>

        <label className="field">
          <span className="field__label">Repetir</span>
          <select className="input input--compact" value={preset} onChange={(e) => setPreset(e.target.value as Preset)}>
            <option value="none">Não repete</option>
            <option value="daily">Todo dia</option>
            <option value="weekdays">Dias úteis (seg a sex)</option>
            <option value="weekly">Toda semana</option>
            <option value="monthly">Todo mês (dia {Number(startDay.slice(8))})</option>
            <option value="yearly">Todo ano</option>
            <option value="custom">Personalizar…</option>
          </select>
        </label>
        {preset === 'custom' && (
          <div className="event-editor__custom">
            <div className="event-editor__pair">
              <span className="hint">A cada</span>
              <input className="input input--compact event-editor__number" type="number" min={1} max={99} value={interval} onChange={(e) => setInterval(Number(e.target.value) || 1)} />
              <select className="input input--compact" value={freq} onChange={(e) => setFreq(e.target.value as Recurrence['freq'])}>
                {(Object.keys(UNIT_LABELS) as Recurrence['freq'][]).map((key) => (
                  <option key={key} value={key}>
                    {UNIT_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>
            {freq === 'weekly' && <WeekdayPicker days={days} onChange={setDays} label="Dias da semana" />}
            <div className="event-editor__pair">
              <span className="hint">Termina</span>
              <select className="input input--compact" value={ending} onChange={(e) => setEnding(e.target.value as Ending)}>
                <option value="never">Nunca</option>
                <option value="until">Em uma data</option>
                <option value="count">Depois de algumas vezes</option>
              </select>
              {ending === 'until' && <input className="input input--compact" type="date" value={until} min={startDay} onChange={(e) => setUntil(e.target.value)} />}
              {ending === 'count' && (
                <>
                  <input className="input input--compact event-editor__number" type="number" min={1} max={999} value={count} onChange={(e) => setCount(Number(e.target.value) || 1)} />
                  <span className="hint">vezes</span>
                </>
              )}
            </div>
          </div>
        )}

        <label className="field">
          <span className="field__label">
            <MapPin size={12} aria-hidden /> Local
          </span>
          <input className="input" value={location} maxLength={200} placeholder="Opcional" onChange={(e) => setLocation(e.target.value)} />
        </label>

        <div className="field">
          <span className="field__label">
            <Bell size={12} aria-hidden /> Alertas
          </span>
          <div className="event-editor__alerts">
            {alerts.map((minutes) => (
              <span key={minutes} className="chip chip--removable">
                {describeAlert(minutes)}
                <button type="button" aria-label={`Tirar alerta ${describeAlert(minutes)}`} onClick={() => setAlerts(alerts.filter((m) => m !== minutes))}>
                  <X size={11} />
                </button>
              </span>
            ))}
            {alerts.length < 5 && (
              <select
                className="input input--compact event-editor__add-alert"
                value=""
                aria-label="Adicionar alerta"
                onChange={(e) => {
                  const minutes = Number(e.target.value);
                  if (e.target.value !== '' && !alerts.includes(minutes)) setAlerts([...alerts, minutes].sort((a, b) => a - b));
                }}
              >
                <option value="">+ Alerta</option>
                {ALERT_OPTIONS.filter((m) => !alerts.includes(m)).map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {describeAlert(minutes)}
                  </option>
                ))}
              </select>
            )}
            {alerts.length === 0 && <span className="hint">Sem alerta</span>}
          </div>
        </div>

        <label className="field">
          <span className="field__label">Anotações</span>
          <textarea className="input sheet__notes" value={notes} maxLength={4000} rows={3} onChange={(e) => setNotes(e.target.value)} />
        </label>

        {askScope ? (
          <div className="event-editor__scope">
            <p>{askScope === 'save' ? 'Este evento se repete. Salvar a mudança em:' : 'Este evento se repete. Apagar:'}</p>
            <div className="event-editor__scope-options">
              <Button onClick={() => (askScope === 'save' ? void run('this') : void remove('this'))}>Só este</Button>
              <Button onClick={() => (askScope === 'save' ? void run('following') : void remove('following'))}>Este e os próximos</Button>
              <Button variant={askScope === 'delete' ? 'danger' : 'primary'} onClick={() => (askScope === 'save' ? void run('all') : void remove('all'))}>
                Todos
              </Button>
              <Button onClick={() => setAskScope(null)}>Cancelar</Button>
            </div>
          </div>
        ) : (
          <footer className="routine-editor__footer">
            {!isNew && (
              <div className="memory__danger">
                {confirmDelete ? (
                  <div className="inline-confirm">
                    <Button onClick={() => setConfirmDelete(false)}>Cancelar</Button>
                    <Button variant="danger" onClick={() => void remove('all')}>
                      Apagar
                    </Button>
                  </div>
                ) : (
                  <IconButton icon={Trash2} label="Apagar evento" onClick={() => (target.recurring ? setAskScope('delete') : setConfirmDelete(true))} />
                )}
                <IconButton icon={Copy} label="Duplicar evento" onClick={() => void duplicate()} />
              </div>
            )}
            <div className="routine-editor__save">
              <Button onClick={onClose}>Cancelar</Button>
              <Button type="submit" variant="primary" icon={Save} disabled={saving || !title.trim()}>
                {isNew ? 'Criar' : 'Salvar'}
              </Button>
            </div>
          </footer>
        )}
        {prefs.default_alert >= 0 && isNew && alerts.length > 0 && <p className="hint event-editor__tip">O aviso aparece na KIRA e nas notificações do Windows.</p>}
      </form>
    </div>
  );
}
