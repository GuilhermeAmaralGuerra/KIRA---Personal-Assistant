/** Rotinas no horário, execuções perdidas e verificação periódica (heartbeat). */
import { CalendarClock } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { Routine, RoutineAgenda, Settings } from '../../bridge/types';
import { Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { useChat } from '../chat/ChatProvider';

/** 1 = segunda ... 7 = domingo (como no Python). */
const WEEKDAYS = [
  { day: 1, short: 'S', name: 'segunda' },
  { day: 2, short: 'T', name: 'terça' },
  { day: 3, short: 'Q', name: 'quarta' },
  { day: 4, short: 'Q', name: 'quinta' },
  { day: 5, short: 'S', name: 'sexta' },
  { day: 6, short: 'S', name: 'sábado' },
  { day: 7, short: 'D', name: 'domingo' },
];
const EVERY_DAY = [1, 2, 3, 4, 5, 6, 7];

const CATCHUP_OPTIONS = [
  { value: 0, label: 'Não rodar depois' },
  { value: 1, label: 'Rodar se passou até 1 h' },
  { value: 2, label: 'Rodar se passou até 2 h' },
  { value: 6, label: 'Rodar se passou até 6 h' },
  { value: 12, label: 'Rodar se passou até 12 h' },
  { value: 24, label: 'Rodar se passou até 24 h' },
];

const HEARTBEAT_OPTIONS = [15, 30, 60, 120, 240];

const nextFormatter = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

export function ScheduleSettings() {
  const { settings, update } = useSettings();
  const { memoryVersion } = useChat();
  const notify = useNotify();
  const { schedule } = settings;
  const [routines, setRoutines] = useState<Routine[] | null>(null);

  const load = useCallback(() => {
    bridge.routines().then(setRoutines).catch(() => setRoutines([]));
  }, []);

  // A KIRA pode mudar dados/rotinas.json numa conversa: recarrega junto.
  useEffect(() => load(), [load, memoryVersion]);

  const save = (patch: Partial<Settings['schedule']>) => void update({ schedule: patch });

  const setAgenda = (routine: Routine, agenda: RoutineAgenda | null) => {
    // Mostra na hora; o Python confirma (e calcula a próxima vez).
    setRoutines((current) => current?.map((r) => (r.nome === routine.nome ? { ...r, agenda } : r)) ?? current);
    bridge
      .routineSchedule(routine.nome, agenda)
      .then(setRoutines)
      .catch((error) => {
        notify.error(errorMessage(error));
        load();
      });
  };

  return (
    <Section title="Rotinas e agendamentos">
      <SettingRow
        label="Rodar rotinas no horário"
        description="Rotinas com horário rodam sozinhas e aparecem na conversa (ex.: “Rotina: Resumo da noite”). Cada vez usa o limite do seu plano."
      >
        <Toggle label="Rodar rotinas no horário" checked={schedule.enabled} onChange={(enabled) => save({ enabled })} />
      </SettingRow>
      <SettingRow label="Se o PC estava desligado no horário" description="Ao abrir a KIRA, ela roda a rotina perdida uma vez só (nunca várias acumuladas).">
        <select
          className="input input--compact"
          aria-label="Execuções perdidas"
          value={schedule.catchup_hours}
          onChange={(event) => save({ catchup_hours: Number(event.target.value) })}
        >
          {CATCHUP_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </SettingRow>

      <div className={cn('routine-schedules', !schedule.enabled && 'routine-schedules--off')}>
        {routines === null ? (
          <p className="hint">Carregando...</p>
        ) : routines.length === 0 ? (
          <p className="hint">Nenhuma rotina. Crie em Memória → dados/rotinas.json ou peça para a KIRA.</p>
        ) : (
          routines.map((routine) => <RoutineRow key={routine.nome} routine={routine} onChange={(agenda) => setAgenda(routine, agenda)} />)
        )}
      </div>

      <SettingRow
        label="Verificação periódica (heartbeat)"
        description="De tempos em tempos a KIRA confere a lista em Memória → dados/heartbeat.md e só aparece se houver algo importante. Desligada por padrão: cada verificação usa o limite do plano. Não roda no horário de dormir."
      >
        <div className="inline-confirm">
          {schedule.heartbeat_enabled && (
            <select
              className="input input--compact"
              aria-label="Intervalo da verificação"
              value={schedule.heartbeat_minutes}
              onChange={(event) => save({ heartbeat_minutes: Number(event.target.value) })}
            >
              {HEARTBEAT_OPTIONS.map((minutes) => (
                <option key={minutes} value={minutes}>
                  a cada {minutes < 60 ? `${minutes} min` : `${minutes / 60} h`}
                </option>
              ))}
            </select>
          )}
          <Toggle label="Verificação periódica" checked={schedule.heartbeat_enabled} onChange={(heartbeat_enabled) => save({ heartbeat_enabled })} />
        </div>
      </SettingRow>
    </Section>
  );
}

function RoutineRow({ routine, onChange }: { routine: Routine; onChange: (agenda: RoutineAgenda | null) => void }) {
  const { agenda } = routine;
  const on = Boolean(agenda?.ativa);
  const toggleDay = (day: number) => {
    if (!agenda) return;
    const days = agenda.dias.includes(day) ? agenda.dias.filter((d) => d !== day) : [...agenda.dias, day].sort((a, b) => a - b);
    if (days.length) onChange({ ...agenda, dias: days });
  };

  return (
    <div className={cn('routine-schedule', !on && 'routine-schedule--off')}>
      <div className="routine-schedule__name">
        <CalendarClock size={14} aria-hidden />
        <span>{routine.nome}</span>
        <span className="hint">
          {on
            ? routine.proxima
              ? `próxima: ${nextFormatter.format(new Date(routine.proxima))}`
              : `todo ${agenda?.hora}`
            : agenda
              ? 'horário desligado'
              : 'sem horário'}
        </span>
      </div>
      {agenda && (
        <div className="routine-schedule__when">
          <input
            type="time"
            className="input input--time"
            aria-label={`Horário de ${routine.nome}`}
            value={agenda.hora}
            onChange={(event) => event.target.value && onChange({ ...agenda, hora: event.target.value })}
          />
          <div className="weekday-picker" role="group" aria-label={`Dias de ${routine.nome}`}>
            {WEEKDAYS.map(({ day, short, name }) => (
              <button
                key={day}
                type="button"
                className={cn('weekday-picker__day', agenda.dias.includes(day) && 'weekday-picker__day--on')}
                aria-pressed={agenda.dias.includes(day)}
                aria-label={name}
                title={name}
                onClick={() => toggleDay(day)}
              >
                {short}
              </button>
            ))}
          </div>
        </div>
      )}
      <Toggle
        label={`Rodar ${routine.nome} no horário`}
        checked={on}
        onChange={(checked) => onChange(agenda ? { ...agenda, ativa: checked } : { hora: '08:00', dias: EVERY_DAY, ativa: checked })}
      />
    </div>
  );
}
