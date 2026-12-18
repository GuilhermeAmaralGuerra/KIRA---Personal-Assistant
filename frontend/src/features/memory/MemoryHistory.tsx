/**
 * Histórico da memória: cada mudança (de uma conversa, da revisão automática, de uma rotina ou sua),
 * com o antes × depois de cada arquivo e o botão para voltar à versão anterior.
 */
import { ArrowLeft, Bot, CalendarClock, FileMinus, FilePen, FilePlus, History, MessageSquare, RotateCcw, Sparkles, Trash2, User } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { MemoryChange, MemoryDiff, MemoryHistoryEntry, MemorySource } from '../../bridge/types';
import { Button } from '../../components/Button';
import { EmptyState } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';

const SOURCE_ICONS: Record<MemorySource, typeof Bot> = {
  conversa: MessageSquare,
  revisao: Sparkles,
  rotina: CalendarClock,
  heartbeat: Bot,
  voce: User,
  restaurar: RotateCcw,
};
const CHANGE_ICONS = { criado: FilePlus, alterado: FilePen, apagado: FileMinus };
const CHANGE_LABELS = { criado: 'criado', alterado: 'alterado', apagado: 'apagado' };

const dayFormatter = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' });
const timeFormatter = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });

function dayLabel(iso: string): string {
  const date = new Date(iso);
  const today = new Date();
  const yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return 'Hoje';
  if (date.toDateString() === yesterday.toDateString()) return 'Ontem';
  return dayFormatter.format(date);
}

interface Selected {
  entry: MemoryHistoryEntry;
  change: MemoryChange;
}

export function MemoryHistoryPanel({ version, onChanged, onOpen }: { version: number; onChanged: () => void; onOpen: (path: string) => void }) {
  const notify = useNotify();
  const [entries, setEntries] = useState<MemoryHistoryEntry[] | null>(null);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [diff, setDiff] = useState<MemoryDiff | null>(null);
  const [filter, setFilter] = useState<MemorySource | 'todas'>('todas');
  const [confirmClear, setConfirmClear] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);

  const load = useCallback(
    () =>
      bridge
        .memoryHistory(200)
        .then(setEntries)
        .catch((error) => notify.error(errorMessage(error))),
    [notify],
  );

  useEffect(() => {
    void load();
  }, [load, version]);

  useEffect(() => {
    setDiff(null);
    setConfirmRestore(false);
    if (!selected) return;
    bridge
      .memoryDiff(selected.entry.id, selected.change.path)
      .then(setDiff)
      .catch((error) => notify.error(errorMessage(error)));
  }, [selected, notify]);

  const shown = useMemo(() => (entries ?? []).filter((entry) => filter === 'todas' || entry.source === filter), [entries, filter]);
  const days = useMemo(() => {
    const groups = new Map<string, MemoryHistoryEntry[]>();
    for (const entry of shown) {
      const key = dayLabel(entry.at);
      groups.set(key, [...(groups.get(key) ?? []), entry]);
    }
    return [...groups.entries()];
  }, [shown]);
  const sources = useMemo(() => [...new Set((entries ?? []).map((entry) => entry.source))], [entries]);

  const restore = async () => {
    if (!selected) return;
    try {
      await bridge.memoryRestore(selected.entry.id, selected.change.path);
      notify.info(selected.change.change === 'criado' ? `${selected.change.path} foi removido.` : `${selected.change.path} voltou para a versão anterior.`);
      setSelected(null);
      await load();
      onChanged();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const clear = async () => {
    try {
      await bridge.memoryHistoryClear();
      setConfirmClear(false);
      setSelected(null);
      await load();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  if (entries === null) return <p className="muted">Carregando...</p>;
  if (entries.length === 0) {
    return (
      <EmptyState
        icon={History}
        title="Nada mudou na memória ainda"
        description="Tudo o que a KIRA (ou você) anotar aparece aqui, com o antes e o depois, e dá para desfazer."
      />
    );
  }

  if (selected) {
    const { entry, change } = selected;
    return (
      <div className="mhist__diff card">
        <header className="mhist__diff-header">
          <Button icon={ArrowLeft} onClick={() => setSelected(null)}>
            Voltar
          </Button>
          <div className="mhist__diff-title">
            <p className="memory__editor-title">{change.path}</p>
            <p className="hint">
              {CHANGE_LABELS[change.change]} · {entry.source_label} · {dayLabel(entry.at)} às {timeFormatter.format(new Date(entry.at))}
              {entry.label ? ` · “${entry.label}”` : ''}
            </p>
          </div>
          {change.change !== 'apagado' && (
            <Button onClick={() => onOpen(change.path)}>
              Abrir arquivo
            </Button>
          )}
        </header>
        <div className="mhist__lines" aria-label="Diferença">
          {diff === null ? (
            <p className="muted">Carregando...</p>
          ) : (
            diff.lines.map((line, index) => (
              <div key={index} className={cn('mhist__line', `mhist__line--${line.kind}`)}>
                <span className="mhist__sign" aria-hidden>
                  {line.kind === 'add' ? '+' : line.kind === 'del' ? '−' : line.kind === 'gap' ? '⋯' : ' '}
                </span>
                <span className="mhist__text">{line.text || ' '}</span>
              </div>
            ))
          )}
        </div>
        <footer className="memory__editor-footer">
          <span className="hint">
            <span className="mhist__added">+{change.added}</span> <span className="mhist__removed">−{change.removed}</span> linhas
          </span>
          {confirmRestore ? (
            <div className="inline-confirm">
              <span className="hint">{change.change === 'criado' ? 'Apagar este arquivo (ele não existia antes)?' : 'Voltar o arquivo para como estava antes desta mudança?'}</span>
              <Button onClick={() => setConfirmRestore(false)}>Cancelar</Button>
              <Button variant="primary" onClick={() => void restore()}>
                Confirmar
              </Button>
            </div>
          ) : (
            <Button variant="primary" icon={RotateCcw} onClick={() => setConfirmRestore(true)}>
              {change.change === 'criado' ? 'Desfazer (apagar)' : 'Restaurar versão anterior'}
            </Button>
          )}
        </footer>
      </div>
    );
  }

  return (
    <div className="mhist">
      <div className="mhist__toolbar">
        <div className="mhist__filters" role="radiogroup" aria-label="Filtrar por origem">
          {(['todas', ...sources] as const).map((source) => (
            <button
              key={source}
              type="button"
              role="radio"
              aria-checked={filter === source}
              className={cn('filter-chip', filter === source && 'filter-chip--active')}
              onClick={() => setFilter(source)}
            >
              {source === 'todas' ? 'Todas' : entries.find((entry) => entry.source === source)?.source_label}
            </button>
          ))}
        </div>
        {confirmClear ? (
          <div className="inline-confirm">
            <span className="hint">Limpar o histórico? As versões antigas deixam de existir.</span>
            <Button onClick={() => setConfirmClear(false)}>Cancelar</Button>
            <Button variant="danger" onClick={() => void clear()}>
              Limpar
            </Button>
          </div>
        ) : (
          <Button icon={Trash2} onClick={() => setConfirmClear(true)}>
            Limpar histórico
          </Button>
        )}
      </div>

      <div className="mhist__days">
        {days.map(([day, items]) => (
          <section key={day} className="mhist__day">
            <p className="memory__folder">{day}</p>
            <ol className="mhist__timeline">
              {items.map((entry) => {
                const Icon = SOURCE_ICONS[entry.source] ?? MessageSquare;
                return (
                  <li key={entry.id} className={cn('mhist__entry', `mhist__entry--${entry.source}`)}>
                    <span className="mhist__dot" aria-hidden>
                      <Icon size={13} />
                    </span>
                    <div className="mhist__body">
                      <p className="mhist__head">
                        <strong>{entry.source_label}</strong>
                        {entry.label && entry.label !== entry.source_label && <span className="mhist__label">{entry.label}</span>}
                        <span className="hint">{timeFormatter.format(new Date(entry.at))}</span>
                      </p>
                      <ul className="mhist__files">
                        {entry.changes.map((change) => {
                          const ChangeIcon = CHANGE_ICONS[change.change];
                          return (
                            <li key={change.path}>
                              <button type="button" className={cn('mhist__file', `mhist__file--${change.change}`)} onClick={() => setSelected({ entry, change })}>
                                <ChangeIcon size={12} aria-hidden />
                                <span className="memory-file__name">{change.path}</span>
                                <span className="mhist__added">+{change.added}</span>
                                <span className="mhist__removed">−{change.removed}</span>
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        ))}
      </div>
    </div>
  );
}
