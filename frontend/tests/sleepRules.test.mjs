/**
 * Regras do modo dormir (src/island/sleepRules.ts). Roda com o Node (>= 22.18, que entende TypeScript):
 *   npm test
 */
import assert from 'node:assert/strict';
import { describe, test } from 'node:test';

import { decideSleep, inSleepSchedule, minutesOf, SCHEDULE_IDLE_MS } from '../src/island/sleepRules.ts';

const MIN = 60_000;
const at = (hour, minute = 0) => new Date(2026, 11, 9, hour, minute);
const base = { idle_enabled: true, idle_minutes: 15, schedule_enabled: false, start: '23:00', end: '07:00', wake_on_hover: true };
const night = { ...base, idle_enabled: false, schedule_enabled: true };
const check = (over) =>
  decideSleep({ mode: 'collapsed', reason: null, idleMs: 0, busy: false, needsUser: false, now: at(12), settings: base, ...over });

describe('horário de dormir', () => {
  test('lê HH:MM e recusa horários inválidos', () => {
    assert.equal(minutesOf('07:30'), 450);
    assert.equal(minutesOf('24:00'), null);
    assert.equal(minutesOf('7:30'), null);
  });

  test('aceita horários que passam da meia-noite', () => {
    assert.equal(inSleepSchedule(at(23, 30), '23:00', '07:00'), true);
    assert.equal(inSleepSchedule(at(3), '23:00', '07:00'), true);
    assert.equal(inSleepSchedule(at(7), '23:00', '07:00'), false);
    assert.equal(inSleepSchedule(at(12), '23:00', '07:00'), false);
  });

  test('horário no mesmo dia e início igual ao fim', () => {
    assert.equal(inSleepSchedule(at(13), '12:00', '14:00'), true);
    assert.equal(inSleepSchedule(at(13), '12:00', '12:00'), false);
  });
});

describe('dormir sozinha', () => {
  test('depois do tempo sem uso', () => {
    assert.equal(check({ idleMs: 14 * MIN }), null);
    assert.deepEqual(check({ idleMs: 15 * MIN }), { action: 'sleep', reason: 'idle' });
  });

  test('não dorme por falta de uso se a opção estiver desligada', () => {
    assert.equal(check({ idleMs: 999 * MIN, settings: { ...base, idle_enabled: false } }), null);
  });

  test('nunca com o painel aberto, respondendo ou precisando do usuário', () => {
    for (const mode of ['peek', 'panel', 'fullscreen']) assert.equal(check({ mode, idleMs: 999 * MIN }), null);
    assert.equal(check({ idleMs: 999 * MIN, busy: true }), null);
    assert.equal(check({ idleMs: 999 * MIN, needsUser: true }), null);
  });

  test('no horário de dormir, 1 minuto sem uso basta', () => {
    assert.equal(check({ now: at(23, 30), idleMs: SCHEDULE_IDLE_MS - 1, settings: night }), null);
    assert.deepEqual(check({ now: at(23, 30), idleMs: SCHEDULE_IDLE_MS, settings: night }), { action: 'sleep', reason: 'schedule' });
  });
});

describe('acordar sozinha', () => {
  test('no fim do horário de dormir', () => {
    assert.deepEqual(check({ mode: 'sleep', reason: 'schedule', now: at(7, 1), settings: night }), { action: 'wake' });
    assert.equal(check({ mode: 'sleep', reason: 'schedule', now: at(2), settings: night }), null);
  });

  test('quem mandou dormir foi o usuário: só ele acorda', () => {
    assert.equal(check({ mode: 'sleep', reason: 'manual', now: at(7, 1), settings: night }), null);
  });

  test('cochilou antes do horário: passa a acordar no fim dele', () => {
    assert.deepEqual(check({ mode: 'sleep', reason: 'idle', now: at(23, 30), settings: night }), { action: 'sleep', reason: 'schedule' });
  });

  test('confirmação pendente ou lembrete acordam', () => {
    assert.deepEqual(check({ mode: 'sleep', reason: 'manual', needsUser: true }), { action: 'wake' });
  });
});
