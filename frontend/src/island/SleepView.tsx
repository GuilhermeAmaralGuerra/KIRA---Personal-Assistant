import { useEffect, type KeyboardEvent, type MouseEvent, type PointerEvent } from 'react';

import { bridge } from '../bridge/api';
import { onChannel } from '../bridge/events';
import { Kira } from '../components/Kira';
import { useIsland } from './IslandProvider';

/**
 * Modo dormir: pílula mini com a KIRA cochilando.
 *
 * Arrastar leva a pílula para qualquer lugar (inclusive outra tela); um clique a acorda, e ela
 * acorda no topo da tela onde estiver. Quem move a janela é o Python: como a janela anda junto
 * com o mouse, o WebView não percebe o arraste; o Python avisa no fim se foi arraste ou clique.
 */
export function SleepView() {
  const { wake } = useIsland();

  useEffect(
    () =>
      onChannel<{ drag_end?: { moved: boolean } }>('island', (event) => {
        if (event.drag_end && !event.drag_end.moved) wake('peek');
      }),
    [wake],
  );

  const press = (event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    event.preventDefault();
    void bridge.sleepDrag().catch(() => wake('peek'));
  };

  // Teclado (Enter/Espaço): acorda. Cliques do mouse já são tratados no aperto (press).
  const keyboardClick = (event: MouseEvent<HTMLButtonElement>) => {
    if (event.detail === 0) wake('peek');
  };
  const escape = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === 'Escape') event.currentTarget.blur();
  };

  return (
    <button
      type="button"
      className="sleep view-enter"
      onPointerDown={press}
      onClick={keyboardClick}
      onKeyDown={escape}
      aria-label="KIRA dormindo. Clique para acordar ou arraste para mudar de lugar"
      title="Dormindo · clique para acordar · arraste para mudar de lugar"
    >
      <Kira size={22} mood="sleeping" className="sleep__kira" />
      <span className="sleep__zzz" aria-hidden>
        <span>z</span>
        <span>z</span>
        <span>z</span>
      </span>
    </button>
  );
}
