/**
 * Mapa da memória: o "cérebro" da KIRA. Arquivos e assuntos são nós; links e menções são ligações.
 * Dois modos: "Cérebro 3D" (canvas com brilho, impulsos e rotação; veja MemoryBrain) e "Simples"
 * (SVG leve: arrastar o fundo move, a roda aproxima, arrastar um nó o puxa, clicar abre o arquivo).
 * A escolha fica salva neste PC.
 */
import { Focus, Maximize2, Minimize2, Network, Search, Sparkles, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type WheelEvent } from 'react';

import { bridge, errorMessage } from '../../bridge/api';
import type { MemoryGraph, MemoryGraphNode } from '../../bridge/types';
import { IconButton } from '../../components/Button';
import { Segmented, Toggle } from '../../components/controls';
import { EmptyState } from '../../components/layout';
import { normalize } from '../../island/normalize';
import { useNotify } from '../../state/NotifyProvider';
import { cn } from '../../utils/cn';
import { bounds, createSimulation, neighbors, placeLabels, settle, step, type Simulation } from './graph';
import { MemoryBrain } from './MemoryBrain';

const PRE_SETTLE_STEPS = 150; // o resto da arrumação aparece animado (o "cérebro" se acomodando)
const GROUP_TONES: Record<string, string> = { indice: 'accent', raiz: 'c1', projetos: 'c2', diario: 'c3', dados: 'c4' };
const GROUP_LABELS: Record<string, string> = { indice: 'Índice', raiz: 'Sobre você', projetos: 'Projetos', diario: 'Diário', dados: 'Dados' };
const tone = (group: string) => GROUP_TONES[group] ?? 'c5';
const MODE_KEY = 'kira.memoria.mapa';
type Mode = 'brain' | 'simple';
const MODES: { value: Mode; label: string }[] = [
  { value: 'brain', label: 'Cérebro 3D' },
  { value: 'simple', label: 'Simples' },
];

interface Camera {
  x: number;
  y: number;
  k: number;
}

type Drag = { kind: 'pan'; startX: number; startY: number; camera: Camera; moved: boolean } | { kind: 'node'; index: number; moved: boolean };

export function MemoryMap({ version, onOpen }: { version: number; onOpen: (path: string) => void }) {
  const notify = useNotify();
  const [graph, setGraph] = useState<MemoryGraph | null>(null);
  const [showTopics, setShowTopics] = useState(true);
  const [query, setQuery] = useState('');
  const [hovered, setHovered] = useState<string | null>(null);
  const [camera, setCamera] = useState<Camera>({ x: 0, y: 0, k: 1 });
  const [, setFrame] = useState(0);
  const [size, setSize] = useState({ width: 600, height: 400 });
  const box = useRef<HTMLDivElement>(null);
  const sim = useRef<Simulation | null>(null);
  const raf = useRef(0);
  const drag = useRef<Drag | null>(null);
  // Enquanto o usuário não mexe na câmera, ela acompanha o mapa se acomodando.
  const userMoved = useRef(false);
  const fitRef = useRef<() => void>(() => undefined);
  const [mode, setModeState] = useState<Mode>(() => (localStorage.getItem(MODE_KEY) === 'simple' ? 'simple' : 'brain'));
  const [expanded, setExpanded] = useState(false);
  const [resetSignal, setResetSignal] = useState(0);
  const [reheatSignal, setReheatSignal] = useState(0);
  const setMode = (next: Mode) => {
    setModeState(next);
    localStorage.setItem(MODE_KEY, next);
  };

  useEffect(() => {
    bridge
      .memoryGraph()
      .then(setGraph)
      .catch((error) => notify.error(errorMessage(error)));
  }, [version, notify]);

  // Tamanho da área do mapa (a ilha muda de tamanho em tela cheia). A área só existe depois de carregar.
  const hasCanvas = graph !== null && graph.nodes.length > 1;
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasCanvas, mode]);

  const visible = useMemo(() => {
    if (!graph) return null;
    const nodes = showTopics ? graph.nodes : graph.nodes.filter((node) => node.kind === 'file');
    const ids = new Set(nodes.map((node) => node.id));
    return { nodes, edges: graph.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target)) };
  }, [graph, showTopics]);

  const fit = useCallback(() => {
    if (!sim.current) return;
    const area = bounds(sim.current.nodes);
    // Margens: rótulos embaixo dos nós e a legenda no rodapé.
    const side = 60;
    const top = 30;
    const bottom = 64;
    const k = Math.min(2, Math.max(0.3, Math.min((size.width - side * 2) / (area.maxX - area.minX || 1), (size.height - top - bottom) / (area.maxY - area.minY || 1))));
    setCamera({ k, x: size.width / 2 - ((area.minX + area.maxX) / 2) * k, y: top + (size.height - top - bottom) / 2 - ((area.minY + area.maxY) / 2) * k });
  }, [size]);
  fitRef.current = fit;

  const animate = useCallback(() => {
    cancelAnimationFrame(raf.current);
    const tick = () => {
      if (!sim.current) return;
      const moving = step(sim.current);
      if (!userMoved.current) fitRef.current();
      setFrame((value) => value + 1);
      if (moving) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
  }, []);

  // Grafo novo: monta a física, adianta a arrumação, enquadra e anima o resto.
  useEffect(() => {
    if (!visible || mode !== 'simple') return;
    sim.current = createSimulation(visible.nodes, visible.edges);
    userMoved.current = false;
    settle(sim.current, PRE_SETTLE_STEPS);
    fit();
    animate();
    return () => cancelAnimationFrame(raf.current);
    // fit depende do tamanho: enquadrar só quando o grafo muda (o usuário pode ter movido a câmera).
  }, [visible, animate, mode]);

  const links = useMemo(() => (visible ? neighbors(visible.edges) : new Map<string, Set<string>>()), [visible]);
  const folded = normalize(query.trim());
  const matches = useMemo(
    () => (folded.length >= 2 && visible ? new Set(visible.nodes.filter((node) => normalize(node.label).includes(folded) || normalize(node.path).includes(folded)).map((node) => node.id)) : null),
    [folded, visible],
  );
  const focusId = hovered;
  const focusSet = focusId ? new Set([focusId, ...(links.get(focusId) ?? [])]) : null;

  const toWorld = (clientX: number, clientY: number) => {
    const rect = box.current!.getBoundingClientRect();
    return { x: (clientX - rect.left - camera.x) / camera.k, y: (clientY - rect.top - camera.y) / camera.k };
  };

  const onWheel = (event: WheelEvent) => {
    const rect = box.current!.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const py = event.clientY - rect.top;
    userMoved.current = true;
    const k = Math.min(4, Math.max(0.25, camera.k * (event.deltaY < 0 ? 1.12 : 1 / 1.12)));
    setCamera({ k, x: px - ((px - camera.x) / camera.k) * k, y: py - ((py - camera.y) / camera.k) * k });
  };

  const onPointerDown = (event: ReactPointerEvent, nodeIndex?: number) => {
    event.stopPropagation();
    (event.currentTarget as Element).setPointerCapture?.(event.pointerId);
    drag.current =
      nodeIndex === undefined
        ? { kind: 'pan', startX: event.clientX, startY: event.clientY, camera, moved: false }
        : { kind: 'node', index: nodeIndex, moved: false };
  };

  const onPointerMove = (event: ReactPointerEvent) => {
    const current = drag.current;
    if (!current || !sim.current) return;
    if (current.kind === 'pan') {
      const dx = event.clientX - current.startX;
      const dy = event.clientY - current.startY;
      if (Math.abs(dx) + Math.abs(dy) > 3) current.moved = userMoved.current = true;
      setCamera({ ...current.camera, x: current.camera.x + dx, y: current.camera.y + dy });
      return;
    }
    const node = sim.current.nodes[current.index];
    const point = toWorld(event.clientX, event.clientY);
    if (!current.moved && Math.hypot(point.x - node.x, point.y - node.y) * camera.k < 4) return;
    current.moved = true;
    node.fixed = true;
    node.x = point.x;
    node.y = point.y;
    userMoved.current = true; // arrastando um nó: a câmera fica parada
    sim.current.alpha = Math.max(sim.current.alpha, 0.25); // os vizinhos acompanham
    animate();
  };

  const onPointerUp = (node?: MemoryGraphNode) => {
    const current = drag.current;
    drag.current = null;
    if (current?.kind === 'node' && sim.current) {
      sim.current.nodes[current.index].fixed = false;
      if (!current.moved && node) onOpen(node.path);
    }
  };

  const reheat = () => {
    if (mode === 'brain') {
      setReheatSignal((value) => value + 1);
      return;
    }
    if (!sim.current) return;
    sim.current.alpha = 0.6;
    animate();
  };

  if (!graph || !visible) return <p className="muted">Montando o mapa...</p>;
  if (graph.nodes.length <= 1) {
    return <EmptyState icon={Network} title="O mapa ainda está vazio" description="Conforme a KIRA aprende sobre você, os arquivos e assuntos aparecem aqui, ligados entre si." />;
  }

  const nodes = sim.current?.nodes ?? [];
  // Modo simples: rótulos que cabem sem cobrir outros (o resto aparece ao passar o mouse ou aproximar).
  const shownLabels =
    mode === 'simple'
      ? placeLabels(
          visible.nodes.flatMap((node, index) => {
            const point = nodes[index];
            if (!point) return [];
            const important = node.id === focusId || Boolean(focusSet?.has(node.id)) || Boolean(matches?.has(node.id));
            const fontSize = (node.kind === 'file' ? 11 : 9.5) * camera.k;
            const text = Math.min(26, node.label.length);
            return [{
              id: node.id, x: camera.x + point.x * camera.k, y: camera.y + (point.y + point.r + 11) * camera.k - fontSize * 0.35,
              width: text * fontSize * 0.56, height: fontSize * 1.15,
              priority: (node.id === focusId ? 1000 : 0) + (important ? 400 : 0) + (node.kind === 'file' ? 200 : 0) + node.degree,
            }];
          }),
          visible.nodes.map((node, index) => ({ id: node.id, x: camera.x + (nodes[index]?.x ?? 0) * camera.k, y: camera.y + (nodes[index]?.y ?? 0) * camera.k, r: (nodes[index]?.r ?? 0) * camera.k })),
        )
      : new Set<string>();
  const groups = [...new Set(graph.nodes.map((node) => node.group))];
  const topicCount = graph.nodes.filter((node) => node.kind === 'topic').length;

  return (
    <div className={cn('mmap', expanded && 'mmap--expanded')}>
      <div className="mmap__toolbar">
        <div className="tasks__search">
          <Search size={13} aria-hidden />
          <input
            value={query}
            placeholder="Destacar no mapa"
            aria-label="Destacar no mapa"
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Escape' && query) {
                event.stopPropagation();
                setQuery('');
              }
            }}
          />
          {query && <IconButton icon={X} label="Limpar" size={13} onClick={() => setQuery('')} />}
        </div>
        <label className="memory__switch">
          <span>Assuntos</span>
          <Toggle label="Mostrar assuntos" checked={showTopics} onChange={setShowTopics} />
        </label>
        <span className="mmap__spacer" />
        <Segmented label="Modo do mapa" value={mode} options={MODES} onChange={setMode} />
        <IconButton icon={Sparkles} label="Reorganizar" onClick={reheat} />
        <IconButton
          icon={Focus}
          label="Centralizar"
          onClick={() => {
            if (mode === 'brain') {
              setResetSignal((value) => value + 1);
              return;
            }
            userMoved.current = false;
            fit();
          }}
        />
        <IconButton
          icon={expanded ? Minimize2 : Maximize2}
          label={expanded ? 'Voltar ao tamanho normal' : 'Expandir o mapa'}
          onClick={() => setExpanded((value) => !value)}
        />
      </div>

      {mode === 'brain' ? (
        <div className="mmap__canvas mmap__canvas--brain">
          <MemoryBrain nodes={visible.nodes} edges={visible.edges} matches={matches} onOpen={onOpen} resetSignal={resetSignal} reheatSignal={reheatSignal} />
          <Legend groups={groups} count={`${graph.nodes.length - topicCount} arquivos · ${topicCount} assuntos · ${graph.edges.length} ligações${graph.truncated ? ' (cortado)' : ''}`} />
        </div>
      ) : (
      <div
        ref={box}
        className={cn('mmap__canvas', drag.current?.kind === 'pan' && 'mmap__canvas--panning')}
        onWheel={onWheel}
        onPointerDown={(event) => onPointerDown(event)}
        onPointerMove={onPointerMove}
        onPointerUp={() => onPointerUp()}
        onPointerLeave={() => setHovered(null)}
      >
        <svg width={size.width} height={size.height} role="img" aria-label="Mapa da memória">
          <g transform={`translate(${camera.x} ${camera.y}) scale(${camera.k})`}>
            {sim.current?.links.map((link, position) => {
              const a = nodes[link.a];
              const b = nodes[link.b];
              const edge = visible.edges[position];
              const lit = focusSet ? focusSet.has(a.id) && focusSet.has(b.id) && (a.id === focusId || b.id === focusId) : false;
              return (
                <line
                  key={`${a.id}>${b.id}`}
                  x1={a.x}
                  y1={a.y}
                  x2={b.x}
                  y2={b.y}
                  className={cn('mmap__edge', `mmap__edge--${edge?.kind ?? 'link'}`, lit && 'mmap__edge--lit', focusSet && !lit && 'mmap__edge--dim')}
                />
              );
            })}
            {visible.nodes.map((node, index) => {
              const point = nodes[index];
              if (!point) return null;
              const dim = (focusSet && !focusSet.has(node.id)) || (matches && !matches.has(node.id));
              const showLabel = shownLabels.has(node.id);
              return (
                <g
                  key={node.id}
                  transform={`translate(${point.x} ${point.y})`}
                  className={cn('mmap__node', `mmap__node--${tone(node.group)}`, `mmap__node--${node.kind}`, dim && 'mmap__node--dim', matches?.has(node.id) && 'mmap__node--match', node.id === focusId && 'mmap__node--focus')}
                  onPointerDown={(event) => onPointerDown(event, index)}
                  onPointerUp={(event) => {
                    event.stopPropagation();
                    onPointerUp(node);
                  }}
                  onPointerEnter={() => !drag.current && setHovered(node.id)}
                  onPointerLeave={() => !drag.current && setHovered(null)}
                >
                  <title>{node.kind === 'file' ? `${node.path} · ${node.degree} ligações · clique para abrir` : `${node.label} (em ${node.path})`}</title>
                  {node.group === 'indice' && <circle r={point.r + 6} className="mmap__halo" />}
                  <circle r={point.r} />
                  {showLabel && (
                    <text y={point.r + 11} textAnchor="middle" fontSize={node.kind === 'file' ? 11 : 9.5}>
                      {node.label.length > 26 ? `${node.label.slice(0, 25)}…` : node.label}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </svg>
        <Legend groups={groups} count={`${graph.nodes.length - topicCount} arquivos · ${topicCount} assuntos · ${graph.edges.length} ligações${graph.truncated ? ' (cortado)' : ''}`} />
      </div>
      )}
    </div>
  );
}

function Legend({ groups, count }: { groups: string[]; count: string }) {
  return (
    <div className="mmap__legend" aria-label="Legenda">
      {groups.map((group) => (
        <span key={group} className="mmap__legend-item">
          <span className={cn('mmap__swatch', `mmap__node--${tone(group)}`)} aria-hidden />
          {GROUP_LABELS[group] ?? group}
        </span>
      ))}
      <span className="mmap__legend-item">
        <span className="mmap__swatch mmap__swatch--topic" aria-hidden /> assunto
      </span>
      <span className="mmap__legend-count">{count}</span>
    </div>
  );
}
