/**
 * Respostas da KIRA em HTML, com o tema da KIRA.
 *
 * O HTML vem do Claude, que pode ter lido páginas maliciosas (prompt injection). Como esta
 * janela tem acesso à ponte com o Python, o HTML passa por uma limpeza rígida (DOMPurify):
 * - só elementos e atributos de uma lista fechada (nada de script, style, on*, iframe, form...);
 * - sem `style` e sem cores fixas: quem define cores, fontes e tamanhos é o tema (assistant.css);
 * - classes só do vocabulário `kira-*` (componentes do tema);
 * - links abrem no navegador padrão (nunca navegam dentro da KIRA);
 * - imagens externas só carregam com um clique (uma imagem pode vazar dados pela URL).
 *
 * Respostas antigas ou de erro, em texto/Markdown, continuam no renderizador de Markdown.
 */
import DOMPurify from 'dompurify';
import { useMemo, type MouseEvent } from 'react';

import { bridge } from '../../bridge/api';
import { Markdown } from './Markdown';

const TEXT_TAGS = [
  'p', 'br', 'hr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'strong', 'b', 'em', 'i', 'u', 's', 'mark', 'small',
  'sub', 'sup', 'code', 'pre', 'kbd', 'blockquote', 'ul', 'ol', 'li', 'dl', 'dt', 'dd', 'abbr', 'time',
  'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'caption', 'a', 'img', 'div', 'span', 'section',
  'header', 'footer', 'figure', 'figcaption', 'details', 'summary', 'progress', 'meter',
];
const SVG_TAGS = ['svg', 'g', 'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon', 'text', 'tspan', 'title'];
const ATTRIBUTES = [
  'href', 'src', 'alt', 'title', 'class', 'colspan', 'rowspan', 'scope', 'value', 'max', 'min', 'low', 'high',
  'optimum', 'open', 'datetime', 'start', 'reversed',
  // SVG (geometria; cores só por classe ou currentColor)
  'viewbox', 'width', 'height', 'd', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'cx', 'cy', 'r', 'rx', 'ry', 'points',
  'transform', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-dasharray',
  'opacity', 'fill-opacity', 'text-anchor', 'dominant-baseline', 'font-size', 'font-weight', 'preserveaspectratio',
];
const SAFE_URL = /^https?:\/\//i;
const THEME_CLASS = /^kira-[a-z0-9_-]+$/;
const NEUTRAL_PAINT = /^(none|currentcolor|transparent)$/i;

/** Detecta resposta em HTML (o formato novo); o resto segue como Markdown. */
const HTML_HINT = /<(p|div|table|ul|ol|h[1-6]|section|br|strong|span|svg|details|blockquote|pre)[\s>/]/i;
export const looksLikeHtml = (text: string) => HTML_HINT.test(text);

/** Remove a cerca ```html ... ``` se o Claude embrulhar a resposta nela. */
const stripFence = (text: string) => text.replace(/^\s*```(?:html)?[ \t]*\n/i, '').replace(/\n?```\s*$/, '');

const purifier = DOMPurify(window);
purifier.addHook('afterSanitizeAttributes', (node) => {
  if (!(node instanceof Element)) return;
  const classes = (node.getAttribute('class') ?? '').split(/\s+/).filter((name) => THEME_CLASS.test(name));
  if (classes.length) node.setAttribute('class', classes.join(' '));
  else node.removeAttribute('class');

  for (const paint of ['fill', 'stroke']) {
    const value = node.getAttribute(paint);
    if (value !== null && !NEUTRAL_PAINT.test(value.trim())) node.removeAttribute(paint);
  }
  for (const attribute of ['href', 'src']) {
    const value = node.getAttribute(attribute);
    if (value !== null && !SAFE_URL.test(value.trim())) node.removeAttribute(attribute);
  }
});

export function sanitizeHtml(html: string): string {
  const fragment = purifier.sanitize(html, {
    ALLOWED_TAGS: [...TEXT_TAGS, ...SVG_TAGS],
    ALLOWED_ATTR: ATTRIBUTES,
    ALLOW_DATA_ATTR: false,
    ALLOW_ARIA_ATTR: false,
    FORBID_ATTR: ['style', 'id', 'name'],
    // A regra de URL padrão do DOMPurify (que já barra javascript: e afins) também vale para
    // números e coordenadas; por isso não é trocada aqui. O "só http(s)" de href/src fica no hook.
    RETURN_DOM_FRAGMENT: true,
  });
  if (!fragment) return '';

  // Imagens externas viram um botão "carregar" (o usuário decide).
  fragment.querySelectorAll('img').forEach((image) => {
    const src = image.getAttribute('src') ?? '';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'kira-img-load';
    if (SAFE_URL.test(src)) {
      button.dataset.src = src;
      button.dataset.alt = image.getAttribute('alt') ?? '';
      button.textContent = `Carregar imagem${image.getAttribute('alt') ? `: ${image.getAttribute('alt')}` : ''} (${hostOf(src)})`;
    } else {
      button.disabled = true;
      button.textContent = 'Imagem indisponível';
    }
    image.replaceWith(button);
  });

  // Tabelas largas rolam de lado sem quebrar o balão.
  fragment.querySelectorAll('table').forEach((table) => {
    if (table.parentElement?.classList.contains('kira-table-wrap')) return;
    const wrapper = document.createElement('div');
    wrapper.className = 'kira-table-wrap';
    table.replaceWith(wrapper);
    wrapper.appendChild(table);
  });

  const container = document.createElement('div');
  container.appendChild(fragment);
  return container.innerHTML;
}

function hostOf(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return 'link';
  }
}

function onContentClick(event: MouseEvent<HTMLDivElement>) {
  const target = event.target as HTMLElement;
  const link = target.closest('a');
  if (link) {
    event.preventDefault();
    const href = link.getAttribute('href') ?? '';
    if (SAFE_URL.test(href)) void bridge.openUrl(href).catch(() => undefined);
    return;
  }
  const loader = target.closest<HTMLButtonElement>('button.kira-img-load');
  const src = loader?.dataset.src;
  if (loader && src && SAFE_URL.test(src)) {
    const image = document.createElement('img');
    image.src = src;
    image.alt = loader.dataset.alt ?? '';
    image.loading = 'lazy';
    image.referrerPolicy = 'no-referrer';
    loader.replaceWith(image);
  }
}

/** Mostra a resposta: HTML limpo e com o tema da KIRA, ou Markdown para textos simples. */
export function RichContent({ text }: { text: string }) {
  const html = useMemo(() => (looksLikeHtml(text) ? sanitizeHtml(stripFence(text)) : null), [text]);
  if (html === null) return <Markdown text={text} />;
  // Seguro: `html` já passou por sanitizeHtml (lista fechada de tags e atributos, sem scripts nem estilos).
  return <div className="kira-html" onClick={onContentClick} dangerouslySetInnerHTML={{ __html: html }} />;
}
