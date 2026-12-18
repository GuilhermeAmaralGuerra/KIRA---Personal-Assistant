import assert from 'node:assert/strict';
import { test } from 'node:test';

import { bounds, createSimulation, hashUnit, neighbors, nodeRadius, settle, step } from '../src/features/memory/graph.ts';

const nodes = [
  { id: 'MEMORIA.md', kind: 'file', group: 'indice', degree: 3 },
  { id: 'perfil.md', kind: 'file', group: 'raiz', degree: 1 },
  { id: 'pessoas.md', kind: 'file', group: 'raiz', degree: 2 },
  { id: 'pessoas.md#ana', kind: 'topic', group: 'raiz', degree: 2 },
  { id: 'diario/2026-12-18.md', kind: 'file', group: 'diario', degree: 1 },
];
const edges = [
  { source: 'MEMORIA.md', target: 'perfil.md', kind: 'link' },
  { source: 'MEMORIA.md', target: 'pessoas.md', kind: 'link' },
  { source: 'pessoas.md', target: 'pessoas.md#ana', kind: 'contem' },
  { source: 'diario/2026-12-18.md', target: 'pessoas.md#ana', kind: 'mencao' },
  { source: 'x', target: 'perfil.md', kind: 'link' }, // nó que não existe: ignorado
];

test('posições iniciais são estáveis e o índice fica no centro', () => {
  const a = createSimulation(nodes, edges);
  const b = createSimulation(nodes, edges);
  assert.deepEqual(a.nodes.map((n) => [n.x, n.y]), b.nodes.map((n) => [n.x, n.y]));
  assert.deepEqual([a.nodes[0].x, a.nodes[0].y], [0, 0]);
  assert.equal(a.links.length, 4);
  assert.ok(hashUnit('abc') >= 0 && hashUnit('abc') < 1);
});

test('a física assenta: nós não se sobrepõem e ligações curtas ficam perto', () => {
  const sim = createSimulation(nodes, edges);
  settle(sim, 2000);
  assert.equal(step(sim), false); // parou (economiza CPU)
  for (let i = 0; i < sim.nodes.length; i += 1) {
    for (let j = i + 1; j < sim.nodes.length; j += 1) {
      const [a, b] = [sim.nodes[i], sim.nodes[j]];
      assert.ok(Math.hypot(a.x - b.x, a.y - b.y) > a.r + b.r, `${a.id} e ${b.id} sobrepostos`);
    }
  }
  const owner = sim.nodes[2];
  const topic = sim.nodes[3];
  const far = sim.nodes[4];
  assert.ok(Math.hypot(owner.x - topic.x, owner.y - topic.y) < Math.hypot(far.x - owner.x, far.y - owner.y));
  const box = bounds(sim.nodes);
  assert.ok(box.maxX > box.minX && box.maxY > box.minY);
});

test('nó preso (arrastado) não se move', () => {
  const sim = createSimulation(nodes, edges);
  sim.nodes[1].fixed = true;
  const before = [sim.nodes[1].x, sim.nodes[1].y];
  settle(sim, 50);
  assert.deepEqual([sim.nodes[1].x, sim.nodes[1].y], before);
});

test('raio e vizinhos', () => {
  assert.equal(nodeRadius(nodes[0]), 13);
  assert.ok(nodeRadius(nodes[2]) > nodeRadius(nodes[3]));
  const map = neighbors(edges);
  assert.deepEqual([...map.get('pessoas.md#ana')].sort(), ['diario/2026-12-18.md', 'pessoas.md']);
});
