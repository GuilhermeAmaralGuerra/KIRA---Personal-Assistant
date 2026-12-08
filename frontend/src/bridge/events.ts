/**
 * Eventos enviados pelo Python para a interface (via `window.__kira`):
 * - `onHover`: o mouse entrou/saiu da janela;
 * - `onEvent(canal, dados)`: avisos em tempo real (ex.: pedaços da resposta da KIRA).
 *
 * Os componentes se inscrevem aqui, em vez de cada um sobrescrever `window.__kira`.
 */
type Handler = (payload: unknown) => void;

const hoverHandlers = new Set<(inside: boolean) => void>();
const channelHandlers = new Map<string, Set<Handler>>();

declare global {
  interface Window {
    __kira?: { onHover: (inside: boolean) => void; onEvent: (channel: string, payload: unknown) => void };
  }
}

window.__kira = {
  onHover: (inside) => hoverHandlers.forEach((handler) => handler(inside)),
  onEvent: (channel, payload) => channelHandlers.get(channel)?.forEach((handler) => handler(payload)),
};

export function onHover(handler: (inside: boolean) => void): () => void {
  hoverHandlers.add(handler);
  return () => hoverHandlers.delete(handler);
}

export function onChannel<T>(channel: string, handler: (payload: T) => void): () => void {
  const handlers = channelHandlers.get(channel) ?? new Set<Handler>();
  handlers.add(handler as Handler);
  channelHandlers.set(channel, handlers);
  return () => handlers.delete(handler as Handler);
}

/** Usado pelo backend simulado (navegador) para imitar os eventos do Python. */
export function emitLocal(channel: string, payload: unknown): void {
  window.__kira?.onEvent(channel, payload);
}
