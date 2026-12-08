import { ChatProvider } from './features/chat/ChatProvider';
import { MusicProvider } from './features/music/MusicProvider';
import { SystemMediaProvider } from './features/music/SystemMediaProvider';
import { Island } from './island/Island';
import { IslandProvider } from './island/IslandProvider';
import { NotifyProvider } from './state/NotifyProvider';
import { SettingsProvider } from './state/SettingsProvider';

export function App() {
  return (
    <NotifyProvider>
      <SettingsProvider fallback={<div className="boot" aria-label="Carregando" />}>
        <IslandProvider>
          <MusicProvider>
            <SystemMediaProvider>
              <ChatProvider>
                <Island />
              </ChatProvider>
            </SystemMediaProvider>
          </MusicProvider>
        </IslandProvider>
      </SettingsProvider>
    </NotifyProvider>
  );
}
