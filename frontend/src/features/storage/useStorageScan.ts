/**
 * Estado da análise de espaço. A varredura roda no Python (pode levar minutos); aqui
 * acompanhamos o progresso e carregamos o conteúdo da pasta aberta quando ela termina.
 */
import { useCallback, useEffect, useRef, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { StorageFolder, StorageStatus } from '../../bridge/types';

const PROGRESS_POLL_MS = 500;

/** `path` está dentro de `root`? (Windows não diferencia maiúsculas.) */
function isInside(path: string, root: string): boolean {
  const normalize = (value: string) => value.replace(/[\\/]+$/, '').toLowerCase();
  const target = normalize(path);
  const base = normalize(root);
  return target === base || target.startsWith(`${base}\\`) || target.startsWith(`${base}/`);
}

export function useStorageScan(root: string) {
  const [status, setStatus] = useState<StorageStatus | null>(null);
  const [folder, setFolder] = useState<StorageFolder | null>(null);
  const [path, setPath] = useState(root);
  const [error, setError] = useState<string | null>(null);
  const pollTimer = useRef<number>();

  // A análise já concluída serve para `root` se ela começou nele ou numa pasta acima.
  const covers = status?.status === 'done' && status.root !== null && isInside(root, status.root);

  const openFolder = useCallback(async (target: string) => {
    try {
      setFolder(await bridge.getStorageFolder(target));
      setPath(target);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const next = await bridge.getStorageStatus();
      setStatus(next);
      if (next.status === 'scanning') pollTimer.current = window.setTimeout(refreshStatus, PROGRESS_POLL_MS);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void refreshStatus();
    return () => window.clearTimeout(pollTimer.current);
  }, [refreshStatus]);

  // Quando há resultado que cobre a pasta escolhida, mostra o conteúdo dela.
  useEffect(() => {
    if (covers) void openFolder(root);
    else setFolder(null);
  }, [covers, root, openFolder]);

  const start = useCallback(async () => {
    window.clearTimeout(pollTimer.current);
    setFolder(null);
    setError(null);
    try {
      setStatus(await bridge.startStorageScan(root));
      pollTimer.current = window.setTimeout(refreshStatus, PROGRESS_POLL_MS);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [root, refreshStatus]);

  const cancel = useCallback(async () => {
    await bridge.cancelStorageScan().catch(() => undefined);
    void refreshStatus();
  }, [refreshStatus]);

  return {
    status,
    folder,
    path,
    error,
    /** Há uma análise rodando para OUTRA pasta (ex.: começada no menu Sistema). */
    busyElsewhere: status?.status === 'scanning' && status.root !== null && !isInside(root, status.root),
    scanning: status?.status === 'scanning',
    hasResult: covers,
    start,
    cancel,
    openFolder,
  };
}
