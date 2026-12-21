/**
 * "Cérebro 3D": o mapa da memória num canvas, como uma rede de neurônios girando no espaço.
 *
 * - nós com brilho (cor por pasta), o índice pulsando no centro com ondas;
 * - impulsos de luz correndo pelas ligações (sinapses), mais fortes perto do nó em foco;
 * - nebulosa e estrelas no fundo, profundidade (o que está longe fica menor e mais apagado);
 * - abre com um "big bang" (tudo sai do centro); gira sozinho devagar.
 *
 * Arrastar gira, a roda aproxima, clicar num nó voa até ele (cartão com as ligações e "Abrir"),
 * clique duplo abre o arquivo, Esc ou clicar no vazio volta. Pausa quando a aba não está visível e
 * respeita "reduzir movimento" do Windows (sem giro nem impulsos).
 */
import { ExternalLink, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import type { MemoryGraphEdge, MemoryGraphNode } from '../../bridge/types';
import { Button, IconButton } from '../../components/Button';
import { hashUnit, neighbors, placeLabels, type LabelBox } from './graph';
import { angleTowards, createSim3, ease, project, settle3, step3, type Camera3, type Projected, type Sim3 } from './graph3d';

const TONES: Record<string, string> = { c1: '#60a5fa', c2: '#34d399', c3: '#f59e0b', c4: '#f472b6', c5: '#a78bfa' };
const GROUP_TONES: Record<string, string> = { indice: 'accent', raiz: 'c1', projetos: 'c2', diario: 'c3', dados: 'c4' };
const BIG_BANG_MS = 1600;
const PRE_SETTLE = 120;
const AUTO_ROTATE = 0.0018;
const MAX_PARTICLES = 320;
const NODE_SCALE = 1.7; // nós maiores que no modo simples
const FIT = 3.2; // distância da câmera em "raios" do cérebro (perspectiva suave)
const FILL = 0.46; // o cérebro ocupa ~80% da menor dimensão da área
const STARS = 160;

interface Particle {
  link: number;
  t: number;
  speed: number;
  forward: boolean;
}

interface Props {
  nodes: MemoryGraphNode[];
  edges: MemoryGraphEdge[];
  matches: Set<string> | null;
  onOpen: (path: string) => void;
  /** Sobe para recentralizar a câmera (botão Centralizar). */
  resetSignal: number;
  /** Sobe para "chacoalhar" a física (botão Reorganizar). */
  reheatSignal: number;
}

function hexToRgb(hex: string): [number, number, number] {
  const value = hex.replace('#', '');
  const full = value.length === 3 ? value.split('').map((c) => c + c).join('') : value;
  return [parseInt(full.slice(0, 2), 16), parseInt(full.slice(2, 4), 16), parseInt(full.slice(4, 6), 16)];
}

/** Bolinha de brilho pré-desenhada por cor (desenhar imagem é bem mais leve que sombra a cada quadro). */
function glowSprite(hex: string): HTMLCanvasElement {
  const size = 128;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const context = canvas.getContext('2d')!;
  const [r, g, b] = hexToRgb(hex);
  const gradient = context.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gradient.addColorStop(0, `rgba(${r},${g},${b},0.9)`);
  gradient.addColorStop(0.18, `rgba(${r},${g},${b},0.45)`);
  gradient.addColorStop(0.45, `rgba(${r},${g},${b},0.12)`);
  gradient.addColorStop(1, `rgba(${r},${g},${b},0)`);
  context.fillStyle = gradient;
  context.fillRect(0, 0, size, size);
  return canvas;
}

const easeOutCubic = (t: number) => 1 - (1 - t) ** 3;

/** Centro do conjunto e o raio que cobre todos os nós a partir dele. */
function framing(sim: Sim3): { center: { tx: number; ty: number; tz: number }; radius: number } {
  const count = Math.max(1, sim.nodes.length);
  let tx = 0;
  let ty = 0;
  let tz = 0;
  for (const node of sim.nodes) {
    tx += node.x / count;
    ty += node.y / count;
    tz += node.z / count;
  }
  let radius = 60;
  for (const node of sim.nodes) radius = Math.max(radius, Math.hypot(node.x - tx, node.y - ty, node.z - tz) + node.r * NODE_SCALE);
  return { center: { tx, ty, tz }, radius };
}

export function MemoryBrain({ nodes, edges, matches, onOpen, resetSignal, reheatSignal }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const sim = useRef<Sim3 | null>(null);
  const camera = useRef<Camera3>({ yaw: 0.6, pitch: -0.28, distance: 700, tx: 0, ty: 0, tz: 0 });
  const target = useRef<Camera3>({ ...camera.current });
  const fitRadius = useRef(260);
  // Zoom do usuário (roda do mouse), multiplicando a distância que enquadra tudo.
  const zoom = useRef(1);
  const particles = useRef<Particle[]>([]);
  const born = useRef(performance.now());
  const hover = useRef<number | null>(null);
  const focus = useRef<number | null>(null);
  const projected = useRef<Projected[]>([]);
  const drag = useRef<{ x: number; y: number; yaw: number; pitch: number; moved: boolean } | null>(null);
  const size = useRef({ width: 600, height: 400, dpr: 1 });
  const [selected, setSelected] = useState<number | null>(null);
  const [hovered, setHovered] = useState<number | null>(null);

  const reducedMotion = useMemo(() => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false, []);
  const links = useMemo(() => neighbors(edges), [edges]);
  const indexOf = useMemo(() => new Map(nodes.map((node, index) => [node.id, index])), [nodes]);
  const stars = useMemo(
    () => Array.from({ length: STARS }, (_, n) => ({ x: hashUnit(`s${n}x`), y: hashUnit(`s${n}y`), size: 0.4 + hashUnit(`s${n}r`) * 1.3, phase: hashUnit(`s${n}p`) * 6.28, speed: 0.4 + hashUnit(`s${n}v`) * 1.6 })),
    [],
  );

  // Cores (a de destaque vem do tema do usuário).
  const palette = useMemo(() => {
    const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#7c5cff';
    const colors: Record<string, string> = { accent, ...TONES };
    const sprites: Record<string, HTMLCanvasElement> = {};
    for (const [key, hex] of Object.entries(colors)) sprites[key] = glowSprite(hex.startsWith('#') ? hex : '#7c5cff');
    sprites.white = glowSprite('#ffffff');
    return { colors, sprites };
  }, []);
  const toneOf = useCallback((node: MemoryGraphNode) => GROUP_TONES[node.group] ?? 'c5', []);

  // Grafo novo: física nova, "big bang" e câmera enquadrando tudo.
  useEffect(() => {
    sim.current = createSim3(nodes, edges);
    settle3(sim.current, PRE_SETTLE);
    const frame = framing(sim.current);
    fitRadius.current = frame.radius;
    zoom.current = 1;
    target.current = { ...target.current, ...frame.center, distance: frame.radius * FIT };
    camera.current = { ...camera.current, ...frame.center, distance: frame.radius * FIT * 1.8 };
    particles.current = [];
    born.current = performance.now();
    focus.current = hover.current = null;
    setSelected(null);
    setHovered(null);
  }, [nodes, edges]);

  useEffect(() => {
    if (!sim.current) return;
    focus.current = null;
    setSelected(null);
    zoom.current = 1;
    target.current = { ...target.current, pitch: -0.28 };
  }, [resetSignal]);

  useEffect(() => {
    if (sim.current && reheatSignal > 0) sim.current.alpha = 0.7;
  }, [reheatSignal]);

  // Tamanho do canvas (nítido em telas com escala de 125%, 150%...).
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      size.current = { width: entry.contentRect.width, height: entry.contentRect.height, dpr };
      if (canvas.current) {
        canvas.current.width = Math.round(entry.contentRect.width * dpr);
        canvas.current.height = Math.round(entry.contentRect.height * dpr);
      }
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // O laço de desenho.
  useEffect(() => {
    let frame = 0;
    let running = true;
    const draw = (now: number) => {
      if (!running) return;
      frame = requestAnimationFrame(draw);
      const element = canvas.current;
      const physics = sim.current;
      if (!element || !physics || document.hidden) return;
      const context = element.getContext('2d');
      if (!context) return;
      const { width, height, dpr } = size.current;
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      const time = now / 1000;
      const bang = reducedMotion ? 1 : easeOutCubic(Math.min(1, (now - born.current) / BIG_BANG_MS));

      step3(physics);

      // Câmera: gira sozinha devagar (menos quando o usuário mexe) e desliza até o alvo.
      const cam = camera.current;
      const goal = target.current;
      if (!drag.current && hover.current === null && focus.current === null && !reducedMotion) goal.yaw += AUTO_ROTATE;
      // Sem nó em foco, a câmera mira o centro do conjunto e enquadra tudo (acompanha a física se acomodando).
      if (focus.current === null) {
        const frame = framing(physics);
        fitRadius.current = frame.radius;
        Object.assign(goal, frame.center, { distance: frame.radius * FIT * zoom.current });
      }
      cam.yaw = angleTowards(cam.yaw, goal.yaw, drag.current ? 1 : 0.08);
      cam.pitch = ease(cam.pitch, goal.pitch, drag.current ? 1 : 0.08);
      cam.distance = ease(cam.distance, goal.distance, 0.06);
      cam.tx = ease(cam.tx, goal.tx, 0.07);
      cam.ty = ease(cam.ty, goal.ty, 0.07);
      cam.tz = ease(cam.tz, goal.tz, 0.07);

      // ---- fundo: espaço, nebulosa que respira e estrelas que piscam ----
      const background = context.createLinearGradient(0, 0, 0, height);
      background.addColorStop(0, '#07060d');
      background.addColorStop(1, '#0c0a18');
      context.fillStyle = background;
      context.fillRect(0, 0, width, height);
      context.globalCompositeOperation = 'lighter';
      const nebulae: [string, number, number, number][] = [
        ['accent', 0.5 + Math.sin(time * 0.11) * 0.08, 0.45 + Math.cos(time * 0.09) * 0.06, 0.55],
        ['c1', 0.22 + Math.cos(time * 0.07) * 0.05, 0.3, 0.38],
        ['c4', 0.8 + Math.sin(time * 0.05) * 0.05, 0.72, 0.34],
      ];
      for (const [tone, nx, ny, radius] of nebulae) {
        const [r, g, b] = hexToRgb(palette.colors[tone].startsWith('#') ? palette.colors[tone] : '#7c5cff');
        const gradient = context.createRadialGradient(nx * width, ny * height, 0, nx * width, ny * height, radius * Math.max(width, height));
        gradient.addColorStop(0, `rgba(${r},${g},${b},0.16)`);
        gradient.addColorStop(1, `rgba(${r},${g},${b},0)`);
        context.fillStyle = gradient;
        context.fillRect(0, 0, width, height);
      }
      const drift = cam.yaw * 30;
      for (const star of stars) {
        const twinkle = reducedMotion ? 0.6 : 0.25 + 0.75 * Math.abs(Math.sin(time * star.speed + star.phase));
        const x = (((star.x * width - drift * star.size) % width) + width) % width;
        context.fillStyle = `rgba(220,225,255,${0.55 * twinkle})`;
        context.fillRect(x, star.y * height, star.size, star.size);
      }

      // ---- projeção ----
      const focal = Math.min(width, height) * FILL * FIT;
      const cx = width / 2;
      const cy = height / 2 - 16; // um pouco acima: a legenda fica no rodapé
      const points = physics.nodes.map((node) => project(node.x * bang, node.y * bang, node.z * bang, cam, cx, cy, focal));
      projected.current = points;
      const depths = points.map((p) => p.depth);
      const near = Math.min(...depths);
      const far = Math.max(...depths);
      const fog = (depth: number) => 1 - 0.72 * ((depth - near) / Math.max(1, far - near));

      const lit = focus.current ?? hover.current;
      const litNodes = lit !== null ? links.get(nodes[lit].id) ?? new Set<string>() : null;
      const isLit = (index: number) => lit === null || index === lit || Boolean(litNodes?.has(nodes[index].id));
      const isMatch = (index: number) => !matches || matches.has(nodes[index].id);

      // ---- ligações ----
      physics.links.forEach((link) => {
        const a = points[link.a];
        const b = points[link.b];
        const glow = lit !== null && (link.a === lit || link.b === lit);
        const dim = (lit !== null && !glow) || (matches && !(isMatch(link.a) && isMatch(link.b)));
        const [r, g, bl] = hexToRgb(palette.colors[toneOf(nodes[link.a])].startsWith('#') ? palette.colors[toneOf(nodes[link.a])] : '#7c5cff');
        const alpha = (glow ? 0.9 : dim ? 0.05 : link.kind === 'contem' ? 0.42 : 0.3) * Math.min(fog(a.depth), fog(b.depth)) * bang;
        const thickness = Math.min(2, (a.scale + b.scale) / 2);
        const path = () => {
          context.beginPath();
          context.moveTo(a.x, a.y);
          if (link.kind === 'contem') {
            context.lineTo(b.x, b.y);
          } else {
            // Curva suave (parece fibra nervosa, não fio esticado).
            context.quadraticCurveTo((a.x + b.x) / 2 + (a.y - b.y) * 0.12, (a.y + b.y) / 2 + (b.x - a.x) * 0.12, b.x, b.y);
          }
        };
        // Brilho largo e fraco por baixo, fio fino por cima.
        context.strokeStyle = glow ? `rgba(255,255,255,${alpha * 0.25})` : `rgba(${r},${g},${bl},${alpha * 0.22})`;
        context.lineWidth = (glow ? 7 : 4.5) * thickness;
        path();
        context.stroke();
        context.strokeStyle = glow ? `rgba(255,255,255,${alpha})` : `rgba(${r},${g},${bl},${alpha})`;
        context.lineWidth = (glow ? 1.8 : 1.1) * thickness;
        path();
        context.stroke();
      });

      // ---- impulsos (sinapses) ----
      if (!reducedMotion && physics.links.length) {
        const wanted = Math.min(MAX_PARTICLES, Math.round(physics.links.length * 1.1) + 12);
        let spawns = 0;
        while (particles.current.length < wanted && spawns < 3) {
          // Com um nó em foco, os impulsos nascem nas ligações dele.
          const pool = lit !== null ? physics.links.map((l, i) => [l, i] as const).filter(([l]) => l.a === lit || l.b === lit) : null;
          const pick = pool && pool.length && Math.random() < 0.8 ? pool[Math.floor(Math.random() * pool.length)][1] : Math.floor(Math.random() * physics.links.length);
          particles.current.push({ link: pick, t: 0, speed: 0.004 + Math.random() * 0.01, forward: Math.random() < 0.5 });
          spawns += 1;
        }
        particles.current = particles.current.filter((particle) => {
          particle.t += particle.speed;
          if (particle.t >= 1) return false;
          const link = physics.links[particle.link];
          if (!link) return false;
          const [from, to] = particle.forward ? [points[link.a], points[link.b]] : [points[link.b], points[link.a]];
          const k = particle.t;
          const mx = link.kind === 'contem' ? (from.x + to.x) / 2 : (from.x + to.x) / 2 + (from.y - to.y) * 0.12 * (particle.forward ? 1 : -1);
          const my = link.kind === 'contem' ? (from.y + to.y) / 2 : (from.y + to.y) / 2 + (to.x - from.x) * 0.12 * (particle.forward ? 1 : -1);
          const x = (1 - k) ** 2 * from.x + 2 * (1 - k) * k * mx + k * k * to.x;
          const y = (1 - k) ** 2 * from.y + 2 * (1 - k) * k * my + k * k * to.y;
          const glow = lit !== null && (link.a === lit || link.b === lit);
          const fade = Math.sin(k * Math.PI) * fog((from.depth + to.depth) / 2) * bang * (lit !== null && !glow ? 0.25 : 1);
          const radius = (glow ? 16 : 11) * Math.min(1.8, (from.scale + to.scale) / 2);
          const sprite = palette.sprites[glow ? 'white' : toneOf(nodes[particle.forward ? link.b : link.a])];
          // Rastro: o impulso deixa uma cauda que apaga.
          for (let tail = 3; tail >= 1; tail -= 1) {
            const back = Math.max(0, k - tail * 0.025);
            const tx = (1 - back) ** 2 * from.x + 2 * (1 - back) * back * mx + back * back * to.x;
            const ty = (1 - back) ** 2 * from.y + 2 * (1 - back) * back * my + back * back * to.y;
            const tailRadius = radius * (1 - tail * 0.2);
            context.globalAlpha = fade * (0.35 - tail * 0.08);
            context.drawImage(sprite, tx - tailRadius, ty - tailRadius, tailRadius * 2, tailRadius * 2);
          }
          context.globalAlpha = fade;
          context.drawImage(sprite, x - radius, y - radius, radius * 2, radius * 2);
          context.globalAlpha = Math.min(1, fade * 1.4);
          context.fillStyle = '#ffffff';
          context.fillRect(x - 0.9, y - 0.9, 1.8, 1.8);
          context.globalAlpha = 1;
          return true;
        });
      }

      // ---- nós (de trás para frente) ----
      const order = points.map((_, index) => index).sort((a, b) => points[b].depth - points[a].depth);
      for (const index of order) {
        const node = nodes[index];
        const point = points[index];
        const tone = toneOf(node);
        const brightness = fog(point.depth) * bang * (isLit(index) ? 1 : 0.18) * (isMatch(index) ? 1 : 0.15);
        const radius = sim.current!.nodes[index].r * NODE_SCALE * point.scale * (index === lit ? 1.35 : 1);
        const breathe = reducedMotion ? 1 : 1 + Math.sin(time * 1.6 + hashUnit(node.id) * 6.28) * 0.08;
        context.globalAlpha = brightness;
        const halo = radius * (node.kind === 'file' ? 6 : 4.5) * breathe;
        context.drawImage(palette.sprites[tone], point.x - halo, point.y - halo, halo * 2, halo * 2);
        // Núcleo: brilho branco no centro, cor por fora.
        const core = context.createRadialGradient(point.x - radius * 0.3, point.y - radius * 0.3, 0, point.x, point.y, radius);
        core.addColorStop(0, 'rgba(255,255,255,0.95)');
        core.addColorStop(0.35, palette.colors[tone].startsWith('#') ? palette.colors[tone] : '#7c5cff');
        core.addColorStop(1, 'rgba(10,10,20,0.6)');
        context.globalCompositeOperation = 'source-over';
        context.fillStyle = core;
        context.beginPath();
        context.arc(point.x, point.y, Math.max(1.5, radius), 0, Math.PI * 2);
        context.fill();
        context.globalCompositeOperation = 'lighter';
        // O índice pulsa: ondas saindo do centro, como um coração.
        if (node.group === 'indice' && node.kind === 'file' && !reducedMotion) {
          for (let wave = 0; wave < 3; wave += 1) {
            const progress = (time * 0.45 + wave / 3) % 1;
            context.strokeStyle = `rgba(255,255,255,${0.45 * (1 - progress) ** 1.5 * brightness})`;
            context.lineWidth = 1.2;
            context.beginPath();
            context.arc(point.x, point.y, radius * (1.2 + progress * 5), 0, Math.PI * 2);
            context.stroke();
          }
        }
        if (index === lit) {
          context.strokeStyle = `rgba(255,255,255,${0.8 * brightness})`;
          context.lineWidth = 1.5;
          context.beginPath();
          context.arc(point.x, point.y, radius + 5 + Math.sin(time * 4) * 1.5, 0, Math.PI * 2);
          context.stroke();
        }
        context.globalAlpha = 1;
      }

      // ---- rótulos (sem sobrepor; os mais importantes primeiro) ----
      context.globalCompositeOperation = 'source-over';
      const candidates: (LabelBox & { index: number; size: number })[] = [];
      for (let index = 0; index < nodes.length; index += 1) {
        const node = nodes[index];
        const point = points[index];
        const important = index === lit || Boolean(litNodes?.has(node.id)) || (matches?.has(node.id) ?? false);
        if (node.kind === 'topic' && !important && point.scale < 1.25) continue;
        if (lit !== null && !isLit(index)) continue;
        const fontSize = Math.max(9, Math.min(16, (node.kind === 'file' ? 12 : 10.5) * point.scale));
        const text = node.label.length > 28 ? `${node.label.slice(0, 27)}…` : node.label;
        const radius = sim.current!.nodes[index].r * NODE_SCALE * point.scale;
        const priority = (index === lit ? 1000 : 0) + (important ? 400 : 0) + (node.kind === 'file' ? 200 : 0) + point.scale * 50 + node.degree;
        const base = { id: node.id, index, size: fontSize, x: point.x, width: text.length * fontSize * 0.56, height: fontSize * 1.2 };
        // Embaixo da bolinha; se não couber, em cima (prioridade um pouco menor).
        candidates.push({ ...base, y: point.y + radius + fontSize * 0.9, priority });
        candidates.push({ ...base, y: point.y - radius - fontSize * 0.8, priority: priority - 0.5 });
      }
      // Só o miolo das bolinhas de arquivo bloqueia rótulos (o brilho em volta não).
      const blockers = nodes.flatMap((node, index) => (node.kind === 'file' ? [{ id: node.id, x: points[index].x, y: points[index].y, r: sim.current!.nodes[index].r * NODE_SCALE * points[index].scale * 0.75 }] : []));
      const shown = placeLabels(candidates, blockers);
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      for (const label of candidates) {
        if (shown.get(label.id) !== label) continue;
        const node = nodes[label.index];
        const alpha = fog(points[label.index].depth) * bang;
        const text = node.label.length > 28 ? `${node.label.slice(0, 27)}…` : node.label;
        context.font = `${node.kind === 'file' ? 600 : 500} ${label.size}px "Segoe UI Variable Text", "Segoe UI", sans-serif`;
        context.lineWidth = 3.5;
        context.strokeStyle = `rgba(7,6,13,${0.85 * alpha})`;
        context.strokeText(text, label.x, label.y);
        context.fillStyle = node.kind === 'file' ? `rgba(245,245,255,${alpha})` : `rgba(190,195,215,${alpha})`;
        context.fillText(text, label.x, label.y);
      }
    };
    frame = requestAnimationFrame(draw);
    return () => {
      running = false;
      cancelAnimationFrame(frame);
    };
  }, [nodes, links, matches, palette, stars, reducedMotion, toneOf]);

  /** Nó sob o mouse (o mais perto da tela, se houver dois). */
  const hitTest = (clientX: number, clientY: number): number | null => {
    const rect = canvas.current?.getBoundingClientRect();
    if (!rect || !sim.current) return null;
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    let best: number | null = null;
    let bestDepth = Infinity;
    projected.current.forEach((point, index) => {
      const radius = sim.current!.nodes[index].r * NODE_SCALE * point.scale + 6;
      if ((point.x - x) ** 2 + (point.y - y) ** 2 <= radius * radius && point.depth < bestDepth) {
        best = index;
        bestDepth = point.depth;
      }
    });
    return best;
  };

  const focusOn = (index: number | null) => {
    focus.current = index;
    setSelected(index);
    if (index === null || !sim.current) {
      return; // o laço volta a enquadrar tudo sozinho
    }
    const node = sim.current.nodes[index];
    target.current = { ...target.current, tx: node.x, ty: node.y, tz: node.z, distance: Math.max(120, fitRadius.current * 2) };
  };

  const selectedNode = selected !== null ? nodes[selected] : null;
  const selectedNeighbors = selectedNode
    ? [...(links.get(selectedNode.id) ?? [])].map((id) => nodes[indexOf.get(id) ?? -1]).filter(Boolean).sort((a, b) => Number(b.kind === 'file') - Number(a.kind === 'file') || b.degree - a.degree)
    : [];
  const hoveredNode = hovered !== null && hovered !== selected ? nodes[hovered] : null;

  return (
    <div
      ref={box}
      className="mbrain"
      tabIndex={-1}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && focus.current !== null) {
          event.stopPropagation();
          focusOn(null);
        }
      }}
    >
      <canvas
        ref={canvas}
        className="mbrain__canvas"
        role="img"
        aria-label="Mapa da memória em 3D"
        style={{ cursor: hovered !== null ? 'pointer' : drag.current ? 'grabbing' : 'grab' }}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { x: event.clientX, y: event.clientY, yaw: target.current.yaw, pitch: target.current.pitch, moved: false };
        }}
        onPointerMove={(event) => {
          const current = drag.current;
          if (current) {
            const dx = event.clientX - current.x;
            const dy = event.clientY - current.y;
            if (Math.abs(dx) + Math.abs(dy) > 4) current.moved = true;
            if (current.moved) {
              target.current.yaw = current.yaw + dx * 0.008;
              target.current.pitch = Math.max(-1.3, Math.min(1.3, current.pitch + dy * 0.006));
            }
            return;
          }
          const hit = hitTest(event.clientX, event.clientY);
          if (hit !== hover.current) {
            hover.current = hit;
            setHovered(hit);
          }
        }}
        onPointerUp={(event) => {
          const current = drag.current;
          drag.current = null;
          if (current && !current.moved) focusOn(hitTest(event.clientX, event.clientY));
        }}
        onPointerLeave={() => {
          hover.current = null;
          setHovered(null);
        }}
        onDoubleClick={(event) => {
          const hit = hitTest(event.clientX, event.clientY);
          if (hit !== null) onOpen(nodes[hit].path);
        }}
        onWheel={(event) => {
          const factor = event.deltaY > 0 ? 1.12 : 1 / 1.12;
          if (focus.current === null) zoom.current = Math.max(0.3, Math.min(3, zoom.current * factor));
          else target.current.distance = Math.max(fitRadius.current * 0.3, Math.min(fitRadius.current * 9, target.current.distance * factor));
        }}
      />

      {hoveredNode && (
        <div className="mbrain__tip" aria-hidden>
          <strong>{hoveredNode.label}</strong>
          <span>{hoveredNode.kind === 'file' ? `${hoveredNode.path} · ${hoveredNode.degree} ligações` : `assunto em ${hoveredNode.path}`}</span>
        </div>
      )}

      {selectedNode && (
        <div className="mbrain__card card" role="dialog" aria-label={`Detalhes de ${selectedNode.label}`}>
          <header className="mbrain__card-head">
            <span className={`mbrain__dot mmap__node--${toneOf(selectedNode)}`} aria-hidden />
            <div>
              <p className="mbrain__card-title">{selectedNode.label}</p>
              <p className="hint">{selectedNode.kind === 'file' ? selectedNode.path : `Assunto em ${selectedNode.path}`}</p>
            </div>
            <IconButton icon={X} label="Fechar" size={14} onClick={() => focusOn(null)} />
          </header>
          {selectedNeighbors.length > 0 && (
            <>
              <p className="memory__folder">{selectedNeighbors.length} ligações</p>
              <div className="mbrain__links">
                {selectedNeighbors.slice(0, 10).map((neighbor) => (
                  <button key={neighbor.id} type="button" className="filter-chip" onClick={() => focusOn(indexOf.get(neighbor.id) ?? null)}>
                    {neighbor.label}
                  </button>
                ))}
              </div>
            </>
          )}
          <Button variant="primary" icon={ExternalLink} onClick={() => onOpen(selectedNode.path)}>
            Abrir {selectedNode.kind === 'file' ? 'arquivo' : 'onde está'}
          </Button>
        </div>
      )}

      {!selectedNode && (
      <p className="mbrain__help" aria-hidden>
        arraste para girar · roda para aproximar · clique para focar · clique duplo abre
      </p>
      )}
    </div>
  );
}
