/**
 * Uma visão única de "o que está tocando", seja no player local da KIRA ou em outro
 * app do PC. É o que a pílula, o mini player e o Início exibem.
 *
 * Prioridade: o que estiver TOCANDO (local primeiro); senão, o que estiver pausado.
 */
import { useMusic } from './MusicProvider';
import { useSystemMedia } from './SystemMediaProvider';

export interface ActiveMedia {
  kind: 'local' | 'system';
  title: string;
  artist: string;
  /** Nome do app de origem (ex.: "Spotify"); "Arquivos locais" para o player da KIRA. */
  source: string;
  artwork: string | null;
  isPlaying: boolean;
  position: number;
  duration: number;
  canPrevious: boolean;
  canNext: boolean;
  togglePlay: () => void;
  next: () => void;
  previous: () => void;
}

export function useActiveMedia(): ActiveMedia | null {
  const local = useMusic();
  const system = useSystemMedia();

  const localMedia: ActiveMedia | null = local.current
    ? {
        kind: 'local',
        title: local.current.title,
        artist: local.current.artist,
        source: 'Arquivos locais',
        artwork: null,
        isPlaying: local.isPlaying,
        position: local.position,
        duration: local.duration,
        canPrevious: true,
        canNext: true,
        togglePlay: local.togglePlay,
        next: local.next,
        previous: local.previous,
      }
    : null;

  const media = system.media;
  const systemMedia: ActiveMedia | null = media
    ? {
        kind: 'system',
        title: media.title,
        artist: media.artist,
        source: media.source,
        artwork: media.artwork,
        isPlaying: media.status === 'playing',
        position: system.position,
        duration: media.duration,
        canPrevious: media.can_previous,
        canNext: media.can_next,
        togglePlay: () => system.send('play_pause'),
        next: () => system.send('next'),
        previous: () => system.send('previous'),
      }
    : null;

  if (localMedia?.isPlaying) return localMedia;
  if (systemMedia?.isPlaying) return systemMedia;
  return localMedia ?? systemMedia;
}
