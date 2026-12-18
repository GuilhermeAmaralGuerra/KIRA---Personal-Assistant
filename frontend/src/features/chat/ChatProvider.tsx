/**
 * Conversa com a KIRA e conexão com o Claude Code do usuário.
 *
 * O Python roda o Claude e envia pelo canal "chat": pedaços da resposta, atividade, uso do
 * plano e "cartões de ação" (o que a KIRA faz no PC, inclusive pedidos de confirmação).
 * Aqui tudo isso é juntado na mensagem "ao vivo" e, no fim, ela entra no histórico.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { onChannel } from '../../bridge/events';
import type { ChatAction, ChatEvent, ChatMessage, ClaudeStatus, ConversationSummary, RateLimit } from '../../bridge/types';
import type { KiraMood } from '../../components/Kira';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { sounds } from '../../utils/sounds';

interface ChatContextValue {
  conversationId: string;
  messages: ChatMessage[];
  /** Resposta sendo escrita agora (null quando a KIRA não está respondendo). */
  live: ChatMessage | null;
  isReplying: boolean;
  activity: string | null;
  rateLimit: RateLimit | null;
  /** Conexão com o Claude Code (null enquanto verifica pela primeira vez). */
  connection: ClaudeStatus | null;
  checkingConnection: boolean;
  /** Incrementa sempre que a KIRA altera a memória (para o menu Memória recarregar). */
  memoryVersion: number;
  /** Incrementa quando ferramentas mudam notas/lembretes (para os menus recarregarem). */
  dataVersion: number;
  /** Expressão da mascote de acordo com o que a KIRA está fazendo. */
  mood: KiraMood;
  /** Ações esperando o usuário confirmar. */
  pending: ChatAction[];
  /** A KIRA respondeu enquanto o chat não estava aberto. */
  unseenReply: boolean;
  conversations: ConversationSummary[];
  send: (content: string, attachments?: string[]) => Promise<boolean>;
  stop: () => void;
  decide: (action: ChatAction, decision: 'allow' | 'always' | 'deny') => void;
  newConversation: () => void;
  openConversation: (id: string) => void;
  deleteConversation: (id: string) => void;
  refreshConversations: () => void;
  refreshConnection: () => Promise<ClaudeStatus | null>;
  markSeen: () => void;
}

const ChatContext = createContext<ChatContextValue | null>(null);

const placeholder = (): ChatMessage => ({
  id: 'live',
  role: 'assistant',
  content: '',
  created_at: new Date().toISOString(),
  activity: [],
  actions: [],
});

export const isConnected = (status: ClaudeStatus | null) => Boolean(status?.installed && status.logged_in);

function upsertAction(actions: ChatAction[] | undefined, action: ChatAction): ChatAction[] {
  const list = actions ?? [];
  return list.some((a) => a.id === action.id) ? list.map((a) => (a.id === action.id ? action : a)) : [...list, action];
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const notify = useNotify();
  const { settings } = useSettings();
  const { mode, menu, openMenu } = useIsland();
  const [conversationId, setConversationId] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [live, setLive] = useState<ChatMessage | null>(null);
  const [activity, setActivity] = useState<string | null>(null);
  const [rateLimit, setRateLimit] = useState<RateLimit | null>(null);
  const [connection, setConnection] = useState<ClaudeStatus | null>(null);
  const [checkingConnection, setCheckingConnection] = useState(false);
  const [memoryVersion, setMemoryVersion] = useState(0);
  const [dataVersion, setDataVersion] = useState(0);
  const [afterglow, setAfterglow] = useState<KiraMood | null>(null);
  const [unseenReply, setUnseenReply] = useState(false);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const checking = useRef<Promise<ClaudeStatus | null> | null>(null);
  const afterglowTimer = useRef<number>();

  // Valores atuais para os callbacks registrados uma vez só.
  const live$ = useRef({ mode, menu, sounds: settings.user.sounds, openMenu });
  live$.current = { mode, menu, sounds: settings.user.sounds, openMenu };
  const chatVisible = () => {
    const { mode: m, menu: id } = live$.current;
    return (m === 'panel' || m === 'fullscreen') && id === 'chat';
  };

  const refreshConnection = useCallback(() => {
    if (checking.current) return checking.current;
    setCheckingConnection(true);
    checking.current = bridge
      .getClaudeStatus(true)
      .then((status) => {
        setConnection(status);
        return status;
      })
      .catch((error) => {
        notify.error(errorMessage(error));
        return null;
      })
      .finally(() => {
        checking.current = null;
        setCheckingConnection(false);
      });
    return checking.current;
  }, [notify]);

  const refreshConversations = useCallback(() => {
    bridge.chatConversations().then(setConversations).catch(() => undefined);
  }, []);

  const applyState = useCallback((state: { conversation_id: string; messages: ChatMessage[]; live: ChatMessage | null; rate_limit: RateLimit | null }) => {
    setConversationId(state.conversation_id);
    setMessages(state.messages);
    setLive(state.live);
    setRateLimit(state.rate_limit);
    setActivity(state.live?.current_activity ?? null);
  }, []);

  // Estado inicial: histórico salvo e status do Claude Code.
  useEffect(() => {
    bridge.chatState().then(applyState).catch(() => undefined);
    bridge.getClaudeStatus(false).then(setConnection).catch(() => undefined);
    refreshConversations();
  }, [applyState, refreshConversations]);

  const glow = useCallback((next: KiraMood, ms: number) => {
    window.clearTimeout(afterglowTimer.current);
    setAfterglow(next);
    afterglowTimer.current = window.setTimeout(() => setAfterglow(null), ms);
  }, []);

  useEffect(
    () =>
      onChannel<ChatEvent>('chat', (event) => {
        switch (event.type) {
          case 'delta':
            setLive((current) => {
              const base = current ?? placeholder();
              return { ...base, content: base.content + event.text };
            });
            setActivity(null);
            break;
          case 'activity':
            setActivity(event.label);
            break;
          case 'usage':
            setRateLimit(event.rate_limit);
            break;
          case 'action': {
            const { action } = event;
            if (!event.standalone) setLive((current) => ({ ...(current ?? placeholder()), actions: upsertAction(current?.actions, action) }));
            if (action.status === 'running') setActivity(action.label);
            if (action.status === 'awaiting') {
              // Precisa do usuário: abre o chat (se estiver recolhida) e avisa.
              if (!chatVisible()) live$.current.openMenu('chat');
              if (live$.current.sounds) sounds.attention();
            }
            if (action.status === 'done' && /^(nota|lembrete|tarefa|agenda)/.test(action.tool)) setDataVersion((v) => v + 1);
            break;
          }
          case 'turn_start':
            // A KIRA começou sozinha (rotina no horário): a linha "Rotina: ..." entra e a resposta vem ao vivo.
            setMessages((current) => [...current.filter((m) => m.id !== event.user.id), event.user]);
            setLive((current) => current ?? event.assistant);
            setActivity('Pensando');
            break;
          case 'done':
            setLive(null);
            setActivity(null);
            if (event.discarded) {
              // Verificação periódica sem novidade ou revisão da memória: nada aparece na conversa,
              // mas se a memória mudou, as telas que a mostram recarregam.
              if (event.message.memory_changed) setMemoryVersion((value) => value + 1);
              break;
            }
            setMessages((current) => [
              ...current.filter((m) => m.id !== event.message.id && m.id !== event.user?.id),
              ...(event.user ? [event.user] : []),
              event.message,
            ]);
            if (event.message.memory_changed) setMemoryVersion((value) => value + 1);
            if (event.reconnect) void refreshConnection();
            glow(event.message.status === 'error' ? 'sad' : 'happy', event.message.status === 'error' ? 5000 : 2200);
            if (!chatVisible()) {
              setUnseenReply(true);
              if (live$.current.sounds && live$.current.mode !== 'sleep') sounds.done(); // dormindo: sem som
            }
            refreshConversations();
            break;
        }
      }),
    [refreshConnection, refreshConversations, glow],
  );

  const send = useCallback(
    async (raw: string, attachments: string[] = []) => {
      const content = raw.trim();
      if ((!content && attachments.length === 0) || live) return false;
      try {
        const { user, assistant } = await bridge.chatSend(content, attachments);
        setMessages((current) => [...current, user]);
        // Se algum pedaço já chegou, mantém o que foi recebido.
        setLive((current) => current ?? assistant ?? placeholder());
        setActivity((current) => current ?? 'Pensando');
        return true;
      } catch (error) {
        notify.error(errorMessage(error));
        void refreshConnection();
        return false;
      }
    },
    [live, notify, refreshConnection],
  );

  const stop = useCallback(() => {
    bridge.chatStop().catch((error) => notify.error(errorMessage(error)));
  }, [notify]);

  const decide = useCallback(
    (action: ChatAction, decision: 'allow' | 'always' | 'deny') => {
      // Some o botão na hora; o Python confirma com o novo status do cartão.
      setLive((current) =>
        current ? { ...current, actions: upsertAction(current.actions, { ...action, status: decision === 'deny' ? 'denied' : 'running' }) } : current,
      );
      bridge.actionDecide(action.id, decision).catch((error) => notify.error(errorMessage(error)));
    },
    [notify],
  );

  const replaceConversation = useCallback(
    (request: Promise<{ conversation_id: string; messages: ChatMessage[]; live: ChatMessage | null; rate_limit: RateLimit | null }>) => {
      request
        .then((state) => {
          applyState(state);
          refreshConversations();
        })
        .catch((error) => notify.error(errorMessage(error)));
    },
    [applyState, notify, refreshConversations],
  );

  const newConversation = useCallback(() => replaceConversation(bridge.chatNew()), [replaceConversation]);
  const openConversation = useCallback((id: string) => replaceConversation(bridge.chatOpen(id)), [replaceConversation]);
  const deleteConversation = useCallback((id: string) => replaceConversation(bridge.chatDelete(id)), [replaceConversation]);
  const markSeen = useCallback(() => setUnseenReply(false), []);

  const pending = useMemo(() => (live?.actions ?? []).filter((a) => a.status === 'awaiting'), [live]);
  const mood: KiraMood = useMemo(() => {
    if (pending.length) return 'alert';
    if (live) {
      if ((live.actions ?? []).some((a) => a.status === 'running')) return 'working';
      if (activity && activity !== 'Pensando' && !live.content) return 'working';
      return live.content && !activity ? 'talking' : 'thinking';
    }
    return afterglow ?? 'idle';
  }, [pending, live, activity, afterglow]);

  const value = useMemo<ChatContextValue>(
    () => ({
      conversationId,
      messages,
      live,
      isReplying: live !== null,
      activity,
      rateLimit,
      connection,
      checkingConnection,
      memoryVersion,
      dataVersion,
      mood,
      pending,
      unseenReply,
      conversations,
      send,
      stop,
      decide,
      newConversation,
      openConversation,
      deleteConversation,
      refreshConversations,
      refreshConnection,
      markSeen,
    }),
    [conversationId, messages, live, activity, rateLimit, connection, checkingConnection, memoryVersion, dataVersion, mood, pending,
      unseenReply, conversations, send, stop, decide, newConversation, openConversation, deleteConversation, refreshConversations,
      refreshConnection, markSeen],
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext);
  if (!context) throw new Error('useChat precisa de <ChatProvider>.');
  return context;
}
