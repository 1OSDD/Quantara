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
    text: 'A few questions about your time horizon and how you react to losses, and a profile that explains itself.',
  },
  {
    n: 'II',
    title: 'Build with real market data',
    text: 'Stocks, funds, bonds, gold and crypto, with the source and date of every price.',
  },
  {
    n: 'III',
    title: 'See the risks before they happen',
    text: 'Spot concentration, test a market fall and see how the mix held up in past crises.',
  },
  {
    n: 'IV',
    title: 'Ask, then decide',
    text: 'Ask the advisor anything about your portfolio. Every change waits for your approval.',
  },
]

function Welcome() {
  return (
    <div className="min-h-dvh bg-canvas text-fg">
      {/* ── The navy frame the app itself lives in. It fills the first screen (svh, so mobile
          browser bars never cut it off); on phones the paper sheet then rises over it with the
          app's rounded corner, so the frame does not just stop. ── */}
      <div className="relative flex min-h-[calc(100svh+1.75rem)] flex-col overflow-hidden bg-frame text-frame-fg lg:min-h-svh">
        <img
          src="/art/forum.webp"
          alt=""
          aria-hidden
          className="engraving-frame absolute inset-y-0 right-0 hidden h-full w-[50%] object-cover object-left lg:block"
        />
        <span aria-hidden className="absolute inset-y-0 left-[50%] hidden w-48 bg-gradient-to-r from-frame to-transparent lg:block" />
        {/* Fade the engraving's printed border into the frame at the top and bottom edges. */}
        <span aria-hidden className="absolute inset-x-0 bottom-0 hidden h-40 bg-gradient-to-t from-frame to-transparent lg:block" />
        <span aria-hidden className="absolute inset-x-0 top-0 hidden h-24 bg-gradient-to-b from-frame to-transparent lg:block" />
        {/* Phones and tablets: the compass, large and faint, instead of forcing the desktop engraving in. */}
        <QuantaraMark title="" className="pointer-events-none absolute top-[12%] -right-[22%] size-[min(34rem,115vw)] text-white opacity-[0.06] lg:hidden dark:opacity-[0.035]" />
        <header className="relative mx-auto flex w-full max-w-6xl items-center justify-between px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-4 sm:px-8">
          <span className="flex items-center gap-2.5">
            <QuantaraMark title="" className="text-white" />
            <span className="font-display text-[1.6rem] leading-none text-white">Quantara</span>
          </span>
          <nav aria-label="Account" className="hidden items-center gap-2 sm:flex">
            <Button asChild variant="ghost" className="text-frame-fg hover:bg-frame-2 hover:text-white">
              <Link to="/login">Sign in</Link>
            </Button>
            <Button asChild className="border-0 bg-white text-frame hover:bg-frame-fg">
              <Link to="/register">Create account</Link>
            </Button>
          </nav>
        </header>

        <section className="relative mx-auto flex w-full max-w-6xl flex-1 flex-col justify-end px-5 pt-10 pb-[calc(3.25rem+env(safe-area-inset-bottom))] sm:px-8 lg:justify-center lg:pt-8 lg:pb-[12vh]">
          <div className="max-w-xl lg:max-w-[36rem] xl:max-w-2xl">
            <p className="font-display text-[1.3rem] text-frame-accent italic sm:text-[1.4rem]">Intelligent investment decision support</p>
            <h1 className="mt-4 font-display text-[2.9rem] leading-[0.98] text-white sm:text-[4.25rem] lg:text-[4.6rem] xl:text-[5.25rem]">
              Invest with a clear head and a clear record.
            </h1>
            <p className="mt-6 max-w-lg text-[1.0625rem] leading-relaxed text-frame-muted">
              Understand markets, build a portfolio that fits you and see its risks in plain language. You stay in
              charge of every decision.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg" className="h-12 border-0 bg-white text-frame hover:bg-frame-fg">
                <Link to="/register">
                  Create your account <ArrowRight aria-hidden />
                </Link>
              </Button>
              <Button
                asChild
                size="lg"
                className="h-12 border border-frame-muted/40 bg-transparent text-frame-fg hover:bg-frame-2 hover:text-white"
              >
                <Link to="/login">I already have an account</Link>
              </Button>
            </div>
          </div>
        </section>
      </div>

      <main className="relative -mt-7 rounded-t-[1.75rem] bg-canvas lg:mt-0 lg:rounded-none">
        <section aria-labelledby="how" className="mx-auto max-w-6xl px-5 py-16 sm:px-8">
          <h2 id="how" className="font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
            How it works
          </h2>
          <ol className="mt-10 grid border-t border-line sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((s, i) => (
              <li
                key={s.n}
                className={`border-b border-line py-6 sm:pr-6 lg:border-b-0 ${i > 0 ? 'lg:border-l lg:pl-6' : ''} ${i % 2 === 1 ? 'sm:border-l sm:pl-6 lg:pl-6' : ''}`}
              >
                <span className="font-display text-[2rem] leading-none text-accent">{s.n}</span>
                <h3 className="mt-4 text-[1.0625rem] font-semibold">{s.title}</h3>
                <p className="mt-2 text-body-sm text-fg-muted">{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="promises" className="border-t border-line">
          <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-2">
            <div>
              <h2 id="promises" className="font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
                What we promise
              </h2>
              <p className="mt-4 max-w-md text-body-sm text-fg-muted">
                Where data is late or missing, Quantara says so instead of guessing.
              </p>
            </div>
            <ul className="divide-y divide-line border-y border-line">
              {[
                ['Sources on every number', 'Each price and figure carries its provider and date.'],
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
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 pt-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] text-caption text-fg-subtle sm:px-8">
          <p>Not investment advice. Quantara never places trades.</p>
          <Link to="/about" className="underline underline-offset-2 hover:text-fg">
            About and data sources
          </Link>
        </div>
      </footer>
    </div>
  )
}
