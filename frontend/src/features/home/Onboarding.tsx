/** Boas-vindas (primeira vez): nome, conexão com o Claude e atalhos. */
import { CircleCheck, Keyboard, PartyPopper, Plug } from 'lucide-react';
import { useState } from 'react';

import { Button } from '../../components/Button';
import { Kira } from '../../components/Kira';
import { useIsland } from '../../island/IslandProvider';
import { useSettings } from '../../state/SettingsProvider';
import { sounds } from '../../utils/sounds';
import { isConnected, useChat } from '../chat/ChatProvider';

export function Onboarding() {
  const { settings, app, update } = useSettings();
  const { connection } = useChat();
  const { openMenu } = useIsland();
  const [name, setName] = useState(settings.user.name);
  const connected = isConnected(connection);

  const finish = async () => {
    if (await update({ user: { name: name.trim(), onboarded: true } })) {
      if (settings.user.sounds) sounds.woof();
    }
  };

  return (
    <section className="onboarding card" aria-label="Boas-vindas">
      <header className="onboarding__header">
        <Kira size={56} animated greet="bark" />
        <div>
          <p className="onboarding__title">Oi! Eu sou a {app.assistant_name} 🐶</p>
          <p className="muted">Três passos rápidos e eu fico pronta para te ajudar no PC.</p>
        </div>
      </header>
      <ol className="onboarding__steps">
        <li>
          <span className="onboarding__label">1. Como posso te chamar?</span>
          <input className="input input--compact" value={name} maxLength={40} placeholder="Seu nome" aria-label="Seu nome" onChange={(e) => setName(e.target.value)} />
        </li>
        <li>
          <span className="onboarding__label">2. Conecte o seu Claude (eu penso com a sua assinatura)</span>
          {connected ? (
            <span className="onboarding__ok">
              <CircleCheck size={15} aria-hidden /> Conectado
            </span>
          ) : (
            <Button icon={Plug} onClick={() => openMenu('chat')}>
              Conectar
            </Button>
          )}
        </li>
        <li>
          <span className="onboarding__label">3. Atalhos</span>
          <span className="onboarding__keys">
            <Keyboard size={14} aria-hidden /> <kbd>{app.hotkey}</kbd> de qualquer lugar · <kbd>Ctrl+K</kbd> na KIRA · ou passe o mouse na pílula
          </span>
        </li>
      </ol>
      <footer className="onboarding__footer">
        <Button variant="primary" icon={PartyPopper} onClick={() => void finish()}>
          Pronto, vamos lá!
        </Button>
      </footer>
    </section>
  );
}
