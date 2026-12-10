import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';

import { bridge, errorMessage } from '../bridge/api';
import { onChannel } from '../bridge/events';
import type { AppInfo, BrowserEvent, Settings, SettingsPatch } from '../bridge/types';
import { useNotify } from './NotifyProvider';

interface SettingsContextValue {
  settings: Settings;
  app: AppInfo;
  update: (patch: SettingsPatch) => Promise<boolean>;
  replace: (settings: Settings) => void;
}

const SettingsContext = createContext<SettingsContextValue | null>(null);

/** Carrega as configurações do JSON (via Python) e aplica tema e cor de destaque. */
export function SettingsProvider({ children, fallback }: { children: ReactNode; fallback: ReactNode }) {
  const [state, setState] = useState<{ settings: Settings; app: AppInfo } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const notify = useNotify();

  useEffect(() => {
    bridge
      .getBootstrap()
      .then(setState)
      .catch((error) => setLoadError(errorMessage(error)));
  }, []);

  useEffect(() => {
    if (!state) return;
    const root = document.documentElement;
    root.dataset.theme = state.settings.user.theme;
    root.style.setProperty('--accent', state.settings.user.accent);
    // Tamanhos de cada modo vêm do Python: a janela e o conteúdo usam os mesmos números.
    for (const [mode, [width, height]] of Object.entries(state.app.island_sizes)) {
      root.style.setProperty(`--island-${mode}-w`, `${width}px`);
      root.style.setProperty(`--island-${mode}-h`, `${height}px`);
    }
  }, [state]);

  const replace = useCallback((settings: Settings) => {
    setState((current) => (current ? { ...current, settings } : current));
  }, []);

  // O Python também muda configurações sozinho (ex.: a KIRA acordou em outra tela depois de arrastada).
  useEffect(
    () =>
      onChannel<SettingsPatch>('settings', (patch) =>
        setState((current) => (current ? { ...current, settings: applyPatch(current.settings, patch) } : current)),
      ),
    [],
  );

  // A janela de login do navegador da KIRA fechou (pode ser bem depois de aberta): diz o que mudou.
  useEffect(
    () =>
      onChannel<BrowserEvent>('browser', (event) => {
        if (event.login_open || !event.sites) return;
        notify.info(
          event.sites.length
            ? `Logins salvos no navegador da KIRA (${event.sites.join(', ')}). Ela pede sua permissão antes de usar.`
            : 'Janela de login fechada.',
        );
      }),
    [notify],
  );

  const update = useCallback(
    async (patch: SettingsPatch) => {
      try {
        replace(await bridge.updateSettings(patch));
        return true;
      } catch (error) {
        notify.error(errorMessage(error));
        // Recarrega para desfazer qualquer valor que não foi aceito.
        bridge.getBootstrap().then((data) => replace(data.settings)).catch(() => undefined);
        return false;
      }
    },
    [notify, replace],
  );

  if (loadError) return <div className="boot-error">Não foi possível carregar: {loadError}</div>;
  if (!state) return <>{fallback}</>;

  return (
    <SettingsContext.Provider value={{ settings: state.settings, app: state.app, update, replace }}>
      {children}
    </SettingsContext.Provider>
  );
}

export function useSettings(): SettingsContextValue {
  const context = useContext(SettingsContext);
  if (!context) throw new Error('useSettings precisa de <SettingsProvider>.');
  return context;
}

/** Junta um pedaço de configurações (por seção) às configurações atuais. */
function applyPatch(settings: Settings, patch: SettingsPatch): Settings {
  const next: Record<string, unknown> = { ...settings };
  for (const [section, values] of Object.entries(patch)) {
    next[section] = { ...(settings[section as keyof Settings] as object), ...(values as object) };
  }
  return next as unknown as Settings;
}
