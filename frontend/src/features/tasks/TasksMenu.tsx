/**
 * Menu Tarefas: quadro com colunas (Planejamento → Em andamento → Em revisão → Concluídas, editáveis).
 * Arraste os cartões entre colunas (ou dentro delas, para reordenar); clique para editar.
 * A KIRA também mexe no quadro pelo chat (ferramentas tarefa_*).
 */
import { CalendarDays, Columns3, Eraser, FileText, Plus, Search, SquareKanban, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState, type DragEvent, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import { onChannel } from '../../bridge/events';
import type { Board, BoardColumn, BoardTask, TaskPriority } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { EmptyState, MenuHeader } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';
import { useChat } from '../chat/ChatProvider';
import { PRIORITY_LABELS, boardSummary, dueLabel, filterTasks, isOverdue, todayIso } from './board';
import { ColumnsEditor } from './ColumnsEditor';
import { TaskEditor } from './TaskEditor';

const DRAG_TYPE = 'text/kira-task';

export function TasksMenu() {
  const notify = useNotify();
  const { dataVersion } = useChat();
  const [board, setBoard] = useState<Board | null>(null);
  const [draft, setDraft] = useState('');
  const [draftColumn, setDraftColumn] = useState('');
  const [query, setQuery] = useState('');
  const [priority, setPriority] = useState<TaskPriority | ''>('');
  const [editing, setEditing] = useState<BoardTask | 'new' | null>(null);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [drop, setDrop] = useState<{ column: string; index: number } | null>(null);
  const today = todayIso();

  const load = useCallback(() => {
    bridge
      .boardGet()
      .then(setBoard)
      .catch((error) => notify.error(errorMessage(error)));
  }, [notify]);

  useEffect(() => load(), [load, dataVersion]);
  // A KIRA mexeu no quadro pelo chat.
  useEffect(() => onChannel('tasks', () => load()), [load]);

  const run = async (request: Promise<unknown>, message?: string) => {
    try {
      await request;
      if (message) notify.info(message);
    } catch (error) {
      notify.error(errorMessage(error));
    }
    load();
  };

  const quickAdd = async (event: FormEvent) => {
    event.preventDefault();
    if (!draft.trim()) return;
    await run(bridge.taskCreate(draft, draftColumn || null));
    setDraft('');
  };

  const visible = useMemo(() => (board ? filterTasks(board.tasks, query, priority) : []), [board, query, priority]);
  const summary = board ? boardSummary(board.tasks, board.columns, today) : null;
  const hasDone = board?.tasks.some((t) => board.columns.find((c) => c.id === t.column)?.done) ?? false;

  // ---- arrastar e soltar ----
  const onDragStart = (event: DragEvent, task: BoardTask) => {
    event.dataTransfer.setData(DRAG_TYPE, task.id);
    event.dataTransfer.effectAllowed = 'move';
  };
  const onDragOverCard = (event: DragEvent, column: string, index: number) => {
    if (!event.dataTransfer.types.includes(DRAG_TYPE)) return;
    event.preventDefault();
    event.stopPropagation();
    const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
    const position = event.clientY < box.top + box.height / 2 ? index : index + 1;
    setDrop((current) => (current?.column === column && current.index === position ? current : { column, index: position }));
  };
  const onDragOverColumn = (event: DragEvent, column: string, count: number) => {
    if (!event.dataTransfer.types.includes(DRAG_TYPE)) return;
    event.preventDefault();
    setDrop((current) => (current?.column === column ? current : { column, index: count }));
  };
  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    const id = event.dataTransfer.getData(DRAG_TYPE);
    const target = drop;
    setDrop(null);
    if (!id || !target || !board) return;
    // O índice conta as tarefas da coluna SEM a que está sendo arrastada.
    const inColumn = board.tasks.filter((t) => t.column === target.column);
    const from = inColumn.findIndex((t) => t.id === id);
    const index = from !== -1 && from < target.index ? target.index - 1 : target.index;
    // Mostra na hora; o Python confirma.
    setBoard((current) => (current ? moveLocally(current, id, target.column, index) : current));
    void run(bridge.taskMove(id, target.column, index));
  };

  if (board === null) {
    return (
      <div className="tasks">
        <MenuHeader title="Tarefas" subtitle="Carregando..." />
      </div>
    );
  }

  return (
    <div className="tasks">
      <MenuHeader
        title="Tarefas"
        subtitle={summary ? `${summary.pending} pendentes${summary.overdue ? ` · ${summary.overdue} atrasadas` : ''} · arraste para mudar de coluna` : undefined}
        actions={
          <>
            {hasDone &&
              (confirmClear ? (
                <div className="inline-confirm">
                  <Button onClick={() => setConfirmClear(false)}>Cancelar</Button>
                  <Button
                    variant="danger"
                    onClick={() => {
                      setConfirmClear(false);
                      void run(bridge.boardClearDone(), 'Tarefas concluídas apagadas.');
                    }}
                  >
                    Apagar concluídas
                  </Button>
                </div>
              ) : (
                <IconButton icon={Eraser} label="Limpar tarefas concluídas" onClick={() => setConfirmClear(true)} />
              ))}
            <Button icon={Columns3} onClick={() => setColumnsOpen(true)}>
              Colunas
            </Button>
          </>
        }
      />

      <div className="tasks__toolbar">
        <form className="tasks__add" onSubmit={(event) => void quickAdd(event)}>
          <input className="input" value={draft} maxLength={200} placeholder="Nova tarefa… (Enter)" aria-label="Nova tarefa" onChange={(e) => setDraft(e.target.value)} />
          <select className="input input--compact" aria-label="Coluna da nova tarefa" value={draftColumn} onChange={(e) => setDraftColumn(e.target.value)}>
            {board.columns.map((column, index) => (
              <option key={column.id} value={index === 0 ? '' : column.id}>
                {column.name}
              </option>
            ))}
          </select>
          <IconButton icon={Plus} label="Adicionar tarefa" type="submit" disabled={!draft.trim()} />
          <IconButton icon={FileText} label="Nova tarefa com detalhes" onClick={() => setEditing('new')} />
        </form>
        <div className="tasks__filters">
          <div className="tasks__search">
            <Search size={13} aria-hidden />
            <input value={query} placeholder="Buscar" aria-label="Buscar tarefas" onChange={(e) => setQuery(e.target.value)} />
            {query && <IconButton icon={X} label="Limpar a busca" size={13} onClick={() => setQuery('')} />}
          </div>
          <select className="input input--compact" aria-label="Filtrar por prioridade" value={priority} onChange={(e) => setPriority(e.target.value as TaskPriority | '')}>
            <option value="">Todas as prioridades</option>
            <option value="alta">Alta</option>
            <option value="media">Média</option>
            <option value="baixa">Baixa</option>
          </select>
        </div>
      </div>

      {board.tasks.length === 0 && (
        <EmptyState icon={SquareKanban} title="Nenhuma tarefa ainda" description="Escreva acima e aperte Enter, ou peça no chat: “põe ‘revisar contrato’ em planejamento, prioridade alta”." />
      )}

      <div className="board" onDragEnd={() => setDrop(null)}>
        {board.columns.map((column) => {
          const tasks = visible.filter((t) => t.column === column.id);
          const total = board.tasks.filter((t) => t.column === column.id).length;
          return (
            <section
              key={column.id}
              className={cn('board__column', column.done && 'board__column--done', drop?.column === column.id && 'board__column--target')}
              aria-label={column.name}
              onDragOver={(event) => onDragOverColumn(event, column.id, tasks.length)}
              onDrop={onDrop}
            >
              <header className="board__column-header">
                <span className="board__column-name">{column.name}</span>
                <span className="board__count">{tasks.length !== total ? `${tasks.length}/${total}` : total}</span>
              </header>
              <ul className="board__list">
                {tasks.map((task, index) => (
                  <li key={task.id} onDragOver={(event) => onDragOverCard(event, column.id, index)}>
                    {drop?.column === column.id && drop.index === index && <div className="board__drop-line" />}
                    <TaskCard task={task} column={column} columns={board.columns} today={today} onOpen={() => setEditing(task)} onDragStart={onDragStart} />
                  </li>
                ))}
                {drop?.column === column.id && drop.index >= tasks.length && <li className="board__drop-line" aria-hidden />}
              </ul>
            </section>
          );
        })}
      </div>

      {editing && (
        <TaskEditor
          task={editing === 'new' ? null : editing}
          columns={board.columns}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            load();
          }}
        />
      )}
      {columnsOpen && (
        <ColumnsEditor
          board={board}
          onClose={() => setColumnsOpen(false)}
          onSaved={(next) => {
            setBoard(next);
            setColumnsOpen(false);
          }}
        />
      )}
    </div>
  );
}

function TaskCard({
  task,
  column,
  columns,
  today,
  onOpen,
  onDragStart,
}: {
  task: BoardTask;
  column: BoardColumn;
  columns: BoardColumn[];
  today: string;
  onOpen: () => void;
  onDragStart: (event: DragEvent, task: BoardTask) => void;
}) {
  const overdue = isOverdue(task, columns, today);
  return (
    <button
      type="button"
      className={cn('task-card', `task-card--${task.priority}`, column.done && 'task-card--done')}
      draggable
      onDragStart={(event) => onDragStart(event, task)}
      onClick={onOpen}
      title="Clique para editar · arraste para mover"
    >
      <span className="task-card__title">{task.title}</span>
      <span className="task-card__meta">
        {task.priority !== 'media' && <span className={cn('task-card__priority', `task-card__priority--${task.priority}`)}>{PRIORITY_LABELS[task.priority]}</span>}
        {task.due && (
          <span className={cn('task-card__due', overdue && 'task-card__due--late')}>
            <CalendarDays size={11} aria-hidden /> {dueLabel(task.due, today)}
          </span>
        )}
        {task.notes && <FileText size={11} aria-label="Tem anotações" className="task-card__notes" />}
        {task.tags.map((tag) => (
          <span key={tag} className="task-card__tag">
            {tag}
          </span>
        ))}
      </span>
    </button>
  );
}

/** Mesmo movimento do Python, para o cartão já aparecer no lugar enquanto ele confirma. */
function moveLocally(board: Board, id: string, column: string, index: number): Board {
  const task = board.tasks.find((t) => t.id === id);
  if (!task) return board;
  const moved = { ...task, column };
  const others = board.tasks.filter((t) => t.id !== id);
  const inColumn = others.filter((t) => t.column === column);
  const at = index < inColumn.length ? others.indexOf(inColumn[index]) : inColumn.length ? others.indexOf(inColumn[inColumn.length - 1]) + 1 : others.length;
  others.splice(at, 0, moved);
  return { ...board, tasks: others };
}
