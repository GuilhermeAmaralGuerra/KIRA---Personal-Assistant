/** Agendas (nome, cor, mostrar) e preferências da agenda (início da semana, duração, alerta, expediente). */
import { Eye, EyeOff, Plus, Save, Trash2, X } from 'lucide-react';
import { useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { AgendaCalendar, AgendaPrefs } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented } from '../../components/controls';
import { useNotify } from '../../state/NotifyProvider';
import { describeAlert } from './calendar';

const COLORS = ['#7c5cff', '#3b82f6', '#22c55e', '#ec4899', '#f59e0b', '#ef4444', '#14b8a6', '#a855f7', '#64748b'];
const DURATIONS = [15, 30, 45, 60, 90, 120];
const ALERTS = [-1, 0, 5, 10, 15, 30, 60, 1440];

type Draft = Partial<AgendaCalendar> & { key: string; name: string; color: string; visible: boolean };

export function CalendarsEditor({ calendars, prefs, onClose, onSaved }: { calendars: AgendaCalendar[]; prefs: AgendaPrefs; onClose: () => void; onSaved: () => void }) {
  const notify = useNotify();
  const [drafts, setDrafts] = useState<Draft[]>(calendars.map((c) => ({ ...c, key: c.id })));
  const [weekStart, setWeekStart] = useState<'0' | '1'>(String(prefs.week_start) as '0' | '1');
  const [duration, setDuration] = useState(prefs.default_duration);
  const [alert, setAlert] = useState(prefs.default_alert);
  const [workStart, setWorkStart] = useState(prefs.work_start);
  const [workEnd, setWorkEnd] = useState(prefs.work_end);
  const [saving, setSaving] = useState(false);

  const change = (key: string, patch: Partial<Draft>) => setDrafts((list) => list.map((d) => (d.key === key ? { ...d, ...patch } : d)));

  const save = async () => {
    setSaving(true);
    try {
      await bridge.calendarsSave(drafts.map(({ key: _key, ...calendar }) => calendar));
      await bridge.agendaPrefs({ week_start: weekStart === '1' ? 1 : 0, default_duration: duration, default_alert: alert, work_start: workStart, work_end: workEnd });
      onSaved();
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label="Agendas e preferências" onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), onClose())}>
      <div className="sheet__body card">
        <header className="sheet__header">
          <h3>Agendas e preferências</h3>
          <IconButton icon={X} label="Fechar" onClick={onClose} />
        </header>
        <p className="hint">Cada agenda tem uma cor. Ao apagar uma agenda, os eventos dela vão para a primeira da lista.</p>
        <ul className="columns-editor">
          {drafts.map((draft) => (
            <li key={draft.key} className="columns-editor__row calendars-editor__row">
              <label className="calendars-editor__color" style={{ background: draft.color }} title="Cor">
                <input type="color" value={draft.color} aria-label={`Cor de ${draft.name}`} onChange={(e) => change(draft.key, { color: e.target.value })} />
              </label>
              <input className="input input--compact" value={draft.name} maxLength={40} aria-label="Nome da agenda" onChange={(e) => change(draft.key, { name: e.target.value })} />
              <IconButton icon={draft.visible ? Eye : EyeOff} label={draft.visible ? 'Esconder da agenda' : 'Mostrar na agenda'} active={draft.visible} onClick={() => change(draft.key, { visible: !draft.visible })} />
              <IconButton icon={Trash2} label={`Apagar ${draft.name}`} disabled={drafts.length <= 1} onClick={() => setDrafts((list) => list.filter((d) => d.key !== draft.key))} />
            </li>
          ))}
        </ul>
        <Button
          icon={Plus}
          disabled={drafts.length >= 20}
          onClick={() => setDrafts((list) => [...list, { key: crypto.randomUUID(), name: `Agenda ${list.length + 1}`, color: COLORS[list.length % COLORS.length], visible: true }])}
        >
          Nova agenda
        </Button>

        <div className="calendars-editor__prefs">
          <div className="field">
            <span className="field__label">A semana começa no</span>
            <Segmented label="Início da semana" value={weekStart} options={[{ value: '0', label: 'Domingo' }, { value: '1', label: 'Segunda' }]} onChange={setWeekStart} />
          </div>
          <div className="sheet__row">
            <label className="field">
              <span className="field__label">Duração padrão</span>
              <select className="input input--compact" value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                {DURATIONS.map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {minutes < 60 ? `${minutes} min` : `${minutes / 60} h`}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field__label">Alerta padrão</span>
              <select className="input input--compact" value={alert} onChange={(e) => setAlert(Number(e.target.value))}>
                {ALERTS.map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {minutes < 0 ? 'Sem alerta' : describeAlert(minutes)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="sheet__row">
            <label className="field">
              <span className="field__label">Expediente começa</span>
              <input className="input input--compact" type="time" value={workStart} onChange={(e) => e.target.value && setWorkStart(e.target.value)} />
            </label>
            <label className="field">
              <span className="field__label">Expediente termina</span>
              <input className="input input--compact" type="time" value={workEnd} onChange={(e) => e.target.value && setWorkEnd(e.target.value)} />
            </label>
          </div>
        </div>

        <footer className="routine-editor__footer">
          <span />
          <div className="routine-editor__save">
            <Button onClick={onClose}>Cancelar</Button>
            <Button variant="primary" icon={Save} disabled={saving || drafts.some((d) => !d.name.trim())} onClick={() => void save()}>
              Salvar
            </Button>
          </div>
        </footer>
      </div>
    </div>
  );
}
