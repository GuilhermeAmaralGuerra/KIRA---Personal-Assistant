/**
 * Guia para ligar a KIRA ao Claude do próprio usuário.
 *
 * A KIRA não tem tela de login própria: o usuário instala o Claude Code (app oficial da
 * Anthropic) e entra com a conta dele pelo fluxo oficial. A KIRA só conversa com esse app.
 */
import { Check, CircleCheck, Copy, ExternalLink, LogIn, RefreshCw, Terminal } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { Button } from '../../components/Button';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { isConnected, useChat } from '../chat/ChatProvider';
import { MemoryPrivacyNotice } from '../memory/MemoryPrivacyNotice';

const POLL_MS = 4000;

export const PLAN_NAMES: Record<string, string> = {
  free: 'Free',
  pro: 'Pro',
  max: 'Max',
  ultra: 'Ultra',
  team: 'Team',
  enterprise: 'Enterprise',
};

export function planName(plan: string | null): string {
  if (!plan) return '';
  return PLAN_NAMES[plan.toLowerCase()] ?? plan.charAt(0).toUpperCase() + plan.slice(1);
}

export function ClaudeSetup() {
  const { connection, refreshConnection, checkingConnection } = useChat();
  const { settings, update } = useSettings();
  const notify = useNotify();
  const [copied, setCopied] = useState(false);

  const installed = Boolean(connection?.installed);
  const loggedIn = isConnected(connection);
  const acknowledged = settings.ai.privacy_acknowledged || !settings.ai.memory_enabled;

  // Enquanto falta instalar/entrar, verifica sozinho (o usuário faz isso em outra janela).
  useEffect(() => {
    if (loggedIn) return;
    const timer = window.setInterval(() => void refreshConnection(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [loggedIn, refreshConnection]);

  const run = (action: () => Promise<unknown>, message: string) =>
    action()
      .then(() => notify.info(message))
      .catch((error) => notify.error(errorMessage(error)));

  const copyCommand = async () => {
    if (!connection) return;
    try {
      await navigator.clipboard.writeText(connection.install_command);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      notify.error('Não foi possível copiar. Selecione o comando e copie com Ctrl+C.');
    }
  };

  return (
    <div className="claude-setup">
      <header className="claude-setup__intro">
        <p className="claude-setup__title">Conecte a KIRA ao seu Claude</p>
        <ul className="claude-setup__facts">
          <li>
            A KIRA pensa usando o <strong>Claude Code</strong>, o app oficial da Anthropic, instalado no seu PC.
          </li>
          <li>
            Ela usa a <strong>sua assinatura Claude</strong> (Pro, Max...): conta nos limites do seu plano, sem cobrança por
            crédito.
          </li>
          <li>
            O login é feito no próprio Claude Code, no site oficial. <strong>A KIRA nunca vê sua senha nem guarda tokens.</strong>
          </li>
        </ul>
      </header>

      <ol className="setup-steps">
        <SetupStep
          number={1}
          done={installed}
          title="Instale o Claude Code"
          detail={installed ? `Instalado${connection?.version ? ` (versão ${connection.version})` : ''}.` : undefined}
        >
          {!installed && (
            <>
              <p className="muted">
                Clique em <strong>Instalar</strong> para abrir o PowerShell com o instalador oficial, ou copie o comando e rode
                você mesmo:
              </p>
              <div className="setup-command">
                <code>{connection?.install_command ?? 'irm https://claude.ai/install.ps1 | iex'}</code>
                <button type="button" className="setup-command__copy" onClick={() => void copyCommand()} aria-label="Copiar comando">
                  {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
                </button>
              </div>
              <div className="setup-step__actions">
                <Button variant="primary" icon={Terminal} onClick={() => void run(bridge.openClaudeInstall, 'Instalador aberto no PowerShell.')}>
                  Instalar
                </Button>
                {connection && (
                  <Button icon={ExternalLink} onClick={() => void bridge.openUrl(connection.docs_url).catch(() => undefined)}>
                    Instruções oficiais
                  </Button>
                )}
              </div>
            </>
          )}
        </SetupStep>

        <SetupStep
          number={2}
          done={loggedIn}
          disabled={!installed}
          title="Entre com a sua conta Claude"
          detail={
            loggedIn
              ? connection?.auth_method === 'claude.ai'
                ? `Conectado${connection.plan ? ` · plano ${planName(connection.plan)}` : ''}.`
                : 'Conectado por chave de API (Console): o uso é cobrado por crédito na sua conta Anthropic.'
              : undefined
          }
        >
          {installed && !loggedIn && (
            <>
              <p className="muted">
                Abre uma janela do Claude Code e o navegador na página oficial da Anthropic. Entre com a conta da sua assinatura e
                volte para cá: a KIRA percebe sozinha.
              </p>
              <div className="setup-step__actions">
                <Button variant="primary" icon={LogIn} onClick={() => void run(() => bridge.openClaudeLogin(false), 'Login aberto: termine no navegador.')}>
                  Fazer login
                </Button>
                <Button
                  onClick={() => void run(() => bridge.openClaudeLogin(true), 'Login do Console aberto: termine no navegador.')}
                  title="Alternativa: chave de API do Anthropic Console, cobrada por uso (crédito)"
                >
                  Usar chave de API (Console)
                </Button>
              </div>
            </>
          )}
        </SetupStep>

        <SetupStep number={3} done={acknowledged} disabled={!loggedIn} title="Memória e privacidade">
          {loggedIn && !acknowledged && (
            <MemoryPrivacyNotice
              action={
                <div className="setup-step__actions">
                  <Button variant="primary" onClick={() => void update({ ai: { privacy_acknowledged: true } })}>
                    Entendi, pode usar a memória
                  </Button>
                  <Button onClick={() => void update({ ai: { memory_enabled: false } })}>Usar sem memória</Button>
                </div>
              }
            />
          )}
        </SetupStep>
      </ol>

      <div className="claude-setup__footer">
        <Button icon={RefreshCw} onClick={() => void refreshConnection()} disabled={checkingConnection}>
          {checkingConnection ? 'Verificando...' : 'Verificar de novo'}
        </Button>
        <span className="hint">Cada pessoa usa a própria conta Claude: a KIRA não compartilha a assinatura de ninguém.</span>
      </div>
    </div>
  );
}

interface SetupStepProps {
  number: number;
  title: string;
  done: boolean;
  disabled?: boolean;
  detail?: string;
  children?: ReactNode;
}

function SetupStep({ number, title, done, disabled, detail, children }: SetupStepProps) {
  return (
    <li className={cn('setup-step', done && 'setup-step--done', disabled && !done && 'setup-step--disabled')}>
      <span className="setup-step__marker" aria-hidden>
        {done ? <CircleCheck size={20} /> : number}
      </span>
      <div className="setup-step__body">
        <p className="setup-step__title">
          {title}
          <span className="visually-hidden">{done ? ' (concluído)' : ''}</span>
        </p>
        {detail && <p className="setup-step__detail">{detail}</p>}
        {!done && !disabled && children}
      </div>
    </li>
  );
}
