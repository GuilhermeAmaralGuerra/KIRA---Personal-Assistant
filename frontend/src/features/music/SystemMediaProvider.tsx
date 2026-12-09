/**
 * O que está tocando em outros apps do PC (Spotify, YouTube Music no navegador...),
 * lido do controle de mídia do Windows pelo Python.
 *
 * Consulta o Python a cada segundo e, entre uma consulta e outra, avança a posição
 * localmente para a barra de progresso andar suave.
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { MediaCommand, SystemMedia } from '../../bridge/types';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';

const POLL_MS = 1000;
const TICK_MS = 250;
/** Depois de um comando, consulta logo para refletir a mudança (o app leva um instante). */
const REFRESH_AFTER_COMMAND_MS = 250;

interface SystemMediaContextValue {
  available: boolean;
  media: SystemMedia | null;
  /** Posição estimada agora (segundos). */
  position: number;
  send: (command: MediaCommand, value?: number) => void;
}

const SystemMediaContext = createContext<SystemMediaContextValue | null>(null);

export function SystemMediaProvider({ children }: { children: ReactNode }) {
  const notify = useNotify();
  // Dormindo, a KIRA não consulta o que está tocando (volta a consultar ao acordar).
  const asleep = useIsland().mode === 'sleep';
  const [available, setAvailable] = useState(true);
  const [media, setMedia] = useState<SystemMedia | null>(null);
  const [position, setPosition] = useState(0);
  const receivedAt = useRef(0);
  const pollTimer = useRef<number>();

  const refresh = useCallback(async () => {
    try {
      const state = await bridge.getNowPlaying();
      setAvailable(state.available);
      setMedia(state.media);
      setPosition(state.media?.position ?? 0);
      receivedAt.current = performance.now();
    } catch {
      // Falha pontual na leitura: mantém o último estado e tenta de novo.
    }
  }, []);

  useEffect(() => {
    if (asleep) return;
    let active = true;
    const loop = async () => {
      await refresh();
      if (active) pollTimer.current = window.setTimeout(loop, POLL_MS);
    };
    void loop();
    return () => {
      active = false;
      window.clearTimeout(pollTimer.current);
    };
  }, [refresh, asleep]);

  // Avança a posição entre consultas enquanto estiver tocando.
  useEffect(() => {
    if (asleep || media?.status !== 'playing') return;
    const timer = window.setInterval(() => {
      const elapsed = (performance.now() - receivedAt.current) / 1000;
      const estimated = media.position + elapsed;
      setPosition(media.duration > 0 ? Math.min(estimated, media.duration) : estimated);
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [media, asleep]);

  const send = useCallback(
    (command: MediaCommand, value?: number) => {
      if (command === 'seek' && value !== undefined) setPosition(value);
      bridge
        .controlNowPlaying(command, value)
        .catch((error) => notify.error(errorMessage(error)))
        .finally(() => window.setTimeout(() => void refresh(), REFRESH_AFTER_COMMAND_MS));
    },
    [notify, refresh],
  );

  return <SystemMediaContext.Provider value={{ available, media, position, send }}>{children}</SystemMediaContext.Provider>;
}

export function useSystemMedia(): SystemMediaContextValue {
  const context = useContext(SystemMediaContext);
  if (!context) throw new Error('useSystemMedia precisa de <SystemMediaProvider>.');
  return context;
}
