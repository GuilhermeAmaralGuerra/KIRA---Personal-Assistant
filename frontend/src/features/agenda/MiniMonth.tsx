/** Mini calendário do painel do Dia: navegar entre meses e pular para um dia. */
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useEffect, useState } from 'react';

import { IconButton } from '../../components/Button';
import { cn } from '../../utils/cn';
import { MONTHS, WEEKDAY_LETTER, addMonths, monthGrid, startOfMonth, todayKey } from './calendar';

export function MiniMonth({ selected, weekStart, marked, onPick }: { selected: string; weekStart: 0 | 1; marked: Set<string>; onPick: (key: string) => void }) {
  const [month, setMonth] = useState(startOfMonth(selected));
  useEffect(() => setMonth(startOfMonth(selected)), [selected]);
  const today = todayKey();
  const grid = monthGrid(month, weekStart);
  return (
    <div className="mini-month">
      <div className="mini-month__head">
        <IconButton icon={ChevronLeft} size={14} label="Mês anterior" onClick={() => setMonth(addMonths(month, -1))} />
        <span>
          {MONTHS[Number(month.slice(5, 7)) - 1]} {month.slice(0, 4)}
        </span>
        <IconButton icon={ChevronRight} size={14} label="Próximo mês" onClick={() => setMonth(addMonths(month, 1))} />
      </div>
      <div className="mini-month__grid">
        {Array.from({ length: 7 }, (_, index) => (
          <span key={index} className="mini-month__letter">
            {WEEKDAY_LETTER[(index + weekStart) % 7]}
          </span>
        ))}
        {grid.map((key) => (
          <button
            key={key}
            type="button"
            className={cn(
              'mini-month__day',
              key.slice(0, 7) !== month.slice(0, 7) && 'mini-month__day--other',
              key === today && 'mini-month__day--today',
              key === selected && 'mini-month__day--selected',
              marked.has(key) && 'mini-month__day--marked',
            )}
            onClick={() => onPick(key)}
          >
            {Number(key.slice(8))}
          </button>
        ))}
      </div>
    </div>
  );
}
