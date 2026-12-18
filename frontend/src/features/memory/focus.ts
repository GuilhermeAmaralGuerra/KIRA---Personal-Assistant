/** Outra tela (ex.: Agenda → diário) pede para o menu Memória abrir já num arquivo. */
let pending: string | null = null;

export function requestMemoryFile(path: string): void {
  pending = path;
}

export function takeMemoryFile(): string | null {
  const path = pending;
  pending = null;
  return path;
}
