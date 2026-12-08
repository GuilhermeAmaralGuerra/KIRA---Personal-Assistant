/**
 * Sons curtinhos da KIRA, gerados na hora (Web Audio), sem arquivos de áudio.
 * Respeitam a opção "Sons da KIRA" (Configurações).
 */
let context: AudioContext | null = null;

function audio(): AudioContext | null {
  try {
    context ??= new AudioContext();
    if (context.state === 'suspended') void context.resume();
    return context;
  } catch {
    return null;
  }
}

function tone(frequency: number, start: number, duration: number, volume = 0.08, type: OscillatorType = 'sine') {
  const ctx = audio();
  if (!ctx) return;
  const oscillator = ctx.createOscillator();
  const gain = ctx.createGain();
  oscillator.type = type;
  oscillator.frequency.setValueAtTime(frequency, ctx.currentTime + start);
  gain.gain.setValueAtTime(0.0001, ctx.currentTime + start);
  gain.gain.exponentialRampToValueAtTime(volume, ctx.currentTime + start + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + start + duration);
  oscillator.connect(gain).connect(ctx.destination);
  oscillator.start(ctx.currentTime + start);
  oscillator.stop(ctx.currentTime + start + duration + 0.05);
}

export const sounds = {
  /** Lembrete/timer: três notas subindo. */
  reminder() {
    [660, 880, 990].forEach((f, i) => tone(f, i * 0.16, 0.35, 0.09));
  },
  /** Resposta pronta com a KIRA recolhida: um "plim". */
  done() {
    tone(880, 0, 0.18, 0.05);
    tone(1320, 0.09, 0.22, 0.04);
  },
  /** Precisa de confirmação: dois toques. */
  attention() {
    tone(520, 0, 0.14, 0.07, 'triangle');
    tone(520, 0.2, 0.14, 0.07, 'triangle');
  },
  /** "Au!" bem curtinho (boas-vindas). */
  woof() {
    tone(320, 0, 0.09, 0.06, 'square');
    tone(240, 0.07, 0.12, 0.05, 'square');
  },
};
