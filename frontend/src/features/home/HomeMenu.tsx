import { AlarmClock, ArrowRight, CalendarDays, Cpu, Globe, LogIn, MemoryStick, Music2, Play, Sparkles, SquareKanban, StickyNote } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';

import { bridge } from '../../bridge/api';
import type { AgendaOccurrence, Board, Note, Reminder, Routine } from '../../bridge/types';
import { Button } from '../../components/Button';
import { Kira } from '../../components/Kira';
import { Meter } from '../../components/layout';
import { useClock } from '../../hooks/useClock';
import { AFTER_TRANSITION_MS, usePolling } from '../../hooks/usePolling';
import { useIsland } from '../../island/IslandProvider';
import type { MenuId } from '../../island/menus';
import { useSettings } from '../../state/SettingsProvider';
import { formatLongDate, formatTime, greetingFor } from '../../utils/format';
import { addDays, todayKey } from '../agenda/calendar';
import { useChat } from '../chat/ChatProvider';
import { MiniPlayer } from '../music/MiniPlayer';
import { Onboarding } from './Onboarding';
import { useActiveMedia } from '../music/useActiveMedia';
import { useKiraBrowser } from '../settings/useKiraBrowser';

export function HomeMenu() {
  const { settings, app } = useSettings();
  const { openMenu } = useIsland();
  const media = useActiveMedia();
  const now = useClock(true);
  const stats = usePolling(() => bridge.getSystemStats(), 3000).data;
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [reminders, setReminders] = useState<Reminder[] | null>(null);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [board, setBoard] = useState<Board | null>(null);
  const [agenda, setAgenda] = useState<AgendaOccurrence[] | null>(null);
  // Pendentes (fora das colunas concluídas), as de prioridade alta primeiro.
  const pendingTasks = (board?.tasks ?? [])
    .filter((task) => !board?.columns.find((c) => c.id === task.column)?.done)
    .sort((a, b) => Number(b.priority === 'alta') - Number(a.priority === 'alta'));
  const { send, mood, isReplying, dataVersion } = useChat();
  const { status: browser, openLogin } = useKiraBrowser();
  const accountSites = settings.ai.browser_account_sites;

  useEffect(() => {
    // Depois da animação de abertura, para não disputar o processador com ela.
    const timer = window.setTimeout(() => {
      bridge.listNotes().then(setNotes).catch(() => setNotes([]));
      bridge.remindersList().then(setReminders).catch(() => setReminders([]));
      bridge.routines().then(setRoutines).catch(() => setRoutines([]));
      bridge.boardGet().then(setBoard).catch(() => setBoard({ columns: [], tasks: [] }));
      // Hoje e amanhã (das agendas visíveis), para o cartão Agenda.
      const today = todayKey();
      bridge
        .agendaGet(today, addDays(today, 1))
        .then((data) => setAgenda(data.events.filter((e) => data.calendars.find((c) => c.id === e.calendar)?.visible !== false)))
        .catch(() => setAgenda([]));
    }, AFTER_TRANSITION_MS);
    return () => window.clearTimeout(timer);
  }, [dataVersion]);

  const runRoutine = (routine: Routine) => {
    openMenu('chat');
    if (!isReplying) void send(`Execute a rotina "${routine.nome}".`);
  };

  const { user } = settings;
  // O que ainda vai acontecer (eventos de hoje que já terminaram saem da lista).
  const nowMoment = `${todayKey()}T${now.toTimeString().slice(0, 5)}`;
  const upcomingEvents = (agenda ?? []).filter((event) => (event.all_day ? event.end >= todayKey() : event.end > nowMoment));

  return (
    <div className="home">
      {!user.onboarded && <Onboarding />}
      <section className="home__hero">
        <Kira size={76} animated greet="tilt" mood={mood} />
        <div>
          <p className="home__greeting">
            {greetingFor(now)}
            {user.name ? `, ${user.name}` : ''}!
          </p>
          <p className="home__date">
            {formatLongDate(now)} · <span className="home__clock">{formatTime(now, true)}</span>
          </p>
        </div>
      </section>

      <div className="home__grid">
        <HomeCard icon={Sparkles} title={`Falar com a ${app.assistant_name}`} target="chat" onOpen={openMenu}>
          <p className="muted">Pergunte algo ou peça uma tarefa.</p>
        </HomeCard>

        <HomeCard icon={Music2} title="Tocando agora" target="music" onOpen={openMenu}>
          {media ? (
            <MiniPlayer layout="stacked" />
          ) : (
            <p className="muted">Nada tocando. Dê play no Spotify, no YouTube Music ou nos seus arquivos.</p>
          )}
        </HomeCard>

        <HomeCard icon={Cpu} title="Sistema" target="system" onOpen={openMenu}>
          {stats ? (
            <div className="home__stats">
              <StatLine icon={Cpu} label="CPU" value={stats.cpu.percent} />
              <StatLine icon={MemoryStick} label="RAM" value={stats.memory.percent} />
            </div>
          ) : (
            <p className="muted">Carregando...</p>
          )}
        </HomeCard>

        <HomeCard icon={AlarmClock} title="Próximos lembretes" target="notes" onOpen={openMenu}>
          {reminders === null ? (
            <p className="muted">Carregando...</p>
          ) : reminders.length === 0 ? (
            <p className="muted">Nada marcado. Peça: “me lembra de ... às 15h”.</p>
          ) : (
            <ul className="home__reminders">
              {reminders.slice(0, 3).map((reminder) => (
                <li key={reminder.id}>
                  <span className="home__reminder-time">{new Date(reminder.due).toLocaleString('pt-BR', { weekday: 'short', hour: '2-digit', minute: '2-digit' })}</span>
                  <span className="home__reminder-text">{reminder.text}</span>
                </li>
              ))}
            </ul>
          )}
        </HomeCard>

        <HomeCard icon={CalendarDays} title="Agenda" target="agenda" onOpen={openMenu}>
          {agenda === null ? (
            <p className="muted">Carregando...</p>
          ) : upcomingEvents.length === 0 ? (
            <p className="muted">Nada marcado para hoje e amanhã. Peça: “marca dentista sexta às 15h”.</p>
          ) : (
            <ul className="home__reminders">
              {upcomingEvents.slice(0, 3).map((event) => (
                <li key={event.id}>
                  <span className="home__reminder-time">
                    {event.start.slice(0, 10) === todayKey() ? 'Hoje' : 'Amanhã'} {event.all_day ? '' : event.start.slice(11, 16)}
                  </span>
                  <span className="home__reminder-text">{event.title}</span>
                </li>
              ))}
            </ul>
          )}
        </HomeCard>

        <HomeCard icon={SquareKanban} title="Tarefas" target="tasks" onOpen={openMenu}>
          {board === null ? (
            <p className="muted">Carregando...</p>
          ) : pendingTasks.length === 0 ? (
            <p className="muted">Nada pendente. Crie no menu Tarefas ou peça: “põe ‘revisar contrato’ em planejamento”.</p>
          ) : (
            <ul className="home__reminders">
              {pendingTasks.slice(0, 3).map((task) => (
                <li key={task.id}>
                  <span className="home__reminder-time">{board.columns.find((c) => c.id === task.column)?.name}</span>
                  <span className="home__reminder-text">{task.title}</span>
                </li>
              ))}
            </ul>
          )}
        </HomeCard>

        <HomeCard icon={Play} title="Rotinas" target="routines" onOpen={openMenu}>
          {routines.length === 0 ? (
            <p className="muted">Crie rotinas no menu Rotinas (ou peça para a KIRA).</p>
          ) : (
            <div className="chips">
              {routines.map((routine) => (
                <button
                  key={routine.nome}
                  type="button"
                  className="chip"
                  onClick={() => runRoutine(routine)}
                  title={`${routine.passos} passos${routine.agenda?.ativa ? ` · roda sozinha às ${routine.agenda.hora}` : ''}`}
                >
                  <Play size={11} aria-hidden /> {routine.nome}
                  {routine.agenda?.ativa && <span className="chip__meta">{routine.agenda.hora}</span>}
                </button>
              ))}
            </div>
          )}
        </HomeCard>

        <HomeCard icon={Globe} title={`Navegador da ${app.assistant_name}`} target="settings" onOpen={openMenu}>
          <p className="muted">
            {accountSites.length
              ? `Logada em ${accountSites.slice(0, 3).join(', ')}${accountSites.length > 3 ? '…' : ''}. Ela pede sua permissão antes de usar.`
              : 'Entre nas suas contas (YouTube Music, Gmail...) para a KIRA usar, sempre com a sua permissão.'}
          </p>
          <div>
            <Button icon={LogIn} disabled={!browser?.available || browser.login_open} onClick={openLogin}>
              {browser?.login_open ? 'Janela aberta' : 'Fazer login'}
            </Button>
          </div>
        </HomeCard>

        <HomeCard icon={StickyNote} title="Notas" target="notes" onOpen={openMenu}>
          {notes === null ? (
            <p className="muted">Carregando...</p>
          ) : notes.length === 0 ? (
            <p className="muted">Nenhuma nota ainda.</p>
          ) : (
            <p className="home__note">{notes[0].text}</p>
          )}
        </HomeCard>
      </div>
    </div>
  );
}

interface HomeCardProps {
  icon: typeof Sparkles;
  title: string;
  target: MenuId;
  onOpen: (menu: MenuId) => void;
  children: ReactNode;
}

function HomeCard({ icon: Icon, title, target, onOpen, children }: HomeCardProps) {
  return (
    <article className="card home-card">
      <header className="home-card__header">
        <span className="home-card__icon">
          <Icon size={15} aria-hidden />
        </span>
        <h2>{title}</h2>
        <button type="button" className="home-card__open" onClick={() => onOpen(target)} aria-label={`Abrir ${title}`}>
          <ArrowRight size={15} aria-hidden />
        </button>
      </header>
      {children}
    </article>
  );
}

function StatLine({ icon: Icon, label, value }: { icon: typeof Cpu; label: string; value: number }) {
  return (
    <div className="stat-line">
      <Icon size={14} aria-hidden />
      <span className="stat-line__label">{label}</span>
      <Meter value={value} label={label} />
      <span className="stat-line__value">{Math.round(value)}%</span>
    </div>
  );
}
