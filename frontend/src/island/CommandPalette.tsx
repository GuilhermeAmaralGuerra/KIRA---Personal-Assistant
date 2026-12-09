/**
 * Paleta de comandos (Ctrl+K na KIRA, Ctrl+Alt+K em qualquer lugar).
 *
 * - Comandos rápidos ("pausar", "volume 30", "abrir spotify", "timer 10 min"): executados na hora
 *   pelo Python, sem passar pelo Claude (instantâneo e não gasta o limite do plano).
 * - Qualquer outra coisa vira pergunta para a KIRA no chat.
 * - Também navega pelos menus, ações comuns e rotinas.
 */
import { CornerDownLeft, Maximize2, MessageSquarePlus, Moon, Play, Sparkles, StickyNote, Zap, type LucideIcon } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';

import { bridge, errorMessage } from '../bridge/api';
import type { QuickPreview, Routine } from '../bridge/types';
import { useChat } from '../features/chat/ChatProvider';
import { useNotify } from '../state/NotifyProvider';
import { useSettings } from '../state/SettingsProvider';
import { cn } from '../utils/cn';
import { useIsland } from './IslandProvider';
import { MENUS } from './menus';
import { normalize } from './normalize';

interface PaletteItem {
  id: string;
  icon: LucideIcon;
  title: string;
  hint?: string;
  run: () => void;
}

export function CommandPalette() {
  const { closePalette, openMenu, toggleFullscreen, mode, sleep } = useIsland();
  const { send, newConversation, isReplying } = useChat();
  const { app } = useSettings();
  const notify = useNotify();
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const [preview, setPreview] = useState<QuickPreview | null>(null);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
    bridge.routines().then(setRoutines).catch(() => undefined);
  }, []);

  // Prévia do comando rápido (o reconhecimento fica no Python).
  useEffect(() => {
    const text = query.trim();
    if (!text) {
      setPreview(null);
      return;
    }
    const timer = window.setTimeout(() => {
      bridge.quickPreview(text).then(setPreview).catch(() => setPreview(null));
    }, 120);
    return () => window.clearTimeout(timer);
  }, [query]);

  const ask = (text: string) => {
    closePalette();
    openMenu('chat');
    if (isReplying) {
      notify.info('A KIRA ainda está respondendo. Mande quando ela terminar.');
      return;
    }
    void send(text);
  };

  const items = useMemo<PaletteItem[]>(() => {
    const text = query.trim();
    const needle = normalize(text);
    const list: PaletteItem[] = [];
    if (text && preview) {
      list.push({
        id: 'quick',
        icon: Zap,
        title: preview.description,
        hint: 'comando rápido',
        run: () => {
          closePalette();
          bridge
            .quickRun(text)
            .then((result) => notify.info(result.summary ? `${result.description}: ${result.summary}` : result.description))
            .catch((error) => notify.error(errorMessage(error)));
        },
      });
    }
    if (text) list.push({ id: 'ask', icon: Sparkles, title: `Perguntar à ${app.assistant_name}: “${text}”`, hint: 'chat', run: () => ask(text) });

    const actions: PaletteItem[] = [
      { id: 'new-chat', icon: MessageSquarePlus, title: 'Nova conversa', run: () => { newConversation(); openMenu('chat'); closePalette(); } },
      { id: 'new-note', icon: StickyNote, title: 'Nova nota', run: () => { openMenu('notes'); closePalette(); } },
      { id: 'fullscreen', icon: Maximize2, title: mode === 'fullscreen' ? 'Sair da tela cheia' : 'Tela cheia', run: () => { toggleFullscreen(); closePalette(); } },
      { id: 'sleep', icon: Moon, title: 'Dormir (modo dormir)', hint: 'pílula mini, sem sons', run: () => sleep() },
      ...routines.map((routine) => ({
        id: `routine-${routine.nome}`,
        icon: Play,
        title: `Rotina: ${routine.nome}`,
        hint: `${routine.passos} passos`,
        run: () => ask(`Execute a rotina "${routine.nome}".`),
      })),
      ...MENUS.map((item) => ({ id: `menu-${item.id}`, icon: item.icon, title: item.label, hint: item.description, run: () => { openMenu(item.id); closePalette(); } })),
    ];
    list.push(...(needle ? actions.filter((a) => normalize(a.title).includes(needle)) : actions));
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, preview, routines, mode, app.assistant_name]);

  useEffect(() => setSelected(0), [query, preview]);

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setSelected((index) => Math.min(index + 1, items.length - 1));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setSelected((index) => Math.max(index - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      items[selected]?.run();
    }
  };

  return (
    <div className="palette-backdrop" onMouseDown={(event) => event.target === event.currentTarget && closePalette()}>
      <div className="palette" role="dialog" aria-label="Paleta de comandos">
        <div className="palette__input">
          <Sparkles size={16} aria-hidden />
          <input
            ref={inputRef}
            value={query}
            placeholder='Digite um comando ("pausar", "volume 30", "abrir spotify") ou pergunte algo...'
            aria-label="Comando"
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <kbd>Esc</kbd>
        </div>
        <ul className="palette__list" role="listbox">
          {items.map((item, index) => {
            const Icon = item.icon;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  role="option"
                  aria-selected={index === selected}
                  className={cn('palette__item', index === selected && 'palette__item--active', item.id === 'quick' && 'palette__item--quick')}
                  onMouseEnter={() => setSelected(index)}
                  onClick={item.run}
                >
                  <Icon size={15} aria-hidden />
                  <span className="palette__title">{item.title}</span>
                  {item.hint && <span className="palette__hint">{item.hint}</span>}
                  {index === selected && <CornerDownLeft size={13} aria-hidden className="palette__enter" />}
                </button>
              </li>
            );
          })}
        </ul>
        <footer className="palette__footer">
          <span>
            <Zap size={11} aria-hidden /> comandos rápidos rodam na hora e não gastam o seu plano
          </span>
          <span>{app.hotkey_active ? `${app.hotkey} abre de qualquer lugar` : 'Ctrl+K abre esta paleta'}</span>
        </footer>
      </div>
    </div>
  );
}
