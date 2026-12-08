import { Pin, PinOff, StickyNote, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState, type KeyboardEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { Note } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Segmented } from '../../components/controls';
import { EmptyState, MenuHeader } from '../../components/layout';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';
import { formatDateTime } from '../../utils/format';
import { useChat } from '../chat/ChatProvider';
import { RemindersPanel } from './RemindersPanel';

type NotesTab = 'notes' | 'reminders';
const TABS: { value: NotesTab; label: string }[] = [
  { value: 'notes', label: 'Notas' },
  { value: 'reminders', label: 'Lembretes' },
];

/** Menu Notas: notas rápidas e lembretes/timers. */
export function NotesMenu() {
  const [tab, setTab] = useState<NotesTab>('notes');
  return (
    <div className="notes">
      <MenuHeader title="Notas e lembretes" subtitle="Anotações rápidas e avisos na hora certa" />
      <div className="music__tabs">
        <Segmented label="Notas ou lembretes" value={tab} options={TABS} onChange={setTab} />
      </div>
      {tab === 'notes' ? <NotesList /> : <RemindersPanel />}
    </div>
  );
}

function NotesList() {
  const notify = useNotify();
  const { dataVersion } = useChat();
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [draft, setDraft] = useState('');

  const refresh = useCallback(
    () => bridge.listNotes().then(setNotes).catch((err) => notify.error(errorMessage(err))),
    [notify],
  );

  useEffect(() => {
    void refresh();
  }, [refresh, dataVersion]);

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      await refresh();
    } catch (err) {
      notify.error(errorMessage(err));
    }
  };

  const create = () => {
    if (!draft.trim()) return;
    void act(async () => {
      await bridge.createNote(draft);
      setDraft('');
    });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) create();
  };

  return (
    <div className="notes__list">
      <div className="note-composer card">
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Escreva uma nota... (Ctrl+Enter para salvar)"
          aria-label="Nova nota"
          maxLength={2000}
          rows={3}
        />
        <div className="note-composer__footer">
          <span className="hint">{draft.length}/2000</span>
          <Button variant="primary" onClick={create} disabled={!draft.trim()}>
            Salvar nota
          </Button>
        </div>
      </div>

      {notes === null ? (
        <p className="muted">Carregando...</p>
      ) : notes.length === 0 ? (
        <EmptyState icon={StickyNote} title="Nenhuma nota ainda" description="Ideias, lembretes, listas — anote aqui." />
      ) : (
        <ul className="note-list">
          {notes.map((note) => (
            <NoteCard
              key={note.id}
              note={note}
              onSave={(text) => act(() => bridge.updateNote(note.id, { text }))}
              onTogglePin={() => act(() => bridge.updateNote(note.id, { pinned: !note.pinned }))}
              onDelete={() => act(() => bridge.deleteNote(note.id))}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

interface NoteCardProps {
  note: Note;
  onSave: (text: string) => void;
  onTogglePin: () => void;
  onDelete: () => void;
}

/** Edição direta: clique no texto, edite e saia do campo para salvar. */
function NoteCard({ note, onSave, onTogglePin, onDelete }: NoteCardProps) {
  const [text, setText] = useState(note.text);
  useEffect(() => setText(note.text), [note.text]);

  const save = () => {
    if (text.trim() && text !== note.text) onSave(text);
    else setText(note.text);
  };

  return (
    <li className={cn('note card', note.pinned && 'note--pinned')}>
      <textarea
        className="note__text"
        value={text}
        aria-label="Editar nota"
        maxLength={2000}
        onChange={(e) => setText(e.target.value)}
        onBlur={save}
      />
      <footer className="note__footer">
        <span className="hint">{formatDateTime(note.updated_at)}</span>
        <div>
          <IconButton icon={note.pinned ? PinOff : Pin} label={note.pinned ? 'Desafixar' : 'Fixar no topo'} active={note.pinned} onClick={onTogglePin} size={14} />
          <IconButton icon={Trash2} label="Excluir nota" onClick={onDelete} size={14} />
        </div>
      </footer>
    </li>
  );
}
