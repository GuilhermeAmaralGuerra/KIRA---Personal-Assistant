import { ChevronUp, Command, Maximize2, Minimize2, Moon, Pin, PinOff } from 'lucide-react';

import { IconButton } from '../components/Button';
import { Kira } from '../components/Kira';
import { AgendaMenu } from '../features/agenda/AgendaMenu';
import { ChatMenu } from '../features/chat/ChatMenu';
import { useChat } from '../features/chat/ChatProvider';
import { FilesMenu } from '../features/files/FilesMenu';
import { HomeMenu } from '../features/home/HomeMenu';
import { MemoryMenu } from '../features/memory/MemoryMenu';
import { MiniPlayer } from '../features/music/MiniPlayer';
import { MusicMenu } from '../features/music/MusicMenu';
import { NotesMenu } from '../features/notes/NotesMenu';
import { ProfileMenu } from '../features/profile/ProfileMenu';
import { RoutinesMenu } from '../features/routines/RoutinesMenu';
import { TasksMenu } from '../features/tasks/TasksMenu';
import { SettingsMenu } from '../features/settings/SettingsMenu';
import { SystemMenu } from '../features/system/SystemMenu';
import { useSettings } from '../state/SettingsProvider';
import { cn } from '../utils/cn';
import { useIsland } from './IslandProvider';
import { MENUS, menuById, type MenuId } from './menus';

const MENU_COMPONENTS: Record<MenuId, () => JSX.Element> = {
  home: HomeMenu,
  chat: ChatMenu,
  agenda: AgendaMenu,
  tasks: TasksMenu,
  routines: RoutinesMenu,
  memory: MemoryMenu,
  music: MusicMenu,
  files: FilesMenu,
  notes: NotesMenu,
  system: SystemMenu,
  profile: ProfileMenu,
  settings: SettingsMenu,
};

/** Painel com menus (também usado em tela cheia). */
export function PanelView() {
  const { app } = useSettings();
  const { mode, menu, pinned, openMenu, toggleFullscreen, collapse, togglePinned, openPalette, sleep } = useIsland();
  const { mood, unseenReply, pending } = useChat();
  const isFullscreen = mode === 'fullscreen';
  const ActiveMenu = MENU_COMPONENTS[menu];

  return (
    <div className={cn('panel view-enter', isFullscreen && 'panel--fullscreen')}>
      <header className="panel__header">
        <div className="panel__brand">
          <Kira size={30} animated mood={mood} />
          <span className="panel__name">{app.assistant_name}</span>
          <span className="panel__crumb">/ {menuById(menu).label}</span>
        </div>
        <div className="panel__actions">
          <IconButton icon={Command} label="Paleta de comandos (Ctrl+K)" onClick={openPalette} />
          {!isFullscreen && (
            <IconButton
              icon={pinned ? PinOff : Pin}
              label={pinned ? 'Desafixar (volta a recolher sozinha)' : 'Fixar aberta'}
              active={pinned}
              onClick={togglePinned}
            />
          )}
          <IconButton icon={isFullscreen ? Minimize2 : Maximize2} label={isFullscreen ? 'Sair da tela cheia' : 'Tela cheia'} onClick={toggleFullscreen} />
          <IconButton icon={Moon} label="Dormir (modo dormir)" onClick={() => sleep()} />
          <IconButton icon={ChevronUp} label="Recolher" onClick={collapse} />
        </div>
      </header>

      <div className="panel__body">
        <nav className="sidebar" aria-label="Menus">
          <ul>
            {MENUS.map(({ id, label, icon: Icon }) => (
              <li key={id}>
                <button
                  type="button"
                  aria-current={id === menu ? 'page' : undefined}
                  className={cn('sidebar__item', id === menu && 'sidebar__item--active')}
                  onClick={() => openMenu(id)}
                >
                  <Icon size={16} aria-hidden />
                  <span>{label}</span>
                  {id === 'chat' && (pending.length > 0 || unseenReply) && id !== menu && (
                    <span className={pending.length ? 'sidebar__badge sidebar__badge--alert' : 'sidebar__badge'} aria-label="Novidade" />
                  )}
                </button>
              </li>
            ))}
          </ul>
          <MiniPlayer layout="stacked" />
        </nav>
        <main className="panel__content" key={menu}>
          <ActiveMenu />
        </main>
      </div>
    </div>
  );
}
