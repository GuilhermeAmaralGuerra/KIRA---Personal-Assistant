import { MonitorSpeaker, Pause, Play, SkipBack, SkipForward } from 'lucide-react';
import { useState } from 'react';

import { IconButton } from '../../components/Button';
import { Slider } from '../../components/controls';
import { EmptyState } from '../../components/layout';
import { cn } from '../../utils/cn';
import { formatDuration } from '../../utils/format';
import { Artwork, Equalizer } from './MiniPlayer';
import { useSystemMedia } from './SystemMediaProvider';

/** Aba "Tocando no PC": música de outros apps (Spotify, YouTube Music no navegador...). */
export function SystemNowPlaying() {
  const { available, media, position, send } = useSystemMedia();
  // Enquanto o usuário arrasta, o slider segue o dedo; o comando só vai ao soltar.
  const [dragging, setDragging] = useState<number | null>(null);

  if (!available) {
    return (
      <EmptyState
        icon={MonitorSpeaker}
        title="Controle de mídia indisponível"
        description="Este Windows não oferece o controle de mídia usado pela KIRA (requer Windows 10 ou superior)."
      />
    );
  }

  if (!media) {
    return (
      <EmptyState
        icon={MonitorSpeaker}
        title="Nada tocando no PC"
        description="Dê play no Spotify, no YouTube Music (no navegador ou no app) ou em outro player — a música aparece aqui e na KIRA."
      />
    );
  }

  const isPlaying = media.status === 'playing';
  return (
    <>
      <section className="pc-player card">
        <Artwork src={media.artwork} size={132} />
        <div className="pc-player__body">
          <span className="pc-player__source">
            <Equalizer active={isPlaying} />
            {isPlaying ? 'Tocando' : 'Pausado'} no {media.source}
          </span>
          <p className="pc-player__title">{media.title}</p>
          <p className="pc-player__artist">{[media.artist, media.album].filter(Boolean).join(' · ') || 'Artista desconhecido'}</p>

          {media.duration > 0 && (
            <div className="now-playing__timeline">
              <span>{formatDuration(dragging ?? position)}</span>
              <Slider
                label="Posição da música"
                min={0}
                max={media.duration}
                step={1}
                value={Math.min(dragging ?? position, media.duration)}
                onChange={(value) => media.can_seek && setDragging(value)}
                onCommit={(value) => {
                  setDragging(null);
                  if (media.can_seek) send('seek', value);
                }}
                className={cn(!media.can_seek && 'slider--readonly')}
              />
              <span>{formatDuration(media.duration)}</span>
            </div>
          )}

          <div className="pc-player__controls">
            <IconButton icon={SkipBack} label="Anterior" onClick={() => send('previous')} disabled={!media.can_previous} />
            <IconButton
              icon={isPlaying ? Pause : Play}
              label={isPlaying ? 'Pausar' : 'Tocar'}
              onClick={() => send('play_pause')}
              disabled={!media.can_play_pause}
              className="icon-btn--solid icon-btn--lg"
              size={20}
            />
            <IconButton icon={SkipForward} label="Próxima" onClick={() => send('next')} disabled={!media.can_next} />
          </div>
        </div>
      </section>
      <p className="hint">
        A KIRA usa o controle de mídia do Windows: funciona com Spotify, YouTube Music e outros players, sem login.
        Volume e playlists continuam no próprio app.
      </p>
    </>
  );
}
