import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { providerLabel } from '@/lib/format'
import { AssetLogo, ChangeChip } from './market-bits'

// Synthetic values for component behaviour only; never rendered in the application.
describe('ChangeChip', () => {
  it('states the direction in text, not only colour', () => {
    render(<ChangeChip value={0.0123} />)
    expect(screen.getByText('Up', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('+1.23%', { exact: false })).toBeInTheDocument()
  })

  it('shows a change that rounds to zero as neutral, never green or red', () => {
    const { container } = render(<ChangeChip value={0.00002} />)
    expect(screen.getByText('Unchanged', { exact: false })).toBeInTheDocument()
    expect(container.textContent).toContain('0.00%')
    expect(container.textContent).not.toContain('+')
    expect(container.innerHTML).not.toContain('text-positive')
  })

  it('renders a dash, not zero, when there is no value', () => {
    const { container } = render(<ChangeChip value={null} />)
    expect(container.textContent).toBe('—')
  })
})

describe('AssetLogo', () => {
  it('uses the cached logo when the local cache has one', () => {
    const { container } = render(
      <AssetLogo item={{ symbol: 'JPM', name: 'JPMorgan Chase & Co.', type: 'EQUITY', asset_class: 'equity', sector: 'Financials' }} />,
    )
    expect(container.querySelector('img')?.getAttribute('src')).toMatch(/^\/logos\/JPM\.(png|jpg)$/)
    expect(container.querySelector('img')?.getAttribute('alt')).toBe('')
  })

  it('falls back to a monogram for a company without a cached logo', () => {
    // A symbol that is not in the logo cache (synthetic).
    const { container } = render(
      <AssetLogo item={{ symbol: 'ZZZQ', name: 'Zeta Quarry Corporation', type: 'EQUITY', asset_class: 'equity', sector: 'Materials' }} />,
    )
    expect(container.textContent).toBe('ZQ')
    expect(container.querySelector('img')).toBeNull()
  })
})

describe('providerLabel', () => {
  it('names every provider of a chained series', () => {
    expect(providerLabel('tiingo+alpaca')).toBe('Tiingo and Alpaca')
    expect(providerLabel('alpaca')).toBe('Alpaca')
    expect(providerLabel(null)).toBe('—')
  })
})
