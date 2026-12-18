/**
 * Máquina de estados da ilha:
 *
 *   collapsed ──hover──▶ peek ──clique em menu──▶ panel ⇄ fullscreen
 *       ▲                  │                        │
 *       └──── mouse sai ───┴──── mouse sai (se recolher automático e não fixado)
 *
 *   sleep (modo dormir) ──clique, mouse*, Ctrl+Alt+K, lembrete──▶ peek / panel
 *   (* "Acordar ao passar o mouse", desligado por padrão: dormindo, ela pode ser arrastada.
 *    Quem decide dormir sozinha é o useAutoSleep; ao acordar, o Python a leva ao topo da tela onde ela estava.)
 *
 * O frontend decide o modo; o Python só redimensiona a janela.
 *
 * Também cuida da paleta de comandos (Ctrl+K na KIRA ou Ctrl+Alt+K em qualquer lugar) e dos
 * lembretes que "brotam" da pílula (a ilha expande e só recolhe depois de resolvidos).
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';

import { bridge, errorMessage, isDesktop } from '../bridge/api';
import { onChannel, onHover as subscribeHover } from '../bridge/events';
import type { IslandMode, Reminder } from '../bridge/types';
import { useNotify } from '../state/NotifyProvider';
import { useSettings } from '../state/SettingsProvider';
import { sounds } from '../utils/sounds';
import { MENUS, type MenuId } from './menus';

const PEEK_LEAVE_DELAY_MS = 350;

/** Só no navegador em desenvolvimento: `?mode=peek` abre direto a visão expandida. */
function devInitialMode(): IslandMode | null {
  if (!import.meta.env.DEV) return null;
  return new URLSearchParams(window.location.search).get('mode') === 'peek' ? 'peek' : null;
}

/** Só no navegador em desenvolvimento: `?menu=chat` abre direto um menu (para testar a interface). */
function devInitialMenu(): MenuId | null {
  if (!import.meta.env.DEV) return null;
  const requested = new URLSearchParams(window.location.search).get('menu');
  return MENUS.find((item) => item.id === requested)?.id ?? null;
}

/** Por que a KIRA dormiu: pelo usuário, por falta de uso ou pelo horário de dormir. */
export type SleepReason = 'manual' | 'idle' | 'schedule';

interface IslandContextValue {
  mode: IslandMode;
  menu: MenuId;
  pinned: boolean;
  openMenu: (menu: MenuId) => void;
  toggleFullscreen: () => void;
  collapse: () => void;
  togglePinned: () => void;
  paletteOpen: boolean;
  openPalette: () => void;
  closePalette: () => void;
  /** Lembretes que dispararam e esperam o usuário (concluir ou adiar). */
  alerts: Reminder[];
  /** Concluir ou adiar (por `minutes`, padrão 5) um lembrete que disparou. */
  resolveAlert: (reminder: Reminder, action: 'done' | 'snooze', minutes?: number) => void;
  /** Modo dormir: a ilha vira uma pílula mini e as buscas em segundo plano param. */
  sleep: (reason?: SleepReason) => void;
  wake: (to?: 'collapsed' | 'peek') => void;
  sleepReason: () => SleepReason | null;
  /** Há quanto tempo (ms) o usuário não mexe na KIRA (0 enquanto o mouse está sobre ela). */
  idleFor: () => number;
}

const IslandContext = createContext<IslandContextValue | null>(null);

const isTyping = () => {
  const element = document.activeElement;
  return element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement;
};

export function IslandProvider({ children }: { children: ReactNode }) {
  const { settings } = useSettings();
  const notify = useNotify();
  const [paletteOpen, setPaletteOpen] = useState(() => import.meta.env.DEV && new URLSearchParams(window.location.search).has('palette'));
  const [alerts, setAlerts] = useState<Reminder[]>([]);
  const [mode, setMode] = useState<IslandMode>(() => devInitialMode() ?? (devInitialMenu() ? 'panel' : 'collapsed'));
  const [menu, setMenu] = useState<MenuId>(() => devInitialMenu() ?? 'home');
  const [pinned, setPinned] = useState(false);
  const hovering = useRef(false);
  const collapseTimer = useRef<number>();
  const lastActivity = useRef(Date.now());
  const reason = useRef<SleepReason | null>(null);
  // Cada troca de modo leva um número crescente: o Python descarta pedidos que chegarem fora de ordem.
  const modeSequence = useRef(0);
  const markActivity = useCallback(() => {
    lastActivity.current = Date.now();
  }, []);

  // Valores atuais acessíveis dentro dos callbacks registrados uma única vez.
  const live = useRef({ mode, pinned, settings, alerts, paletteOpen });
  live.current = { mode, pinned, settings, alerts, paletteOpen };

  useEffect(() => {
    modeSequence.current += 1;
    void bridge.setMode(mode, modeSequence.current).catch(() => undefined);
    lastActivity.current = Date.now(); // abrir, recolher ou acordar conta como uso
    if (mode !== 'sleep') reason.current = null;
  }, [mode]);

  // Cliques e teclas dentro da KIRA também contam como uso.
  useEffect(() => {
    window.addEventListener('pointerdown', markActivity, true);
    window.addEventListener('keydown', markActivity, true);
    return () => {
      window.removeEventListener('pointerdown', markActivity, true);
      window.removeEventListener('keydown', markActivity, true);
    };
  }, [markActivity]);

  const scheduleCollapse = useCallback((delay: number) => {
    window.clearTimeout(collapseTimer.current);
    collapseTimer.current = window.setTimeout(function attempt() {
      if (hovering.current) return;
      // Não recolhe enquanto o usuário digita, há lembrete na tela ou a paleta está aberta.
      if (isTyping() || live.current.alerts.length > 0 || live.current.paletteOpen) {
        collapseTimer.current = window.setTimeout(attempt, delay);
        return;
      }
      setMode((current) => (current === 'peek' || current === 'panel' ? 'collapsed' : current));
    }, delay);
  }, []);

  const onHover = useCallback(
    (inside: boolean) => {
      hovering.current = inside;
      const { mode: current, pinned: isPinned, settings: config } = live.current;
      if (inside) {
        window.clearTimeout(collapseTimer.current);
        lastActivity.current = Date.now();
        if (current === 'collapsed') setMode('peek');
        else if (current === 'sleep' && config.sleep.wake_on_hover) setMode('peek');
        return;
      }
      if (current === 'peek') scheduleCollapse(PEEK_LEAVE_DELAY_MS);
      else if (current === 'panel' && config.assistant.auto_collapse && !isPinned) {
        scheduleCollapse(config.assistant.collapse_delay_ms);
      }
    },
    [scheduleCollapse],
  );

  // Dentro do app o Python avisa o hover; no navegador usamos os eventos do documento.
  useEffect(() => {
    const unsubscribe = subscribeHover(onHover);
    let cleanup = () => undefined as void;
    void isDesktop().then((desktop) => {
      if (desktop) return;
      const enter = () => onHover(true);
      const leave = () => onHover(false);
      document.documentElement.addEventListener('mouseenter', enter);
      document.documentElement.addEventListener('mouseleave', leave);
      cleanup = () => {
        document.documentElement.removeEventListener('mouseenter', enter);
        document.documentElement.removeEventListener('mouseleave', leave);
      };
    });
    return () => {
      unsubscribe();
      cleanup();
    };
  }, [onHover]);

  const openMenu = useCallback((id: MenuId) => {
    setMenu(id);
    setMode((current) => (current === 'fullscreen' ? current : 'panel'));
  }, []);

  const toggleFullscreen = useCallback(() => {
    // O painel em tela cheia já nasce com o tamanho final (área útil da tela, sem a
    // barra de tarefas). Assim, enquanto a janela cresce, o conteúdo não é reorganizado.
    const root = document.documentElement.style;
    root.setProperty('--island-fullscreen-w', `${window.screen.availWidth}px`);
    root.setProperty('--island-fullscreen-h', `${window.screen.availHeight}px`);
    setMode((current) => (current === 'fullscreen' ? 'panel' : 'fullscreen'));
  }, []);

  const collapse = useCallback(() => {
    window.clearTimeout(collapseTimer.current);
    setMode('collapsed');
  }, []);

  const togglePinned = useCallback(() => setPinned((value) => !value), []);

  const openPalette = useCallback(() => {
    window.clearTimeout(collapseTimer.current);
    setMode((current) => (current === 'fullscreen' || current === 'panel' ? current : 'panel'));
    setPaletteOpen(true);
  }, []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  const sleep = useCallback((why: SleepReason = 'manual') => {
    if (live.current.alerts.length > 0) return; // com lembrete na tela, ela fica acordada
    window.clearTimeout(collapseTimer.current);
    setPaletteOpen(false);
    reason.current = why;
    setMode('sleep');
  }, []);

  const wake = useCallback((to: 'collapsed' | 'peek' = 'collapsed') => {
    lastActivity.current = Date.now();
    setMode((current) => (current === 'sleep' ? to : current));
  }, []);

  const sleepReason = useCallback(() => reason.current, []);
  const idleFor = useCallback(() => (hovering.current ? 0 : Date.now() - lastActivity.current), []);

  // A ilha mudou de tela: o painel em tela cheia passa a ter o tamanho da tela nova.
  useEffect(
    () =>
      onChannel<{ fullscreen_size?: [number, number] }>('island', (event) => {
        if (!event.fullscreen_size) return;
        const [width, height] = event.fullscreen_size;
        const root = document.documentElement.style;
        root.setProperty('--island-fullscreen-w', `${width}px`);
        root.setProperty('--island-fullscreen-h', `${height}px`);
      }),
    [],
  );

  // Atalho global (Ctrl+Alt+K, vindo do Python) abre a paleta.
  useEffect(
    () =>
      onChannel<{ action: string; menu?: MenuId | null }>('command', (event) => {
        if (event.action === 'palette') openPalette();
        else if (event.action === 'sleep') sleep('manual'); // "dormir" pela paleta, comando rápido, chat ou bandeja
        else if (event.action === 'wake') wake('peek'); // bandeja → Acordar
        else if (event.action === 'open') {
          // Bandeja ou botão "Abrir" da notificação do Windows: acorda e abre (um menu, se vier).
          wake('peek');
          if (event.menu && MENUS.some((item) => item.id === event.menu)) openMenu(event.menu);
        }
      }),
    [openPalette, sleep, wake, openMenu],
  );

  // Lembretes: os que já dispararam (ex.: com o app fechado) e os que disparam agora.
  const showAlert = useCallback((reminder: Reminder) => {
    setAlerts((current) => (current.some((r) => r.id === reminder.id) ? current : [...current, reminder]));
    setMode((current) => (current === 'collapsed' || current === 'sleep' ? 'peek' : current)); // lembrete acorda a KIRA
    if (live.current.settings.user.sounds) sounds.reminder();
  }, []);

  useEffect(() => {
    bridge
      .remindersList()
      .then((items) => items.filter((r) => r.status === 'fired').forEach(showAlert))
      .catch(() => undefined);
    return onChannel<{ kind: string; reminder?: Reminder; id?: string }>('notify', (event) => {
      if (event.kind === 'reminder' && event.reminder) showAlert(event.reminder);
      // Resolvido pelo botão da notificação do Windows: some da ilha também.
      else if (event.kind === 'reminder_resolved') setAlerts((current) => current.filter((r) => r.id !== event.id));
    });
  }, [showAlert]);

  const resolveAlert = useCallback(
    (reminder: Reminder, action: 'done' | 'snooze', minutes = 5) => {
      setAlerts((current) => current.filter((r) => r.id !== reminder.id));
      const request = action === 'done' ? bridge.reminderDismiss(reminder.id) : bridge.reminderSnooze(reminder.id, minutes);
      const later = minutes >= 60 && minutes % 60 === 0 ? `${minutes / 60} ${minutes === 60 ? 'hora' : 'horas'}` : `${minutes} minutos`;
      request
        .then(() => action === 'snooze' && notify.info(`Ok, te lembro de novo em ${later}.`))
        .catch((error) => notify.error(errorMessage(error)));
      if (live.current.alerts.length <= 1 && !hovering.current && live.current.mode === 'peek') scheduleCollapse(PEEK_LEAVE_DELAY_MS);
    },
    [notify, scheduleCollapse],
  );

  // Esc: fecha a paleta, sai da tela cheia e, depois, recolhe. Ctrl+K: paleta de comandos.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (live.current.paletteOpen) setPaletteOpen(false);
        else openPalette();
        return;
      }
      if (event.key !== 'Escape') return;
      if (live.current.paletteOpen) {
        setPaletteOpen(false);
        return;
      }
      setMode((current) => (current === 'fullscreen' ? 'panel' : current === 'collapsed' || current === 'sleep' ? current : 'collapsed'));
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [openPalette]);

  return (
    <IslandContext.Provider
      value={{
        mode, menu, pinned, openMenu, toggleFullscreen, collapse, togglePinned, paletteOpen, openPalette, closePalette, alerts, resolveAlert,
        sleep, wake, sleepReason, idleFor,
      }}
    >
      {children}
    </IslandContext.Provider>
  );
}

export function useIsland(): IslandContextValue {
  const context = useContext(IslandContext);
  if (!context) throw new Error('useIsland precisa de <IslandProvider>.');
  return context;
}
