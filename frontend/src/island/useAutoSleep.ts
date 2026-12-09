import { useEffect, useRef } from 'react';

import { useChat } from '../features/chat/ChatProvider';
import { useSettings } from '../state/SettingsProvider';
import { useIsland } from './IslandProvider';
import { decideSleep } from './sleepRules';

/** De quanto em quanto tempo confere se é hora de dormir/acordar (barato: só compara números). */
const CHECK_MS = 15_000;

/** Faz a KIRA dormir e acordar sozinha (tempo sem uso e horário de dormir). Precisa estar dentro do ChatProvider. */
export function useAutoSleep(): void {
  const { mode, alerts, sleep, wake, sleepReason, idleFor } = useIsland();
  const { settings } = useSettings();
  const { live, pending } = useChat();

  const state = useRef({ mode, settings: settings.sleep, busy: false, needsUser: false });
  state.current = { mode, settings: settings.sleep, busy: Boolean(live), needsUser: pending.length > 0 || alerts.length > 0 };

  useEffect(() => {
    const check = () => {
      const current = state.current;
      const decision = decideSleep({ ...current, reason: sleepReason(), idleMs: idleFor(), now: new Date() });
      if (decision?.action === 'wake') wake();
      else if (decision?.action === 'sleep') sleep(decision.reason);
    };
    const timer = window.setInterval(check, CHECK_MS);
    return () => window.clearInterval(timer);
  }, [sleep, wake, sleepReason, idleFor]);
}
