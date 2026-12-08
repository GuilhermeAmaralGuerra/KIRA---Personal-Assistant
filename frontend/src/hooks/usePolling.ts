import { useEffect, useRef, useState } from 'react';

import { errorMessage } from '../bridge/api';

/**
 * Tempo de uma transição da ilha (com folga). Buscas que começam durante a animação
 * disputam o processador com ela; por isso a primeira busca espera esse tempo.
 */
export const AFTER_TRANSITION_MS = 320;

/** Busca dados periodicamente enquanto o componente estiver na tela. */
export function usePolling<T>(load: () => Promise<T>, intervalMs: number, initialDelayMs = AFTER_TRANSITION_MS) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    let active = true;
    let timer: number;
    const run = async () => {
      try {
        const result = await loadRef.current();
        if (active) {
          setData(result);
          setError(null);
        }
      } catch (err) {
        if (active) setError(errorMessage(err));
      }
      if (active) timer = window.setTimeout(run, intervalMs);
    };
    timer = window.setTimeout(run, initialDelayMs);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [intervalMs, initialDelayMs]);

  return { data, error };
}
