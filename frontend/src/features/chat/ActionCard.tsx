/** Cartão de uma ação da KIRA no PC ("Abrindo Spotify", "Movendo 12 arquivos"...). */
import { Ban, Check, CircleAlert, ExternalLink, FolderOpen, LoaderCircle, ShieldAlert, ShieldQuestion } from 'lucide-react';

import { bridge, errorMessage } from '../../bridge/api';
import type { ChatAction } from '../../bridge/types';
import { Button } from '../../components/Button';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';

const STATUS_ICON = {
  running: LoaderCircle,
  awaiting: ShieldQuestion,
  done: Check,
  error: CircleAlert,
  denied: Ban,
};

const STATUS_TEXT = { running: 'fazendo...', awaiting: 'esperando você', done: 'feito', error: 'não deu certo', denied: 'negada' };

interface ActionCardProps {
  action: ChatAction;
  onDecide?: (decision: 'allow' | 'always' | 'deny') => void;
}

export function ActionCard({ action, onDecide }: ActionCardProps) {
  const notify = useNotify();
  const Icon = action.status === 'awaiting' && action.risk === 'danger' ? ShieldAlert : STATUS_ICON[action.status];
  const awaiting = action.status === 'awaiting';

  const openItem = (item: ChatAction['items'][number]) => {
    const request = item.url ? bridge.openUrl(item.url) : item.path ? bridge.revealPath(item.path) : null;
    request?.catch((error) => notify.error(errorMessage(error)));
  };

  return (
    <div
      className={cn('action-card', `action-card--${action.status}`, awaiting && action.risk === 'danger' && 'action-card--danger')}
      role={awaiting ? 'alertdialog' : undefined}
      aria-label={awaiting ? action.question : undefined}
    >
      <div className="action-card__head">
        <span className="action-card__icon">
          <Icon size={14} aria-hidden className={action.status === 'running' ? 'spin' : undefined} />
        </span>
        <span className="action-card__label">{action.label}</span>
        {!awaiting && <span className="action-card__status">{action.detail || STATUS_TEXT[action.status]}</span>}
      </div>

      {awaiting && (
        <div className="action-card__ask">
          <p>{action.question}</p>
          <div className="action-card__buttons">
            <Button variant={action.risk === 'danger' ? 'danger' : 'primary'} onClick={() => onDecide?.('allow')}>
              {action.allow_label ?? 'Permitir'}
            </Button>
            {action.allow_always && <Button onClick={() => onDecide?.('always')}>{action.always_label ?? 'Sempre permitir'}</Button>}
            <Button onClick={() => onDecide?.('deny')}>Negar</Button>
          </div>
        </div>
      )}

      {action.status === 'done' && action.items.length > 0 && (
        <ul className="action-card__items">
          {action.items.slice(0, 8).map((item, index) => (
            <li key={`${item.label}-${index}`}>
              <button type="button" onClick={() => openItem(item)} title={item.url ?? item.path}>
                {item.url ? <ExternalLink size={12} aria-hidden /> : <FolderOpen size={12} aria-hidden />}
                <span>{item.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
