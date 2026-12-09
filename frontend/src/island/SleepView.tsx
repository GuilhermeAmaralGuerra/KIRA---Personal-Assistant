import { Kira } from '../components/Kira';
import { useIsland } from './IslandProvider';

/** Modo dormir: pílula mini com a KIRA cochilando. Um clique a acorda. */
export function SleepView() {
  const { wake } = useIsland();
  return (
    <button type="button" className="sleep view-enter" onClick={() => wake('peek')} aria-label="KIRA dormindo. Clique para acordar" title="Dormindo · clique para acordar">
      <Kira size={26} mood="sleeping" className="sleep__kira" />
      <span className="sleep__zzz" aria-hidden>
        <span>z</span>
        <span>z</span>
        <span>z</span>
      </span>
    </button>
  );
}
