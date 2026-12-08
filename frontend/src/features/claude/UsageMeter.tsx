import { Gauge } from 'lucide-react';

import type { RateLimit, UsageWindow } from '../../bridge/types';
import { Meter } from '../../components/layout';
import { cn } from '../../utils/cn';

const resetFormatter = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', hour: '2-digit', minute: '2-digit' });

function percent(window: UsageWindow | null): number | null {
  return window?.utilization == null ? null : Math.round(window.utilization * 100);
}

function resetText(window: UsageWindow | null): string {
  return window?.resets_at ? `renova ${resetFormatter.format(window.resets_at * 1000)}` : '';
}

/** Uso do plano Claude do usuário (janela de 5 horas e semana), informado pelo Claude Code. */
export function UsageMeter({ rateLimit, variant = 'full' }: { rateLimit: RateLimit | null; variant?: 'full' | 'chip' }) {
  const session = percent(rateLimit?.five_hour ?? null);
  const week = percent(rateLimit?.seven_day ?? null);
  const blocked = rateLimit?.status === 'rejected';
  const warning = rateLimit?.status === 'allowed_warning';

  if (variant === 'chip') {
    if (session == null && week == null) return null;
    const title = [
      session != null && `Sessão (5h): ${session}% usado ${resetText(rateLimit?.five_hour ?? null)}`,
      week != null && `Semana: ${week}% usado ${resetText(rateLimit?.seven_day ?? null)}`,
    ]
      .filter(Boolean)
      .join('\n');
    return (
      <span className={cn('usage-chip', warning && 'usage-chip--warning', blocked && 'usage-chip--blocked')} title={title}>
        <Gauge size={13} aria-hidden />
        {session != null && <span>5h {session}%</span>}
        {week != null && <span>sem. {week}%</span>}
      </span>
    );
  }

  if (session == null && week == null) {
    return <p className="hint">O uso do seu plano aparece aqui depois da primeira conversa.</p>;
  }
  return (
    <div className="usage">
      {[
        { label: 'Sessão (5 horas)', value: session, window: rateLimit?.five_hour ?? null },
        { label: 'Semana', value: week, window: rateLimit?.seven_day ?? null },
      ].map(({ label, value, window }) =>
        value == null ? null : (
          <div key={label} className="usage__row">
            <span className="usage__label">{label}</span>
            <Meter value={value} label={`${label}: ${value}% usado`} />
            <span className="usage__value">{value}%</span>
            <span className="usage__reset">{resetText(window)}</span>
          </div>
        ),
      )}
      {blocked && <p className="usage__blocked">Limite atingido: a KIRA volta a responder quando o plano renovar.</p>}
      {warning && !blocked && <p className="usage__warning">Você está perto do limite do seu plano.</p>}
    </div>
  );
}
