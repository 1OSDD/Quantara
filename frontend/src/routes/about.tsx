import { createFileRoute, Link, useRouter } from '@tanstack/react-router'
import { ArrowLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import { QuantaraMark } from '@/components/brand/mark'

/* The one place for the product's disclosures and data attribution, linked from the welcome
 * page, sign-in pages, Settings and Markets. Public, so it can be read before signing up. */
export const Route = createFileRoute('/about')({
  component: About,
})

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="grid gap-3 border-t border-line py-8 md:grid-cols-[14rem_minmax(0,1fr)] md:gap-10">
      <h2 id={id} className="font-display text-[1.75rem] leading-none text-fg">
        {title}
      </h2>
      <div className="max-w-2xl space-y-3 text-body-sm text-fg-muted [&_strong]:font-semibold [&_strong]:text-fg">{children}</div>
    </section>
  )
}

function About() {
  const router = useRouter()
  return (
    <div className="min-h-dvh bg-canvas text-fg">
      <header className="bg-frame pt-[env(safe-area-inset-top)] text-frame-fg">
        <div className="mx-auto flex h-[60px] max-w-5xl items-center gap-3 px-5 sm:px-8">
          <button
            type="button"
            onClick={() => (window.history.length > 1 ? router.history.back() : void router.navigate({ to: '/' }))}
            className="-ml-2 flex size-10 items-center justify-center rounded-full text-frame-muted hover:bg-frame-2 hover:text-frame-fg"
            aria-label="Back"
          >
            <ArrowLeft aria-hidden className="size-5" />
          </button>
          <Link to="/" className="flex items-center gap-2" aria-label="Quantara home">
            <QuantaraMark title="" className="size-7 text-white" />
            <span className="font-display text-[1.4rem] leading-none">Quantara</span>
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-5 pt-10 pb-[max(3rem,env(safe-area-inset-bottom))] sm:px-8 sm:pt-14">
        <h1 className="font-display text-[2.75rem] leading-none sm:text-[3.5rem]">About Quantara</h1>
        <p className="mt-4 max-w-2xl text-[1.0625rem] leading-relaxed text-fg-muted">
          Quantara helps you research investments, plan a portfolio and understand its risks before you decide.
        </p>

        <div className="mt-10">
          <Section id="important" title="Important information">
            <p>
              <strong>For education and research.</strong> Quantara does not give personal investment, tax or legal advice,
              and it is not a broker. It holds no money and never places trades.
            </p>
            <p>
              <strong>Past results are not forecasts.</strong> Returns, risk measures, scenarios and replays describe how
              investments behaved in the past. They do not predict what will happen.
            </p>
            <p>
              <strong>Your profile is an estimate.</strong> It comes from your answers and can be changed at any time. Limits
              marked “Quantara policy assumption” are Quantara’s own settings, not regulatory requirements.
            </p>
            <p>
              <strong>The advisor can be wrong.</strong> Its figures come from Quantara’s calculations, and anything it cannot
              confirm is marked. Check before you act.
            </p>
          </Section>

          <Section id="data" title="Market data">
            <p>
              Stock, fund and crypto prices come from <strong>Alpaca Markets</strong> and <strong>Tiingo</strong>. Prices are
              daily closes, and every figure shows the date it refers to.
            </p>
            <p>
              Interest rates come from the Federal Reserve Bank of St. Louis (FRED®). This product uses FRED® data but is not
              endorsed or certified by the Federal Reserve Bank of St. Louis.
            </p>
            <p>
              S&amp;P 500® is a registered trademark of S&amp;P Dow Jones Indices LLC. Index names identify the funds that track
              them; Quantara is not affiliated with any index provider, fund issuer or data provider.
            </p>
          </Section>

          <Section id="privacy" title="Your data">
            <p>
              Your portfolios, profile and advisor conversations are private to your account. Decisions are recorded under a
              pseudonym, not your name or email.
            </p>
          </Section>

          <Section id="credits" title="Credits">
            <p>
              Company logos are freely licensed files from Wikimedia Commons and remain trademarks of their owners; they do
              not imply endorsement. Signed-in users can see each file and licence on the{' '}
              <Link to="/credits" className="text-accent underline underline-offset-2 hover:no-underline">
                logo credits
              </Link>{' '}
              page. Illustrations are public-domain engravings.
            </p>
          </Section>
        </div>
      </main>
    </div>
  )
}
