import { ArrowLeft, ExternalLink, File, FileArchive, FileAudio, FileCode, FileImage, FileText, FileVideo, Folder, FolderSearch, Search, X, type LucideIcon } from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { FileEntry, QuickFolder } from '../../bridge/types';
import { IconButton } from '../../components/Button';
import { Segmented } from '../../components/controls';
import { EmptyState, MenuHeader } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';
import { formatBytes, formatDateTime } from '../../utils/format';
import { StorageAnalyzer } from '../storage/StorageAnalyzer';

const ICONS_BY_EXTENSION: [string[], LucideIcon][] = [
  [['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg', 'heic'], FileImage],
  [['mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac', 'opus'], FileAudio],
  [['mp4', 'mkv', 'avi', 'mov', 'webm'], FileVideo],
  [['zip', 'rar', '7z', 'tar', 'gz'], FileArchive],
  [['txt', 'md', 'pdf', 'doc', 'docx', 'rtf', 'odt'], FileText],
  [['js', 'ts', 'tsx', 'py', 'json', 'html', 'css', 'java', 'cs', 'cpp', 'go', 'rs'], FileCode],
];

function iconFor(entry: FileEntry): LucideIcon {
  if (entry.is_dir) return Folder;
  return ICONS_BY_EXTENSION.find(([extensions]) => extensions.includes(entry.extension))?.[1] ?? File;
}

type FilesMode = 'browse' | 'space';

const MODES: { value: FilesMode; label: string }[] = [
  { value: 'browse', label: 'Navegar' },
  { value: 'space', label: 'Espaço ocupado' },
];

interface View {
  path: string;
  parent: string | null;
  entries: FileEntry[];
  search?: { query: string; truncated: boolean };
}

export function FilesMenu() {
  const notify = useNotify();
  const [quickFolders, setQuickFolders] = useState<QuickFolder[]>([]);
  const [view, setView] = useState<View | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<FilesMode>('browse');

  const run = useCallback(async (load: () => Promise<View>) => {
    setLoading(true);
    setError(null);
    try {
      setView(await load());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const navigate = useCallback(
    (path: string) => {
      setQuery('');
      void run(() => bridge.listDirectory(path));
    },
    [run],
  );

  useEffect(() => {
    bridge
      .getQuickFolders()
      .then((folders) => {
        setQuickFolders(folders);
        if (folders.length > 0) navigate(folders[0].path);
      })
      .catch((err) => setError(errorMessage(err)));
  }, [navigate]);

  const search = (event: FormEvent) => {
    event.preventDefault();
    if (!view) return;
    void run(async () => {
      const result = await bridge.searchFiles(view.path, query);
      return { path: result.path, parent: view.parent, entries: result.entries, search: { query: result.query, truncated: result.truncated } };
    });
  };

  const openEntry = (entry: FileEntry) => {
    if (entry.is_dir) navigate(entry.path);
    else bridge.openPath(entry.path).catch((err) => notify.error(errorMessage(err)));
  };

  const reveal = (entry: FileEntry) => bridge.revealPath(entry.path).catch((err) => notify.error(errorMessage(err)));

  return (
    <div className="files">
      <MenuHeader title="Arquivos" subtitle="Clique para abrir pastas; arquivos abrem no programa padrão." />
      <div className="files__modes">
        <Segmented label="Modo de visualização" value={mode} options={MODES} onChange={setMode} />
      </div>

      <div className="chips" role="tablist" aria-label="Pastas rápidas">
        {quickFolders.map((folder) => (
          <button
            key={folder.id}
            type="button"
            role="tab"
            aria-selected={view?.path === folder.path && !view.search}
            className={cn('chip', view?.path === folder.path && !view.search && 'chip--active')}
            onClick={() => navigate(folder.path)}
          >
            {folder.label}
          </button>
        ))}
      </div>

      {mode === 'space' ? (
        view && <StorageAnalyzer key={view.path} root={view.path} />
      ) : (
        <>
        <div className="files__toolbar">
          <IconButton
            icon={ArrowLeft}
            label={view?.search ? 'Voltar para a pasta' : 'Pasta acima'}
            disabled={!view || (!view.parent && !view.search)}
            onClick={() => view && navigate(view.search ? view.path : (view.parent ?? view.path))}
          />
          <p className="files__path" title={view?.path}>
            {view?.search ? `Resultados para “${view.search.query}” em ${view.path}` : view?.path ?? '—'}
          </p>
          <form className="search-field search-field--compact" onSubmit={search}>
            <Search size={14} aria-hidden />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Buscar nesta pasta" aria-label="Buscar arquivos" />
            {query && (
              <button type="button" className="search-field__clear" aria-label="Limpar busca" onClick={() => view && navigate(view.path)}>
                <X size={13} />
              </button>
            )}
          </form>
        </div>

        {error ? (
          <EmptyState icon={FolderSearch} title="Não foi possível abrir" description={error} />
        ) : loading && !view ? (
          <p className="muted">Carregando...</p>
        ) : view && view.entries.length === 0 ? (
          <EmptyState icon={Folder} title={view.search ? 'Nada encontrado' : 'Pasta vazia'} />
        ) : (
          <ul className={cn('file-list', loading && 'file-list--loading')}>
            {view?.entries.map((entry) => {
              const Icon = iconFor(entry);
              return (
                <li key={entry.path} className="file-row">
                  <button type="button" className="file-row__main" onClick={() => openEntry(entry)} title={entry.path}>
                    <Icon size={17} className={entry.is_dir ? 'file-row__icon--folder' : 'file-row__icon'} aria-hidden />
                    <span className="file-row__name">{entry.name}</span>
                    <span className="file-row__meta">{entry.is_dir ? 'Pasta' : formatBytes(entry.size)}</span>
                    <span className="file-row__meta file-row__date">{formatDateTime(entry.modified)}</span>
                  </button>
                  <IconButton icon={ExternalLink} label="Mostrar no Explorador" onClick={() => void reveal(entry)} size={14} />
                </li>
              );
            })}
          </ul>
        )}
        {view?.search?.truncated && <p className="hint">Mostrando os primeiros resultados. Refine a busca para encontrar mais.</p>}
        </>
      )}
    </div>
  );
}
