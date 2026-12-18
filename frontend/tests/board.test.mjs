import assert from 'node:assert/strict';
import { test } from 'node:test';

import { boardSummary, dueLabel, filterTasks, isOverdue, parseTags, todayIso } from '../src/features/tasks/board.ts';

const columns = [
  { id: 'a', name: 'Planejamento', done: false },
  { id: 'z', name: 'Concluídas', done: true },
];
const task = (extra) => ({ id: '1', title: 'Tarefa', notes: '', column: 'a', priority: 'media', due: null, tags: [], created_at: '', updated_at: '', done_at: null, ...extra });

test('atrasada só com prazo vencido e fora das colunas concluídas', () => {
  assert.equal(isOverdue(task({ due: '2026-12-17' }), columns, '2026-12-18'), true);
  assert.equal(isOverdue(task({ due: '2026-12-18' }), columns, '2026-12-18'), false);
  assert.equal(isOverdue(task({ due: '2026-12-01', column: 'z' }), columns, '2026-12-18'), false);
  assert.equal(isOverdue(task({}), columns, '2026-12-18'), false);
});

test('prazo em palavras perto de hoje', () => {
  assert.equal(dueLabel('2026-12-18', '2026-12-18'), 'hoje');
  assert.equal(dueLabel('2026-12-19', '2026-12-18'), 'amanhã');
  assert.equal(dueLabel('2026-12-17', '2026-12-18'), 'ontem');
  assert.equal(dueLabel('2027-01-05', '2026-12-31'), '05/01');
});

test('busca sem acentos em título, anotações e etiquetas, e filtro de prioridade', () => {
  const tasks = [
    task({ id: '1', title: 'Relatório mensal', tags: ['trabalho'] }),
    task({ id: '2', title: 'Viagem', notes: 'comprar passagem', priority: 'alta' }),
  ];
  assert.deepEqual(filterTasks(tasks, 'relatorio', '').map((t) => t.id), ['1']);
  assert.deepEqual(filterTasks(tasks, 'PASSAGEM', '').map((t) => t.id), ['2']);
  assert.deepEqual(filterTasks(tasks, 'trabalho mensal', '').map((t) => t.id), ['1']);
  assert.deepEqual(filterTasks(tasks, '', 'alta').map((t) => t.id), ['2']);
  assert.equal(filterTasks(tasks, '', '').length, 2);
});

test('resumo conta pendentes e atrasadas', () => {
  const tasks = [task({ due: '2026-12-01' }), task({ id: '2' }), task({ id: '3', column: 'z', due: '2026-12-01' })];
  assert.deepEqual(boardSummary(tasks, columns, '2026-12-18'), { pending: 2, overdue: 1 });
});

test('etiquetas digitadas viram lista limpa', () => {
  assert.deepEqual(parseTags(' Trabalho, urgente,trabalho, ,'), ['trabalho', 'urgente']);
});

test('hoje no fuso local', () => {
  assert.match(todayIso(), /^\d{4}-\d{2}-\d{2}$/);
});
