/** Criar ou editar uma tarefa: título, anotações, coluna, prioridade, prazo e etiquetas. */
import { Save, Trash2, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { BoardColumn, BoardTask, TaskPriority } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented } from '../../components/controls';
import { useNotify } from '../../state/NotifyProvider';
import { PRIORITY_LABELS, parseTags } from './board';

const PRIORITIES: { value: TaskPriority; label: string }[] = (['baixa', 'media', 'alta'] as const).map((value) => ({ value, label: PRIORITY_LABELS[value] }));

export function TaskEditor({
  task,
  columns,
  onClose,
  onSaved,
}: {
  task: BoardTask | null; // null = nova
  columns: BoardColumn[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const notify = useNotify();
  const [title, setTitle] = useState(task?.title ?? '');
  const [notes, setNotes] = useState(task?.notes ?? '');
  const [column, setColumn] = useState(task?.column ?? columns[0]?.id ?? '');
  const [priority, setPriority] = useState<TaskPriority>(task?.priority ?? 'media');
  const [due, setDue] = useState(task?.due ?? '');
  const [tags, setTags] = useState((task?.tags ?? []).join(', '));
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [saving, setSaving] = useState(false);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const fields = { notes, priority, due: due || null, tags: parseTags(tags) };
      if (task) await bridge.taskUpdate(task.id, { title, column, ...fields });
      else await bridge.taskCreate(title, column, fields);
      onSaved();
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!task) return;
    try {
      await bridge.taskDelete(task.id);
      notify.info('Tarefa apagada.');
      onSaved();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  return (
    <div className="sheet" role="dialog" aria-modal="true" aria-label={task ? 'Editar tarefa' : 'Nova tarefa'} onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), onClose())}>
      <form className="sheet__body card" onSubmit={(event) => void save(event)}>
        <header className="sheet__header">
          <h3>{task ? 'Editar tarefa' : 'Nova tarefa'}</h3>
          <IconButton icon={X} label="Fechar" onClick={onClose} />
        </header>
        <label className="field">
          <span className="field__label">Título</span>
          <input className="input" value={title} maxLength={200} autoFocus onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="field">
          <span className="field__label">Anotações</span>
          <textarea className="input sheet__notes" value={notes} maxLength={4000} rows={4} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <div className="sheet__row">
          <label className="field">
            <span className="field__label">Coluna</span>
            <select className="input input--compact" value={column} onChange={(e) => setColumn(e.target.value)}>
              {columns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field__label">Prazo</span>
            <input className="input input--compact" type="date" value={due} onChange={(e) => setDue(e.target.value)} />
          </label>
        </div>
        <div className="field">
          <span className="field__label">Prioridade</span>
          <Segmented label="Prioridade" value={priority} options={PRIORITIES} onChange={setPriority} />
        </div>
        <label className="field">
          <span className="field__label">Etiquetas (separe por vírgula)</span>
          <input className="input" value={tags} placeholder="Ex.: trabalho, pessoal" onChange={(e) => setTags(e.target.value)} />
        </label>
        <footer className="routine-editor__footer">
          {task &&
            (confirmDelete ? (
              <div className="inline-confirm">
                <Button onClick={() => setConfirmDelete(false)}>Cancelar</Button>
                <Button variant="danger" onClick={() => void remove()}>
                  Apagar
                </Button>
              </div>
            ) : (
              <IconButton icon={Trash2} label="Apagar tarefa" onClick={() => setConfirmDelete(true)} />
            ))}
          <div className="routine-editor__save">
            <Button onClick={onClose}>Cancelar</Button>
            <Button type="submit" variant="primary" icon={Save} disabled={saving || !title.trim()}>
              {task ? 'Salvar' : 'Criar'}
            </Button>
          </div>
        </footer>
      </form>
    </div>
  );
}
