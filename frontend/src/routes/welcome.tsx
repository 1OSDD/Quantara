import { createFileRoute, Link, redirect } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'
import { QuantaraMark } from '@/components/brand/mark'
import { Button } from '@/components/ui/button'
import { sessionQuery } from '@/lib/queries'

export const Route = createFileRoute('/welcome')({
  beforeLoad: async ({ context }) => {
    const session = await context.queryClient.ensureQueryData(sessionQuery).catch(() => null)
    if (session) throw redirect({ to: '/' })
  },
  component: Welcome,
})

const STEPS: Array<{ n: string; title: string; text: string }> = [
  {
    n: 'I',
    title: 'Know yourself first',
    text: 'A short conversation about your time horizon and how you react to losses. Quantara explains the profile it reaches and why.',
  },
  {
    n: 'II',
    title: 'Build with real market data',
    text: 'Choose stocks, funds, bonds, gold or crypto. Every price shows its source and how fresh it is; nothing is invented.',
  },
  {
    n: 'III',
    title: 'See the risks before they happen',
    text: 'Check concentration, test a market fall, replay past crises and compare with simple benchmarks.',
  },
  {
    n: 'IV',
    title: 'Ask, then decide',
    text: 'The advisor explains in plain language. The figures come from Quantara’s engines, and every change waits for your approval.',
  },
]

function Welcome() {
  return (
    <div className="min-h-dvh bg-canvas text-fg">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-4 sm:px-8">
        <span className="flex items-center gap-2.5">
          <QuantaraMark title="" />
          <span className="font-display text-[1.6rem] leading-none">Quantara</span>
        </span>
        <nav aria-label="Account" className="flex items-center gap-2">
          <Button asChild variant="ghost">
            <Link to="/login">Sign in</Link>
          </Button>
          <Button asChild variant="primary" className="hidden sm:inline-flex">
            <Link to="/register">Create account</Link>
          </Button>
        </nav>
      </header>

      <main>
        <section className="relative mx-auto grid max-w-6xl gap-10 px-5 pt-8 pb-16 sm:px-8 lg:grid-cols-[1.1fr_0.9fr] lg:items-center lg:pt-16">
          <div>
            <p className="eyebrow text-accent">Intelligent investment decision support</p>
            <h1 className="mt-4 font-display text-[3rem] leading-[0.98] sm:text-[4.25rem] lg:text-[5rem]">
              Invest with a clear head and a clear record.
            </h1>
            <p className="mt-6 max-w-xl text-[1.0625rem] leading-relaxed text-fg-muted">
              Quantara helps you understand markets, build a portfolio that fits you, and see its risks in plain
              language. The calculations are done by tested engines; the AI only explains them. You stay in charge.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button asChild variant="primary" size="lg" className="h-12">
                <Link to="/register">
                  Create your account <ArrowRight aria-hidden />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg" className="h-12">
                <Link to="/login">I already have an account</Link>
              </Button>
            </div>
            <p className="mt-5 text-dense text-fg-subtle">
              An academic project (ICS 487). Not investment advice. No real money and no trades, ever.
            </p>
          </div>
          <figure aria-hidden className="relative hidden aspect-[4/5] overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface lg:block">
            <img src="/art/forum.webp" alt="" className="engraving size-full object-cover" />
            <div className="absolute inset-x-0 bottom-0 border-t border-line bg-surface/90 px-5 py-4 backdrop-blur-sm">
              <QuantaraMark title="" className="mb-2 size-6" />
              <p className="font-display text-[1.5rem] leading-tight">The engines calculate. The AI explains. You decide.</p>
            </div>
          </figure>
        </section>

        <section aria-labelledby="how" className="border-y border-rule bg-surface/60">
          <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
            <h2 id="how" className="font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
              How it works
            </h2>
            <ol className="mt-8 grid gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s) => (
                <li key={s.n} className="bg-surface p-6">
                  <span className="font-display text-[1.75rem] text-accent">{s.n}</span>
                  <h3 className="mt-3 text-[1.0625rem] font-semibold">{s.title}</h3>
                  <p className="mt-2 text-body-sm text-fg-muted">{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section aria-labelledby="promises" className="mx-auto grid max-w-6xl gap-10 px-5 py-14 sm:px-8 lg:grid-cols-2">
          <div>
            <h2 id="promises" className="font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
              What we promise
            </h2>
            <p className="mt-4 max-w-md text-body-sm text-fg-muted">
              Honest tools, honestly labelled. Where data is late or missing, Quantara says so instead of guessing.
            </p>
          </div>
          <ul className="divide-y divide-rule border-y border-rule">
            {[
              ['Sources on every number', 'Each price and figure carries its provider, date and freshness.'],
              ['Your data stays yours', 'Portfolios, profile and chats are private to your account.'],
              ['Nothing changes without you', 'Suggestions are proposals. Only your approval saves them.'],
              ['Clear about limits', 'Past behaviour is not a forecast, and the profile is an educational estimate.'],
            ].map(([t, d]) => (
              <li key={t} className="py-4">
                <p className="font-semibold">{t}</p>
                <p className="text-body-sm text-fg-muted">{d}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 pt-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] text-caption text-fg-subtle sm:flex-row sm:justify-between sm:px-8">
          <p>Quantara · ICS 487, King Fahd University of Petroleum and Minerals</p>
          <p>Market data by Alpaca, Tiingo and FRED, under their free-plan terms.</p>
        </div>
      </footer>
    </div>
  )
}
