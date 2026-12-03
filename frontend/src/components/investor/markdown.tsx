import { Fragment, type ReactNode } from 'react'
import { cn } from '@/lib/cn'

/**
 * A small, safe Markdown renderer for advisor answers.
 *
 * Security: the text is parsed into React elements only. No HTML in the text is interpreted (it
 * shows as literal text), nothing uses dangerouslySetInnerHTML, and links are kept only when they
 * point to http(s). Supported: headings, paragraphs, bold, italic, inline code, links, bullet and
 * numbered lists (one nesting level per indent), tables, block quotes, rules and code fences.
 *
 * `highlight` marks exact substrings (for example figures the grounding check could not match).
 */

type Align = 'left' | 'center' | 'right' | null

type Block =
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'list'; ordered: boolean; start: number; items: ListItem[] }
  | { kind: 'table'; header: string[]; align: Align[]; rows: string[][] }
  | { kind: 'quote'; blocks: Block[] }
  | { kind: 'rule' }
  | { kind: 'code'; text: string }

interface ListItem {
  text: string
  children: Block[]
}

const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/
const BULLET = /^(\s*)[-*+]\s+(.*)$/
const ORDERED = /^(\s*)(\d{1,3})[.)]\s+(.*)$/
const FENCE = /^\s*(```|~~~)/
const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/

function splitRow(line: string): string[] {
  let s = line.trim()
  if (s.startsWith('|')) s = s.slice(1)
  if (s.endsWith('|') && !s.endsWith('\\|')) s = s.slice(0, -1)
  const cells: string[] = []
  let cur = ''
  for (let i = 0; i < s.length; i++) {
    const ch = s.charAt(i)
    if (ch === '\\' && s.charAt(i + 1) === '|') {
      cur += '|'
      i++
    } else if (ch === '|') {
      cells.push(cur.trim())
      cur = ''
    } else cur += ch
  }
  cells.push(cur.trim())
  return cells
}

/** Line i, or '' past the end (keeps the parser total under noUncheckedIndexedAccess). */
const lineAt = (lines: string[], i: number): string => lines[i] ?? ''
const lead = (s: string): number => indentOf(s.match(/^(\s*)/)?.[1] ?? '')

function isTableStart(lines: string[], i: number): boolean {
  const next = lineAt(lines, i + 1)
  return lineAt(lines, i).includes('|') && i + 1 < lines.length && TABLE_SEP.test(next) && next.includes('-')
}

function startsBlock(lines: string[], i: number): boolean {
  const l = lineAt(lines, i)
  return HEADING.test(l) || RULE.test(l) || BULLET.test(l) || ORDERED.test(l) || FENCE.test(l) || /^\s*>/.test(l) || isTableStart(lines, i)
}

function indentOf(s: string): number {
  return s.replace(/\t/g, '    ').length
}

const isItem = (s: string) => BULLET.test(s) || ORDERED.test(s)

function parseList(lines: string[], start: number): { block: Block; next: number } {
  const firstLine = lineAt(lines, start)
  const ordered = !BULLET.test(firstLine)
  const base = lead(firstLine)
  const items: ListItem[] = []
  let i = start
  const num = ordered ? Number(firstLine.match(ORDERED)?.[2] ?? 1) : 1
  while (i < lines.length) {
    const line = lineAt(lines, i)
    if (line.trim() === '') {
      // A blank line ends the list unless the next line continues it.
      const nxt = lines[i + 1]
      if (nxt !== undefined && isItem(nxt) && lead(nxt) >= base) {
        i++
        continue
      }
      break
    }
    const m = ordered ? line.match(ORDERED) : line.match(BULLET)
    const ind = lead(line)
    if (m && ind === base) {
      items.push({ text: (ordered ? m[3] : m[2]) ?? '', children: [] })
      i++
      continue
    }
    const last = items[items.length - 1]
    if (ind > base && last) {
      // Nested list or continuation text, collected until we are back at this indent.
      const sub: string[] = []
      while (i < lines.length && lineAt(lines, i).trim() !== '' && lead(lineAt(lines, i)) > base) {
        const l = lineAt(lines, i)
        sub.push(l.slice(Math.min(base + 2, lead(l))))
        i++
      }
      if (sub.length && isItem(sub[0] ?? '')) last.children.push(...parseBlocks(sub))
      else last.text += ' ' + sub.map((s) => s.trim()).join(' ')
      continue
    }
    if (!m && last && !startsBlock(lines, i) && !isItem(line)) {
      // Lazy continuation of the previous item.
      last.text += ' ' + line.trim()
      i++
      continue
    }
    break
  }
  return { block: { kind: 'list', ordered, start: num, items }, next: i }
}

export function parseBlocks(lines: string[]): Block[] {
  const out: Block[] = []
  let i = 0
  while (i < lines.length) {
    const line = lineAt(lines, i)
    if (line.trim() === '') {
      i++
      continue
    }
    if (FENCE.test(line)) {
      const fence = line.trim().slice(0, 3)
      const body: string[] = []
      i++
      while (i < lines.length && !lineAt(lines, i).trim().startsWith(fence)) body.push(lineAt(lines, i++))
      i++
      out.push({ kind: 'code', text: body.join('\n') })
      continue
    }
    const h = line.match(HEADING)
    if (h) {
      out.push({ kind: 'heading', level: (h[1] ?? '#').length, text: h[2] ?? '' })
      i++
      continue
    }
    if (RULE.test(line)) {
      out.push({ kind: 'rule' })
      i++
      continue
    }
    if (isTableStart(lines, i)) {
      const header = splitRow(line)
      const align: Align[] = splitRow(lineAt(lines, i + 1)).map((c) =>
        c.startsWith(':') && c.endsWith(':') ? 'center' : c.endsWith(':') ? 'right' : c.startsWith(':') ? 'left' : null,
      )
      const rows: string[][] = []
      i += 2
      while (i < lines.length && lineAt(lines, i).includes('|') && lineAt(lines, i).trim() !== '') rows.push(splitRow(lineAt(lines, i++)))
      out.push({ kind: 'table', header, align, rows })
      continue
    }
    if (/^\s*>/.test(line)) {
      const body: string[] = []
      while (i < lines.length && /^\s*>/.test(lineAt(lines, i))) body.push(lineAt(lines, i++).replace(/^\s*>\s?/, ''))
      out.push({ kind: 'quote', blocks: parseBlocks(body) })
      continue
    }
    if (isItem(line)) {
      const { block, next } = parseList(lines, i)
      out.push(block)
      i = next
      continue
    }
    const para: string[] = []
    while (i < lines.length && lineAt(lines, i).trim() !== '' && (para.length === 0 || !startsBlock(lines, i))) para.push(lineAt(lines, i++).trim())
    out.push({ kind: 'paragraph', text: para.join(' ') })
  }
  return out
}

/* ── Inline ─────────────────────────────────────────────────────────────────────────────────── */

const INLINE: Array<{ kind: 'code' | 'link' | 'bold' | 'italic'; re: RegExp }> = [
  { kind: 'code', re: /`([^`]+)`/ },
  { kind: 'link', re: /\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/ },
  { kind: 'bold', re: /\*\*(?=\S)([\s\S]*?\S)\*\*|__(?=\S)([\s\S]*?\S)__/ },
  { kind: 'italic', re: /\*(?=\S)([^*]*?\S)\*|(?<![\w])_(?=\S)([^_]*?\S)_(?![\w])/ },
]

export function safeHref(url: string): string | null {
  try {
    const u = new URL(url)
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : null
  } catch {
    return null
  }
}

function marked(text: string, highlight: string[], key: string): ReactNode[] {
  const terms = highlight.filter((t) => t.length > 0)
  if (terms.length === 0) return [text]
  const out: ReactNode[] = []
  let rest = text
  let n = 0
  while (rest.length) {
    let at = -1
    let term = ''
    for (const t of terms) {
      const idx = rest.indexOf(t)
      if (idx >= 0 && (at < 0 || idx < at)) {
        at = idx
        term = t
      }
    }
    if (at < 0) {
      out.push(rest)
      break
    }
    if (at > 0) out.push(rest.slice(0, at))
    out.push(
      <mark key={`${key}-m${n++}`} title="Not matched to Quantara’s data" className="rounded bg-warning-weak px-0.5 text-inherit underline decoration-warning decoration-dotted underline-offset-2">
        {term}
      </mark>,
    )
    rest = rest.slice(at + term.length)
  }
  return out
}

export function renderInline(text: string, highlight: string[] = [], key = 'i'): ReactNode[] {
  const out: ReactNode[] = []
  let rest = text
  let n = 0
  while (rest.length) {
    let best: { kind: (typeof INLINE)[number]['kind']; m: RegExpMatchArray } | null = null
    for (const p of INLINE) {
      const m = rest.match(p.re)
      if (m && m.index !== undefined && (best === null || m.index < (best.m.index ?? 0))) best = { kind: p.kind, m }
    }
    if (!best || best.m.index === undefined) {
      out.push(...marked(rest, highlight, `${key}-${n++}`))
      break
    }
    const { m, kind } = best
    const idx = m.index ?? 0
    if (idx > 0) out.push(...marked(rest.slice(0, idx), highlight, `${key}-${n++}`))
    const k = `${key}-${n++}`
    if (kind === 'code') {
      out.push(
        <code key={k} className="rounded bg-surface-2 px-1 py-px font-mono text-[0.85em]">
          {m[1] ?? ''}
        </code>,
      )
    } else if (kind === 'link') {
      const href = safeHref(m[2] ?? '')
      out.push(
        href ? (
          <a key={k} href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-accent underline underline-offset-2 hover:no-underline">
            {renderInline(m[1] ?? '', highlight, k)}
          </a>
        ) : (
          <Fragment key={k}>{renderInline(m[1] ?? '', highlight, k)}</Fragment>
        ),
      )
    } else if (kind === 'bold') {
      out.push(
        <strong key={k} className="font-semibold text-fg">
          {renderInline(m[1] ?? m[2] ?? '', highlight, k)}
        </strong>,
      )
    } else {
      out.push(<em key={k}>{renderInline(m[1] ?? m[2] ?? '', highlight, k)}</em>)
    }
    rest = rest.slice(idx + m[0].length)
  }
  return out
}

/* ── Blocks ─────────────────────────────────────────────────────────────────────────────────── */

const ALIGN: Record<string, string> = { left: 'text-left', center: 'text-center', right: 'text-right' }

function BlockView({ b, hl, k }: { b: Block; hl: string[]; k: string }): ReactNode {
  switch (b.kind) {
    case 'heading': {
      const cls = b.level <= 2 ? 'text-[1.0625rem] font-semibold' : 'text-[0.9375rem] font-semibold'
      const Tag = b.level <= 2 ? 'h3' : b.level === 3 ? 'h4' : 'h5'
      return <Tag className={cn('mt-4 mb-1.5 leading-snug text-fg first:mt-0', cls)}>{renderInline(b.text, hl, k)}</Tag>
    }
    case 'paragraph':
      return <p className="my-2 first:mt-0 last:mb-0">{renderInline(b.text, hl, k)}</p>
    case 'rule':
      return <hr className="my-3 border-line" />
    case 'code':
      return (
        <pre className="my-2 overflow-x-auto rounded-lg bg-surface-2 px-3 py-2 font-mono text-[0.8125rem] leading-relaxed">
          <code>{b.text}</code>
        </pre>
      )
    case 'quote':
      return (
        <blockquote className="my-2 border-l-2 border-line-strong pl-3 text-fg-muted">
          {b.blocks.map((x, i) => (
            <BlockView key={i} b={x} hl={hl} k={`${k}-${i}`} />
          ))}
        </blockquote>
      )
    case 'list': {
      const items = b.items.map((it, i) => (
        <li key={i} className="pl-1 marker:text-fg-subtle">
          {renderInline(it.text, hl, `${k}-${i}`)}
          {it.children.map((c, j) => (
            <BlockView key={j} b={c} hl={hl} k={`${k}-${i}-${j}`} />
          ))}
        </li>
      ))
      return b.ordered ? (
        <ol start={b.start} className="my-2 list-decimal space-y-1 pl-5 first:mt-0 last:mb-0">
          {items}
        </ol>
      ) : (
        <ul className="my-2 list-disc space-y-1 pl-5 first:mt-0 last:mb-0">{items}</ul>
      )
    }
    case 'table':
      return (
        <div className="my-3 overflow-x-auto rounded-lg border border-line">
          <table className="w-full border-collapse text-[0.875rem]">
            <thead className="bg-surface-2/70">
              <tr>
                {b.header.map((c, i) => (
                  <th key={i} scope="col" className={cn('px-3 py-2 text-left font-semibold text-fg', ALIGN[b.align[i] ?? ''])}>
                    {renderInline(c, hl, `${k}-h${i}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {b.rows.map((r, ri) => (
                <tr key={ri}>
                  {b.header.map((_, ci) => (
                    <td key={ci} className={cn('px-3 py-2 align-top', (r[ci] ?? '').length <= 16 && 'whitespace-nowrap', ALIGN[b.align[ci] ?? ''])}>
                      {renderInline(r[ci] ?? '', hl, `${k}-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
  }
}

export function Markdown({ text, highlight = [], className }: { text: string; highlight?: string[]; className?: string }) {
  const blocks = parseBlocks(text.replace(/\r\n?/g, '\n').split('\n'))
  return (
    <div className={cn('text-[0.9375rem] leading-relaxed text-fg', className)}>
      {blocks.map((b, i) => (
        <BlockView key={i} b={b} hl={highlight} k={`b${i}`} />
      ))}
    </div>
  )
}

/** The answer as plain text (for copying): Markdown syntax removed, structure kept as lines. */
export function markdownToPlain(text: string): string {
  return text
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .filter((l) => !TABLE_SEP.test(l) || !l.includes('-'))
    .map((l) =>
      l
        .replace(HEADING, '$2')
        .replace(/^\s*>\s?/, '')
        .replace(/^\s*\|(.*)\|\s*$/, (_, inner: string) => inner.split('|').map((c) => c.trim()).join(' · '))
        .replace(/\*\*(.+?)\*\*|__(.+?)__/g, '$1$2')
        .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '$1 ($2)')
        .replace(/`([^`]+)`/g, '$1'),
    )
    .filter((l) => !RULE.test(l))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}
