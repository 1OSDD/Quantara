import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown, markdownToPlain, safeHref } from './markdown'

// Text shaped like a real advisor answer (docs/ADVISOR_AUDIT.md §15.4); synthetic, test-only.
const ANSWER = `Here's the summary for your **Family savings** portfolio:

### Overall risk: higher than your profile suggests

| Issue | Severity |
|---|---|
| **Too volatile** – swings ~17.8%/yr | High |
| **Too much in one company** | High |

**Key numbers:**
- Return: **+3.9%**
- Largest fall: **-17.3%**

1. First
2. Second

> *Past figures are not a prediction.*

---
See [the guide](https://example.org/guide).`

describe('Markdown', () => {
  it('renders structure and leaves no raw markdown characters', () => {
    const { container } = render(<Markdown text={ANSWER} />)
    const text = container.textContent ?? ''
    expect(text).not.toMatch(/\*\*|###|\|---|^>/m)
    expect(text).not.toContain('|')
    expect(screen.getByRole('heading', { name: /Overall risk/ }).tagName).toBe('H4')
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getAllByRole('columnheader').map((c) => c.textContent)).toEqual(['Issue', 'Severity'])
    expect(screen.getAllByRole('row')).toHaveLength(3)
    expect(screen.getByText('Family savings').tagName).toBe('STRONG')
    expect(container.querySelectorAll('ul > li')).toHaveLength(2)
    expect(container.querySelectorAll('ol > li')).toHaveLength(2)
    expect(container.querySelector('blockquote em')?.textContent).toBe('Past figures are not a prediction.')
    expect(container.querySelector('hr')).not.toBeNull()
  })

  it('keeps only http(s) links and never interprets HTML', () => {
    const { container } = render(
      <Markdown text={'[ok](https://example.org) [bad](javascript:alert(1)) <img src=x onerror=alert(1)> <script>x</script>'} />,
    )
    const links = container.querySelectorAll('a')
    expect(links).toHaveLength(1)
    expect(links[0]?.getAttribute('href')).toBe('https://example.org/')
    expect(links[0]?.getAttribute('rel')).toContain('noopener')
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect(container.textContent).toContain('<img src=x onerror=alert(1)>')
    expect(container.textContent).toContain('bad')
  })

  it('handles nested lists, escaped pipes and plain text', () => {
    const { container } = render(<Markdown text={'- Stocks\n  - VTI\n  - QQQ\n- Bonds\n\n| a | b |\n|:--|--:|\n| x \\| y | 2 |\n\nJust a sentence.'} />)
    expect(container.querySelectorAll('ul ul > li')).toHaveLength(2)
    expect(screen.getByText('x | y')).toBeInTheDocument()
    expect(screen.getByText('2').className).toContain('text-right')
    expect(screen.getByText('Just a sentence.').tagName).toBe('P')
  })

  it('does not treat snake_case or arithmetic as emphasis', () => {
    const { container } = render(<Markdown text={'Use max_drawdown_1y and 2 * 3 * 4.'} />)
    expect(container.querySelector('em')).toBeNull()
    expect(container.textContent).toBe('Use max_drawdown_1y and 2 * 3 * 4.')
  })

  it('marks highlighted figures', () => {
    const { container } = render(<Markdown text={'Return was **12.5%** and swing 9%.'} highlight={['12.5%']} />)
    const mark = container.querySelector('mark')
    expect(mark?.textContent).toBe('12.5%')
    expect(mark?.getAttribute('title')).toMatch(/Not matched/)
  })
})

describe('helpers', () => {
  it('safeHref rejects non-http schemes', () => {
    expect(safeHref('https://a.b/c')).toBe('https://a.b/c')
    expect(safeHref('javascript:alert(1)')).toBeNull()
    expect(safeHref('data:text/html,x')).toBeNull()
    expect(safeHref('/relative')).toBeNull()
  })

  it('markdownToPlain gives readable text for copying', () => {
    const plain = markdownToPlain(ANSWER)
    expect(plain).not.toMatch(/\*\*|###|\|---/)
    expect(plain).toContain('Issue · Severity')
    expect(plain).toContain('the guide (https://example.org/guide)')
  })
})
