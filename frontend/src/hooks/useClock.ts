import { useEffect, useState } from 'react';

/** Data/hora atual, atualizada a cada segundo (ou minuto, se os segundos não forem exibidos). */
export function useClock(withSeconds = false): Date {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const interval = withSeconds ? 1000 : 60_000;
    // Alinha o primeiro tique com a virada do segundo/minuto.
    const delay = interval - (Date.now() % interval);
    let timer = window.setTimeout(function tick() {
      setNow(new Date());
      timer = window.setTimeout(tick, interval - (Date.now() % interval));
    }, delay);
    return () => window.clearTimeout(timer);
  }, [withSeconds]);

  return now;
}
