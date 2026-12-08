import { Kira } from '../components/Kira';
import { useChat } from '../features/chat/ChatProvider';
import { Artwork, Equalizer } from '../features/music/MiniPlayer';
import { useActiveMedia } from '../features/music/useActiveMedia';
import { useClock } from '../hooks/useClock';
import { useSettings } from '../state/SettingsProvider';
import { cn } from '../utils/cn';
import { formatShortDate, formatTime, greetingFor } from '../utils/format';
import { useIsland } from './IslandProvider';

/** A pílula compacta exibida no topo da tela (mostra também o que a KIRA está fazendo). */
export function CollapsedView() {
  const { settings, app } = useSettings();
  const { openMenu } = useIsland();
  const { mood, live, activity, pending, unseenReply } = useChat();
  const media = useActiveMedia();
  const { user } = settings;
  const now = useClock(user.show_seconds);

  // O estado da KIRA tem prioridade sobre relógio/música.
  let status: { text: string; tone: 'alert' | 'busy' | 'new' } | null = null;
  if (pending.length) status = { text: 'Precisa da sua confirmação', tone: 'alert' };
  else if (live) status = { text: `${app.assistant_name}: ${activity ?? (live.content ? 'respondendo' : 'pensando')}...`, tone: 'busy' };
  else if (unseenReply) status = { text: `Nova resposta da ${app.assistant_name}`, tone: 'new' };

  const showMusic = user.collapsed_display === 'music' && media;
  let text: string;
  if (status) text = status.text;
  else if (showMusic) text = media.artist ? `${media.title} · ${media.artist}` : media.title;
  else if (user.collapsed_display === 'greeting') text = `${greetingFor(now)}${user.name ? `, ${user.name}` : ''}`;
  else text = `${formatTime(now, user.show_seconds)}  ·  ${formatShortDate(now)}`;

  return (
    <button
      type="button"
      className={cn('collapsed view-enter', status && `collapsed--${status.tone}`)}
      onClick={() => openMenu(status ? 'chat' : 'home')}
      aria-label={status ? status.text : 'Abrir a KIRA'}
    >
      <Kira size={36} animated mood={mood} className="collapsed__kira" />
      <span className="collapsed__text">{text}</span>
      {!status && media?.isPlaying ? (
        <span className="collapsed__media">
          <Equalizer active />
          <Artwork src={media.artwork} size={26} />
        </span>
      ) : (
        <span className={cn('collapsed__dot', status && 'collapsed__dot--on')} aria-hidden />
      )}
    </button>
  );
}
