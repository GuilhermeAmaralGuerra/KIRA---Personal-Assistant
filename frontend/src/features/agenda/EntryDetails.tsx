/**
 * Detalhes do que foi clicado na agenda: um evento (editar, duplicar, apagar) ou algo de outra
 * camada (abre o menu de onde veio: Rotinas, Lembretes, Tarefas ou o diário na Memória).
 */
import { Bell, CalendarDays, Copy, ExternalLink, MapPin, NotebookText, Pencil, Repeat, Trash2, X } from 'lucide-react';
import { useState, type CSSProperties } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { AgendaCalendar, EventScope } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import type { MenuId } from '../../island/menus';
import { useNotify } from '../../state/NotifyProvider';
import { requestMemoryFile } from '../memory/focus';
import { describeAlert, formatDayLong, formatSpan } from './calendar';
import { KINDS, entryColor, type Entry } from './shared';

const ITEM_MENUS: Partial<Record<string, { menu: MenuId; label: string }>> = {
  rotina: { menu: 'routines', label: 'Abrir Rotinas' },
  lembrete: { menu: 'notes', label: 'Abrir Lembretes' },
  tarefa: { menu: 'tasks', label: 'Abrir Tarefas' },
  diario: { menu: 'memory', label: 'Abrir o diário' },
};

export function EntryDetails({
  entry,
  calendars,
  onClose,
  onEdit,
  onChanged,
  openMenu,
}: {
  entry: Entry;
  calendars: AgendaCalendar[];
  onClose: () => void;
  onEdit: () => void;
  onChanged: (message: string) => void;
  openMenu: (menu: MenuId) => void;
}) {
  const notify = useNotify();
  const [deleting, setDeleting] = useState(false);
  const data = entry.data;
  const day = data.start.slice(0, 10);
  const color = entryColor(entry);

  const remove = async (scope: EventScope) => {
    if (entry.type !== 'event') return;
    try {
      await bridge.eventDelete(entry.data.event_id, scope, entry.data.occurrence);
      onChanged(scope === 'this' ? 'Esta vez foi apagada.' : scope === 'following' ? 'Esta e as próximas vezes foram apagadas.' : 'Evento apagado.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const duplicate = async () => {
    if (entry.type !== 'event') return;
    try {
      await bridge.eventDuplicate(entry.data.event_id);
      onChanged('Evento duplicado.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const Icon = entry.type === 'item' ? KINDS[entry.data.kind].icon : CalendarDays;
  const target = entry.type === 'item' ? ITEM_MENUS[entry.data.kind] : undefined;

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label="Detalhes" onClick={onClose} onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), onClose())}>
      <div className="sheet__body card entry-details" style={{ '--chip': color } as CSSProperties} onClick={(e) => e.stopPropagation()}>
        <header className="entry-details__header">
          <span className="entry-details__icon" aria-hidden>
            <Icon size={16} />
          </span>
          <div className="entry-details__title">
            <h3>{data.title}</h3>
            <p className="hint">
              {formatDayLong(day)} · {formatSpan(data)}
            </p>
          </div>
          <IconButton icon={X} label="Fechar" onClick={onClose} autoFocus />
        </header>

        {entry.type === 'event' ? (
          <ul className="entry-details__facts">
            <li>
              <span className="entry-details__swatch" aria-hidden /> {calendars.find((c) => c.id === entry.data.calendar)?.name ?? 'Agenda'}
            </li>
            {entry.data.recurrence_label && (
              <li>
                <Repeat size={13} aria-hidden /> {entry.data.recurrence_label}
              </li>
            )}
            {entry.data.location && (
              <li>
                <MapPin size={13} aria-hidden /> {entry.data.location}
              </li>
            )}
            {entry.data.alerts.length > 0 && (
              <li>
                <Bell size={13} aria-hidden /> {entry.data.alerts.map(describeAlert).join(', ')}
              </li>
            )}
            {entry.data.notes && (
              <li className="entry-details__notes">
                <NotebookText size={13} aria-hidden /> <span>{entry.data.notes}</span>
              </li>
            )}
          </ul>
        ) : (
          <ul className="entry-details__facts">
            <li>
              <span className="entry-details__swatch" aria-hidden /> {KINDS[entry.data.kind].label}
            </li>
            <li>{entry.data.detail}</li>
          </ul>
        )}

        {deleting && entry.type === 'event' ? (
          <div className="event-editor__scope">
            <p>{entry.data.recurring ? 'Este evento se repete. Apagar:' : 'Apagar este evento?'}</p>
            <div className="event-editor__scope-options">
              {entry.data.recurring ? (
                <>
                  <Button onClick={() => void remove('this')}>Só este</Button>
                  <Button onClick={() => void remove('following')}>Este e os próximos</Button>
                  <Button variant="danger" onClick={() => void remove('all')}>
                    Todos
                  </Button>
                </>
              ) : (
                <Button variant="danger" onClick={() => void remove('all')}>
                  Apagar
                </Button>
              )}
              <Button onClick={() => setDeleting(false)}>Cancelar</Button>
            </div>
          </div>
        ) : (
          <footer className="entry-details__actions">
            {entry.type === 'event' ? (
              <>
                <IconButton icon={Trash2} label="Apagar" onClick={() => setDeleting(true)} />
                <IconButton icon={Copy} label="Duplicar" onClick={() => void duplicate()} />
                <Button variant="primary" icon={Pencil} onClick={onEdit}>
                  Editar
                </Button>
              </>
            ) : (
              target && (
                <Button
                  variant="primary"
                  icon={ExternalLink}
                  onClick={() => {
                    if (entry.data.kind === 'diario' && entry.data.ref) requestMemoryFile(entry.data.ref);
                    onClose();
                    openMenu(target.menu);
                  }}
                >
                  {target.label}
                </Button>
              )
            )}
          </footer>
        )}
      </div>
    </div>
  );
}
