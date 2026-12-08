import { CollapsedView } from './CollapsedView';
import { CommandPalette } from './CommandPalette';
import { useIsland } from './IslandProvider';
import { PanelView } from './PanelView';
import { PeekView } from './PeekView';

/** Escolhe a visão de acordo com o modo atual da ilha. */
export function Island() {
  const { mode, paletteOpen } = useIsland();
  const expanded = mode === 'panel' || mode === 'fullscreen';
  return (
    <div className={`island island--${mode}`}>
      {mode === 'collapsed' && <CollapsedView />}
      {mode === 'peek' && <PeekView />}
      {expanded && <PanelView />}
      {expanded && paletteOpen && <CommandPalette />}
    </div>
  );
}
