import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { DisplayOptions } from '../../bridge/types';
import { SettingRow } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';

/** Escolhe em qual tela a ilha fica. A escolha é salva e vale nas próximas aberturas. */
export function DisplaySetting() {
  const { update } = useSettings();
  const notify = useNotify();
  const [options, setOptions] = useState<DisplayOptions | null>(null);

  // Busca de novo ao abrir a lista: o usuário pode ter ligado ou desligado um monitor.
  const load = useCallback(() => {
    bridge.getDisplays().then(setOptions).catch((error) => notify.error(errorMessage(error)));
  }, [notify]);

  useEffect(load, [load]);

  const choose = async (display: string) => {
    await update({ assistant: { display } });
    load();
  };

  if (!options) return null;
  const { displays, current, saved_missing } = options;
  const description = saved_missing
    ? 'A tela escolhida não está conectada; a ilha está na principal até ela voltar.'
    : displays.length > 1
      ? 'Em qual monitor a ilha fica. A escolha fica salva.'
      : 'Só há uma tela conectada. Ligue outro monitor para escolher.';

  return (
    <SettingRow label="Tela da ilha" description={description}>
      <select
        className="input input--compact"
        aria-label="Tela da ilha"
        value={current}
        disabled={displays.length < 2}
        onFocus={load}
        onChange={(event) => void choose(event.target.value)}
      >
        {displays.map((display) => (
          <option key={display.id} value={display.id}>
            {display.label} · {display.width}×{display.height}
          </option>
        ))}
      </select>
    </SettingRow>
  );
}
