/** Lembretes e timers (a KIRA avisa na pílula na hora certa). */
import { AlarmClock, BellPlus, Repeat, Timer, X } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { Reminder, ReminderRepeat } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { EmptyState } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useChat } from '../chat/ChatProvider';

const dueFormatter = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

/** "AAAA-MM-DDTHH:MM" no fuso local, daqui a uma hora (valor inicial do campo). */
function inOneHour(): string {
  const date = new Date(Date.now() + 60 * 60 * 1000);
  date.setSeconds(0, 0);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

type RepeatChoice = 'none' | 'day' | 'weekdays' | 'week' | 'month';

const REPEAT_OPTIONS: { value: RepeatChoice; label: string }[] = [
  { value: 'none', label: 'Não repete' },
  { value: 'day', label: 'Todo dia' },
  { value: 'weekdays', label: 'Dias úteis (seg a sex)' },
  { value: 'week', label: 'Toda semana (mesmo dia)' },
  { value: 'month', label: 'Todo mês (mesmo dia)' },
];

/** Opção do formulário → repetição do Python (1 = segunda ... 7 = domingo). */
export function repeatFor(choice: RepeatChoice, when: string): ReminderRepeat | null {
  if (choice === 'day' || choice === 'month') return { every: choice };
  if (choice === 'weekdays') return { every: 'week', days: [1, 2, 3, 4, 5] };
  if (choice === 'week') {
    const weekday = new Date(when).getDay(); // 0 = domingo
    return { every: 'week', days: [weekday === 0 ? 7 : weekday] };
  }
  return null;
}

export function RemindersPanel() {
  const notify = useNotify();
  const { dataVersion } = useChat();
  const [items, setItems] = useState<Reminder[] | null>(null);
  const [text, setText] = useState('');
  const [when, setWhen] = useState(inOneHour);
  const [repeat, setRepeat] = useState<RepeatChoice>('none');

  const refresh = useCallback(
    () => bridge.remindersList().then(setItems).catch((error) => notify.error(errorMessage(error))),
    [notify],
  );

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => window.clearInterval(timer);
  }, [refresh, dataVersion]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim()) return;
    try {
      await bridge.reminderCreate(text, when, repeatFor(repeat, when));
      setText('');
      setRepeat('none');
      notify.info(repeat === 'none' ? 'Lembrete criado.' : 'Lembrete criado. Ele se repete até você cancelar.');
      await refresh();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const cancel = async (reminder: Reminder) => {
    try {
      await bridge.reminderCancel(reminder.id);
      await refresh();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  return (
    <div className="reminders">
      <form className="reminder-form card" onSubmit={(event) => void create(event)}>
        <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder="Do que devo te lembrar?" aria-label="Texto do lembrete" maxLength={300} />
        <input className="input reminder-form__when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} aria-label="Quando" />
        <select className="input input--compact reminder-form__repeat" value={repeat} onChange={(e) => setRepeat(e.target.value as RepeatChoice)} aria-label="Repetir">
          {REPEAT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <Button variant="primary" icon={BellPlus} type="submit" disabled={!text.trim()}>
          Criar
        </Button>
      </form>
      <p className="hint">
        Dica: peça no chat ("me lembra de ligar pro João amanhã às 9h", "todo dia útil às 9h, beber água") ou use a paleta: "timer 10 min café".
      </p>

      {items === null ? (
        <p className="muted">Carregando...</p>
      ) : items.length === 0 ? (
        <EmptyState icon={AlarmClock} title="Nenhum lembrete pendente" description="Quando chegar a hora, a KIRA avisa no topo da tela." />
      ) : (
        <ul className="reminder-list">
          {items.map((reminder) => (
            <li key={reminder.id} className="reminder card">
              <span className="reminder__icon">{reminder.kind === 'timer' ? <Timer size={15} aria-hidden /> : <AlarmClock size={15} aria-hidden />}</span>
              <div className="reminder__body">
                <span className="reminder__text">{reminder.text}</span>
                <span className="hint">
                  {reminder.status === 'fired' ? 'Agora' : dueFormatter.format(new Date(reminder.due))}
                  {reminder.repeat_label && (
                    <span className="reminder__repeat">
                      <Repeat size={11} aria-hidden /> {reminder.repeat_label}
                    </span>
                  )}
                </span>
              </div>
              <IconButton
                icon={X}
                label={reminder.repeat_label ? 'Cancelar lembrete (e as próximas vezes)' : 'Cancelar lembrete'}
                onClick={() => void cancel(reminder)}
                size={14}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
