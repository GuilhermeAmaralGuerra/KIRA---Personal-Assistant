import { cn } from '../../utils/cn';
import { WEEKDAYS } from './schedule';

/** Bolinhas S T Q Q S S D para escolher os dias (sempre fica pelo menos um). */
export function WeekdayPicker({ days, onChange, label }: { days: number[]; onChange: (days: number[]) => void; label: string }) {
  const toggle = (day: number) => {
    const next = days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort((a, b) => a - b);
    if (next.length) onChange(next);
  };
  return (
    <div className="weekday-picker" role="group" aria-label={label}>
      {WEEKDAYS.map(({ day, short, name }) => (
        <button
          key={day}
          type="button"
          className={cn('weekday-picker__day', days.includes(day) && 'weekday-picker__day--on')}
          aria-pressed={days.includes(day)}
          aria-label={name}
          title={name}
          onClick={() => toggle(day)}
        >
          {short}
        </button>
      ))}
    </div>
  );
}
