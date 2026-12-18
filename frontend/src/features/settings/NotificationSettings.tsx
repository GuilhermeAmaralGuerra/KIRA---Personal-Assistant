/** Ícone na bandeja e notificações do Windows (além da pílula no topo da tela). */
import { BellRing } from 'lucide-react';
import { useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { Settings } from '../../bridge/types';
import { Button } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';

const MODES: { value: Settings['notifications']['windows']; label: string }[] = [
  { value: 'auto', label: 'Automático' },
  { value: 'always', label: 'Sempre' },
  { value: 'never', label: 'Nunca' },
];

const MODE_HINTS: Record<Settings['notifications']['windows'], string> = {
  auto: 'Só quando a pílula pode passar batido: com um jogo, vídeo ou apresentação em tela cheia, ou com a KIRA minimizada.',
  always: 'Todo lembrete e toda rotina que a KIRA rodar sozinha também viram notificação do Windows.',
  never: 'Só a pílula no topo da tela avisa.',
};

export function NotificationSettings() {
  const { settings, update } = useSettings();
  const notify = useNotify();
  const { notifications } = settings;
  const [available, setAvailable] = useState(true);

  useEffect(() => {
    bridge
      .notificationsStatus()
      .then((status) => setAvailable(status.windows_available))
      .catch(() => undefined);
  }, [notifications.tray]);

  const test = async () => {
    try {
      await bridge.notificationTest();
      notify.info('Notificação enviada. Ela aparece no canto da tela (e fica na Central de notificações).');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  return (
    <Section title="Bandeja e notificações">
      <SettingRow label="Ícone na bandeja" description="Ícone da KIRA perto do relógio: clique para abrir; botão direito para dormir, acordar, configurações ou sair.">
        <Toggle label="Ícone na bandeja" checked={notifications.tray} onChange={(tray) => void update({ notifications: { tray } })} />
      </SettingRow>
      <SettingRow
        label="Notificações do Windows"
        description={available ? `${MODE_HINTS[notifications.windows]} Os botões “Adiar 5 min” e “Concluir” funcionam direto na notificação.` : 'Não disponíveis neste PC: a pílula continua avisando.'}
      >
        <div className="inline-confirm">
          <select
            className="input input--compact"
            aria-label="Notificações do Windows"
            value={notifications.windows}
            disabled={!available}
            onChange={(event) => void update({ notifications: { windows: event.target.value as Settings['notifications']['windows'] } })}
          >
            {MODES.map((mode) => (
              <option key={mode.value} value={mode.value}>
                {mode.label}
              </option>
            ))}
          </select>
          <Button icon={BellRing} onClick={() => void test()} disabled={!available}>
            Testar
          </Button>
        </div>
      </SettingRow>
    </Section>
  );
}
