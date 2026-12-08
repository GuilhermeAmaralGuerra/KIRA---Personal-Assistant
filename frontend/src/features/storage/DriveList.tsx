import { HardDrive } from 'lucide-react';

import type { Drive } from '../../bridge/types';
import { cn } from '../../utils/cn';
import { formatBytes } from '../../utils/format';

interface DriveListProps {
  drives: Drive[];
  /** Unidade escolhida para a análise (destacada). */
  selected?: string;
  onSelect?: (path: string) => void;
}

/** Unidades de disco com o espaço usado/livre. */
export function DriveList({ drives, selected, onSelect }: DriveListProps) {
  return (
    <ul className="drives">
      {drives.map((drive) => (
        <li key={drive.path}>
          <button
            type="button"
            className={cn('drive card', selected === drive.path && 'drive--selected')}
            onClick={() => onSelect?.(drive.path)}
            disabled={!onSelect}
            title={onSelect ? `Analisar o disco ${drive.label}` : undefined}
          >
            <HardDrive size={18} className="drive__icon" aria-hidden />
            <span className="drive__body">
              <span className="drive__head">
                <span className="drive__label">Disco {drive.label}</span>
                <span className="hint">
                  {formatBytes(drive.free)} livres de {formatBytes(drive.total)}
                </span>
              </span>
              <span className="meter">
                <span className={cn('meter__fill', drive.percent > 90 && 'meter__fill--high')} style={{ width: `${drive.percent}%` }} />
              </span>
            </span>
            <span className="drive__percent">{Math.round(drive.percent)}%</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
