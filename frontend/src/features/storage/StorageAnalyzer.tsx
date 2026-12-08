import { ChevronRight, ExternalLink, File, Folder, HardDrive, Loader2, Play, RefreshCw, Square } from 'lucide-react';

import { bridge, errorMessage } from '../../bridge/api';
import { Button, IconButton } from '../../components/Button';
import { EmptyState } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { formatBytes } from '../../utils/format';
import { useStorageScan } from './useStorageScan';

interface StorageAnalyzerProps {
  /** Pasta (ou unidade) a analisar. */
  root: string;
  /** Versão resumida (menu Sistema): menos linhas. */
  compact?: boolean;
}

const COMPACT_CHILDREN = 8;
const COMPACT_FILES = 5;

/** Mostra quais pastas e arquivos ocupam mais espaço, com navegação para dentro das pastas. */
export function StorageAnalyzer({ root, compact = false }: StorageAnalyzerProps) {
  const scan = useStorageScan(root);
  const notify = useNotify();
  const { status, folder } = scan;

  const reveal = (path: string) => bridge.revealPath(path).catch((err) => notify.error(errorMessage(err)));

  if (scan.scanning && !scan.busyElsewhere) {
    return (
      <div className="storage storage--scanning card">
        <Loader2 size={20} className="spin" aria-hidden />
        <div className="storage__progress">
          <p className="storage__progress-title">Analisando {status?.root}…</p>
          <p className="hint">
            {status?.files.toLocaleString('pt-BR')} arquivos · {formatBytes(status?.bytes ?? 0)} · {status?.elapsed_seconds.toFixed(0)}s
          </p>
        </div>
        <Button icon={Square} onClick={() => void scan.cancel()}>
          Cancelar
        </Button>
      </div>
    );
  }

  if (!scan.hasResult || !folder) {
    return (
      <EmptyState
        icon={HardDrive}
        title="Descubra o que ocupa mais espaço"
        description={
          scan.busyElsewhere
            ? `Já há uma análise em andamento em ${status?.root}. Aguarde ela terminar.`
            : status?.status === 'cancelled'
              ? 'Análise cancelada.'
              : status?.status === 'error'
                ? `A análise falhou: ${status.error}`
                : `Soma o tamanho de cada pasta em ${root}. Pastas grandes podem levar alguns minutos.`
        }
        action={
          <Button variant="primary" icon={Play} onClick={() => void scan.start()} disabled={scan.busyElsewhere}>
            Analisar
          </Button>
        }
      />
    );
  }

  const children = compact ? folder.children.slice(0, COMPACT_CHILDREN) : folder.children;
  const files = compact ? folder.largest_files.slice(0, COMPACT_FILES) : folder.largest_files;
  const crumbs = breadcrumbs(folder.root, folder.path);
  const share = (size: number) => (folder.size > 0 ? (size / folder.size) * 100 : 0);

  return (
    <div className="storage">
      <div className="storage__toolbar">
        <nav className="storage__crumbs" aria-label="Caminho">
          {crumbs.map((crumb, index) => (
            <span key={crumb.path} className="storage__crumb">
              {index > 0 && <ChevronRight size={13} aria-hidden />}
              <button type="button" onClick={() => void scan.openFolder(crumb.path)} disabled={crumb.path === folder.path}>
                {crumb.label}
              </button>
            </span>
          ))}
        </nav>
        <span className="storage__total">
          {formatBytes(folder.size)} · {folder.files.toLocaleString('pt-BR')} arquivos
        </span>
        <IconButton icon={RefreshCw} label="Analisar de novo" onClick={() => void scan.start()} />
      </div>

      {scan.error && <p className="storage__error">{scan.error}</p>}

      <ul className="storage__list">
        {children.map((child) => (
          <li key={child.path} className="storage__row">
            <button type="button" className="storage__row-main" onClick={() => void scan.openFolder(child.path)} title={child.path}>
              <Folder size={16} className="storage__icon storage__icon--folder" aria-hidden />
              <span className="storage__name">{child.name}</span>
              <span className="storage__bar" aria-hidden>
                <span style={{ width: `${Math.max(share(child.size), 0.5)}%` }} />
              </span>
              <span className="storage__size">{formatBytes(child.size)}</span>
              <span className="storage__share">{share(child.size).toFixed(share(child.size) < 10 ? 1 : 0)}%</span>
            </button>
            <IconButton icon={ExternalLink} label="Mostrar no Explorador" onClick={() => void reveal(child.path)} size={14} />
          </li>
        ))}
        {folder.loose_files_size > 0 && (
          <li className="storage__row storage__row--static">
            <div className="storage__row-main">
              <File size={16} className="storage__icon" aria-hidden />
              <span className="storage__name muted">Arquivos soltos nesta pasta</span>
              <span className="storage__bar" aria-hidden>
                <span style={{ width: `${Math.max(share(folder.loose_files_size), 0.5)}%` }} />
              </span>
              <span className="storage__size">{formatBytes(folder.loose_files_size)}</span>
              <span className="storage__share">{share(folder.loose_files_size).toFixed(1)}%</span>
            </div>
            {/* Mesmo espaço do botão "Mostrar no Explorador", para alinhar as colunas. */}
            <span className="storage__row-spacer" aria-hidden />
          </li>
        )}
      </ul>
      {compact && folder.children.length > COMPACT_CHILDREN && (
        <p className="hint">+ {folder.children.length - COMPACT_CHILDREN} pastas menores. Veja tudo em Arquivos → Espaço ocupado.</p>
      )}

      {files.length > 0 && (
        <>
          <h3 className="storage__subtitle">Maiores arquivos aqui dentro</h3>
          <ul className="storage__list storage__list--files">
            {files.map((file) => (
              <li key={file.path} className="storage__row">
                <button type="button" className="storage__row-main" onClick={() => void reveal(file.path)} title={file.path}>
                  <File size={16} className="storage__icon" aria-hidden />
                  <span className="storage__name">{file.name}</span>
                  <span className="storage__path">{parentFolder(file.path, folder.path)}</span>
                  <span className="storage__size">{formatBytes(file.size)}</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function breadcrumbs(root: string, path: string): { label: string; path: string }[] {
  const separator = '\\';
  const cleanRoot = root.replace(/[\\/]+$/, '');
  const crumbs = [{ label: cleanRoot.split(/[\\/]/).pop() || cleanRoot, path: root }];
  const relative = path.slice(cleanRoot.length).replace(/^[\\/]+/, '');
  let current = cleanRoot;
  for (const part of relative ? relative.split(/[\\/]/) : []) {
    current = `${current}${separator}${part}`;
    crumbs.push({ label: part, path: current });
  }
  return crumbs;
}

/** Subpasta do arquivo relativa à pasta aberta (ou "nesta pasta"). */
function parentFolder(filePath: string, base: string): string {
  const relative = filePath.slice(base.replace(/[\\/]+$/, '').length).replace(/^[\\/]+/, '');
  const parts = relative.split(/[\\/]/);
  parts.pop();
  return parts.length ? parts.join('\\') : 'nesta pasta';
}

