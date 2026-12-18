/** Criar ou editar uma rotina: nome, frases que ativam, passos e horário (opcional). */
import { ArrowDown, ArrowUp, Plus, Save, Trash2, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { RoutineAgenda, RoutineFull, RoutinesState } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { useNotify } from '../../state/NotifyProvider';
import { EVERY_DAY, describeDays } from './schedule';
import { WeekdayPicker } from './WeekdayPicker';

const DEFAULT_AGENDA: RoutineAgenda = { hora: '08:00', dias: EVERY_DAY, ativa: true };

export function RoutineEditor({
  routine,
  onCancel,
  onSaved,
}: {
  routine: RoutineFull | null; // null = nova
  onCancel: () => void;
  onSaved: (state: RoutinesState) => void;
}) {
  const notify = useNotify();
  const [name, setName] = useState(routine?.nome ?? '');
  const [triggers, setTriggers] = useState((routine?.gatilhos ?? []).join(', '));
  const [steps, setSteps] = useState<string[]>(routine?.passos.length ? routine.passos : ['']);
  const [agenda, setAgenda] = useState<RoutineAgenda | null>(routine?.agenda ?? null);
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const setStep = (index: number, value: string) => setSteps((current) => current.map((step, i) => (i === index ? value : step)));
  const moveStep = (index: number, delta: number) =>
    setSteps((current) => {
      const target = index + delta;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const state = await bridge.routineSave(routine?.nome ?? null, {
        nome: name.trim(),
        gatilhos: triggers.split(',').map((t) => t.trim()).filter(Boolean),
        passos: steps.map((s) => s.trim()).filter(Boolean),
        agenda,
      });
      notify.info(routine ? 'Rotina salva.' : 'Rotina criada.');
      onSaved(state);
    } catch (error) {
      notify.error(errorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!routine) return;
    try {
      onSaved(await bridge.routineDelete(routine.nome));
      notify.info('Rotina apagada.');
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  return (
    <form className="card routine-editor" onSubmit={(event) => void save(event)}>
      <header className="routine-editor__header">
        <h3>{routine ? `Editar “${routine.nome}”` : 'Nova rotina'}</h3>
        <IconButton icon={X} label="Fechar sem salvar" onClick={onCancel} />
      </header>

      <label className="field">
        <span className="field__label">Nome</span>
        <input className="input" value={name} maxLength={60} autoFocus={!routine} placeholder="Ex.: Fim do expediente" onChange={(e) => setName(e.target.value)} />
      </label>

      <label className="field">
        <span className="field__label">Frases que ativam no chat (separe por vírgula)</span>
        <input className="input" value={triggers} placeholder="Ex.: fim do expediente, encerrar o dia" onChange={(e) => setTriggers(e.target.value)} />
      </label>

      <div className="field">
        <span className="field__label">Passos (a KIRA faz na ordem, com as ferramentas dela)</span>
        <ol className="routine-editor__steps">
          {steps.map((step, index) => (
            <li key={index /* a posição é a identidade do passo */}>
              <span className="routine-editor__number">{index + 1}</span>
              <input
                className="input"
                value={step}
                maxLength={300}
                aria-label={`Passo ${index + 1}`}
                placeholder="Ex.: Listar os lembretes de amanhã"
                onChange={(e) => setStep(index, e.target.value)}
              />
              <IconButton icon={ArrowUp} label="Subir" size={14} disabled={index === 0} onClick={() => moveStep(index, -1)} />
              <IconButton icon={ArrowDown} label="Descer" size={14} disabled={index === steps.length - 1} onClick={() => moveStep(index, 1)} />
              <IconButton icon={Trash2} label="Tirar este passo" size={14} disabled={steps.length === 1} onClick={() => setSteps((c) => c.filter((_, i) => i !== index))} />
            </li>
          ))}
        </ol>
        <div>
          <Button icon={Plus} onClick={() => setSteps((c) => [...c, ''])} disabled={steps.length >= 30}>
            Adicionar passo
          </Button>
        </div>
      </div>

      <div className="field routine-editor__schedule">
        <div className="routine-editor__schedule-row">
          <span className="field__label">Rodar sozinha num horário</span>
          <Toggle label="Rodar sozinha num horário" checked={agenda !== null} onChange={(on) => setAgenda(on ? routine?.agenda ?? DEFAULT_AGENDA : null)} />
        </div>
        {agenda && (
          <div className="routine-editor__schedule-row">
            <input
              type="time"
              className="input input--time"
              aria-label="Horário"
              value={agenda.hora}
              onChange={(e) => e.target.value && setAgenda({ ...agenda, hora: e.target.value })}
            />
            <WeekdayPicker label="Dias da semana" days={agenda.dias} onChange={(dias) => setAgenda({ ...agenda, dias })} />
            <span className="hint">{describeDays(agenda.dias)}</span>
            <label className="routine-editor__active">
              <span className="hint">Ligada</span>
              <Toggle label="Horário ligado" checked={agenda.ativa} onChange={(ativa) => setAgenda({ ...agenda, ativa })} />
            </label>
          </div>
        )}
      </div>

      <footer className="routine-editor__footer">
        {routine &&
          (confirmDelete ? (
            <div className="inline-confirm">
              <span className="hint">Apagar “{routine.nome}”?</span>
              <Button onClick={() => setConfirmDelete(false)}>Cancelar</Button>
              <Button variant="danger" onClick={() => void remove()}>
                Apagar
              </Button>
            </div>
          ) : (
            <Button variant="danger" icon={Trash2} onClick={() => setConfirmDelete(true)}>
              Apagar
            </Button>
          ))}
        <div className="routine-editor__save">
          <Button onClick={onCancel}>Cancelar</Button>
          <Button type="submit" variant="primary" icon={Save} disabled={saving || !name.trim() || !steps.some((s) => s.trim())}>
            {saving ? 'Salvando...' : 'Salvar'}
          </Button>
        </div>
      </footer>
    </form>
  );
}
