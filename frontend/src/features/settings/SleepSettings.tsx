import { Moon } from 'lucide-react';
import { useEffect, useState } from 'react';

import type { Settings } from '../../bridge/types';
import { Button } from '../../components/Button';
import { Slider, Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useIsland } from '../../island/IslandProvider';
import { useSettings } from '../../state/SettingsProvider';

/** Configurações do modo dormir (tudo salvo em settings.json, seção "sleep"). */
export function SleepSettings() {
  const { settings, update } = useSettings();
  const { sleep: goToSleep } = useIsland();
  const { sleep } = settings;
  const [minutes, setMinutes] = useState(sleep.idle_minutes);

  useEffect(() => setMinutes(sleep.idle_minutes), [sleep.idle_minutes]);

  const save = (patch: Partial<Settings['sleep']>) => void update({ sleep: patch });

  return (
    <Section title="Modo dormir">
      <SettingRow
        label="Dormir agora"
        description="A ilha vira uma pílula mini com a KIRA cochilando (sem sons nem buscas em segundo plano). Arraste-a para qualquer lugar, até para outra tela: ela acorda no topo da tela onde estiver. Clique para acordar; lembretes e pedidos de confirmação também a acordam."
      >
        <Button icon={Moon} onClick={() => goToSleep()}>
          Dormir
        </Button>
      </SettingRow>
      <SettingRow label="Dormir quando não estiver usando" description="Com a pílula recolhida, ela cochila depois de um tempo sem você mexer na KIRA.">
        <Toggle label="Dormir quando não estiver usando" checked={sleep.idle_enabled} onChange={(idle_enabled) => save({ idle_enabled })} />
      </SettingRow>
      {sleep.idle_enabled && (
        <SettingRow label="Tempo sem uso" description={`Dorme depois de ${minutes} ${minutes === 1 ? 'minuto' : 'minutos'} sem uso.`}>
          <Slider
            label="Tempo sem uso"
            min={1}
            max={120}
            step={1}
            value={minutes}
            onChange={setMinutes}
            onCommit={(idle_minutes) => save({ idle_minutes })}
            className="slider--setting"
          />
        </SettingRow>
      )}
      <SettingRow label="Horário de dormir" description="Nesse horário ela dorme 1 minuto depois que você para de usar e acorda sozinha no fim.">
        <Toggle label="Horário de dormir" checked={sleep.schedule_enabled} onChange={(schedule_enabled) => save({ schedule_enabled })} />
      </SettingRow>
      {sleep.schedule_enabled && (
        <SettingRow label="Horário" description={`Dorme das ${sleep.start} às ${sleep.end}${sleep.start > sleep.end ? ' do dia seguinte' : ''}.`}>
          <div className="time-range">
            <input
              type="time"
              className="input input--time"
              aria-label="Começa a dormir às"
              value={sleep.start}
              onChange={(event) => event.target.value && save({ start: event.target.value })}
            />
            <span>às</span>
            <input
              type="time"
              className="input input--time"
              aria-label="Acorda às"
              value={sleep.end}
              onChange={(event) => event.target.value && save({ end: event.target.value })}
            />
          </div>
        </SettingRow>
      )}
      <SettingRow
        label="Acordar ao passar o mouse"
        description="Desligado (padrão): ela só acorda com clique ou Ctrl+Alt+K. Ligado, ela acorda antes de você conseguir arrastá-la."
      >
        <Toggle label="Acordar ao passar o mouse" checked={sleep.wake_on_hover} onChange={(wake_on_hover) => save({ wake_on_hover })} />
      </SettingRow>
    </Section>
  );
}
