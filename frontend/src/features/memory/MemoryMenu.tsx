/**
 * Memória da KIRA: o que ela sabe sobre o usuário, em arquivos .md e .json.
 * O usuário vê, edita, cria e apaga tudo aqui, e pode desligar a memória. Abas: Arquivos, Mapa (o
 * "cérebro"), Histórico (o que mudou, com restaurar) e Visão geral (saúde e memória de longo prazo).
 */
import { Brain, Braces, Eraser, FilePlus, FileText, FolderOpen, Save, Search, Trash2, TriangleAlert, Undo2, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { MemoryFile, MemoryFileContent, MemorySearch, MemorySummary } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented, Toggle } from '../../components/controls';
import { EmptyState, MenuHeader } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { formatBytes, formatDateTime } from '../../utils/format';
import { useChat } from '../chat/ChatProvider';
import { takeMemoryFile } from './focus';
import { MemoryHistoryPanel } from './MemoryHistory';
import { MemoryMap } from './MemoryMap';
import { MemoryOverview } from './MemoryOverview';
import { MemoryPrivacyNotice } from './MemoryPrivacyNotice';

type Tab = 'files' | 'map' | 'history' | 'overview';
const TABS: { value: Tab; label: string }[] = [
  { value: 'files', label: 'Arquivos' },
  { value: 'map', label: 'Mapa' },
  { value: 'history', label: 'Histórico' },
  { value: 'overview', label: 'Visão geral' },
];

const INDEX_FILE = 'MEMORIA.md';
const MIN_SEARCH = 2;
const SEARCH_DELAY_MS = 200;

export function MemoryMenu() {
  const { settings, update } = useSettings();
  const { memoryVersion } = useChat();
  const notify = useNotify();
  const [summary, setSummary] = useState<MemorySummary | null>(null);
  const [selected, setSelected] = useState<string>(INDEX_FILE);
  const [file, setFile] = useState<MemoryFileContent | null>(null);
  const [draft, setDraft] = useState('');
  const [creating, setCreating] = useState(false);
  const [newPath, setNewPath] = useState('projetos/');
  const [confirm, setConfirm] = useState<'delete' | 'clear' | null>(null);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<Tab>('files');
  // Sobe quando algo muda a memória por esta tela (salvar, restaurar, arrumar): as abas recarregam.
  const [localVersion, setLocalVersion] = useState(0);
  const version = memoryVersion + localVersion;

  const dirty = file !== null && draft !== file.content;
  const enabled = settings.ai.memory_enabled;

  const loadSummary = useCallback(
    () =>
      bridge
        .memorySummary()
        .then(setSummary)
        .catch((error) => notify.error(errorMessage(error))),
    [notify],
  );

  const loadFile = useCallback(
    (path: string) =>
      bridge
        .memoryRead(path)
        .then((data) => {
          setFile(data);
          setDraft(data.content);
          setSelected(path);
        })
        .catch((error) => notify.error(errorMessage(error))),
    [notify],
  );

  useEffect(() => {
    void loadSummary();
    void loadFile(takeMemoryFile() ?? INDEX_FILE); // outra tela pode pedir um arquivo (ex.: o diário de um dia)
  }, [loadSummary, loadFile]);

  // A KIRA mudou a memória numa conversa: recarrega (sem perder o que o usuário está editando).
  // Depende só de memoryVersion de propósito: não deve recarregar a cada tecla digitada.
  useEffect(() => {
    if (memoryVersion === 0) return;
    void loadSummary();
    if (!dirty) void loadFile(selected);
  }, [memoryVersion]);

  const select = (path: string) => {
    if (dirty && !window.confirm('Descartar as alterações não salvas?')) return;
    setConfirm(null);
    void loadFile(path);
  };

  /** Mapa, Histórico e Visão geral abrem um arquivo na aba Arquivos. */
  const openPath = (path: string) => {
    setTab('files');
    select(path);
  };

  /** A memória mudou por outra aba (restaurar, arrumar): recarrega a lista e o arquivo aberto. */
  const changedElsewhere = () => {
    setLocalVersion((value) => value + 1);
    void loadSummary();
    if (!dirty) void loadFile(selected);
  };

  const save = async () => {
    if (!file) return;
    setSaving(true);
    try {
      const saved = await bridge.memoryWrite(file.path, draft);
      setFile(saved);
      setDraft(saved.content);
      notify.info('Memória salva.');
      setLocalVersion((value) => value + 1);
      void loadSummary();
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!file) return;
    try {
      await bridge.memoryDelete(file.path);
      notify.info('Arquivo apagado.');
      setConfirm(null);
      await loadSummary();
      await loadFile(INDEX_FILE);
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const clearAll = async () => {
    try {
      await bridge.memoryClear();
      notify.info('Memória apagada. A KIRA recomeça do zero.');
      setConfirm(null);
      await loadSummary();
      await loadFile(INDEX_FILE);
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const create = async (event: FormEvent) => {
    event.preventDefault();
    let path = newPath.trim().replace(/\\/g, '/');
    if (!path || path.endsWith('/')) return;
    if (!/\.(md|json)$/i.test(path)) path += '.md';
    try {
      await bridge.memoryCreate(path);
      setCreating(false);
      setNewPath('projetos/');
      await loadSummary();
      await loadFile(path);
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const groups = useMemo(() => groupByFolder(summary?.files ?? []), [summary]);

  // ---- busca (no Python: sem acentos, sem diferenciar maiúsculas) ----
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<MemorySearch | null>(null);
  const searching = query.trim().length >= MIN_SEARCH;

  useEffect(() => {
    if (!searching) {
      setFound(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      bridge
        .memorySearch(query.trim())
        .then((result) => !cancelled && setFound(result))
        .catch((error) => !cancelled && notify.error(errorMessage(error)));
    }, SEARCH_DELAY_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // summary muda quando a memória muda (salvar, KIRA editou): refaz a busca.
  }, [query, searching, summary, notify]);

  return (
    <div className="memory">
      <MenuHeader
        title="Memória"
        subtitle={
          summary
            ? `${summary.files.length} arquivos · ${formatBytes(summary.total_size)}${summary.updated_at ? ` · atualizada ${formatDateTime(summary.updated_at)}` : ''}`
            : 'O que a KIRA sabe sobre você'
        }
        actions={
          <>
            <label className="memory__switch">
              <span>{enabled ? 'Memória ligada' : 'Memória desligada'}</span>
              <Toggle label="Memória ligada" checked={enabled} onChange={(memory_enabled) => void update({ ai: { memory_enabled } })} />
            </label>
            <IconButton icon={FolderOpen} label="Abrir a pasta no Explorador" onClick={() => void bridge.memoryOpenFolder().catch((e) => notify.error(errorMessage(e)))} />
          </>
        }
      />

      <MemoryPrivacyNotice compact={settings.ai.privacy_acknowledged} />
      {!enabled && (
        <p className="memory__off">
          <Brain size={14} aria-hidden /> Com a memória desligada, a KIRA não lê nem salva nada aqui. Os arquivos continuam guardados.
        </p>
      )}

      <div className="music__tabs">
        <Segmented label="Seção da memória" value={tab} options={TABS} onChange={setTab} />
      </div>

      {tab === 'map' && <MemoryMap version={version} onOpen={openPath} />}
      {tab === 'history' && <MemoryHistoryPanel version={version} onOpen={openPath} onChanged={changedElsewhere} />}
      {tab === 'overview' && <MemoryOverview version={version} onOpen={openPath} onChanged={changedElsewhere} />}

      {tab === 'files' && (
      <div className={cn('memory__body card', searching && 'memory__body--searching')}>
        <nav className="memory__files" aria-label="Arquivos da memória">
          <div className="memory__search">
            <Search size={14} aria-hidden />
            <input
              className="memory__search-input"
              type="search"
              value={query}
              placeholder="Buscar na memória"
              aria-label="Buscar na memória"
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== 'Escape' || !query) return;
                event.stopPropagation(); // Esc limpa a busca em vez de recolher a ilha
                setQuery('');
              }}
            />
            {query && <IconButton icon={X} label="Limpar a busca" onClick={() => setQuery('')} />}
          </div>
          {searching ? (
            <SearchResults found={found} selected={selected} onOpen={select} />
          ) : summary === null ? (
            <p className="muted">Carregando...</p>
          ) : (
            groups.map(([folder, files]) => (
              <div key={folder || 'raiz'} className="memory__group">
                {folder && <p className="memory__folder">{folder}/</p>}
                <ul>
                  {files.map((entry) => (
                    <li key={entry.path}>
                      <button
                        type="button"
                        className={cn('memory-file', entry.path === selected && 'memory-file--active')}
                        onClick={() => select(entry.path)}
                        title={entry.preview || entry.path}
                      >
                        {entry.kind === 'json' ? <Braces size={14} aria-hidden /> : <FileText size={14} aria-hidden />}
                        <span className="memory-file__name">{entry.name}</span>
                        {!entry.valid && <TriangleAlert size={13} aria-label="JSON inválido" className="memory-file__warn" />}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
          <div className="memory__files-footer">
            {creating ? (
              <form onSubmit={(event) => void create(event)} className="memory__new">
                <input
                  className="input input--compact"
                  value={newPath}
                  autoFocus
                  aria-label="Nome do novo arquivo"
                  placeholder="projetos/viagem.md"
                  onChange={(event) => setNewPath(event.target.value)}
                  onKeyDown={(event) => event.key === 'Escape' && setCreating(false)}
                />
                <Button type="submit" variant="primary">
                  Criar
                </Button>
              </form>
            ) : (
              <Button icon={FilePlus} onClick={() => setCreating(true)}>
                Novo arquivo
              </Button>
            )}
          </div>
        </nav>

        <section className="memory__editor">
          {!file ? (
            <EmptyState icon={FileText} title="Escolha um arquivo" />
          ) : (
            <>
              <header className="memory__editor-header">
                <div>
                  <p className="memory__editor-title">{file.path}</p>
                  <p className="hint">
                    {file.path === INDEX_FILE ? 'Vai junto em toda conversa: mantenha curto. · ' : ''}
                    {file.kind === 'json' ? 'JSON (dados estruturados)' : 'Markdown'} · editado {formatDateTime(file.modified)}
                  </p>
                </div>
              </header>
              <textarea
                className="memory__textarea"
                value={draft}
                spellCheck={file.kind === 'md'}
                aria-label={`Conteúdo de ${file.path}`}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 's' && (event.ctrlKey || event.metaKey)) {
                    event.preventDefault();
                    if (dirty) void save();
                  }
                }}
              />
              <footer className="memory__editor-footer">
                {confirm === 'delete' ? (
                  <div className="inline-confirm">
                    <span className="hint">Apagar {file.name}? (Fica no Histórico.)</span>
                    <Button onClick={() => setConfirm(null)}>Cancelar</Button>
                    <Button variant="danger" onClick={() => void remove()}>
                      Apagar
                    </Button>
                  </div>
                ) : confirm === 'clear' ? (
                  <div className="inline-confirm">
                    <span className="hint">Apagar TODA a memória? (Dá para desfazer pelo Histórico.)</span>
                    <Button onClick={() => setConfirm(null)}>Cancelar</Button>
                    <Button variant="danger" onClick={() => void clearAll()}>
                      Apagar tudo
                    </Button>
                  </div>
                ) : (
                  <div className="memory__danger">
                    <IconButton icon={Trash2} label="Apagar este arquivo" onClick={() => setConfirm('delete')} />
                    <IconButton icon={Eraser} label="Apagar toda a memória" onClick={() => setConfirm('clear')} />
                  </div>
                )}
                <div className="memory__save">
                  {dirty && (
                    <Button icon={Undo2} onClick={() => setDraft(file.content)}>
                      Descartar
                    </Button>
                  )}
                  <Button variant="primary" icon={Save} onClick={() => void save()} disabled={!dirty || saving}>
                    {saving ? 'Salvando...' : 'Salvar'}
                  </Button>
                </div>
              </footer>
            </>
          )}
        </section>
      </div>
      )}
    </div>
  );
}

function SearchResults({ found, selected, onOpen }: { found: MemorySearch | null; selected: string; onOpen: (path: string) => void }) {
  if (found === null) return <p className="muted memory__search-status">Buscando...</p>;
  if (found.results.length === 0) return <p className="muted memory__search-status">Nada encontrado para “{found.query}”.</p>;
  return (
    <div className="memory__results" aria-live="polite">
      <p className="memory__folder">
        {found.results.length}
        {found.truncated ? '+' : ''} {found.results.length === 1 ? 'arquivo' : 'arquivos'}
      </p>
      <ul>
        {found.results.map((result) => (
          <li key={result.path}>
            <button
              type="button"
              className={cn('memory-result', result.path === selected && 'memory-result--active')}
              onClick={() => onOpen(result.path)}
            >
              <span className="memory-result__head">
                {result.kind === 'json' ? <Braces size={13} aria-hidden /> : <FileText size={13} aria-hidden />}
                <span className="memory-file__name">{result.path}</span>
                {result.matches > 0 && <span className="memory-result__count">{result.matches}</span>}
              </span>
              {result.snippets.map((snippet) => (
                <span key={snippet.line} className="memory-result__snippet">
                  <span className="memory-result__line">{snippet.line}</span>
                  <Highlighted text={snippet.text} ranges={snippet.highlights} />
                </span>
              ))}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Texto com os trechos encontrados em <mark> (sem HTML vindo do arquivo: só texto). */
function Highlighted({ text, ranges }: { text: string; ranges: [number, number][] }) {
  const parts: ReactNode[] = [];
  let cursor = 0;
  for (const [start, end] of ranges) {
    if (start < cursor || end <= start) continue;
    if (start > cursor) parts.push(text.slice(cursor, start));
    parts.push(<mark key={start}>{text.slice(start, end)}</mark>);
    cursor = end;
  }
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <span className="memory-result__text">{parts}</span>;
}

function groupByFolder(files: MemoryFile[]): [string, MemoryFile[]][] {
  const groups = new Map<string, MemoryFile[]>();
  for (const file of files) {
    const folder = file.path.includes('/') ? file.path.slice(0, file.path.lastIndexOf('/')) : '';
    groups.set(folder, [...(groups.get(folder) ?? []), file]);
  }
  return [...groups.entries()].sort(([a], [b]) => (a === '' ? -1 : b === '' ? 1 : a.localeCompare(b)));
}
