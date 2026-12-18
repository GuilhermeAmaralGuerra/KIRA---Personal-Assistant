import {
  BookOpen, Brain, CalendarClock, FileText, Globe, History, MessageSquarePlus, MonitorCog, Music2, Paperclip, Radar, Save, SendHorizontal,
  Square, Trash2, X,
} from 'lucide-react';
import { useEffect, useRef, useState, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { ChatMessage } from '../../bridge/types';
import { IconButton } from '../../components/Button';
import { Kira } from '../../components/Kira';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { formatDateTime } from '../../utils/format';
import { ClaudeSetup, planName } from '../claude/ClaudeSetup';
import { UsageMeter } from '../claude/UsageMeter';
import { ActionCard } from './ActionCard';
import { isConnected, useChat } from './ChatProvider';
import { RichContent, looksLikeHtml } from './RichContent';

/** Sugestões do que a KIRA consegue fazer. */
const SUGGESTIONS = [
  { icon: Music2, title: 'Tocar música', prompt: 'Toca Ciclo de Karma do Anirap no YouTube Music' },
  { icon: MonitorCog, title: 'Cuidar do PC', prompt: 'Por que meu PC está lento?' },
  { icon: Globe, title: 'Pesquisar e navegar', prompt: 'Quais são as principais notícias de hoje?' },
  { icon: Brain, title: 'Lembrar de você', prompt: 'Me lembra de beber água daqui a 30 minutos' },
  { icon: FileText, title: 'Organizar arquivos', prompt: 'Organize minha pasta Downloads por tipo de arquivo' },
  { icon: BookOpen, title: 'Ver a tela', prompt: 'O que tem na minha tela?' },
];

const MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024;

interface Attachment {
  name: string;
  path: string;
}

function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] ?? '');
    reader.onerror = () => reject(new Error('Não consegui ler o arquivo.'));
    reader.readAsDataURL(file);
  });
}

/** Chat com a KIRA, usando o Claude do próprio usuário. */
export function ChatMenu() {
  const { settings, app } = useSettings();
  const chat = useChat();
  const { messages, live, isReplying, activity, rateLimit, connection, mood, send, stop, decide, newConversation, markSeen } = chat;
  const { openMenu } = useIsland();
  const notify = useNotify();
  const [draft, setDraft] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [dragging, setDragging] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const assistantName = app.assistant_name;

  const connected = isConnected(connection);
  const ready = connected && (settings.ai.privacy_acknowledged || !settings.ai.memory_enabled);

  useEffect(() => markSeen(), [messages, markSeen]);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    // Acompanha a resposta só se o usuário já estava no fim (não "puxa" quem está lendo acima).
    const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 200;
    if (nearBottom) list.scrollTo({ top: list.scrollHeight });
  }, [messages, live?.content, live?.actions, activity]);

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    if ((!draft.trim() && attachments.length === 0) || isReplying) return;
    const text = draft;
    const files = attachments;
    setDraft('');
    setAttachments([]);
    if (!(await send(text, files.map((f) => f.path)))) {
      setDraft(text);
      setAttachments(files);
    }
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  const addFiles = async (files: File[]) => {
    for (const file of files) {
      if (file.size > MAX_ATTACHMENT_BYTES) {
        notify.error(`${file.name}: no máximo 15 MB.`);
        continue;
      }
      try {
        const name = file.name || `print-${Date.now()}.png`;
        const path = await bridge.attachSave(name, await readAsBase64(file));
        setAttachments((current) => [...current, { name, path }].slice(0, 10));
      } catch (error) {
        notify.error(errorMessage(error));
      }
    }
  };

  const chooseFiles = async () => {
    try {
      const paths = await bridge.attachChoose();
      setAttachments((current) =>
        [...current, ...paths.map((path) => ({ path, name: path.split(/[\\/]/).pop() ?? path }))].slice(0, 10),
      );
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const onPaste = (event: ClipboardEvent<HTMLTextAreaElement>) => {
    const files = Array.from(event.clipboardData.files);
    if (files.length) {
      event.preventDefault();
      void addFiles(files);
    }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    if (ready) void addFiles(Array.from(event.dataTransfer.files));
  };

  const status =
    connection === null
      ? { tone: 'pending', text: 'Verificando o Claude...' }
      : !connection.installed
        ? { tone: 'off', text: 'Claude Code não instalado' }
        : !connection.logged_in
          ? { tone: 'off', text: 'Desconectada do Claude' }
          : {
              tone: 'on',
              text: `Conectada ao seu Claude${connection.plan ? ` · ${planName(connection.plan)}` : ''}${
                settings.ai.memory_enabled ? '' : ' · sem memória'
              }`,
            };

  return (
    <div
      className={cn('chat', dragging && 'chat--dragging')}
      onDragOver={(event) => {
        if (!ready || !event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (event.currentTarget === event.target) setDragging(false);
      }}
      onDrop={onDrop}
    >
      <header className="chat__header">
        <div className="chat__identity">
          <Kira size={42} animated mood={mood} />
          <div>
            <h1 className="chat__title">{assistantName}</h1>
            <p className="chat__status">
              <span className={cn('chat__status-dot', `chat__status-dot--${status.tone}`)} /> {status.text}
            </p>
          </div>
        </div>
        <div className="chat__header-actions">
          {ready && <UsageMeter rateLimit={rateLimit} variant="chip" />}
          <IconButton icon={History} label="Conversas anteriores" active={historyOpen} onClick={() => setHistoryOpen((v) => !v)} />
          {messages.length > 0 && (
            <IconButton icon={MessageSquarePlus} label="Nova conversa (a KIRA esquece o contexto, mas não a memória)" onClick={newConversation} />
          )}
        </div>
      </header>

      <div className="chat__body">
        {historyOpen && <HistoryPanel onClose={() => setHistoryOpen(false)} />}
        <div ref={listRef} className="chat__messages" role="log" aria-live="polite">
          {connection === null ? (
            <p className="muted chat__loading">Verificando a conexão com o Claude...</p>
          ) : !ready ? (
            <ClaudeSetup />
          ) : messages.length === 0 && !live ? (
            <div className="chat__welcome">
              <Kira size={104} animated greet="bark" className="chat__welcome-kira" />
              <p className="chat__welcome-title">Como posso ajudar{settings.user.name ? `, ${settings.user.name}` : ''}?</p>
              <p className="muted">
                Eu mexo no seu PC, pesquiso, navego e {settings.ai.memory_enabled ? 'lembro de você' : 'te ajudo'}. Experimente:
              </p>
              <div className="chat__capabilities">
                {SUGGESTIONS.map(({ icon: Icon, title, prompt }) => (
                  <button
                    key={title}
                    type="button"
                    className="capability"
                    onClick={() => {
                      setDraft(prompt);
                      inputRef.current?.focus();
                    }}
                  >
                    <Icon size={16} aria-hidden />
                    <span className="capability__title">{title}</span>
                    <span className="capability__prompt">“{prompt}”</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} onOpenMemory={() => openMenu('memory')} />
              ))}
              {live && <LiveBubble message={live} activity={activity} onDecide={decide} />}
            </>
          )}
        </div>
      </div>

      {ready && (
        <form className="chat__composer-wrap" onSubmit={(event) => void submit(event)}>
          {attachments.length > 0 && (
            <ul className="chat__attachments" aria-label="Anexos">
              {attachments.map((file) => (
                <li key={file.path} className="attachment-chip">
                  <Paperclip size={12} aria-hidden />
                  <span title={file.path}>{file.name}</span>
                  <button type="button" aria-label={`Remover ${file.name}`} onClick={() => setAttachments((c) => c.filter((f) => f.path !== file.path))}>
                    <X size={12} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="chat__composer">
            <IconButton icon={Paperclip} label="Anexar arquivo (ou cole um print com Ctrl+V / arraste para cá)" onClick={() => void chooseFiles()} />
            <textarea
              ref={inputRef}
              rows={1}
              value={draft}
              maxLength={8000}
              placeholder={`Mensagem para a ${assistantName}...`}
              aria-label="Mensagem"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={onKeyDown}
              onPaste={onPaste}
            />
            {isReplying ? (
              <button type="button" className="chat__send chat__send--stop" aria-label="Parar tudo" title="Parar tudo (resposta e ações pendentes)" onClick={stop}>
                <Square size={14} aria-hidden fill="currentColor" />
              </button>
            ) : (
              <button type="submit" className="chat__send" aria-label="Enviar" disabled={!draft.trim() && attachments.length === 0}>
                <SendHorizontal size={17} aria-hidden />
              </button>
            )}
          </div>
        </form>
      )}
      {dragging && <div className="chat__drop">Solte para anexar</div>}
    </div>
  );
}

function MessageBubble({ message, onOpenMemory }: { message: ChatMessage; onOpenMemory: () => void }) {
  if (message.role === 'user' && message.origin) {
    // A KIRA começou sozinha: em vez da bolha do usuário, uma linha discreta ("Rotina: Bom dia").
    const Icon = message.origin === 'heartbeat' ? Radar : CalendarClock;
    return (
      <div className="chat__auto-turn" role="note">
        <Icon size={12} aria-hidden />
        <span>{message.content}</span>
        <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</time>
      </div>
    );
  }
  if (message.role === 'user') {
    return (
      <div className="bubble-group bubble-group--user">
        {message.attachments?.length ? (
          <ul className="chat__attachments chat__attachments--sent">
            {message.attachments.map((file) => (
              <li key={file.path} className="attachment-chip" title={file.path}>
                <Paperclip size={12} aria-hidden />
                <span>{file.name}</span>
              </li>
            ))}
          </ul>
        ) : null}
        <div className="bubble bubble--user">{message.content}</div>
      </div>
    );
  }
  const actions = message.actions ?? [];
  return (
    <div className={cn('bubble-group', looksLikeHtml(message.content) && 'bubble-group--rich')}>
      {actions.length > 0 && (
        <div className="action-list">
          {actions.map((action) => (
            <ActionCard key={action.id} action={action} />
          ))}
        </div>
      )}
      <div className={cn('bubble bubble--assistant', message.status === 'error' && 'bubble--error', message.status === 'stopped' && 'bubble--stopped')}>
        <RichContent text={message.content} />
      </div>
      {(message.activity?.some((label) => !label.includes('memória')) || message.memory_changed) && (
        <div className="bubble-meta">
          {message.activity
            ?.filter((label) => !label.includes('memória'))
            .map((label) => (
              <span key={label} className="bubble-meta__item">
                {label}
              </span>
            ))}
          {message.memory_changed && (
            <button type="button" className="bubble-meta__item bubble-meta__item--memory" onClick={onOpenMemory}>
              <Save size={11} aria-hidden />{' '}
              {message.memory_files?.length
                ? `Anotado em ${message.memory_files.slice(0, 2).join(', ')}${message.memory_files.length > 2 ? ` +${message.memory_files.length - 2}` : ''}`
                : 'Memória atualizada'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

interface LiveBubbleProps {
  message: ChatMessage;
  activity: string | null;
  onDecide: ReturnType<typeof useChat>['decide'];
}

function LiveBubble({ message, activity, onDecide }: LiveBubbleProps) {
  const actions = message.actions ?? [];
  const waiting = actions.some((a) => a.status === 'awaiting');
  return (
    <div className={cn('bubble-group', looksLikeHtml(message.content) && 'bubble-group--rich')}>
      {actions.length > 0 && (
        <div className="action-list">
          {actions.map((action) => (
            <ActionCard key={action.id} action={action} onDecide={(decision) => onDecide(action, decision)} />
          ))}
        </div>
      )}
      {message.content && (
        <div className="bubble bubble--assistant bubble--live">
          <RichContent text={message.content} />
        </div>
      )}
      {!waiting && (activity || !message.content) && (
        <div className="bubble bubble--assistant typing" aria-label={activity ?? 'Digitando'}>
          <span />
          <span />
          <span />
          {activity && <em className="typing__label">{activity}...</em>}
        </div>
      )}
    </div>
  );
}

function HistoryPanel({ onClose }: { onClose: () => void }) {
  const { conversations, conversationId, openConversation, deleteConversation, refreshConversations, isReplying } = useChat();
  useEffect(() => refreshConversations(), [refreshConversations]);

  return (
    <aside className="history" aria-label="Conversas anteriores">
      <header className="history__header">
        <span>Conversas</span>
        <IconButton icon={X} label="Fechar" onClick={onClose} size={14} />
      </header>
      {conversations.length === 0 ? (
        <p className="hint history__empty">Nenhuma conversa salva ainda.</p>
      ) : (
        <ul>
          {conversations.map((item) => (
            <li key={item.id} className={cn('history__item', item.id === conversationId && 'history__item--active')}>
              <button type="button" disabled={isReplying} onClick={() => openConversation(item.id)} title={item.title}>
                <span className="history__title">{item.title}</span>
                <span className="history__meta">
                  {item.updated_at ? formatDateTime(item.updated_at) : ''} · {item.messages} msgs
                </span>
              </button>
              <IconButton icon={Trash2} label="Apagar conversa" size={13} onClick={() => deleteConversation(item.id)} />
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
