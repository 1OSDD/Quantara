/**
 * Suggested questions for the advisor. Chosen from the selected portfolio's holdings (symbols and
 * weights only) and from the kind of analysis the last answer showed. No figure is computed here:
 * a weight only decides *which* question to offer, and the "20%" in a what-if is a hypothetical
 * input the investor can change, not a result.
 */

export interface Suggestion {
  text: string
  /** When set, the suggestion opens this page instead of asking (the advisor cannot build portfolios). */
  to?: '/portfolios/new'
}

export interface HoldingLite {
  symbol: string
  name: string
  asset_class: string
  weight: number
}

const FUND = /\b(ETF|Fund|Trust|Shares|Index|Portfolio|iShares|SPDR|Vanguard|Invesco)\b/i
const SINGLE_CLASSES = new Set(['equity', 'crypto'])

/** "Apple Inc." -> "Apple", "NVIDIA Corporation" -> "NVIDIA". */
export function shortName(name: string): string {
  const s = name
    .replace(/,?\s+(Inc\.?|Incorporated|Corporation|Corp\.?|Company|Co\.?|plc|PLC|Ltd\.?|Limited|Holdings|N\.V\.|S\.A\.|AG)(?=\s|$)/g, '')
    .replace(/\s+Class [A-Z]\b/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return s || name
}

/** "Apple (AAPL)"; the ticker in brackets lets both the AI and the guided mode identify it exactly. */
export function holdingLabel(h: Pick<HoldingLite, 'symbol' | 'name'>): string {
  const n = shortName(h.name)
  return n.toUpperCase() === h.symbol.toUpperCase() ? h.symbol : `${n} (${h.symbol})`
}

/** The largest position in a single company or coin (funds, bonds, gold and cash excluded). */
export function largestSingle(holdings: HoldingLite[]): HoldingLite | null {
  const singles = holdings.filter((h) => SINGLE_CLASSES.has(h.asset_class) && !FUND.test(h.name) && h.symbol !== 'CASH')
  return singles.sort((a, b) => b.weight - a.weight)[0] ?? null
}

const NO_PORTFOLIO: Suggestion[] = [
  { text: 'Build me a growth portfolio' },
  { text: 'Compare gold and Bitcoin' },
  { text: 'Compare the S&P 500 and the Nasdaq' },
  { text: 'Tell me about Bitcoin' },
]

/** About four opening questions for the selected portfolio. */
export function starterSuggestions(holdings: HoldingLite[] | null | undefined): Suggestion[] {
  if (!holdings || holdings.length === 0) return NO_PORTFOLIO
  const top = largestSingle(holdings)
  if (top && top.weight >= 0.25) {
    const l = holdingLabel(top)
    return [
      { text: `Am I investing too much in ${l}?` },
      { text: `What if ${l} falls by 20%?` },
      { text: 'How can I reduce my concentration risk?' },
      { text: 'How risky is my portfolio?' },
    ]
  }
  if (top && top.weight >= 0.1) {
    const l = holdingLabel(top)
    return [
      { text: 'How risky is my portfolio?' },
      { text: `Am I investing too much in ${l}?` },
      { text: `What if ${l} falls by 20%?` },
      { text: 'How can I improve my portfolio?' },
    ]
  }
  return [
    { text: 'How risky is my portfolio?' },
    { text: 'Am I well diversified?' },
    { text: 'What happens if the market crashes?' },
    { text: 'How can I improve my portfolio?' },
  ]
}

const norm = (s: string) => s.toLowerCase().replace(/[?.!\s]+$/g, '').trim()

/**
 * Up to three follow-ups that build on the last answer, or none. Questions already asked in this
 * conversation are never offered again, and nothing is offered after a proposal (the next step is
 * the investor's review, not another question).
 */
export function followUpSuggestions(
  blockTypes: string[],
  asked: string[],
  holdings: HoldingLite[] | null | undefined,
): Suggestion[] {
  const has = (t: string) => blockTypes.includes(t)
  const hasPortfolio = !!holdings && holdings.length > 0
  if (has('proposal')) return []
  if (blockTypes.length === 0) return hasPortfolio ? starterSuggestions(holdings).slice(0, 3) : NO_PORTFOLIO.slice(0, 3)
  const top = hasPortfolio ? largestSingle(holdings) : null
  const out: string[] = []
  if (has('findings')) {
    out.push('How can I improve my portfolio?')
    if (top && top.weight >= 0.1) out.push(`What if ${holdingLabel(top)} falls by 20%?`)
    out.push('What happens if the market crashes?')
  }
  if (has('alternatives')) out.push('What happens if the market crashes?', 'How would my portfolio have done in past crashes?')
  if (has('scenario')) out.push('How would my portfolio have done in past crashes?', 'How can I make my portfolio safer?')
  if (has('history')) out.push('What happens if the market crashes?', 'How can I make my portfolio safer?')
  if (has('backtest')) out.push('How can I improve my portfolio?')
  if (has('holdings')) out.push('How risky is my portfolio?', 'Am I well diversified?')
  if ((has('comparison') || has('metrics') || has('instruments')) && hasPortfolio) out.push('How risky is my portfolio?')
  const seen = new Set(asked.map(norm))
  // Better mixes were just shown: asking how to improve again (in any wording) would repeat them.
  const alreadyAnswered = has('alternatives') ? /improve|safer/i : null
  const unique: Suggestion[] = []
  for (const t of out) {
    if (seen.has(norm(t)) || alreadyAnswered?.test(t)) continue
    seen.add(norm(t))
    unique.push({ text: t })
  }
  return unique.slice(0, 3)
}
