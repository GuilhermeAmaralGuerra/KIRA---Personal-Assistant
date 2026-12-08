import { FolderOpen, Music2, Pause, Play, RefreshCw, Repeat, Repeat1, Search, Shuffle, SkipBack, SkipForward, Volume2, VolumeX } from 'lucide-react';
import { useMemo, useState } from 'react';

import { Button, IconButton } from '../../components/Button';
import { Slider } from '../../components/controls';
import { EmptyState } from '../../components/layout';
import { cn } from '../../utils/cn';
import { formatDuration } from '../../utils/format';
import { Equalizer } from './MiniPlayer';
import { useMusic } from './MusicProvider';

/** Aba "Arquivos locais": biblioteca de uma pasta do PC, tocada pelo player da própria KIRA. */
export function LocalLibrary() {
  const music = useMusic();
  const { library, loading, current, isPlaying } = music;
  const [filter, setFilter] = useState('');

  const tracks = useMemo(() => {
    const term = filter.trim().toLowerCase();
    const all = library?.tracks ?? [];
    return term ? all.filter((t) => `${t.title} ${t.artist} ${t.album}`.toLowerCase().includes(term)) : all;
  }, [library, filter]);

  return (
    <>
      <div className="local-library__toolbar">
        <p className="hint" title={library?.folder}>{library?.folder}</p>
        <IconButton icon={RefreshCw} label="Atualizar biblioteca" onClick={() => void music.reload()} disabled={loading} />
        <Button icon={FolderOpen} onClick={() => void music.chooseFolder()}>
          Trocar pasta
        </Button>
      </div>

      <NowPlaying />

      {loading && !library ? (
        <p className="muted">Lendo sua biblioteca...</p>
      ) : !library?.exists ? (
        <EmptyState
          icon={FolderOpen}
          title="Pasta de músicas não encontrada"
          description="Escolha a pasta onde ficam suas músicas (MP3, FLAC, M4A, WAV, OGG...)."
          action={<Button variant="primary" onClick={() => void music.chooseFolder()}>Escolher pasta</Button>}
        />
      ) : library.tracks.length === 0 ? (
        <EmptyState icon={Music2} title="Nenhuma música nesta pasta" description="Adicione arquivos de áudio à pasta ou escolha outra." />
      ) : (
        <>
          <label className="search-field">
            <Search size={15} aria-hidden />
            <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={`Buscar em ${library.tracks.length} músicas`} aria-label="Buscar músicas" />
          </label>
          <ul className="track-list">
            {tracks.map((track, index) => {
              const active = current?.id === track.id;
              return (
                <li key={track.id}>
                  <button
                    type="button"
                    className={cn('track', active && 'track--active')}
                    onClick={() => (active ? music.togglePlay() : music.playTrack(track))}
                  >
                    <span className="track__index">
                      {active ? <Equalizer active={isPlaying} /> : <span className="track__number">{index + 1}</span>}
                      {!active && <Play size={13} className="track__play" aria-hidden />}
                    </span>
                    <span className="track__main">
                      <span className="track__title">{track.title}</span>
                      <span className="track__meta">{[track.artist, track.album].filter(Boolean).join(' · ') || 'Artista desconhecido'}</span>
                    </span>
                    <span className="track__duration">{formatDuration(track.duration)}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </>
  );
}

function NowPlaying() {
  const { current, isPlaying, position, duration, volume, shuffle, repeat, togglePlay, next, previous, seek, setVolume, toggleShuffle, cycleRepeat } = useMusic();
  const [lastVolume, setLastVolume] = useState(volume || 0.7);

  return (
    <section className={cn('now-playing card', !current && 'now-playing--idle')}>
      <div className="now-playing__art" aria-hidden>
        <Music2 size={26} />
      </div>
      <div className="now-playing__body">
        <p className="now-playing__title">{current?.title ?? 'Nada tocando'}</p>
        <p className="now-playing__artist">{current ? current.artist || 'Artista desconhecido' : 'Escolha uma música da lista'}</p>
        <div className="now-playing__timeline">
          <span>{formatDuration(position)}</span>
          <Slider label="Posição da música" min={0} max={duration || 1} step={0.5} value={Math.min(position, duration || 1)} onChange={seek} />
          <span>{formatDuration(duration)}</span>
        </div>
      </div>
      <div className="now-playing__controls">
        <div className="now-playing__buttons">
          <IconButton icon={Shuffle} label="Aleatório" active={shuffle} onClick={toggleShuffle} />
          <IconButton icon={SkipBack} label="Anterior" onClick={previous} />
          <IconButton icon={isPlaying ? Pause : Play} label={isPlaying ? 'Pausar' : 'Tocar'} onClick={togglePlay} className="icon-btn--solid icon-btn--lg" size={20} />
          <IconButton icon={SkipForward} label="Próxima" onClick={next} />
          <IconButton
            icon={repeat === 'one' ? Repeat1 : Repeat}
            label={repeat === 'off' ? 'Repetir: desligado' : repeat === 'all' ? 'Repetir: todas' : 'Repetir: uma'}
            active={repeat !== 'off'}
            onClick={cycleRepeat}
          />
        </div>
        <div className="now-playing__volume">
          <IconButton
            icon={volume === 0 ? VolumeX : Volume2}
            label={volume === 0 ? 'Ativar som' : 'Silenciar'}
            onClick={() => {
              if (volume > 0) setLastVolume(volume);
              setVolume(volume > 0 ? 0 : lastVolume);
            }}
          />
          <Slider label="Volume" min={0} max={1} step={0.01} value={volume} onChange={setVolume} />
        </div>
      </div>
    </section>
  );
}
