import { ShieldAlert } from 'lucide-react';
import type { ReactNode } from 'react';

import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';

/** Aviso: a KIRA e o Claude têm acesso à memória (mostrado no guia e no menu Memória). */
export function MemoryPrivacyNotice({ compact = false, action }: { compact?: boolean; action?: ReactNode }) {
  const { app } = useSettings();
  return (
    <aside className={cn('privacy-notice', compact && 'privacy-notice--compact')} role="note">
      <ShieldAlert size={18} aria-hidden className="privacy-notice__icon" />
      <div className="privacy-notice__body">
        <p className="privacy-notice__title">A KIRA e o Claude têm acesso à sua memória</p>
        <ul>
          <li>
            Os arquivos ficam <strong>só neste PC</strong>, em <code>{app.memory_dir}</code>.
          </li>
          <li>
            Em cada conversa, o índice (<code>MEMORIA.md</code>) vai junto com a sua mensagem para o Claude, e a KIRA pode{' '}
            <strong>ler e alterar</strong> os arquivos dessa pasta enquanto conversa com você.
          </li>
          {!compact && (
            <>
              <li>
                O que é enviado passa pelos servidores da Anthropic, como qualquer mensagem do chat, e segue as regras da sua
                conta Claude.
              </li>
              <li>
                A KIRA não acessa nada fora dessa pasta. Ela foi orientada a não guardar senhas, dados bancários ou documentos,
                mas evite digitar esse tipo de informação.
              </li>
            </>
          )}
          <li>Você pode ver, editar e apagar tudo, ou desligar a memória, no menu Memória.</li>
        </ul>
        {action && <div className="privacy-notice__action">{action}</div>}
      </div>
    </aside>
  );
}
