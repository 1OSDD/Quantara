import { createFileRoute } from '@tanstack/react-router'
import { useMemo, useState } from 'react'
import { AssetLogo } from '@/components/market/market-bits'
import { PageHeader } from '@/components/states/states'
import { Panel } from '@/components/ui/primitives'
import logoManifest from '@/lib/logos.json'

export const Route = createFileRoute('/_app/credits')({
  component: CreditsPage,
})

interface LogoEntry {
  file: string
  title: string
  licence: string
  artist: string
  page: string
}

const manifest = logoManifest as { built?: string; logos: Record<string, LogoEntry> }

/** Attribution for every cached logo: file, licence, author and source page (licence terms). */
function CreditsPage() {
  const [q, setQ] = useState('')
  const rows = useMemo(() => {
    const all = Object.entries(manifest.logos).sort(([a], [b]) => a.localeCompare(b))
    const t = q.trim().toLowerCase()
    return t ? all.filter(([s, e]) => s.toLowerCase().includes(t) || e.title.toLowerCase().includes(t)) : all
  }, [q])
  return (
    <>
      <PageHeader
        title="Logo credits"
        description="Company and crypto logos are freely licensed files from Wikimedia Commons, found through Wikidata. Each logo identifies its company only; it does not imply any endorsement of Quantara. Logos remain trademarks of their owners."
      />
      <Panel>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
          <p className="text-dense text-fg-muted">
            {Object.keys(manifest.logos).length} logos{manifest.built ? `, cached on ${manifest.built}` : ''}. Investments without a
            logo here are shown with a letter or icon.
          </p>
          <label className="w-full sm:w-64">
            <span className="sr-only">Filter credits</span>
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter by symbol or file"
              className="h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm"
            />
          </label>
        </div>
        <ul className="divide-y divide-line">
          {rows.map(([symbol, e]) => (
            <li key={symbol} className="flex items-center gap-3 px-5 py-2.5">
              <AssetLogo item={{ symbol, name: symbol, asset_class: 'equity' }} size="sm" />
              <span className="figure w-20 shrink-0 text-dense font-semibold text-fg">{symbol}</span>
              <span className="min-w-0 flex-1 text-dense">
                <a href={e.page} target="_blank" rel="noreferrer" className="block truncate text-accent hover:underline">
                  {e.title}
                </a>
                <span className="block truncate text-caption text-fg-muted">
                  {e.licence}
                  {e.artist ? ` · ${e.artist}` : ''}
                </span>
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  )
}
