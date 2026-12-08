/**
 * Markdown simples para as respostas da KIRA, gerado como elementos React (sem innerHTML,
 * então nada que venha da resposta vira HTML executável).
 *
 * Suporta: parágrafos, quebras de linha, títulos, listas, citações, blocos de código,
 * `código`, **negrito**, *itálico*, [links](https://...) e links soltos.
 * Links abrem no navegador padrão do usuário.
 */
import { Fragment, type ReactNode } from 'react';

import { bridge } from '../../bridge/api';

type Block =
  | { kind: 'code'; text: string; language: string }
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'list'; ordered: boolean; items: string[] }
  | { kind: 'quote'; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'table'; header: string[]; rows: string[][] }
  | { kind: 'rule' };

const LIST_ITEM = /^\s*(?:[-*•]|\d+[.)])\s+/;
const ORDERED_ITEM = /^\s*\d+[.)]\s+/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

const tableCells = (line: string) =>
  line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());

function parseBlocks(source: string): Block[] {
  const lines = source.replace(/\r\n/g, '\n').split('\n');
  const blocks: Block[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];

    if (line.trim().startsWith('```')) {
      const language = line.trim().slice(3).trim();
      const body: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith('```')) body.push(lines[index++]);
      index += 1; // fecha o bloco (ou termina o texto, se a resposta ainda está chegando)
      blocks.push({ kind: 'code', text: body.join('\n'), language });
      continue;
    }
    if (!line.trim()) {
      index += 1;
      continue;
    }
    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push({ kind: 'heading', level: heading[1].length, text: heading[2] });
      index += 1;
      continue;
    }
    if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
      blocks.push({ kind: 'rule' });
      index += 1;
      continue;
    }
    if (TABLE_ROW.test(line) && index + 1 < lines.length && TABLE_SEPARATOR.test(lines[index + 1])) {
      const header = tableCells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && TABLE_ROW.test(lines[index])) rows.push(tableCells(lines[index++]));
      blocks.push({ kind: 'table', header, rows });
      continue;
    }
    if (LIST_ITEM.test(line)) {
      const ordered = ORDERED_ITEM.test(line);
      const items: string[] = [];
      while (index < lines.length && LIST_ITEM.test(lines[index])) {
        items.push(lines[index].replace(LIST_ITEM, ''));
        index += 1;
        // Linhas de continuação (recuadas) pertencem ao item anterior.
        while (index < lines.length && /^\s{2,}\S/.test(lines[index]) && !LIST_ITEM.test(lines[index])) {
          items[items.length - 1] += `\n${lines[index].trim()}`;
          index += 1;
        }
      }
      blocks.push({ kind: 'list', ordered, items });
      continue;
    }
    if (line.trim().startsWith('>')) {
      const body: string[] = [];
      while (index < lines.length && lines[index].trim().startsWith('>')) body.push(lines[index++].trim().replace(/^>\s?/, ''));
      blocks.push({ kind: 'quote', text: body.join('\n') });
      continue;
    }
    const body: string[] = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !lines[index].trim().startsWith('```') &&
      !/^#{1,6}\s/.test(lines[index]) &&
      !LIST_ITEM.test(lines[index]) &&
      !TABLE_ROW.test(lines[index]) &&
      !lines[index].trim().startsWith('>')
    ) {
      body.push(lines[index++]);
    }
    blocks.push({ kind: 'paragraph', text: body.join('\n') });
  }
  return blocks;
}

const INLINE =
  /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[[^\]\n]+\]\((?:https?:\/\/)[^\s)]+\))|(https?:\/\/[^\s<>()]*[^\s<>().,;:!?'"*_])|(\*[^*\s][^*\n]*\*)|(\b_[^_\s][^_\n]*_\b)/g;

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      className="md__link"
      title={href}
      onClick={(event) => {
        event.preventDefault();
        void bridge.openUrl(href).catch(() => undefined);
      }}
    >
      {children}
    </a>
  );
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let count = 0;
  for (const match of text.matchAll(INLINE)) {
    const [token] = match;
    const start = match.index ?? 0;
    if (start > last) nodes.push(...withBreaks(text.slice(last, start), `${keyPrefix}-t${count}`));
    const key = `${keyPrefix}-${count++}`;
    if (match[1]) nodes.push(<code key={key} className="md__code">{token.slice(1, -1)}</code>);
    else if (match[2]) nodes.push(<strong key={key}>{renderInline(token.slice(2, -2), key)}</strong>);
    else if (match[3]) {
      const split = token.lastIndexOf('](');
      nodes.push(
        <ExternalLink key={key} href={token.slice(split + 2, -1)}>
          {renderInline(token.slice(1, split), key)}
        </ExternalLink>,
      );
    } else if (match[4]) nodes.push(<ExternalLink key={key} href={token}>{token}</ExternalLink>);
    else nodes.push(<em key={key}>{renderInline(token.slice(1, -1), key)}</em>);
    last = start + token.length;
  }
  if (last < text.length) nodes.push(...withBreaks(text.slice(last), `${keyPrefix}-end`));
  return nodes;
}

function withBreaks(text: string, key: string): ReactNode[] {
  return text.split('\n').map((part, index) => (
    <Fragment key={`${key}-${index}`}>
      {index > 0 && <br />}
      {part}
    </Fragment>
  ));
}

export function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      {parseBlocks(text).map((block, index) => {
        const key = `b${index}`;
        switch (block.kind) {
          case 'code':
            return (
              <pre key={key} className="md__pre" data-language={block.language || undefined}>
                <code>{block.text}</code>
              </pre>
            );
          case 'heading':
            return (
              <p key={key} className={`md__heading md__heading--${Math.min(block.level, 3)}`}>
                {renderInline(block.text, key)}
              </p>
            );
          case 'list': {
            const List = block.ordered ? 'ol' : 'ul';
            return (
              <List key={key} className="md__list">
                {block.items.map((item, itemIndex) => (
                  <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
                ))}
              </List>
            );
          }
          case 'quote':
            return (
              <blockquote key={key} className="md__quote">
                {renderInline(block.text, key)}
              </blockquote>
            );
          case 'rule':
            return <hr key={key} className="md__rule" />;
          case 'table':
            return (
              <div key={key} className="kira-table-wrap">
                <table>
                  <thead>
                    <tr>
                      {block.header.map((cell, cellIndex) => (
                        <th key={cellIndex}>{renderInline(cell, `${key}-h${cellIndex}`)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {row.map((cell, cellIndex) => (
                          <td key={cellIndex}>{renderInline(cell, `${key}-${rowIndex}-${cellIndex}`)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          default:
            return <p key={key}>{renderInline(block.text, key)}</p>;
        }
      })}
    </div>
  );
}
