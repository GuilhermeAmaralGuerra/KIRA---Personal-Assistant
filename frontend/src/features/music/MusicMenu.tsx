import { useState } from 'react';

import { Segmented } from '../../components/controls';
import { MenuHeader } from '../../components/layout';
import { LocalLibrary } from './LocalLibrary';
import { useMusic } from './MusicProvider';
import { useSystemMedia } from './SystemMediaProvider';
import { SystemNowPlaying } from './SystemNowPlaying';

type MusicTab = 'pc' | 'local';

const TABS: { value: MusicTab; label: string }[] = [
  { value: 'pc', label: 'Tocando no PC' },
  { value: 'local', label: 'Arquivos locais' },
];

/** Menu Músicas: o que toca em outros apps (Spotify, YouTube Music...) e a biblioteca local. */
export function MusicMenu() {
  const { media } = useSystemMedia();
  const { isPlaying: isLocalPlaying } = useMusic();
  // Abre na aba que tem algo acontecendo: o player local só ganha se estiver tocando.
  const [tab, setTab] = useState<MusicTab>(() => (isLocalPlaying && !media ? 'local' : 'pc'));

  return (
    <div className="music">
      <MenuHeader title="Músicas" subtitle="Spotify, YouTube Music e outros players do PC, ou arquivos de uma pasta." />
      <div className="music__tabs">
        <Segmented label="Origem das músicas" value={tab} options={TABS} onChange={setTab} />
      </div>
      {tab === 'pc' ? <SystemNowPlaying /> : <LocalLibrary />}
    </div>
  );
}
