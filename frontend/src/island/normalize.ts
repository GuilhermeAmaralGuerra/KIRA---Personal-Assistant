/** Texto sem acentos e em minúsculas, para buscas ("Música" casa com "musica"). */
export function normalize(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim();
}
