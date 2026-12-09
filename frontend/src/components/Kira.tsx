/**
 * A KIRA: mascote e assistente (uma bulldog cartunesca).
 *
 * O desenho vem de `assets/mascot.svg` (o mesmo arquivo que gera o ícone do .exe) e é
 * inserido inline para que o CSS consiga animar cada parte (olhos, boca, língua...).
 * Com `animated`, ela pisca com frequência e, de tempos em tempos, late, mostra a
 * língua ou inclina a cabeça.
 */
import { useEffect, useState } from 'react';

import kiraSvg from '../assets/mascot.svg?raw';
import { cn } from '../utils/cn';

export type KiraAction = 'idle' | 'blink' | 'bark' | 'blep' | 'tilt';
/** Estado da assistente (contínuo): pausa as ações aleatórias enquanto dura. */
export type KiraMood = 'idle' | 'thinking' | 'talking' | 'working' | 'happy' | 'sad' | 'alert' | 'sleeping';

/** Duração de cada ação (precisa casar com as animações em styles/kira.css). */
const ACTION_DURATION_MS: Record<Exclude<KiraAction, 'idle'>, number> = {
  blink: 220,
  bark: 950,
  blep: 1700,
  tilt: 1300,
};

/** Piscar é o mais comum; latir, língua e inclinar são "surpresas". */
const ACTION_WEIGHTS: [Exclude<KiraAction, 'idle'>, number][] = [
  ['blink', 5],
  ['bark', 2],
  ['blep', 2],
  ['tilt', 1],
];

const MIN_PAUSE_MS = 2500;
const MAX_PAUSE_MS = 6500;

function pickAction(): Exclude<KiraAction, 'idle'> {
  const total = ACTION_WEIGHTS.reduce((sum, [, weight]) => sum + weight, 0);
  let roll = Math.random() * total;
  for (const [action, weight] of ACTION_WEIGHTS) {
    roll -= weight;
    if (roll <= 0) return action;
  }
  return 'blink';
}

const prefersReducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

interface KiraProps {
  size?: number;
  animated?: boolean;
  /** Ação disparada uma vez ao aparecer (ex.: latir ao abrir o chat). */
  greet?: Exclude<KiraAction, 'idle' | 'blink'>;
  /** Expressão ligada ao que a KIRA está fazendo (pensando, falando, executando...). */
  mood?: KiraMood;
  className?: string;
}

export function Kira({ size = 32, animated = false, greet, mood = 'idle', className }: KiraProps) {
  const [action, setAction] = useState<KiraAction>('idle');
  const busy = mood !== 'idle';

  useEffect(() => {
    if (!animated || busy || prefersReducedMotion()) {
      setAction('idle');
      return;
    }
    let timer: number;

    const perform = (next: Exclude<KiraAction, 'idle'>) => {
      setAction(next);
      timer = window.setTimeout(() => {
        setAction('idle');
        schedule();
      }, ACTION_DURATION_MS[next]);
    };
    const schedule = () => {
      const pause = MIN_PAUSE_MS + Math.random() * (MAX_PAUSE_MS - MIN_PAUSE_MS);
      timer = window.setTimeout(() => perform(pickAction()), pause);
    };

    if (greet) timer = window.setTimeout(() => perform(greet), 350);
    else schedule();
    return () => window.clearTimeout(timer);
  }, [animated, greet, busy]);

  return (
    <span
      className={cn('kira', className)}
      data-action={action}
      data-mood={mood}
      style={{ width: size, height: size }}
      aria-hidden
      // SVG local e estático (não vem do usuário).
      dangerouslySetInnerHTML={{ __html: kiraSvg }}
    />
  );
}
