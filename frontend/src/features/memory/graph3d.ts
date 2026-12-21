/**
 * Física e câmera do "Cérebro 3D" (mapa da memória): nós num espaço 3D que se repelem, ligações
 * que puxam como molas, e a projeção em perspectiva para desenhar no canvas. Funções puras,
 * testadas em tests/memory-graph.test.mjs.
 */
import { hashUnit, nodeRadius, type LayoutEdge, type LayoutNode } from './graph.ts';

export interface Node3 {
  id: string;
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  r: number;
}

export interface Sim3 {
  nodes: Node3[];
  links: { a: number; b: number; length: number; strength: number; kind: LayoutEdge['kind'] }[];
  alpha: number;
}

const REST: Record<LayoutEdge['kind'], number> = { contem: 42, link: 130, mencao: 150 };
const STRENGTH: Record<LayoutEdge['kind'], number> = { contem: 0.45, link: 0.1, mencao: 0.045 };
const REPULSION = 2600;
const GRAVITY = 0.01;
const DECAY = 0.6;
const ALPHA_DECAY = 0.988;
export const ALPHA_MIN_3D = 0.003;

/** Posições iniciais numa esfera (pastas em regiões diferentes; o índice no centro). */
export function createSim3(nodes: LayoutNode[], edges: LayoutEdge[]): Sim3 {
  const groups = [...new Set(nodes.map((n) => n.group))].sort();
  const index = new Map(nodes.map((n, i) => [n.id, i]));
  const sim = nodes.map((node) => {
    const r = nodeRadius(node);
    if (node.group === 'indice' && node.kind === 'file') return { id: node.id, x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, r };
    const theta = (groups.indexOf(node.group) / Math.max(1, groups.length)) * Math.PI * 2 + hashUnit(node.id) * 1.1;
    const phi = Math.acos(2 * hashUnit(`${node.id}#phi`) - 1);
    const distance = (node.kind === 'file' ? 150 : 210) + hashUnit(`${node.id}!`) * 90;
    return {
      id: node.id,
      x: Math.sin(phi) * Math.cos(theta) * distance,
      y: Math.cos(phi) * distance * 0.8,
      z: Math.sin(phi) * Math.sin(theta) * distance,
      vx: 0,
      vy: 0,
      vz: 0,
      r,
    };
  });
  const links = edges
    .filter((e) => index.has(e.source) && index.has(e.target))
    .map((e) => ({ a: index.get(e.source)!, b: index.get(e.target)!, length: REST[e.kind], strength: STRENGTH[e.kind], kind: e.kind }));
  return { nodes: sim, links, alpha: 1 };
}

export function step3(sim: Sim3): boolean {
  if (sim.alpha < ALPHA_MIN_3D) return false;
  const { nodes, links, alpha } = sim;
  for (let i = 0; i < nodes.length; i += 1) {
    const a = nodes[i];
    for (let j = i + 1; j < nodes.length; j += 1) {
      const b = nodes[j];
      let dx = b.x - a.x;
      let dy = b.y - a.y;
      let dz = b.z - a.z;
      let d2 = dx * dx + dy * dy + dz * dz;
      if (d2 < 0.01) {
        dx = hashUnit(a.id + b.id) - 0.5;
        dy = hashUnit(b.id + a.id) - 0.5;
        dz = 0.3;
        d2 = 0.5;
      }
      const minimum = (a.r + b.r) * 2.2;
      const force = (REPULSION * alpha) / Math.max(d2, minimum * minimum);
      const d = Math.sqrt(d2);
      const fx = (dx / d) * force;
      const fy = (dy / d) * force;
      const fz = (dz / d) * force;
      a.vx -= fx;
      a.vy -= fy;
      a.vz -= fz;
      b.vx += fx;
      b.vy += fy;
      b.vz += fz;
    }
  }
  for (const link of links) {
    const a = nodes[link.a];
    const b = nodes[link.b];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dz = b.z - a.z;
    const d = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
    const pull = ((d - link.length) / d) * link.strength * alpha * 0.5;
    a.vx += dx * pull;
    a.vy += dy * pull;
    a.vz += dz * pull;
    b.vx -= dx * pull;
    b.vy -= dy * pull;
    b.vz -= dz * pull;
  }
  for (const node of nodes) {
    node.vx = (node.vx - node.x * GRAVITY * alpha) * DECAY;
    node.vy = (node.vy - node.y * GRAVITY * alpha) * DECAY;
    node.vz = (node.vz - node.z * GRAVITY * alpha) * DECAY;
    node.x += node.vx;
    node.y += node.vy;
    node.z += node.vz;
  }
  sim.alpha *= ALPHA_DECAY;
  return true;
}

export function settle3(sim: Sim3, steps: number): void {
  for (let n = 0; n < steps && step3(sim); n += 1);
}

/** Raio da esfera que contém tudo (para a câmera enquadrar). */
export function radius3(nodes: Node3[]): number {
  let max = 60;
  for (const n of nodes) max = Math.max(max, Math.sqrt(n.x * n.x + n.y * n.y + n.z * n.z) + n.r);
  return max;
}

export interface Camera3 {
  yaw: number; // giro em volta do eixo vertical
  pitch: number; // inclinação
  distance: number;
  /** Ponto que a câmera olha (voar até um nó). */
  tx: number;
  ty: number;
  tz: number;
}

export interface Projected {
  x: number;
  y: number;
  /** Escala da perspectiva (perto > 1, longe < 1). */
  scale: number;
  /** Profundidade depois de girar (maior = mais longe). */
  depth: number;
}

/** Gira o ponto pela câmera e projeta na tela (centro = cx, cy). */
export function project(x: number, y: number, z: number, camera: Camera3, cx: number, cy: number, focal: number): Projected {
  const px = x - camera.tx;
  const py = y - camera.ty;
  const pz = z - camera.tz;
  const cosY = Math.cos(camera.yaw);
  const sinY = Math.sin(camera.yaw);
  const x1 = px * cosY - pz * sinY;
  const z1 = px * sinY + pz * cosY;
  const cosP = Math.cos(camera.pitch);
  const sinP = Math.sin(camera.pitch);
  const y2 = py * cosP - z1 * sinP;
  const z2 = py * sinP + z1 * cosP;
  const depth = z2 + camera.distance;
  const scale = focal / Math.max(40, depth);
  return { x: cx + x1 * scale, y: cy + y2 * scale, scale, depth };
}

/** Aproxima `current` de `target` (animações suaves da câmera). */
export function ease(current: number, target: number, factor: number): number {
  return current + (target - current) * factor;
}

/** Menor caminho entre dois ângulos (para a câmera não dar a volta inteira). */
export function angleTowards(current: number, target: number, factor: number): number {
  let delta = (target - current) % (Math.PI * 2);
  if (delta > Math.PI) delta -= Math.PI * 2;
  if (delta < -Math.PI) delta += Math.PI * 2;
  return current + delta * factor;
}
