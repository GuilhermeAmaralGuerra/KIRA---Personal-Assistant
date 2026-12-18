/**
 * Visão geral da memória: uma nota de "saúde", os números, o que vale arrumar (com conserto
 * automático quando dá) e os ajustes da memória de longo prazo (revisão automática e organização).
 */
import { BookOpen, CalendarClock, CircleAlert, CircleCheck, Info, Sparkles, TriangleAlert, Wand2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { MemoryHealth, MemoryIssue, RoutineFull } from '../../bridge/types';
import { Button } from '../../components/Button';
import { Toggle } from '../../components/controls';
import { Section, SettingRow } from '../../components/layout';
import { useIsland } from '../../island/IslandProvider';
import { useNotify } from '../../state/NotifyProvider';
import { useSettings } from '../../state/SettingsProvider';
import { cn } from '../../utils/cn';
import { useChat } from '../chat/ChatProvider';
import { describeAgenda } from '../routines/schedule';

const ORGANIZE_ROUTINE = 'Organizar memória';
const IDLE_OPTIONS = [10, 20, 30, 60, 120];
const SEVERITY_ICONS = { danger: CircleAlert, warn: TriangleAlert, info: Info };
const FOLDER_LABELS: Record<string, string> = { indice: 'Índice', raiz: 'Sobre você', projetos: 'Projetos', diario: 'Diário', dados: 'Dados' };
const dateFormatter = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
const formatDay = (iso: string) => dateFormatter.format(new Date(`${iso}T12:00:00`));

export function MemoryOverview({ version, onOpen, onChanged }: { version: number; onOpen: (path: string) => void; onChanged: () => void }) {
  const { settings, update } = useSettings();
  const { send, isReplying } = useChat();
  const { openMenu } = useIsland();
  const notify = useNotify();
  const [health, setHealth] = useState<MemoryHealth | null>(null);
  const [organizer, setOrganizer] = useState<RoutineFull | null | undefined>(undefined);
  const memory = settings.memory;

  const load = useCallback(() => {
    bridge
      .memoryHealth()
      .then(setHealth)
      .catch((error) => notify.error(errorMessage(error)));
    bridge
      .routinesFull()
      .then((state) => setOrganizer(state.routines.find((routine) => routine.nome === ORGANIZE_ROUTINE) ?? null))
      .catch(() => setOrganizer(null));
  }, [notify]);

  useEffect(() => load(), [load, version]);

  const fix = async (issue: MemoryIssue) => {
    if (!issue.fix) return;
    try {
      const result = await bridge.memoryFix(issue.fix);
      setHealth(result.health);
      notify.info(result.fixed === 1 ? '1 arquivo entrou no índice.' : `${result.fixed} arquivos entraram no índice.`);
      onChanged();
    } catch (error) {
      notify.error(errorMessage(error));
    }
  };

  const organizeNow = () => {
    if (isReplying) {
      notify.info('A KIRA ainda está respondendo. Tente quando ela terminar.');
      return;
    }
    openMenu('chat');
    void send(organizer ? `Execute a rotina "${ORGANIZE_ROUTINE}".` : 'Organize a sua memória: junte duplicados, corrija o desatualizado e deixe o índice curto.');
  };

  if (!health) return <p className="muted">Carregando...</p>;
  const { stats } = health;
  const tone = health.score >= 85 ? 'ok' : health.score >= 60 ? 'warn' : 'danger';
  const indexRatio = Math.min(1, stats.index_chars / stats.index_limit);
  const realIssues = health.issues.filter((issue) => issue.kind !== 'empty' || health.issues.length === 1);

  return (
    <div className="mover">
      <div className="mover__top">
        <div className={cn('mover__score card', `mover__score--${tone}`)}>
          <svg viewBox="0 0 80 80" className="mover__ring" aria-hidden>
            <circle cx="40" cy="40" r="33" className="mover__ring-track" />
            <circle cx="40" cy="40" r="33" className="mover__ring-value" strokeDasharray={`${(health.score / 100) * 207.3} 207.3`} />
          </svg>
          <div>
            <p className="mover__score-value">{health.score}</p>
            <p className="hint">{tone === 'ok' ? 'Memória em ordem' : tone === 'warn' ? 'Vale dar uma arrumada' : 'Precisa de atenção'}</p>
          </div>
        </div>
        <div className="mover__stats">
          <Stat label="Arquivos" value={stats.files} />
          <Stat label="Assuntos" value={stats.topics} />
          <Stat label="Palavras" value={stats.words.toLocaleString('pt-BR')} />
          <Stat label="Dias no diário" value={stats.diary_days} hint={stats.first_diary ? `desde ${formatDay(stats.first_diary)}` : undefined} />
          <div className="mover__index card">
            <p className="hint">Índice (vai em toda conversa)</p>
            <div className="mover__bar" aria-label={`${Math.round(indexRatio * 100)}% do limite`}>
              <span className={cn(indexRatio > 0.75 && 'mover__bar--warn')} style={{ width: `${Math.max(2, indexRatio * 100)}%` }} />
            </div>
            <p className="hint">
              {stats.index_chars.toLocaleString('pt-BR')} de {stats.index_limit.toLocaleString('pt-BR')} caracteres
            </p>
          </div>
        </div>
      </div>

      <div className="mover__folders">
        {Object.entries(stats.folders).map(([folder, count]) => (
          <span key={folder} className="mover__folder">
            <span className={cn('mmap__swatch', `mmap__node--${{ indice: 'accent', raiz: 'c1', projetos: 'c2', diario: 'c3', dados: 'c4' }[folder] ?? 'c5'}`)} aria-hidden />
            {FOLDER_LABELS[folder] ?? folder} <strong>{count}</strong>
          </span>
        ))}
      </div>

      <Section title="O que vale arrumar">
        {realIssues.length === 0 ? (
          <p className="mover__ok">
            <CircleCheck size={15} aria-hidden /> Nada para arrumar: índice completo, links funcionando e JSON válido.
          </p>
        ) : (
          <ul className="mover__issues">
            {realIssues.map((issue) => {
              const Icon = SEVERITY_ICONS[issue.severity];
              return (
                <li key={issue.kind} className={cn('mover__issue', `mover__issue--${issue.severity}`)}>
                  <Icon size={15} aria-hidden className="mover__issue-icon" />
                  <div className="mover__issue-body">
                    <p>{issue.message}</p>
                    {issue.paths.length > 0 && (
                      <p className="mover__paths">
                        {issue.paths.slice(0, 8).map((path) => {
                          const file = path.split(' → ')[0];
                          return (
                            <button key={path} type="button" className="mover__path" onClick={() => onOpen(file)}>
                              {path}
                            </button>
                          );
                        })}
                        {issue.paths.length > 8 && <span className="hint">e mais {issue.paths.length - 8}</span>}
                      </p>
                    )}
                  </div>
                  {issue.fix && (
                    <Button icon={Wand2} onClick={() => void fix(issue)}>
                      Arrumar
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      <Section title="Memória de longo prazo">
        <SettingRow
          label="Revisão automática"
          description="Quando a conversa fica parada, a KIRA relê o que foi dito e guarda o que for duradouro (pessoas, preferências, decisões, datas). Não aparece na conversa; tudo fica no Histórico. Usa um pouco do plano."
        >
          <Toggle label="Revisão automática" checked={memory.auto_review} onChange={(auto_review) => void update({ memory: { auto_review } })} />
        </SettingRow>
        {memory.auto_review && (
          <SettingRow label="Revisar depois de" description="Tempo sem mensagens para a conversa contar como parada.">
            <select
              className="input input--compact"
              aria-label="Revisar depois de"
              value={memory.review_idle_minutes}
              onChange={(event) => void update({ memory: { review_idle_minutes: Number(event.target.value) } })}
            >
              {[...new Set([...IDLE_OPTIONS, memory.review_idle_minutes])].sort((a, b) => a - b).map((minutes) => (
                <option key={minutes} value={minutes}>
                  {minutes < 60 ? `${minutes} minutos` : `${minutes / 60} ${minutes === 60 ? 'hora' : 'horas'}`}
                </option>
              ))}
            </select>
          </SettingRow>
        )}
        <SettingRow
          label="Organização semanal"
          description={
            organizer === undefined
              ? 'Carregando...'
              : organizer
                ? `Rotina “${ORGANIZE_ROUTINE}”: ${organizer.agenda ? describeAgenda(organizer.agenda) : 'sem horário'}${organizer.agenda && !organizer.agenda.ativa ? ' (pausada)' : ''}${settings.schedule.enabled ? '' : ' · os horários das rotinas estão desligados'}. Junta duplicados, tira o desatualizado, resume diários antigos e mantém o índice curto.`
                : 'A rotina de organização foi apagada. Você ainda pode pedir “organize sua memória” no chat.'
          }
        >
          <div className="mover__actions">
            {organizer && (
              <Button icon={CalendarClock} onClick={() => openMenu('routines')}>
                Horário
              </Button>
            )}
            <Button variant="primary" icon={Sparkles} onClick={organizeNow}>
              Organizar agora
            </Button>
          </div>
        </SettingRow>
        <SettingRow label="Índice" description="O MEMORIA.md vai junto em toda conversa. Abra para ver ou ajustar o que a KIRA sempre lembra.">
          <Button icon={BookOpen} onClick={() => onOpen('MEMORIA.md')}>
            Abrir índice
          </Button>
        </SettingRow>
      </Section>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <div className="mover__stat card">
      <p className="mover__stat-value">{value}</p>
      <p className="hint">{label}</p>
      {hint && <p className="mover__stat-hint">{hint}</p>}
    </div>
  );
}
