/** Verificação periódica (heartbeat): liga/desliga, intervalo e a lista que a KIRA confere (dados/heartbeat.md). */
import { Save, Undo2 } from 'lucide-react';
import { useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { Button } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';

const HEARTBEAT_FILE = 'dados/heartbeat.md';
const INTERVALS = [15, 30, 60, 120, 240];
const lastFormatter = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

export function HeartbeatPanel({ lastCheck }: { lastCheck: string | null }) {
  const { settings, update } = useSettings();
  const notify = useNotify();
  const { schedule } = settings;
  const [saved, setSaved] = useState<string | null>(null);
  const [draft, setDraft] = useState('');

  useEffect(() => {
    bridge
      .memoryRead(HEARTBEAT_FILE)
      .then((file) => {
        setSaved(file.content);
        setDraft(file.content);
      })
      .catch((error) => notify.error(errorMessage(error)));
  }, [notify]);

  const save = async () => {
    try {
      const file = await bridge.memoryWrite(HEARTBEAT_FILE, draft);
      setSaved(file.content);
      notify.info('Lista da verificação salva.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  return (
    <Section>
      <SettingRow
        label="Verificação periódica"
        description="De tempos em tempos a KIRA confere a lista abaixo e só aparece se houver algo importante (se não houver nada, nem aparece). Cada verificação usa o limite do seu plano. Não roda no horário de dormir."
      >
        <div className="inline-confirm">
          {schedule.heartbeat_enabled && (
            <select
              className="input input--compact"
              aria-label="Intervalo da verificação"
              value={schedule.heartbeat_minutes}
              onChange={(event) => void update({ schedule: { heartbeat_minutes: Number(event.target.value) } })}
            >
              {INTERVALS.map((minutes) => (
                <option key={minutes} value={minutes}>
                  a cada {minutes < 60 ? `${minutes} min` : `${minutes / 60} h`}
                </option>
              ))}
            </select>
          )}
          <Toggle
            label="Verificação periódica"
            checked={schedule.heartbeat_enabled}
            onChange={(heartbeat_enabled) => void update({ schedule: { heartbeat_enabled } })}
          />
        </div>
      </SettingRow>
      <p className="hint">{lastCheck ? `Última verificação: ${lastFormatter.format(new Date(lastCheck))}` : 'Ainda não houve verificação.'}</p>
      <div className="heartbeat-editor">
        <span className="setting-row__label">O que a KIRA confere</span>
        <textarea
          className="memory__textarea heartbeat-editor__text"
          value={draft}
          spellCheck
          aria-label="Lista da verificação periódica"
          disabled={saved === null}
          onChange={(event) => setDraft(event.target.value)}
        />
        <div className="heartbeat-editor__actions">
          {saved !== null && draft !== saved && (
            <Button icon={Undo2} onClick={() => setDraft(saved)}>
              Descartar
            </Button>
          )}
          <Button variant="primary" icon={Save} disabled={saved === null || draft === saved} onClick={() => void save()}>
            Salvar lista
          </Button>
        </div>
      </div>
    </Section>
  );
}
