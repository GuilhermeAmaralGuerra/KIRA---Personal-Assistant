import { AlarmClock, Check, Maximize2, Moon, PanelTop, SendHorizontal, TimerReset, Zap } from 'lucide-react';
import { useState, type FormEvent } from 'react';

import { bridge, errorMessage } from '../bridge/api';
import { Button, IconButton } from '../components/Button';
import { Kira } from '../components/Kira';
import { useChat } from '../features/chat/ChatProvider';
import { MiniPlayer } from '../features/music/MiniPlayer';
import { useClock } from '../hooks/useClock';
import { useNotify } from '../state/NotifyProvider';
import { useSettings } from '../state/SettingsProvider';
import { formatLongDate, formatTime, greetingFor } from '../utils/format';
import { useIsland } from './IslandProvider';
import { MENUS } from './menus';

/** Adiar um lembrete que disparou. */
const SNOOZE_OPTIONS = [
  { minutes: 5, label: '5 min' },
  { minutes: 15, label: '15 min' },
  { minutes: 60, label: '1 h' },
];

/** Visão expandida ao passar o mouse: saudação, resposta rápida, atalhos para os menus e player. */
export function PeekView() {
  const { settings, app } = useSettings();
  const { openMenu, toggleFullscreen, alerts, resolveAlert, sleep } = useIsland();
  const { mood, send, isReplying } = useChat();
  const notify = useNotify();
  const { user } = settings;
  const now = useClock(user.show_seconds);
  const [draft, setDraft] = useState('');
  const alert = alerts[0];

  // Comando rápido roda na hora (sem gastar o plano); o resto vira pergunta no chat.
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setDraft('');
    try {
      const preview = await bridge.quickPreview(text);
      if (preview) {
        const result = await bridge.quickRun(text);
        notify.info(result.summary ? `${result.description}: ${result.summary}` : result.description);
        return;
      }
    } catch (error) {
      notify.error(errorMessage(error));
      return;
    }
    openMenu('chat');
    if (isReplying) notify.info('A KIRA ainda está respondendo. Mande quando ela terminar.');
    else void send(text);
  };

  return (
    <div className="peek view-enter">
      {alert ? (
        <div className="peek__alert" role="alert">
          <Kira size={48} animated mood="alert" />
          <div className="peek__alert-text">
            <p className="peek__alert-kind">
              <AlarmClock size={13} aria-hidden /> {alert.kind === 'timer' ? 'Timer' : 'Lembrete'}
              {alert.late ? ' (atrasado)' : ''} · {formatTime(new Date(alert.due), false)}
              {alerts.length > 1 ? ` · +${alerts.length - 1}` : ''}
            </p>
            <p className="peek__alert-title">{alert.text}</p>
          </div>
          <div className="peek__alert-actions" role="group" aria-label="Adiar ou concluir">
            {SNOOZE_OPTIONS.map(({ minutes, label }, index) => (
              <Button
                key={minutes}
                icon={index === 0 ? TimerReset : undefined}
                onClick={() => resolveAlert(alert, 'snooze', minutes)}
                title={`Adiar ${label}`}
              >
                {label}
              </Button>
            ))}
            <Button variant="primary" icon={Check} onClick={() => resolveAlert(alert, 'done')}>
              Concluir
            </Button>
          </div>
        </div>
      ) : (
        <div className="peek__top">
          <div className="peek__greeting">
            <Kira size={48} animated greet="tilt" mood={mood} />
            <div>
              <p className="peek__hello">
                {greetingFor(now)}
                {user.name && `, ${user.name}`}
              </p>
              <p className="peek__date">{formatLongDate(now)}</p>
            </div>
          </div>
          <MiniPlayer />
          <div className="peek__right">
            <span className="peek__clock">{formatTime(now, user.show_seconds)}</span>
            <IconButton icon={PanelTop} label="Abrir painel" onClick={() => openMenu('home')} />
            <IconButton icon={Maximize2} label="Tela cheia" onClick={() => { openMenu('home'); toggleFullscreen(); }} />
            <IconButton icon={Moon} label="Dormir (modo dormir)" onClick={() => sleep()} />
          </div>
        </div>
      )}

      <form className="peek__ask" onSubmit={(event) => void submit(event)}>
        <Zap size={14} aria-hidden />
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={`Pergunte à ${app.assistant_name} ou mande um comando: "pausar", "volume 30", "abrir spotify"...`}
          aria-label={`Pergunte à ${app.assistant_name}`}
        />
        <IconButton icon={SendHorizontal} label="Enviar" type="submit" disabled={!draft.trim()} size={14} />
      </form>

      <nav className="peek__menus" aria-label="Menus">
        {MENUS.map(({ id, label, icon: Icon }) => (
          <button key={id} type="button" className="peek__menu" title={label} onClick={() => openMenu(id)}>
            <span className="peek__menu-icon">
              <Icon size={18} aria-hidden />
            </span>
            <span className="peek__menu-label">{label}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}
