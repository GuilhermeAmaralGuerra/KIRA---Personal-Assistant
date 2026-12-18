import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  addDays, addMinutes, addMonths, describeAlert, describeRule, diffMinutes, formatSpan, isAllDayLane, layoutDay, monthGrid, rangeFor,
  shift, startOfWeek, titleFor, touchesDay,
} from '../src/features/agenda/calendar.ts';

test('somar dias e meses (fim de mês, virada de ano)', () => {
  assert.equal(addDays('2026-12-31', 1), '2027-01-01');
  assert.equal(addDays('2026-03-01', -1), '2026-02-28');
  assert.equal(addMonths('2026-01-31', 1), '2026-02-28');
  assert.equal(addMonths('2024-01-31', 1), '2024-02-29');
  assert.equal(addMonths('2026-12-15', 12), '2027-12-15');
});

test('semana começando no domingo ou na segunda', () => {
  assert.equal(startOfWeek('2026-12-18', 0), '2026-12-13'); // sexta → domingo
  assert.equal(startOfWeek('2026-12-18', 1), '2026-12-14'); // sexta → segunda
  assert.equal(startOfWeek('2026-12-13', 1), '2026-12-07'); // domingo, semana na segunda
});

test('grade do mês e períodos de cada visão', () => {
  const grid = monthGrid('2026-12-18', 0);
  assert.equal(grid.length, 42);
  assert.equal(grid[0], '2026-11-29');
  assert.equal(grid[41], '2027-01-09');
  assert.deepEqual(rangeFor('week', '2026-12-18', 1), { start: '2026-12-14', end: '2026-12-20' });
  assert.deepEqual(rangeFor('year', '2026-06-01', 0), { start: '2026-01-01', end: '2026-12-31' });
  assert.deepEqual(rangeFor('list', '2026-12-18', 0), { start: '2026-12-18', end: '2027-01-16' });
  assert.equal(shift('month', '2026-01-31', 1), '2026-02-28');
  assert.equal(shift('week', '2026-12-18', -1), '2026-12-11');
});

test('títulos', () => {
  assert.equal(titleFor('month', '2026-12-18', 0), 'Dezembro de 2026');
  assert.equal(titleFor('week', '2026-12-18', 0), '13 – 19 de dez. de 2026');
  assert.equal(titleFor('week', '2026-12-30', 1), '28/12/2026 – 3/01/2027'); // semana que vira o ano
  assert.equal(titleFor('day', '2026-12-18', 0), 'Sex, 18 de dezembro de 2026');
});

test('minutos e horários', () => {
  assert.equal(addMinutes('2026-12-18T23:30', 45), '2026-12-19T00:15');
  assert.equal(addMinutes('2026-12-18T00:10', -20), '2026-12-17T23:50');
  assert.equal(diffMinutes('2026-12-18T23:00', '2026-12-19T01:00'), 120);
  assert.equal(formatSpan({ start: '2026-12-18T15:00', end: '2026-12-18T16:30', all_day: false }), '15:00 – 16:30');
  assert.equal(formatSpan({ start: '2026-12-22', end: '2026-12-26', all_day: true }), '22/12 – 26/12');
  assert.equal(formatSpan({ start: '2026-12-18T08:00', end: '2026-12-18T08:00', all_day: false }), '08:00');
});

test('em quais dias algo aparece', () => {
  const trip = { start: '2026-12-22', end: '2026-12-26', all_day: true };
  assert.ok(touchesDay(trip, '2026-12-24') && !touchesDay(trip, '2026-12-27'));
  const night = { start: '2026-12-18T22:00', end: '2026-12-19T00:00', all_day: false };
  assert.ok(touchesDay(night, '2026-12-18') && !touchesDay(night, '2026-12-19')); // acaba à meia-noite
  assert.equal(isAllDayLane(trip), true);
  assert.equal(isAllDayLane({ start: '2026-12-18T22:00', end: '2026-12-19T02:00', all_day: false }), false);
  assert.equal(isAllDayLane({ start: '2026-12-18T08:00', end: '2026-12-20T08:00', all_day: false }), true);
});

test('eventos que se sobrepõem dividem a largura', () => {
  const ev = (id, start, end) => ({ id, start: `2026-12-18T${start}`, end: `2026-12-18T${end}` });
  const placed = layoutDay([ev('a', '10:00', '11:30'), ev('b', '11:00', '12:00'), ev('c', '13:00', '14:00'), ev('d', '10:30', '10:45')], '2026-12-18');
  const byId = Object.fromEntries(placed.map((p) => [p.item.id, p]));
  // A (10:00–11:30) cruza com D (10:30) e com B (11:00), mas D e B não se cruzam: 2 colunas bastam.
  assert.equal(byId.a.columns, 2);
  assert.deepEqual([byId.a.column, byId.d.column, byId.b.column], [0, 1, 1]);
  assert.equal(byId.c.columns, 1);
  assert.equal(byId.d.height, 20); // altura mínima
  const cross = layoutDay([{ id: 'n', start: '2026-12-17T23:00', end: '2026-12-18T02:00' }], '2026-12-18');
  assert.deepEqual([cross[0].top, cross[0].height], [0, 120]);
});

test('textos de repetição e alerta', () => {
  assert.equal(describeRule(null), 'Não repete');
  assert.equal(describeRule({ freq: 'weekly', interval: 1, days: [1, 2, 3, 4, 5] }), 'Dias úteis (seg a sex)');
  assert.equal(describeRule({ freq: 'weekly', interval: 2, days: [1, 3] }), 'A cada 2 semanas (seg, qua)');
  assert.equal(describeAlert(0), 'Na hora');
  assert.equal(describeAlert(90), '1 h 30 min antes');
  assert.equal(describeAlert(2880), '2 dias antes');
});
