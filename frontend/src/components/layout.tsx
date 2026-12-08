/** Blocos de layout dos menus: cabeçalho, seção, linha de configuração e estado vazio. */
import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';

import { cn } from '../utils/cn';

export function MenuHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="menu-header">
      <div>
        <h1 className="menu-header__title">{title}</h1>
        {subtitle && <p className="menu-header__subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="menu-header__actions">{actions}</div>}
    </header>
  );
}

export function Section({ title, children, className }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <section className={cn('section', className)}>
      {title && <h2 className="section__title">{title}</h2>}
      {children}
    </section>
  );
}

/** Linha "rótulo + descrição à esquerda, controle à direita". */
export function SettingRow({ label, description, children }: { label: string; description?: string; children: ReactNode }) {
  return (
    <div className="setting-row">
      <div className="setting-row__text">
        <span className="setting-row__label">{label}</span>
        {description && <span className="setting-row__description">{description}</span>}
      </div>
      <div className="setting-row__control">{children}</div>
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }: { icon: LucideIcon; title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <span className="empty__icon">
        <Icon size={22} aria-hidden />
      </span>
      <p className="empty__title">{title}</p>
      {description && <p className="empty__description">{description}</p>}
      {action}
    </div>
  );
}

export function Meter({ value, label }: { value: number; label: string }) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className="meter" role="meter" aria-label={label} aria-valuenow={Math.round(clamped)} aria-valuemin={0} aria-valuemax={100}>
      <div className={cn('meter__fill', clamped > 85 && 'meter__fill--high')} style={{ width: `${clamped}%` }} />
    </div>
  );
}
