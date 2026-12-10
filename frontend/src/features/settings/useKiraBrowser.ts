/** Estado do navegador da KIRA e o botão de abrir a janela para o usuário fazer login. */
import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { onChannel } from '../../bridge/events';
import type { BrowserStatus } from '../../bridge/types';
import { useNotify } from '../../state/NotifyProvider';

export function useKiraBrowser() {
  const notify = useNotify();
  const [status, setStatus] = useState<BrowserStatus | null>(null);

  const refresh = useCallback(() => {
    bridge.browserStatus().then(setStatus).catch(() => undefined);
  }, []);

  // A janela de login abre e fecha fora da KIRA: o Python avisa pelo canal 'browser'.
  useEffect(() => {
    refresh();
    return onChannel('browser', refresh);
  }, [refresh]);

  const openLogin = useCallback(() => {
    bridge
      .browserLogin()
      .then(() => {
        notify.info('Entre nas suas contas e feche a janela do navegador quando terminar.');
        refresh();
      })
      .catch((error) => notify.error(errorMessage(error)));
  }, [notify, refresh]);

  return { status, refresh, openLogin };
}
