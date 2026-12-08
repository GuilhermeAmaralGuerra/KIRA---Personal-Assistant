import { Music2, Pause, Play, SkipBack, SkipForward } from 'lucide-react';

import { IconButton } from '../../components/Button';
import { cn } from '../../utils/cn';
import { useActiveMedia } from './useActiveMedia';

/** Barras animadas que indicam música tocando. */
export function Equalizer({ active }: { active: boolean }) {
  return (
    <span className={cn('equalizer', active && 'equalizer--active')} aria-hidden>
      <span />
      <span />
      <span />
    </span>
  );
}

/** Capa da música; sem capa, um ícone na cor de destaque. */
export function Artwork({ src, size = 34 }: { src: string | null; size?: number }) {
  return (
    <span className="artwork" style={{ width: size, height: size }} aria-hidden>
      {src ? <img src={src} alt="" /> : <Music2 size={Math.round(size * 0.45)} />}
    </span>
  );
}

/**
 * Controles compactos (visão expandida, barra lateral e Início).
 * Mostra o que estiver tocando: o player local ou outro app do PC (Spotify, YouTube Music...).
 */
export function MiniPlayer({ layout = 'row' }: { layout?: 'row' | 'stacked' }) {
  const media = useActiveMedia();
  if (!media) return null;

  const progress = media.duration > 0 ? Math.min((media.position / media.duration) * 100, 100) : 0;
  return (
    <div className={cn('mini-player', `mini-player--${layout}`)}>
      <div className="mini-player__info">
        <Artwork src={media.artwork} />
        <div className="mini-player__text">
          <span className="mini-player__title">{media.title}</span>
          <span className="mini-player__artist">
            {media.isPlaying && <Equalizer active />}
            {[media.artist, media.source].filter(Boolean).join(' · ')}
          </span>
        </div>
      </div>
      <div className="mini-player__controls">
        <IconButton icon={SkipBack} label="Anterior" onClick={media.previous} disabled={!media.canPrevious} size={14} />
        <IconButton
          icon={media.isPlaying ? Pause : Play}
          label={media.isPlaying ? 'Pausar' : 'Tocar'}
          onClick={media.togglePlay}
          className="icon-btn--solid"
          size={14}
        />
        <IconButton icon={SkipForward} label="Próxima" onClick={media.next} disabled={!media.canNext} size={14} />
      </div>
      <div className="mini-player__progress" aria-hidden>
        <div style={{ width: `${progress}%` }} />
      </div>
    </div>
  );
}
