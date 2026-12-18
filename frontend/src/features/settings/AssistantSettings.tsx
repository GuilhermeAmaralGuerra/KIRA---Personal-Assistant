/** Configurações do assistente: ações e permissões, navegador, área de transferência, conectores, atalho e sons. */
import { Ban, Check, CircleAlert, Eraser, Globe, KeyRound, LogIn, Plug, ShieldCheck, X } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { ActionLogEntry, ToolInfo } from '../../bridge/types';
import { Button } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { formatDateTime } from '../../utils/format';
import { useKiraBrowser } from './useKiraBrowser';

const MCP_EXAMPLE = `{
  "agenda": { "command": "npx", "args": ["-y", "pacote-do-servidor-mcp"] },
  "email": { "type": "http", "url": "https://exemplo.com/mcp" }
}`;

/** Marca que o Python põe no lugar de cada token guardado no Cofre do Windows (integrations.SECRET_MARK). */
const SECRET_MARK = '(guardado no cofre)';

const LOG_ICON ={ done: Check, error: CircleAlert, denied: Ban, running: Check, awaiting: Check };

export function AssistantSettings() {
  const { settings, app, update, replace } = useSettings();
  const notify = useNotify();
  const { ai, assistant, user } = settings;
  const [catalog, setCatalog] = useState<ToolInfo[]>([]);
  const [log, setLog] = useState<ActionLogEntry[]>([]);
  const { status: browser, refresh: refreshBrowser, openLogin } = useKiraBrowser();
  const [mcpText, setMcpText] = useState(ai.extra_mcp_servers === '{}' ? '' : ai.extra_mcp_servers);
  const [confirmClearBrowser, setConfirmClearBrowser] = useState(false);

  // Depois de salvar, o texto volta do Python com os tokens trocados por "(guardado no cofre)".
  useEffect(() => setMcpText(ai.extra_mcp_servers === '{}' ? '' : ai.extra_mcp_servers), [ai.extra_mcp_servers]);

  const refresh = useCallback(() => {
    bridge.toolsCatalog().then(setCatalog).catch(() => undefined);
    bridge.actionsLog().then(setLog).catch(() => undefined);
    refreshBrowser();
  }, [refreshBrowser]);

  useEffect(() => refresh(), [refresh]);

  const titleOf = (name: string) => catalog.find((tool) => tool.name === name)?.title ?? name;

  const act = (request: Promise<unknown>, message: string) =>
    request
      .then(() => {
        notify.info(message);
        refresh();
      })
      .catch((error) => notify.error(errorMessage(error)));

  const accountSites = ai.browser_account_sites;
  const allowedSites = ai.browser_allowed_sites;
  const forgetSite = (site: string) =>
    void update({ ai: { browser_account_sites: accountSites.filter((s) => s !== site), browser_allowed_sites: allowedSites.filter((s) => s !== site) } });
  const askAgain = (site: string) => void update({ ai: { browser_allowed_sites: allowedSites.filter((s) => s !== site) } });

  const saveMcp = async () => {
    const text = mcpText.trim() || '{}';
    if (await update({ ai: { extra_mcp_servers: text } })) notify.info('Conectores salvos. Valem a partir da próxima mensagem.');
  };

  return (
    <>
      <Section title="Ações da KIRA no PC">
        <p className="settings__explain">
          <ShieldCheck size={14} aria-hidden />
          <span>
            Ações simples (abrir programas, volume, tocar música) rodam direto. Ações sensíveis (ler arquivos, ver a tela, mover
            arquivos) pedem sua confirmação e podem ficar como <strong>“sempre permitir”</strong>. Ações perigosas (Lixeira, desligar,
            compras no navegador) <strong>sempre</strong> perguntam. O botão ■ do chat para tudo.
          </span>
        </p>
        <SettingRow label="Sempre permitidas" description={ai.always_allow.length ? 'Clique no X para voltar a perguntar.' : 'Nenhuma: a KIRA sempre pergunta.'}>
          <div className="chips">
            {ai.always_allow.map((name) => (
              <span key={name} className="chip chip--removable">
                {titleOf(name)}
                <button type="button" aria-label={`Voltar a perguntar: ${titleOf(name)}`} onClick={() => bridge.permissionRevoke(name).then(replace).catch((e) => notify.error(errorMessage(e)))}>
                  <X size={11} aria-hidden />
                </button>
              </span>
            ))}
          </div>
        </SettingRow>
        <div className="action-log">
          <div className="action-log__header">
            <span className="setting-row__label">Registro de ações</span>
            {log.length > 0 && (
              <Button icon={Eraser} onClick={() => void act(bridge.actionsLogClear(), 'Registro apagado.')}>
                Limpar
              </Button>
            )}
          </div>
          {log.length === 0 ? (
            <p className="hint">Nada ainda. Tudo o que a KIRA fizer no PC aparece aqui (data/acoes.jsonl).</p>
          ) : (
            <ul>
              {log.slice(0, 30).map((entry, index) => {
                const Icon = LOG_ICON[entry.status] ?? Check;
                return (
                  <li key={`${entry.at}-${index}`} className={cn('action-log__item', `action-log__item--${entry.status}`)}>
                    <Icon size={12} aria-hidden />
                    <span className="action-log__label">{entry.label}</span>
                    <span className="action-log__detail">{entry.detail}</span>
                    <span className="action-log__time">{formatDateTime(entry.at)}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Section>

      <Section title="Navegador da KIRA">
        <SettingRow
          label="Navegador"
          description={
            browser?.available
              ? `Usa o ${browser.browser === 'chrome' ? 'Google Chrome' : 'Microsoft Edge'} instalado, com um perfil só da KIRA: não vê suas abas, senhas nem cookies, e não entra sozinho na sua conta Microsoft.`
              : 'Instale o Microsoft Edge ou o Google Chrome para a KIRA navegar.'
          }
        >
          <div className="inline-confirm">
            <Button icon={Globe} disabled={!browser?.running} onClick={() => void act(bridge.browserClose(), 'Navegador fechado.')}>
              Fechar
            </Button>
            {confirmClearBrowser ? (
              <>
                <Button onClick={() => setConfirmClearBrowser(false)}>Cancelar</Button>
                <Button variant="danger" onClick={() => { setConfirmClearBrowser(false); void act(bridge.browserClear().then(replace), 'Dados do navegador da KIRA apagados.'); }}>
                  Apagar
                </Button>
              </>
            ) : (
              <Button icon={Eraser} onClick={() => setConfirmClearBrowser(true)} title="Apaga logins e cookies do navegador da KIRA">
                Limpar dados
              </Button>
            )}
          </div>
        </SettingRow>
        <SettingRow
          label="Entrar nas suas contas"
          description="Abre o navegador da KIRA como um navegador normal, sem o controle dela. Entre no YouTube Music, Gmail ou onde quiser e feche a janela ao terminar: a KIRA passa a usar esses logins, sempre pedindo sua permissão antes de usar cada site."
        >
          <Button icon={LogIn} disabled={!browser?.available || browser.login_open} onClick={openLogin}>
            {browser?.login_open ? 'Janela aberta' : 'Fazer login'}
          </Button>
        </SettingRow>
        <SettingRow
          label="Sites com a sua conta"
          description={
            accountSites.length
              ? 'A KIRA pergunta antes de usar a sua conta nestes sites. Saiu da conta em algum? Clique no X.'
              : 'Nenhum ainda: aparecem aqui quando você fecha a janela de login.'
          }
        >
          <div className="chips">
            {accountSites.map((site) => (
              <span key={site} className="chip chip--removable">
                {site}
                <button type="button" aria-label={`Esquecer ${site}`} onClick={() => forgetSite(site)}>
                  <X size={11} aria-hidden />
                </button>
              </span>
            ))}
          </div>
        </SettingRow>
        {allowedSites.length > 0 && (
          <SettingRow label="Sempre permitidos" description="Nestes, a KIRA usa a sua conta sem perguntar. Clique no X para ela voltar a perguntar.">
            <div className="chips">
              {allowedSites.map((site) => (
                <span key={site} className="chip chip--removable">
                  {site}
                  <button type="button" aria-label={`Voltar a perguntar: ${site}`} onClick={() => askAgain(site)}>
                    <X size={11} aria-hidden />
                  </button>
                </span>
              ))}
            </div>
          </SettingRow>
        )}
        <SettingRow label="Mostrar a janela do navegador" description="Recomendado: você vê o que a KIRA faz e resolve verificações “sou humano”.">
          <Toggle label="Mostrar a janela do navegador" checked={ai.browser_visible} onChange={(browser_visible) => void update({ ai: { browser_visible } })} />
        </SettingRow>
      </Section>

      <Section title="Área de transferência">
        <SettingRow label="Guardar histórico do que eu copiar" description="Só texto, só na memória do app (nunca em disco). Textos que parecem senha ficam de fora. A KIRA só lê com a sua permissão.">
          <div className="inline-confirm">
            <Button icon={Eraser} onClick={() => void act(bridge.clipboardClear(), 'Histórico apagado.')}>
              Limpar
            </Button>
            <Toggle label="Guardar histórico" checked={ai.clipboard_history} onChange={(clipboard_history) => void update({ ai: { clipboard_history } })} />
          </div>
        </SettingRow>
      </Section>

      <Section title="Conectores (MCP) — avançado">
        <p className="settings__explain">
          <Plug size={14} aria-hidden />
          <span>
            Ligue a KIRA a outros serviços (agenda, e-mail, Notion...) colando servidores MCP no formato do Claude Code. Use só
            conectores de fontes confiáveis: eles rodam no seu PC e a KIRA pode usá-los sem perguntar.
          </span>
        </p>
        <p className="settings__explain">
          <KeyRound size={14} aria-hidden />
          <span>
            Os valores de <code>headers</code> e <code>env</code> (tokens, chaves) vão para o <strong>Cofre do Windows</strong> ao salvar e
            aparecem aqui como <code>{SECRET_MARK}</code>. Nenhum token fica em texto no disco. Para trocar um, cole o valor novo no lugar.
          </span>
        </p>
        <textarea
          className="input settings__code"
          rows={6}
          value={mcpText}
          spellCheck={false}
          placeholder={MCP_EXAMPLE}
          aria-label="Conectores MCP em JSON"
          onChange={(event) => setMcpText(event.target.value)}
        />
        <div className="settings__code-actions">
          <Button variant="primary" onClick={() => void saveMcp()} disabled={(mcpText.trim() || '{}') === ai.extra_mcp_servers}>
            Salvar conectores
          </Button>
        </div>
      </Section>

      <Section title="Atalhos e sons">
        <SettingRow
          label={`Atalho global (${app.hotkey})`}
          description="Abre a paleta de comandos da KIRA de qualquer programa. Dentro da KIRA, use Ctrl+K."
        >
          <Toggle label="Atalho global" checked={assistant.global_hotkey} onChange={(global_hotkey) => void update({ assistant: { global_hotkey } })} />
        </SettingRow>
        <SettingRow label="Sons da KIRA" description="Lembretes, respostas prontas com a KIRA recolhida e pedidos de confirmação.">
          <Toggle label="Sons da KIRA" checked={user.sounds} onChange={(sounds) => void update({ user: { sounds } })} />
        </SettingRow>
        <SettingRow label="Tela de boas-vindas" description="Mostra de novo o passo a passo inicial na tela Início.">
          <Button onClick={() => void update({ user: { onboarded: false } })} disabled={!user.onboarded}>
            Mostrar
          </Button>
        </SettingRow>
      </Section>
    </>
  );
}

