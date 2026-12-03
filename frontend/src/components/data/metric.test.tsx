import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'
import { TooltipProvider } from '@/components/ui/primitives'
import { EM_DASH } from '@/lib/format'
import { worstFreshness, type Metric as MetricT } from '@/lib/metric'
import { FreshnessBadge } from './freshness-badge'
import { FreshnessProvider, useVisibleFreshness } from './freshness-registry'
import { Metric } from './metric'

// Synthetic fixtures for component behaviour only; never rendered in the application.
const base: MetricT = {
  value: 0.1432,
  unit: 'ratio',
  as_of: '2026-11-27',
  freshness: 'END_OF_DAY',
  source: { provider: 'test-fixture', dataset_snapshot: 'snap-1', basis: 'split_dividend', method: 'test', window: '3y' },
  return_derived: true,
  warnings: [],
  unavailable_reason: null,
}

function Summary() {
  const { worst, count } = useVisibleFreshness()
  return <output data-testid="summary">{`${worst ?? 'none'}:${count}`}</output>
}

function wrap(ui: ReactNode) {
  return render(
    <TooltipProvider>
      <FreshnessProvider>
        {ui}
        <Summary />
      </FreshnessProvider>
    </TooltipProvider>,
  )
}

describe('Metric', () => {
  it('shows the value without repeating routine freshness or total-return labels', () => {
    wrap(<Metric label="Volatility" metric={base} />)
    expect(screen.getByRole('button', { name: 'Volatility: 14.32%' })).toBeInTheDocument()
    expect(screen.queryByText('End of day')).toBeNull()
    expect(screen.queryByTitle(/Total return/)).toBeNull()
  })

  it('dates a value that is out of date, never presenting it as current', () => {
    wrap(<Metric label="Volatility" metric={{ ...base, freshness: 'STALE' }} />)
    expect(screen.getByText('close of Nov 27, 2026')).toBeInTheDocument()
    expect(screen.queryByText('Stale')).toBeNull() // a quiet date, not an alarm
  })

  it('keeps the watermark on replayed values', () => {
    wrap(<Metric label="Volatility" metric={{ ...base, freshness: 'REPLAY' }} />)
    expect(screen.getByText(/Replay/)).toBeInTheDocument()
  })

  it('flags price-return basis distinctly', () => {
    wrap(<Metric label="CAGR" metric={{ ...base, source: { ...base.source, basis: 'split_only' } }} />)
    expect(screen.getByTitle(/excludes dividends/)).toHaveTextContent('PR')
  })

  it('renders unavailable values as an em dash with the reason, never zero', () => {
    wrap(
      <Metric
        label="Sharpe"
        metric={{ ...base, value: null, freshness: 'UNAVAILABLE', unavailable_reason: 'Provider down; no validated close' }}
      />,
    )
    const button = screen.getByRole('button', { name: /Sharpe: unavailable/ })
    expect(button).toHaveTextContent(EM_DASH)
    expect(button).not.toHaveTextContent('0')
    expect(screen.getByText('Provider down; no validated close')).toBeInTheDocument()
  })

  it('reports the worst visible freshness to the top bar, and REPLAY dominates', () => {
    const { rerender } = wrap(
      <>
        <Metric label="A" metric={base} />
        <Metric label="B" metric={{ ...base, freshness: 'STALE' }} />
      </>,
    )
    expect(screen.getByTestId('summary')).toHaveTextContent('STALE:2')
    rerender(
      <TooltipProvider>
        <FreshnessProvider>
          <Metric label="A" metric={{ ...base, freshness: 'REPLAY' }} />
          <Summary />
        </FreshnessProvider>
      </TooltipProvider>,
    )
    expect(screen.getByTestId('summary')).toHaveTextContent('REPLAY:1')
  })
})

describe('FreshnessBadge', () => {
  it('always pairs colour with text', () => {
    render(<FreshnessBadge state="CACHED" detail="12 min" />)
    expect(screen.getByText('Cached · 12 min')).toBeInTheDocument()
  })
})

describe('worstFreshness', () => {
  it('orders states by severity', () => {
    expect(worstFreshness([])).toBeNull()
    expect(worstFreshness(['LIVE', 'END_OF_DAY', 'DELAYED'])).toBe('END_OF_DAY')
    expect(worstFreshness(['UNAVAILABLE', 'REPLAY'])).toBe('REPLAY')
  })
})
