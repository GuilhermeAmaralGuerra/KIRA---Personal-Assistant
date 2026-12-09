import { CollapsedView } from './CollapsedView';
import { CommandPalette } from './CommandPalette';
import { useIsland } from './IslandProvider';
import { PanelView } from './PanelView';
import { PeekView } from './PeekView';
import { SleepView } from './SleepView';
import { useAutoSleep } from './useAutoSleep';

/** Escolhe a visão de acordo com o modo atual da ilha. */
export function Island() {
  const { mode, paletteOpen } = useIsland();
  useAutoSleep();
  const expanded = mode === 'panel' || mode === 'fullscreen';
  return (
    <div className={`island island--${mode}`}>
      {mode === 'collapsed' && <CollapsedView />}
      {mode === 'sleep' && <SleepView />}
      {mode === 'peek' && <PeekView />}
      {expanded && <PanelView />}
      {expanded && paletteOpen && <CommandPalette />}
    </div>
  );
}
