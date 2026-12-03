import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider, createMemoryHistory, createRootRoute, createRouter } from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'
import { ContentView, fmt, type ContentBlock } from './advisor-content'

// Synthetic blocks shaped like the server contract (backend/src/quantara/copilot/blocks.py).
const prov = { kind: 'historical', label: 'Past results', window: '2025-12-01 to 2026-12-01' }
const BLOCKS: ContentBlock[] = [
  { type: 'text', markdown: 'Apple was steadier than **NVIDIA**.' },
  { type: 'metrics', evidence: ['E1'], title: 'Apple', provenance: prov, items: [{ label: 'Past-year return', value: -0.052, unit: 'pct_signed' }] },
  { type: 'allocation', evidence: ['E2'], title: 'Draft', provenance: { kind: 'estimate', label: 'Model estimate' }, items: [{ symbol: 'VTI', weight: 0.6 }, { symbol: 'AGG', weight: 0.4 }] },
  {
    type: 'exposure',
    evidence: ['E3'],
    title: 'Companies',
    provenance: prov,
    dimension: 'company',
    items: [{ label: 'Apple', direct: 0.1, indirect: 0.04 }],
    unknown_weight: 0.2,
    unknown_funds: ['QQQ'],
    limit: 0.08,
  },
  { type: 'bars', evidence: ['E4'], title: 'Top movers', provenance: prov, unit: 'pct', items: [{ label: 'NVDA', value: -0.1 }, { label: 'AAPL', value: 0.2 }] },
  { type: 'line', evidence: ['E1'], title: 'Growth of 1', provenance: prov, unit: 'index', x: 'date', series: [{ label: 'AAPL', points: [['2026-01-02', 1], ['2026-01-05', 1.02]] }] },
  { type: 'table', evidence: ['E1'], title: 'Side by side', provenance: prov, columns: [{ key: 'name', label: 'Investment', unit: 'text' }, { key: 'r', label: 'Return', unit: 'pct_signed' }], rows: [{ name: 'Apple', r: 0.18 }] },
  { type: 'heatmap', evidence: ['E1'], title: 'Moving together', provenance: prov, labels: ['AAPL', 'NVDA'], matrix: [[1, 0.61], [0.61, 1]] },
  { type: 'risk', evidence: ['E5'], title: 'Risk checks', provenance: { kind: 'policy', label: 'Quantara policy' }, profile: 'Balanced', checks_run: 21, findings: [{ severity: 'high', title: 'Too much in one company', text: 'AAPL is 55%.', advice: 'Spread it.', rule_id: 'RSK-CONC-001' }], notes: [] },
  { type: 'before_after', evidence: ['E6'], title: 'Better fit', provenance: { kind: 'estimate', label: 'Model estimate' }, before_label: 'Now', after_label: 'Suggested', rows: [{ symbol: 'AAPL', before: 0.55, after: 0.08 }], metrics: [{ label: 'Yearly swing', unit: 'pct', before: 0.25, after: 0.14 }] },
  { type: 'frontier', evidence: ['E6'], title: 'Risk and return', provenance: { kind: 'estimate', label: 'Model estimate' }, x_label: 'Swing', y_label: 'Return', points: [{ label: 'Now', x: 0.25, y: 0.1, highlight: true }], curve: [[0.1, 0.05], [0.2, 0.09]] },
  { type: 'scenario', evidence: ['E7'], title: 'If Apple fell 20%', provenance: { kind: 'hypothetical', label: 'Hypothetical' }, total: -0.12, low: -0.15, high: -0.09, direct: -0.11, knock_on: -0.01, rows: [{ symbol: 'AAPL', contribution: -0.11, change: -0.2, direct: true }], moves: { AAPL: -0.2 } },
  { type: 'rule', evidence: ['E8'], title: 'RSK-CONC-001', provenance: { kind: 'policy', label: 'Quantara policy' }, heading: 'One company limit', body: 'Limits single-company risk.', values: { single_stock_max: 0.08 } },
  { type: 'proposal', evidence: ['E9'], title: 'Pending proposal', provenance: { kind: 'proposal', label: 'Pending proposal' }, proposal_id: 'p', portfolio_id: 'x', status: 'pending', rows: [{ symbol: 'AAPL', before: 0.55, after: 0.08 }] },
]

function wrap(ui: ReactNode) {
  const qc = new QueryClient()
  const root = createRootRoute({ component: () => <QueryClientProvider client={qc}>{ui}</QueryClientProvider> })
  const router = createRouter({ routeTree: root, history: createMemoryHistory() })
  return render(<RouterProvider router={router} />)
}

describe('ContentView', () => {
  it('renders every block type with its provenance and never raw markers', async () => {
    const { container } = wrap(
      <>
        {BLOCKS.map((b, i) => (
          <ContentView key={i} block={b} />
        ))}
      </>,
    )
    await screen.findByText('Risk checks')
    const text = container.textContent ?? ''
    expect(text).toContain('−5.2%')
    expect(text).toContain('Hypothetical')
    expect(text).toContain('Knock-on effect (modelled)')
    expect(text).toContain('QQQ')
    expect(text).toContain('Review and decide')
    expect(text).toContain('0.61')
    expect(text).not.toContain('[[viz')
    expect(container.querySelectorAll('[data-advisor-block]').length).toBe(BLOCKS.length - 1)
  })

  it('skips block types it does not know (newer server, older page)', async () => {
    const { container } = wrap(<ContentView block={{ type: 'sparkle', evidence: [] } as unknown as ContentBlock} />)
    await new Promise((r) => setTimeout(r, 0))
    expect(container.querySelector('[data-advisor-block]')).toBeNull()
  })

  it('formats by unit', () => {
    expect(fmt(0.1234, 'pct')).toBe('12.3%')
    expect(fmt(-0.05, 'pct_signed')).toBe('−5.0%')
    expect(fmt(1.25, 'index')).toBe('+25%')
    expect(fmt(null, 'pct')).toBe('—')
    expect(fmt(Number.NaN, 'usd')).toBe('—')
  })
})
