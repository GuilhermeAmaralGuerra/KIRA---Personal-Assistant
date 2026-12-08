import type { LucideIcon } from 'lucide-react';
import type { ButtonHTMLAttributes } from 'react';

import { cn } from '../utils/cn';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'ghost' | 'danger';
  icon?: LucideIcon;
}

export function Button({ variant = 'ghost', icon: Icon, className, children, type = 'button', ...props }: ButtonProps) {
  return (
    <button type={type} className={cn('btn', `btn--${variant}`, className)} {...props}>
      {Icon && <Icon size={15} aria-hidden />}
      {children}
    </button>
  );
}

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: LucideIcon;
  label: string;
  active?: boolean;
  size?: number;
}

export function IconButton({ icon: Icon, label, active, size = 16, className, type = 'button', ...props }: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={cn('icon-btn', active && 'icon-btn--active', className)}
      {...props}
    >
      <Icon size={size} aria-hidden />
    </button>
  );
}
