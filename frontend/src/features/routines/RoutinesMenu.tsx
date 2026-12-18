/**
 * Menu Rotinas: rotinas (o que a KIRA faz ao ouvir "bom dia" ou num horário), verificação periódica
 * (heartbeat) e o histórico do agendador. Tudo fica em dados/rotinas.json e dados/heartbeat.md na memória.
 */
import { CalendarClock, History, Pencil, Play, Plus, Radar } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { RoutineFull, RoutinesState, Settings } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented, Toggle } from '../../components/controls';
import { EmptyState, MenuHeader, Section, SettingRow } from '../../components/layout';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { useChat } from '../chat/ChatProvider';
import { HeartbeatPanel } from './HeartbeatPanel';
import { RoutineEditor } from './RoutineEditor';
import { RUN_STATUS, describeAgenda } from './schedule';

type Tab = 'routines' | 'heartbeat' | 'history';
const TABS: { value: Tab; label: string }[] = [
  { value: 'routines', label: 'Rotinas' },
  { value: 'heartbeat', label: 'Verificação periódica' },
  { value: 'history', label: 'Histórico' },
];

const CATCHUP_OPTIONS = [
  { value: 0, label: 'Não rodar depois' },
  { value: 1, label: 'Rodar se passou até 1 h' },
  { value: 2, label: 'Rodar se passou até 2 h' },
  { value: 6, label: 'Rodar se passou até 6 h' },
  { value: 12, label: 'Rodar se passou até 12 h' },
  { value: 24, label: 'Rodar se passou até 24 h' },
];

const whenFormatter = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
const formatWhen = (iso: string) => whenFormatter.format(new Date(iso));

/** null = lista; 'new' = criando; nome = editando essa rotina. */
type Editing = null | 'new' | string;

export function RoutinesMenu() {
  const { settings, update } = useSettings();
  const { memoryVersion, send, isReplying } = useChat();
  const { openMenu } = useIsland();
  const notify = useNotify();
  const { schedule } = settings;
  const [tab, setTab] = useState<Tab>('routines');
  const [state, setState] = useState<RoutinesState | null>(null);
  const [editing, setEditing] = useState<Editing>(null);

  const load = useCallback(() => {
    bridge
      .routinesFull()
      .then(setState)
      .catch((error) => notify.error(errorMessage(error)));
  }, [notify]);

  // A KIRA pode mudar as rotinas numa conversa: recarrega junto.
  useEffect(() => load(), [load, memoryVersion]);

  const saveSchedule = (patch: Partial<Settings['schedule']>) => void update({ schedule: patch });

  const toggleActive = async (routine: RoutineFull, ativa: boolean) => {
    if (!routine.agenda) return;
    try {
      await bridge.routineSchedule(routine.nome, { ...routine.agenda, ativa });
      load();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const runNow = (routine: RoutineFull) => {
    if (isReplying) {
      notify.info('A KIRA ainda está respondendo. Tente quando ela terminar.');
      return;
    }
    openMenu('chat');
    void send(`Execute a rotina "${routine.nome}".`);
  };

  const scheduled = state?.routines.filter((r) => r.agenda?.ativa) ?? [];
  const nextUp = scheduled.filter((r) => r.proxima).sort((a, b) => String(a.proxima).localeCompare(String(b.proxima)))[0];

  const current = editing && editing !== 'new' ? state?.routines.find((r) => r.nome === editing) ?? null : null;

  return (
    <div className="routines">
      <MenuHeader
        title="Rotinas"
        subtitle={
          state
            ? `${state.routines.length} ${state.routines.length === 1 ? 'rotina' : 'rotinas'} · ${scheduled.length} com horário${
                schedule.enabled && nextUp?.proxima ? ` · próxima: ${nextUp.nome}, ${formatWhen(nextUp.proxima)}` : ''
              }`
            : 'O que a KIRA faz sozinha ou quando você pede'
        }
        actions={
          <label className="memory__switch">
            <span>{schedule.enabled ? 'Horários ligados' : 'Horários desligados'}</span>
            <Toggle label="Rodar rotinas no horário" checked={schedule.enabled} onChange={(enabled) => saveSchedule({ enabled })} />
          </label>
        }
      />
      <div className="music__tabs">
        <Segmented label="Seção" value={tab} options={TABS} onChange={(value) => { setEditing(null); setTab(value); }} />
      </div>

      {tab === 'routines' &&
        (editing ? (
          <RoutineEditor
            key={editing}
            routine={current}
            onCancel={() => setEditing(null)}
            onSaved={(next) => {
              setState(next);
              setEditing(null);
            }}
          />
        ) : (
          <>
            {!schedule.enabled && (
              <p className="routines__off">
                <CalendarClock size={14} aria-hidden /> Os horários estão desligados: nenhuma rotina roda sozinha. Você ainda pode rodar pelo botão ▶ ou pedindo no chat.
              </p>
            )}
            <div className="routines__toolbar">
              <Button variant="primary" icon={Plus} onClick={() => setEditing('new')}>
                Nova rotina
              </Button>
              <label className="routines__catchup">
                <span className="hint">PC desligado no horário:</span>
                <select
                  className="input input--compact"
                  aria-label="Execuções perdidas"
                  value={schedule.catchup_hours}
                  onChange={(event) => saveSchedule({ catchup_hours: Number(event.target.value) })}
                >
                  {CATCHUP_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {state === null ? (
              <p className="muted">Carregando...</p>
            ) : state.routines.length === 0 ? (
              <EmptyState icon={CalendarClock} title="Nenhuma rotina ainda" description="Crie uma rotina, ou peça para a KIRA: “toda manhã às 8h me dê bom dia com a agenda”." />
            ) : (
              <div className="routine-grid">
                {state.routines.map((routine) => (
                  <RoutineCard
                    key={routine.nome}
                    routine={routine}
                    enabled={schedule.enabled}
                    onRun={() => runNow(routine)}
                    onEdit={() => setEditing(routine.nome)}
                    onToggle={(ativa) => void toggleActive(routine, ativa)}
                  />
                ))}
              </div>
            )}
          </>
        ))}

      {tab === 'heartbeat' && <HeartbeatPanel lastCheck={state?.heartbeat_at ?? null} />}

      {tab === 'history' && (
        <Section>
          {!state || state.history.length === 0 ? (
            <EmptyState icon={History} title="Nada rodou sozinho ainda" description="Quando uma rotina rodar no horário (ou for perdida com o PC desligado), aparece aqui." />
          ) : (
            <ul className="routine-history">
              {state.history.map((run) => (
                <li key={`${run.nome}-${run.em}`} className="routine-history__item">
                  <span className={cn('kira-dot', `kira-dot--${RUN_STATUS[run.status].tone}`)} aria-hidden />
                  <span className="routine-history__name">{run.nome}</span>
                  <span className="hint">marcada para {formatWhen(run.horario)}</span>
                  <span className={cn('routine-history__status', `routine-history__status--${RUN_STATUS[run.status].tone}`)}>{RUN_STATUS[run.status].label}</span>
                </li>
              ))}
            </ul>
          )}
          <SettingRow label="Verificação periódica" description={state?.heartbeat_at ? `Última: ${formatWhen(state.heartbeat_at)}` : 'Ainda não rodou (fica na aba Verificação periódica).'}>
            <Radar size={16} aria-hidden className="muted" />
          </SettingRow>
        </Section>
      )}
    </div>
  );
}

function RoutineCard({
  routine,
  enabled,
  onRun,
  onEdit,
  onToggle,
}: {
  routine: RoutineFull;
  enabled: boolean;
  onRun: () => void;
  onEdit: () => void;
  onToggle: (ativa: boolean) => void;
}) {
  const active = Boolean(routine.agenda?.ativa);
  return (
    <article className={cn('card routine-card', active && enabled && 'routine-card--scheduled')}>
      <header className="routine-card__header">
        <h3>{routine.nome}</h3>
        {routine.agenda && <Toggle label={`Rodar ${routine.nome} no horário`} checked={active} onChange={onToggle} />}
      </header>
      <p className="routine-card__when">
        <CalendarClock size={13} aria-hidden /> {describeAgenda(routine.agenda)}
        {active && enabled && routine.proxima && <span className="hint"> · próxima {formatWhen(routine.proxima)}</span>}
      </p>
      <ol className="routine-card__steps">
        {routine.passos.slice(0, 3).map((step) => (
          <li key={step}>{step}</li>
        ))}
        {routine.passos.length > 3 && <li className="hint">+ {routine.passos.length - 3} passos</li>}
      </ol>
      {routine.gatilhos.length > 0 && (
        <p className="routine-card__triggers hint">Diga: {routine.gatilhos.map((g) => `“${g}”`).join(', ')}</p>
      )}
      <footer className="routine-card__actions">
        <Button icon={Play} onClick={onRun}>
          Rodar agora
        </Button>
        <IconButton icon={Pencil} label={`Editar ${routine.nome}`} onClick={onEdit} />
      </footer>
    </article>
  );
}
