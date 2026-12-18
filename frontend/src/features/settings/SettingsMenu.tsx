import { CalendarClock, ClipboardCopy, FolderOpen, LogOut, Power, RefreshCw, RotateCcw } from 'lucide-react';
import { useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { Button } from '../../components/Button';
import type { AiEffort, AiModel } from '../../bridge/types';
import { Segmented, Slider, Toggle } from '../../components/controls';
import { MenuHeader, Section, SettingRow } from '../../components/layout';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { isConnected, useChat } from '../chat/ChatProvider';
import { ClaudeSetup, planName } from '../claude/ClaudeSetup';
import { UsageMeter } from '../claude/UsageMeter';
import { AssistantSettings } from './AssistantSettings';
import { DisplaySetting } from './DisplaySetting';
import { NotificationSettings } from './NotificationSettings';
import { SleepSettings } from './SleepSettings';
import { useMusic } from '../music/MusicProvider';

const MODEL_OPTIONS: readonly { value: AiModel; label: string }[] = [
  { value: 'default', label: 'Padrão' },
  { value: 'haiku', label: 'Haiku' },
  { value: 'sonnet', label: 'Sonnet' },
  { value: 'opus', label: 'Opus' },
  { value: 'fable', label: 'Fable' },
];

const MODEL_HINTS: Record<AiModel, string> = {
  default: 'O modelo padrão do seu plano no Claude Code.',
  haiku: 'O mais rápido e econômico: gasta menos do limite do plano.',
  sonnet: 'Equilíbrio entre qualidade e velocidade.',
  opus: 'Mais capaz; responde mais devagar e gasta mais do limite.',
  fable: 'O mais avançado; pode não estar disponível em todos os planos.',
};

const EFFORT_OPTIONS: readonly { value: AiEffort; label: string }[] = [
  { value: 'default', label: 'Padrão do Claude Code' },
  { value: 'low', label: 'Baixo (mais rápido)' },
  { value: 'medium', label: 'Médio' },
  { value: 'high', label: 'Alto' },
  { value: 'xhigh', label: 'Muito alto' },
  { value: 'max', label: 'Máximo (mais lento)' },
];

/** Configurações da KIRA (Claude, comportamento da ilha, sistema e dados). */
export function SettingsMenu() {
  const { settings, app, update, replace } = useSettings();
  const { openMenu } = useIsland();
  const { chooseFolder } = useMusic();
  const { connection, rateLimit, refreshConnection, checkingConnection } = useChat();
  const [confirmLogout, setConfirmLogout] = useState(false);
  const notify = useNotify();
  const { assistant, ai } = settings;
  const connected = isConnected(connection);

  const logout = async () => {
    try {
      await bridge.claudeLogout();
      await refreshConnection();
      notify.info('Claude Code desconectado.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
    setConfirmLogout(false);
  };
  const [delay, setDelay] = useState(assistant.collapse_delay_ms);
  const [confirmReset, setConfirmReset] = useState(false);

  useEffect(() => setDelay(assistant.collapse_delay_ms), [assistant.collapse_delay_ms]);

  const copyDiagnostics = async () => {
    try {
      await bridge.diagnosticsCopy();
      notify.info('Diagnóstico copiado. É só colar (Ctrl+V) no pedido de ajuda.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const reset = async () => {
    try {
      replace(await bridge.resetSettings());
      notify.info('Configurações restauradas.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
    setConfirmReset(false);
  };

  return (
    <div className="settings">
      <MenuHeader title="Configurações" subtitle={`${app.name} ${app.version} · assistente ${app.assistant_name}`} />

      <Section title="Inteligência (Claude)">
        {!connected ? (
          <ClaudeSetup />
        ) : (
          <>
            <SettingRow
              label="Conexão"
              description={`Claude Code ${connection?.version ?? ''} · ${
                connection?.auth_method === 'claude.ai'
                  ? `assinatura${connection.plan ? ` ${planName(connection.plan)}` : ''} (usa os limites do seu plano)`
                  : 'chave de API (cobrada por crédito)'
              }`}
            >
              <div className="inline-confirm">
                <Button icon={RefreshCw} onClick={() => void refreshConnection()} disabled={checkingConnection}>
                  Verificar
                </Button>
                {confirmLogout ? (
                  <>
                    <Button onClick={() => setConfirmLogout(false)}>Cancelar</Button>
                    <Button variant="danger" onClick={() => void logout()}>
                      Sair
                    </Button>
                  </>
                ) : (
                  <Button icon={LogOut} onClick={() => setConfirmLogout(true)} title="Também desconecta o Claude Code deste PC">
                    Desconectar
                  </Button>
                )}
              </div>
            </SettingRow>
            <SettingRow label="Modelo" description={MODEL_HINTS[ai.model]}>
              <Segmented label="Modelo do Claude" value={ai.model} options={MODEL_OPTIONS} onChange={(model) => void update({ ai: { model } })} />
            </SettingRow>
            <SettingRow
              label="Esforço do raciocínio"
              description="Quanto a KIRA pensa antes de responder. Mais esforço = respostas melhores, porém mais lentas e com mais uso do plano."
            >
              <select
                className="input input--compact"
                aria-label="Esforço do raciocínio"
                value={ai.effort}
                onChange={(event) => void update({ ai: { effort: event.target.value as AiEffort } })}
              >
                {EFFORT_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </SettingRow>
            <SettingRow label="Memória" description="A KIRA lembra de você entre conversas (arquivos no menu Memória).">
              <Toggle label="Memória" checked={ai.memory_enabled} onChange={(memory_enabled) => void update({ ai: { memory_enabled } })} />
            </SettingRow>
            <div className="settings__usage">
              <span className="setting-row__label">Uso do seu plano</span>
              <UsageMeter rateLimit={rateLimit} />
            </div>
          </>
        )}
      </Section>

      {connected && <AssistantSettings />}

      <Section title="Comportamento da ilha">
        <DisplaySetting />
        <SettingRow label="Recolher automaticamente" description="Volta para a pílula quando o mouse sai do painel.">
          <Toggle label="Recolher automaticamente" checked={assistant.auto_collapse} onChange={(auto_collapse) => void update({ assistant: { auto_collapse } })} />
        </SettingRow>
        <SettingRow label="Tempo para recolher" description={`${(delay / 1000).toFixed(1)} segundos após o mouse sair`}>
          <Slider
            label="Tempo para recolher"
            min={300}
            max={5000}
            step={100}
            value={delay}
            onChange={setDelay}
            onCommit={(collapse_delay_ms) => void update({ assistant: { collapse_delay_ms } })}
            className="slider--setting"
          />
        </SettingRow>
        <SettingRow label="Sempre visível" description="Mantém a ilha acima das outras janelas.">
          <Toggle label="Sempre visível" checked={assistant.always_on_top} onChange={(always_on_top) => void update({ assistant: { always_on_top } })} />
        </SettingRow>
      </Section>

      <SleepSettings />

      <Section title="Rotinas e agendamentos">
        <SettingRow
          label="Agora têm menu próprio"
          description="Rotinas, horários, execuções perdidas, verificação periódica e histórico ficam no menu Rotinas."
        >
          <Button icon={CalendarClock} onClick={() => openMenu('routines')}>
            Abrir Rotinas
          </Button>
        </SettingRow>
      </Section>

      <NotificationSettings />

      <Section title="Sistema">
        <SettingRow
          label="Iniciar com o Windows"
          description={app.startup_supported ? 'Abre a KIRA automaticamente ao entrar no Windows.' : `Disponível ao usar o ${app.executable_name}.`}
        >
          <Toggle
            label="Iniciar com o Windows"
            checked={assistant.start_with_windows}
            disabled={!app.startup_supported}
            onChange={(start_with_windows) => void update({ assistant: { start_with_windows } })}
          />
        </SettingRow>
        <SettingRow label="Pasta de músicas" description={settings.music.folder}>
          <Button icon={FolderOpen} onClick={() => void chooseFolder()}>
            Alterar
          </Button>
        </SettingRow>
      </Section>

      <Section title="Dados">
        <SettingRow label="Pasta de dados" description={`${app.data_dir} — configurações, notas, conversas e memória. Fica fora da pasta do ${app.executable_name}: mover ou atualizar o programa não apaga nada.`}>
          <Button icon={FolderOpen} onClick={() => bridge.openPath(app.data_dir).catch((e) => notify.error(errorMessage(e)))}>
            Abrir
          </Button>
        </SettingRow>
        <SettingRow
          label="Diagnóstico"
          description="Copia a versão da KIRA, do Windows e do Claude Code e as últimas linhas do registro de erros (sem senhas nem tokens), para colar num pedido de ajuda."
        >
          <div className="inline-confirm">
            <Button icon={FolderOpen} onClick={() => bridge.logsOpenFolder().catch((e) => notify.error(errorMessage(e)))} title="Abrir a pasta dos registros (logs)">
              Logs
            </Button>
            <Button icon={ClipboardCopy} onClick={() => void copyDiagnostics()}>
              Copiar diagnóstico
            </Button>
          </div>
        </SettingRow>
        <SettingRow label="Restaurar padrões" description="Volta todas as configurações ao original. As notas são mantidas.">
          {confirmReset ? (
            <div className="inline-confirm">
              <Button onClick={() => setConfirmReset(false)}>Cancelar</Button>
              <Button variant="danger" onClick={() => void reset()}>
                Confirmar
              </Button>
            </div>
          ) : (
            <Button icon={RotateCcw} onClick={() => setConfirmReset(true)}>
              Restaurar
            </Button>
          )}
        </SettingRow>
      </Section>

      <Section>
        <Button variant="danger" icon={Power} onClick={() => void bridge.quitApp()} className="settings__quit">
          Encerrar a KIRA
        </Button>
      </Section>
    </div>
  );
}
