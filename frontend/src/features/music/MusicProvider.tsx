/**
 * Player de música global: continua tocando com a ilha recolhida.
 * O áudio vem do servidor local do Python (somente da pasta de músicas configurada).
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { onChannel } from '../../bridge/events';
import type { MusicLibrary, RepeatMode, Track } from '../../bridge/types';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';

interface MusicContextValue {
  library: MusicLibrary | null;
  loading: boolean;
  current: Track | null;
  isPlaying: boolean;
  position: number;
  duration: number;
  volume: number;
  shuffle: boolean;
  repeat: RepeatMode;
  reload: () => Promise<void>;
  chooseFolder: () => Promise<void>;
  playTrack: (track: Track) => void;
  togglePlay: () => void;
  next: () => void;
  previous: () => void;
  seek: (seconds: number) => void;
  setVolume: (volume: number) => void;
  toggleShuffle: () => void;
  cycleRepeat: () => void;
}

const MusicContext = createContext<MusicContextValue | null>(null);
const REPEAT_ORDER: RepeatMode[] = ['off', 'all', 'one'];
const RESTART_THRESHOLD_SECONDS = 3;

export function MusicProvider({ children }: { children: ReactNode }) {
  const { settings, update, replace } = useSettings();
  const notify = useNotify();
  const audio = useMemo(() => new Audio(), []);
  const [library, setLibrary] = useState<MusicLibrary | null>(null);
  const [loading, setLoading] = useState(false);
  const [current, setCurrent] = useState<Track | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolumeState] = useState(settings.music.volume);

  const { shuffle, repeat } = settings.music;
  const tracks = library?.tracks ?? [];

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      setLibrary(await bridge.listTracks());
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void reload();
  }, [reload, settings.music.folder]);

  // A KIRA pediu para tocar uma música local (ferramenta musica_local).
  const tracksRef = useRef(tracks);
  tracksRef.current = tracks;
  const playTrackRef = useRef<(track: Track) => void>(() => undefined);

  const playTrack = useCallback(
    (track: Track) => {
      setCurrent(track);
      audio.src = track.url;
      audio.play().catch(() => notify.error(`Não foi possível tocar "${track.title}".`));
    },
    [audio, notify],
  );

  const step = useCallback(
    (direction: 1 | -1, fromEnded = false) => {
      if (tracks.length === 0) return;
      if (fromEnded && repeat === 'one' && current) return playTrack(current);
      const index = current ? tracks.findIndex((t) => t.id === current.id) : -1;
      let nextIndex: number;
      if (shuffle && tracks.length > 1) {
        do nextIndex = Math.floor(Math.random() * tracks.length);
        while (nextIndex === index);
      } else {
        nextIndex = index + direction;
      }
      if (nextIndex >= tracks.length || nextIndex < 0) {
        if (fromEnded && repeat === 'off') return setIsPlaying(false);
        nextIndex = (nextIndex + tracks.length) % tracks.length;
      }
      playTrack(tracks[nextIndex]);
    },
    [tracks, current, shuffle, repeat, playTrack],
  );

  playTrackRef.current = playTrack;
  useEffect(
    () =>
      onChannel<{ action: string; track_id: string }>('music', (event) => {
        if (event.action !== 'play') return;
        const found = tracksRef.current.find((t) => t.id === event.track_id);
        if (found) {
          playTrackRef.current(found);
          return;
        }
        bridge
          .listTracks()
          .then((fresh) => {
            setLibrary(fresh);
            const track = fresh.tracks.find((t) => t.id === event.track_id);
            if (track) playTrackRef.current(track);
          })
          .catch(() => undefined);
      }),
    [],
  );

  // Eventos do elemento <audio>.
  const stepRef = useRef(step);
  stepRef.current = step;
  useEffect(() => {
    const handlers: Record<string, () => void> = {
      play: () => setIsPlaying(true),
      pause: () => setIsPlaying(false),
      timeupdate: () => setPosition(audio.currentTime),
      loadedmetadata: () => setDuration(audio.duration),
      ended: () => stepRef.current(1, true),
      error: () => audio.src && notify.error('Erro ao ler o arquivo de áudio.'),
    };
    for (const [event, handler] of Object.entries(handlers)) audio.addEventListener(event, handler);
    return () => {
      for (const [event, handler] of Object.entries(handlers)) audio.removeEventListener(event, handler);
    };
  }, [audio, notify]);

  useEffect(() => {
    audio.volume = volume;
  }, [audio, volume]);

  // Salva o volume no JSON só depois que o usuário para de arrastar.
  const volumeTimer = useRef<number>();
  const setVolume = useCallback(
    (value: number) => {
      setVolumeState(value);
      window.clearTimeout(volumeTimer.current);
      volumeTimer.current = window.setTimeout(() => void update({ music: { volume: value } }), 500);
    },
    [update],
  );

  const togglePlay = useCallback(() => {
    if (!current) {
      if (tracks.length > 0) playTrack(shuffle ? tracks[Math.floor(Math.random() * tracks.length)] : tracks[0]);
      return;
    }
    if (audio.paused) void audio.play();
    else audio.pause();
  }, [audio, current, tracks, shuffle, playTrack]);

  const previous = useCallback(() => {
    if (audio.currentTime > RESTART_THRESHOLD_SECONDS) audio.currentTime = 0;
    else step(-1);
  }, [audio, step]);

  const chooseFolder = useCallback(async () => {
    try {
      const settingsAfter = await bridge.chooseMusicFolder();
      if (settingsAfter) replace(settingsAfter);
    } catch (error) {
      notify.error(errorMessage(error));
    }
  }, [notify, replace]);

  const value: MusicContextValue = {
    library,
    loading,
    current,
    isPlaying,
    position,
    duration,
    volume,
    shuffle,
    repeat,
    reload,
    chooseFolder,
    playTrack,
    togglePlay,
    next: () => step(1),
    previous,
    seek: (seconds) => {
      audio.currentTime = seconds;
      setPosition(seconds);
    },
    setVolume,
    toggleShuffle: () => void update({ music: { shuffle: !shuffle } }),
    cycleRepeat: () => void update({ music: { repeat: REPEAT_ORDER[(REPEAT_ORDER.indexOf(repeat) + 1) % REPEAT_ORDER.length] } }),
  };

  return <MusicContext.Provider value={value}>{children}</MusicContext.Provider>;
}

export function useMusic(): MusicContextValue {
  const context = useContext(MusicContext);
  if (!context) throw new Error('useMusic precisa de <MusicProvider>.');
  return context;
}
