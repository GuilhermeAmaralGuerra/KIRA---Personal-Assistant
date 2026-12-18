/** Editar as colunas do quadro: renomear, criar, apagar, reordenar e marcar quais contam como "concluída". */
import { ArrowDown, ArrowUp, Plus, Save, Trash2, X } from 'lucide-react';
import { useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { Board, BoardColumnDraft } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { useNotify } from '../../state/NotifyProvider';

const MAX_COLUMNS = 12;

export function ColumnsEditor({ board, onClose, onSaved }: { board: Board; onClose: () => void; onSaved: (board: Board) => void }) {
  const notify = useNotify();
  const [columns, setColumns] = useState<BoardColumnDraft[]>(board.columns.map((c) => ({ ...c })));
  const [moveTo, setMoveTo] = useState('');
  const [saving, setSaving] = useState(false);

  const removedWithTasks = board.columns.filter(
    (old) => !columns.some((c) => c.id === old.id) && board.tasks.some((t) => t.column === old.id),
  );
  const kept = columns.filter((c) => c.id);
  const set = (index: number, patch: Partial<BoardColumnDraft>) => setColumns((current) => current.map((c, i) => (i === index ? { ...c, ...patch } : c)));
  const move = (index: number, delta: number) =>
    setColumns((current) => {
      const target = index + delta;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  const countOf = (id?: string) => (id ? board.tasks.filter((t) => t.column === id).length : 0);

  const save = async () => {
    setSaving(true);
    try {
      const saved = await bridge.boardColumnsSave(
        columns.map((c) => ({ ...c, name: c.name.trim() })),
        moveTo || null,
      );
      notify.info('Colunas salvas.');
      onSaved(saved);
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label="Colunas do quadro" onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), onClose())}>
      <div className="sheet__body card">
        <header className="sheet__header">
          <h3>Colunas do quadro</h3>
          <IconButton icon={X} label="Fechar" onClick={onClose} />
        </header>
        <p className="hint">
          A ordem aqui é a ordem no quadro. Marque <strong>Concluída</strong> nas colunas de tarefas terminadas (ex.: “Concluídas”, “Aprovadas”): elas não contam como
          pendentes nem atrasadas.
        </p>
        <ul className="columns-editor">
          {columns.map((column, index) => (
            <li key={column.id ?? `nova-${index}`} className="columns-editor__row">
              <input
                className="input"
                value={column.name}
                maxLength={40}
                aria-label={`Nome da coluna ${index + 1}`}
                placeholder="Nome da coluna"
                autoFocus={!column.id && index === columns.length - 1}
                onChange={(e) => set(index, { name: e.target.value })}
              />
              <span className="hint columns-editor__count">{countOf(column.id)} tarefas</span>
              <label className="columns-editor__done">
                <span className="hint">Concluída</span>
                <Toggle label={`${column.name || 'Coluna'} conta como concluída`} checked={column.done} onChange={(done) => set(index, { done })} />
              </label>
              <IconButton icon={ArrowUp} label="Mover para a esquerda" size={14} disabled={index === 0} onClick={() => move(index, -1)} />
              <IconButton icon={ArrowDown} label="Mover para a direita" size={14} disabled={index === columns.length - 1} onClick={() => move(index, 1)} />
              <IconButton
                icon={Trash2}
                label="Apagar coluna"
                size={14}
                disabled={columns.length === 1}
                onClick={() => setColumns((current) => current.filter((_, i) => i !== index))}
              />
            </li>
          ))}
        </ul>
        <div>
          <Button icon={Plus} disabled={columns.length >= MAX_COLUMNS} onClick={() => setColumns((current) => [...current, { name: '', done: false }])}>
            Nova coluna
          </Button>
        </div>
        {removedWithTasks.length > 0 && (
          <label className="field">
            <span className="field__label">
              {removedWithTasks.map((c) => `“${c.name}”`).join(', ')} {removedWithTasks.length === 1 ? 'tem' : 'têm'} tarefas. Para onde elas vão?
            </span>
            <select className="input input--compact" value={moveTo} onChange={(e) => setMoveTo(e.target.value)}>
              <option value="">{kept[0]?.name ?? 'Primeira coluna'} (primeira)</option>
              {kept.slice(1).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <footer className="routine-editor__footer">
          <div className="routine-editor__save">
            <Button onClick={onClose}>Cancelar</Button>
            <Button variant="primary" icon={Save} disabled={saving || columns.some((c) => !c.name.trim())} onClick={() => void save()}>
              Salvar colunas
            </Button>
          </div>
        </footer>
      </div>
    </div>
  );
}
