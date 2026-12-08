import { useEffect, useState } from 'react';

import { bridge } from '../../bridge/api';
import type { Drive } from '../../bridge/types';
import { Section } from '../../components/layout';
import { AFTER_TRANSITION_MS } from '../../hooks/usePolling';
import { cn } from '../../utils/cn';
import { DriveList } from '../storage/DriveList';
import { StorageAnalyzer } from '../storage/StorageAnalyzer';

/** Unidades de disco + o que ocupa mais espaço (pasta pessoal ou uma unidade inteira). */
export function StorageSection() {
  const [drives, setDrives] = useState<Drive[]>([]);
  const [home, setHome] = useState<string | null>(null);
  const [root, setRoot] = useState<string | null>(null);

  useEffect(() => {
    // Depois da animação de abertura do painel, para não disputar o processador com ela.
    const timer = window.setTimeout(() => {
      bridge.getDrives().then(setDrives).catch(() => setDrives([]));
      bridge
        .getQuickFolders()
        .then((folders) => {
          const homeFolder = folders.find((folder) => folder.id === 'home')?.path ?? null;
          setHome(homeFolder);
          setRoot((current) => current ?? homeFolder);
        })
        .catch(() => undefined);
    }, AFTER_TRANSITION_MS);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <Section title="Armazenamento" className="storage-section">
      <DriveList drives={drives} selected={root ?? undefined} onSelect={setRoot} />

      <div className="storage-section__head">
        <h2 className="storage-section__title">O que ocupa mais espaço</h2>
        {home && (
          <button type="button" className={cn('chip', root === home && 'chip--active')} onClick={() => setRoot(home)}>
            Pasta pessoal
          </button>
        )}
      </div>
      {root && <StorageAnalyzer key={root} root={root} compact />}
    </Section>
  );
}
