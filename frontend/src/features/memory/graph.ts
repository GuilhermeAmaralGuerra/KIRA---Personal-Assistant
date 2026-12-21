/**
 * Física do mapa da memória (sem bibliotecas): nós se repelem, ligações puxam como molas e uma
 * gravidade leve segura tudo no centro. Funções puras, testadas em tests/memory-graph.test.mjs.
 */

export interface LayoutNode {
  id: string;
  kind: 'file' | 'topic';
  group: string;
  degree: number;
}

export interface LayoutEdge {
  source: string;
  target: string;
  kind: 'contem' | 'link' | 'mencao';
}

export interface SimNode {
  id: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  /** Preso (sendo arrastado): a física não move. */
  fixed: boolean;
}

export interface Simulation {
  nodes: SimNode[];
  links: { a: number; b: number; length: number; strength: number }[];
  alpha: number;
}

const REST_LENGTH: Record<LayoutEdge['kind'], number> = { contem: 34, link: 110, mencao: 130 };
const STRENGTH: Record<LayoutEdge['kind'], number> = { contem: 0.5, link: 0.12, mencao: 0.05 };
const REPULSION = 1400;
const GRAVITY = 0.012;
const DECAY = 0.55;
const ALPHA_DECAY = 0.985;
export const ALPHA_MIN = 0.004;

/** Raio do nó: arquivos maiores que assuntos, e quem tem mais ligações cresce um pouco. */
export function nodeRadius(node: LayoutNode): number {
  if (node.group === 'indice' && node.kind === 'file') return 13;
  return node.kind === 'file' ? 7 + Math.min(7, Math.sqrt(node.degree) * 1.8) : 3.5 + Math.min(4, Math.sqrt(node.degree));
}

/** Número estável de 0 a 1 a partir de um texto (posições iniciais iguais a cada abertura). */
export function hashUnit(text: string): number {
  let hash = 2166136261;
  for (let index = 0; index < text.length; index += 1) {
    hash ^= text.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return ((hash >>> 0) % 100000) / 100000;
}

/** Posições iniciais: cada pasta num "gomo" em volta do centro; assuntos perto do arquivo deles. */
export function createSimulation(nodes: LayoutNode[], edges: LayoutEdge[]): Simulation {
  const groups = [...new Set(nodes.map((node) => node.group))].sort();
  const index = new Map(nodes.map((node, position) => [node.id, position]));
  const sim: SimNode[] = nodes.map((node) => {
    if (node.group === 'indice' && node.kind === 'file') return { id: node.id, x: 0, y: 0, vx: 0, vy: 0, r: nodeRadius(node), fixed: false };
    const angle = (groups.indexOf(node.group) / Math.max(1, groups.length)) * Math.PI * 2 + hashUnit(node.id) * 0.9;
    const distance = (node.kind === 'file' ? 120 : 170) + hashUnit(`${node.id}!`) * 80;
    return { id: node.id, x: Math.cos(angle) * distance, y: Math.sin(angle) * distance, vx: 0, vy: 0, r: nodeRadius(node), fixed: false };
  });
  const links = edges
    .filter((edge) => index.has(edge.source) && index.has(edge.target))
    .map((edge) => ({ a: index.get(edge.source)!, b: index.get(edge.target)!, length: REST_LENGTH[edge.kind], strength: STRENGTH[edge.kind] }));
  return { nodes: sim, links, alpha: 1 };
}

/** Um passo da física. Devolve false quando já parou (economiza CPU). */
export function step(sim: Simulation): boolean {
  if (sim.alpha < ALPHA_MIN) return false;
  const { nodes, links, alpha } = sim;
  const count = nodes.length;
  for (let i = 0; i < count; i += 1) {
    const a = nodes[i];
    for (let j = i + 1; j < count; j += 1) {
      const b = nodes[j];
      let dx = b.x - a.x;
      let dy = b.y - a.y;
      let distance2 = dx * dx + dy * dy;
      if (distance2 < 0.01) {
        dx = (hashUnit(a.id + b.id) - 0.5) * 2;
        dy = (hashUnit(b.id + a.id) - 0.5) * 2;
        distance2 = dx * dx + dy * dy + 0.01;
      }
      const minimum = a.r + b.r + 6;
      const force = (REPULSION * alpha) / Math.max(distance2, minimum * minimum * 0.5);
      const distance = Math.sqrt(distance2);
      const fx = (dx / distance) * force;
      const fy = (dy / distance) * force;
      a.vx -= fx;
      a.vy -= fy;
      b.vx += fx;
      b.vy += fy;
    }
  }
  for (const link of links) {
    const a = nodes[link.a];
    const b = nodes[link.b];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const distance = Math.sqrt(dx * dx + dy * dy) || 1;
    const pull = ((distance - link.length) / distance) * link.strength * alpha;
    a.vx += dx * pull * 0.5;
    a.vy += dy * pull * 0.5;
    b.vx -= dx * pull * 0.5;
    b.vy -= dy * pull * 0.5;
  }
  for (const node of nodes) {
    if (node.fixed) {
      node.vx = node.vy = 0;
      continue;
    }
    node.vx = (node.vx - node.x * GRAVITY * alpha) * DECAY;
    node.vy = (node.vy - node.y * GRAVITY * alpha) * DECAY;
    node.x += node.vx;
    node.y += node.vy;
  }
  sim.alpha *= ALPHA_DECAY;
  return true;
}

/** Roda a física sem desenhar (para a primeira imagem já sair arrumada). */
export function settle(sim: Simulation, steps: number): void {
  for (let n = 0; n < steps && step(sim); n += 1);
}

/** Retângulo que contém todos os nós (para enquadrar a câmera). */
export function bounds(nodes: SimNode[]): { minX: number; minY: number; maxX: number; maxY: number } {
  if (nodes.length === 0) return { minX: -100, minY: -100, maxX: 100, maxY: 100 };
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const node of nodes) {
    minX = Math.min(minX, node.x - node.r);
    minY = Math.min(minY, node.y - node.r);
    maxX = Math.max(maxX, node.x + node.r);
    maxY = Math.max(maxY, node.y + node.r);
  }
  return { minX, minY, maxX, maxY };
}

/** Vizinhos de cada nó (para destacar ao passar o mouse). */
export function neighbors(edges: LayoutEdge[]): Map<string, Set<string>> {
  const map = new Map<string, Set<string>>();
  for (const edge of edges) {
    if (!map.has(edge.source)) map.set(edge.source, new Set());
    if (!map.has(edge.target)) map.set(edge.target, new Set());
    map.get(edge.source)!.add(edge.target);
    map.get(edge.target)!.add(edge.source);
  }
  return map;
}

export interface LabelBox {
  id: string;
  /** Centro do texto. */
  x: number;
  y: number;
  width: number;
  height: number;
  /** Maior = escolhido primeiro (em foco, arquivos, mais perto...). */
  priority: number;
}

export interface Blocker {
  id: string;
  x: number;
  y: number;
  r: number;
}

/**
 * Quais rótulos cabem sem cobrir outro rótulo nem as bolinhas dos outros nós (escolha gulosa por
 * prioridade). Um nó pode oferecer mais de uma posição (ex.: embaixo e, com prioridade menor, em
 * cima): vale a primeira que couber. Rótulo que não cabe fica escondido até passar o mouse ou aproximar.
 * Devolve a posição escolhida de cada nó.
 */
export function placeLabels(boxes: LabelBox[], blockers: Blocker[] = [], padding = 2): Map<string, LabelBox> {
  const accepted: LabelBox[] = [];
  const shown = new Map<string, LabelBox>();
  const ordered = [...boxes].sort((a, b) => b.priority - a.priority);
  for (const box of ordered) {
    if (shown.has(box.id)) continue;
    const left = box.x - box.width / 2 - padding;
    const right = box.x + box.width / 2 + padding;
    const top = box.y - box.height / 2 - padding;
    const bottom = box.y + box.height / 2 + padding;
    const hitsLabel = accepted.some(
      (other) => left < other.x + other.width / 2 && right > other.x - other.width / 2 && top < other.y + other.height / 2 && bottom > other.y - other.height / 2,
    );
    if (hitsLabel) continue;
    const hitsNode = blockers.some((node) => {
      if (node.id === box.id) return false;
      const nearestX = Math.max(left, Math.min(node.x, right));
      const nearestY = Math.max(top, Math.min(node.y, bottom));
      return (nearestX - node.x) ** 2 + (nearestY - node.y) ** 2 < node.r * node.r;
    });
    if (hitsNode) continue;
    accepted.push(box);
    shown.set(box.id, box);
  }
  return shown;
}
