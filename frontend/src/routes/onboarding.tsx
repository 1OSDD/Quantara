import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link, redirect, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, ArrowRight, BriefcaseBusiness, CircleCheck, Compass, LoaderCircle, MessageSquareText, TriangleAlert } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { QuantaraMark } from '@/components/brand/mark'
import { FromQuantara, FromYou, Scale } from '@/components/investor/consultation'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { accountQuery, useSaveOnboarding, useSavePreferences, type AccountSettings, type Onboarding, type Preferences } from '@/lib/account'
import { cn } from '@/lib/cn'
import { useAssessProfile, type ProfileAssessment } from '@/lib/domain'
import { sessionQuery } from '@/lib/queries'

export const Route = createFileRoute('/onboarding')({
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionQuery)
    if (!session) throw redirect({ to: '/login', search: { redirect: location.href } })
    return { session }
  },
  component: OnboardingPage,
})

type Step = 'intro' | 'goal' | 'questions' | 'result' | 'start'
type Question = ProfileAssessment['next_questions'][number]
type Goal = NonNullable<Preferences['goal']>

const GOALS: Array<{ value: Goal; label: string; text: string }> = [
  { value: 'grow_wealth', label: 'Grow my money over time', text: 'Long-term growth, accepting ups and downs.' },
  { value: 'save_for_goal', label: 'Save for something specific', text: 'A home, studies or another target.' },
  { value: 'income', label: 'Earn steady income', text: 'Regular payments matter more than growth.' },
  { value: 'preserve', label: 'Protect what I have', text: 'Avoiding losses comes first.' },
  { value: 'learn', label: 'Learn how investing works', text: 'Explore and experiment without pressure.' },
]
/** The rule base can ask at most this many questions (knowledge/policies/profile.yaml). */
const MAX_QUESTIONS = 5

/** Example starting point that best fits a profile (the builder's three labelled examples). */
function starterFor(profile: string | null | undefined): number {
  if (profile === 'Careful' || profile === 'Cautious') return 1
  if (profile === 'Growth' || profile === 'Adventurous') return 2
  return 0
}

/** Focuses each step's heading when it appears, so keyboards and screen readers follow along. */
const focusOnMount = (el: HTMLElement | null) => el?.focus()

function OnboardingPage() {
  const { session } = Route.useRouteContext()
  const account = useQuery(accountQuery)
  if (account.isError)
    return (
      <Frame progress={0}>
        <ErrorState error={account.error} title="Couldn't load your account" onRetry={() => void account.refetch()} />
      </Frame>
    )
  if (!account.data)
    return (
      <Frame progress={0}>
        <output className="flex items-center gap-2 text-dense text-fg-muted">
          <LoaderCircle aria-hidden className="size-4 animate-spin" /> Loading…
        </output>
      </Frame>
    )
  return <Flow account={account.data} name={session.user.display_name?.split(/\s+/)[0] || 'there'} />
}

function initialStep(ob: Onboarding, answered: boolean): Step {
  if (answered && (ob.step === 'questions' || ob.step === 'result')) return 'questions'
  if (ob.step === 'goal' || ob.step === 'questions' || ob.step === 'start') return ob.step
  return 'intro'
}

function Flow({ account, name }: { account: AccountSettings; name: string }) {
  const navigate = useNavigate()
  const saveOb = useSaveOnboarding()
  const savePrefs = useSavePreferences()
  const assess = useAssessProfile()
  const { mutate: assessMutate } = assess
  // Resume where the investor left off: progress is stored on the server, not in this browser.
  const [resumed] = useState<Record<string, string>>(() => account.onboarding.answers ?? {})
  const [answers, setAnswers] = useState<Record<string, string>>(resumed)
  const [step, setStep] = useState<Step>(() => initialStep(account.onboarding, Object.keys(resumed).length > 0))
  const [history, setHistory] = useState<Array<{ q: Question; label: string }>>([])
  const [result, setResult] = useState<ProfileAssessment | null>(null)
  const [goal, setGoal] = useState<Goal | null>(account.preferences.goal ?? null)

  // Ask the rule base where a resumed consultation stands (an external call, once).
  const [resumeAt] = useState(step)
  useEffect(() => {
    if (resumeAt !== 'questions') return
    assessMutate({ answers: resumed, save: false }, {
      onSuccess: (r) => {
        setResult(r)
        if (r.status === 'complete') setStep('result')
      },
    })
  }, [assessMutate, resumed, resumeAt])

  const persist = (patch: Partial<Onboarding>) => {
    saveOb.mutate({ ...account.onboarding, step, answers, ...patch })
  }

  const startQuestions = () => {
    setStep('questions')
    persist({ step: 'questions' })
    if (!result) assess.mutate({ answers, save: false }, { onSuccess: setResult })
  }

  const answer = (q: Question, value: string, label: string) => {
    const next = { ...answers, [q.id]: value }
    setAnswers(next)
    setHistory((h) => [...h, { q, label }])
    persist({ step: 'questions', answers: next })
    assess.mutate({ answers: next, save: false }, {
      onSuccess: (r) => {
        setResult(r)
        if (r.status === 'complete') setStep('result')
      },
    })
  }

  const back = () => {
    if (step === 'goal') return setStep('intro')
    if (step === 'start') return setStep('result')
    const last = history.at(-1)
    if (!last) return setStep('goal')
    const next = { ...answers }
    delete next[last.q.id]
    setAnswers(next)
    setHistory((h) => h.slice(0, -1))
    setStep('questions')
    persist({ step: 'questions', answers: next })
    assess.mutate({ answers: next, save: false }, { onSuccess: setResult })
  }

  const useProfile = () =>
    assess.mutate({ answers, save: true }, {
      onSuccess: (r) => {
        setResult(r)
        setStep('start')
        persist({ step: 'start', answers })
      },
    })

  const finish = (path: 'build' | 'example' | 'advisor' | 'skipped') => {
    const done = { step: 'done', answers, completed_at: new Date().toISOString(), first_portfolio: path } as Onboarding
    saveOb.mutate(done, {
      onSettled: () => {
        if (path === 'build') void navigate({ to: '/portfolios/new' })
        else if (path === 'example') void navigate({ to: '/portfolios/new', search: { starter: starterFor(result?.profile_label) } })
        else if (path === 'advisor') void navigate({ to: '/advisor', search: { ask: 'Help me build my first portfolio for my profile.' } })
        else void navigate({ to: '/' })
      },
    })
  }

  const answered = Object.keys(answers).length
  const progress =
    step === 'intro' ? 0.04 : step === 'goal' ? 0.15 : step === 'questions' ? 0.2 + 0.6 * (answered / MAX_QUESTIONS) : step === 'result' ? 0.85 : 1
  const q = step === 'questions' && result?.status === 'needs_input' ? result.next_questions[0] : undefined

  return (
    <Frame
      progress={progress}
      onBack={step !== 'intro' ? back : undefined}
      onSkip={step !== 'start' ? () => finish('skipped') : undefined}
      busy={assess.isPending || saveOb.isPending}
    >
      {step === 'intro' ? (
        <section aria-labelledby="ob-h" className="animate-rise space-y-6">
          <h1 id="ob-h" ref={focusOnMount} tabIndex={-1} className="font-display text-[2.5rem] leading-none outline-none sm:text-[3.25rem]">
            Welcome, {name}.
          </h1>
          <p className="max-w-lg text-[1.0625rem] leading-relaxed text-fg-muted">
            Before you build anything, let’s get to know how you think about money. It takes about two minutes and you
            can change every answer later.
          </p>
          <ul className="space-y-2 text-body-sm text-fg-muted">
            {['Your goal', 'A few questions about time and risk, only the ones Quantara needs', 'Your profile, explained', 'Your first portfolio'].map((t, i) => (
              <li key={t} className="flex items-center gap-3">
                <span className="figure flex size-7 items-center justify-center rounded-full border border-rule text-caption text-accent">{i + 1}</span>
                {t}
              </li>
            ))}
          </ul>
          <Button variant="primary" size="lg" className="h-12" onClick={() => { setStep('goal'); persist({ step: 'goal' }) }}>
            Let’s begin <ArrowRight aria-hidden />
          </Button>
        </section>
      ) : null}

      {step === 'goal' ? (
        <section aria-labelledby="ob-h" className="animate-rise space-y-5">
          <FromQuantara>
            <h1 id="ob-h" ref={focusOnMount} tabIndex={-1} className="text-[1.0625rem] font-medium text-fg outline-none">
              What would you most like your investments to do?
            </h1>
            <p className="mt-1 text-dense text-fg-muted">This frames how Quantara describes your portfolios. It does not change any calculation.</p>
          </FromQuantara>
          <fieldset className="grid gap-2 sm:grid-cols-2">
            <legend className="sr-only">Your goal</legend>
            {GOALS.map((g) => (
              <Choice
                key={g.value}
                selected={goal === g.value}
                onClick={() => {
                  setGoal(g.value)
                  savePrefs.mutate({ ...account.preferences, goal: g.value })
                }}
                title={g.label}
                text={g.text}
              />
            ))}
          </fieldset>
          <Button variant="primary" size="lg" className="h-12" disabled={!goal} onClick={startQuestions}>
            Continue <ArrowRight aria-hidden />
          </Button>
        </section>
      ) : null}

      {step === 'questions' ? (
        <section aria-labelledby="ob-h" className="animate-rise space-y-4" aria-busy={assess.isPending}>
          <h1 id="ob-h" ref={focusOnMount} tabIndex={-1} className="sr-only outline-none">
            Questions about time and risk
          </h1>
          {history.map(({ q: hq, label }) => (
            <div key={hq.id} className="space-y-3">
              <FromQuantara>
                <p className="text-body-sm text-fg">{hq.text}</p>
              </FromQuantara>
              <FromYou>{label}</FromYou>
            </div>
          ))}
          {q ? (
            <FromQuantara>
              <fieldset disabled={assess.isPending}>
                <legend className="text-[1.0625rem] font-medium text-fg">{q.text}</legend>
                <p className="mt-1 text-dense text-fg-muted">{q.help}</p>
                <div className="mt-3 grid gap-2">
                  {q.options.map((o) => (
                    <button
                      key={o.value}
                      type="button"
                      onClick={() => answer(q, o.value, o.label)}
                      className="min-h-12 rounded-[var(--radius-control)] border border-line-strong/40 bg-canvas px-4 py-2.5 text-left text-body-sm font-medium text-fg transition-colors hover:border-accent hover:bg-accent-weak"
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
                <p className="mt-3 text-caption text-fg-subtle">Why I ask: {q.why}</p>
              </fieldset>
              <p className="mt-2 text-caption text-fg-subtle">
                Question {answered + 1} · at most {MAX_QUESTIONS}. Quantara only asks what its rules still need.
              </p>
            </FromQuantara>
          ) : assess.isError ? (
            <ErrorState error={assess.error} title="Couldn't load the next question" onRetry={() => assess.mutate({ answers, save: false }, { onSuccess: setResult })} />
          ) : (
            <output className="flex items-center gap-2 text-dense text-fg-muted">
              <LoaderCircle aria-hidden className="size-4 animate-spin" /> Thinking about your answers…
            </output>
          )}
        </section>
      ) : null}

      {step === 'result' && result?.status === 'complete' ? (
        <section aria-labelledby="ob-h" className="animate-rise space-y-5">
          <p className="eyebrow">Your investor profile</p>
          <h1 id="ob-h" ref={focusOnMount} tabIndex={-1} className="font-display text-[2.5rem] leading-none outline-none sm:text-[3rem]">
            {result.profile_label}
          </h1>
          <p className="max-w-xl text-body-sm text-fg-muted">{result.profile_text}</p>
          <div className="max-w-md">
            <Scale current={result.profile_label} caption={`Your profile, ${result.profile_label}, on the five-step scale`} />
          </div>
          <div>
            <p className="text-dense font-semibold text-fg">Why Quantara suggests this</p>
            <ul className="mt-1.5 space-y-1.5">
              {result.reasons.map((r) => (
                <li key={r} className="flex gap-2 text-dense text-fg-muted">
                  <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-positive" /> {r}
                </li>
              ))}
            </ul>
          </div>
          {result.conflicts.length > 0 ? (
            <div>
              <p className="text-dense font-semibold text-fg">Worth knowing</p>
              <ul className="mt-1.5 space-y-1.5">
                {result.conflicts.map((c) => (
                  <li key={c} className="flex gap-2 text-dense text-fg-muted">
                    <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" /> {c}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="rounded-[var(--radius-control)] border border-line bg-surface-2/60 px-3 py-2.5 text-caption text-fg-muted">
            {result.assumption} It is an educational estimate from your answers, and you can retake it any time from
            your Profile.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button variant="primary" size="lg" className="h-12" disabled={assess.isPending} onClick={useProfile}>
              {assess.isPending ? <LoaderCircle aria-hidden className="animate-spin" /> : null}
              Use this profile
            </Button>
            <Button size="lg" className="h-12" onClick={back} disabled={assess.isPending}>
              Change my last answer
            </Button>
          </div>
          {assess.isError ? <ErrorState error={assess.error} title="Couldn't save your profile" /> : null}
        </section>
      ) : null}

      {step === 'start' ? (
        <section aria-labelledby="ob-h" className="animate-rise space-y-5">
          <h1 id="ob-h" ref={focusOnMount} tabIndex={-1} className="font-display text-[2.5rem] leading-none outline-none sm:text-[3rem]">
            How would you like to start?
          </h1>
          <p className="max-w-xl text-body-sm text-fg-muted">
            Whatever you choose, nothing is saved as your portfolio until you review and approve it.
          </p>
          <div className="grid gap-3">
            <PathCard icon={BriefcaseBusiness} title="Build my own" text="Pick investments and set how much goes into each, with live feedback on risk." onClick={() => finish('build')} />
            <PathCard
              icon={Compass}
              title="Start from an example"
              text={`Open a hand-picked example mix that suits a ${result?.profile_label ?? 'balanced'} profile, then adjust it. An example, not a recommendation.`}
              onClick={() => finish('example')}
            />
            <PathCard icon={MessageSquareText} title="Ask the Advisor" text="Describe what you want in your own words; the Advisor drafts a portfolio for you to review." onClick={() => finish('advisor')} />
          </div>
          <Button variant="ghost" onClick={() => finish('skipped')}>
            Look around first
          </Button>
        </section>
      ) : null}
    </Frame>
  )
}

function Frame({ children, progress, onBack, onSkip, busy }: { children: ReactNode; progress: number; onBack?: () => void; onSkip?: () => void; busy?: boolean }) {
  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      {/* The same navy frame as the app and the sign-in pages, so setup reads as one journey. */}
      <header className="sticky top-0 z-10 bg-frame pt-[env(safe-area-inset-top)] text-frame-fg">
        <div className="mx-auto flex h-[60px] max-w-2xl items-center gap-3 px-4">
          {onBack ? (
            <Button
              variant="ghost"
              size="icon"
              aria-label="Back"
              onClick={onBack}
              disabled={busy}
              className="size-11 text-frame-muted hover:bg-frame-2 hover:text-frame-fg"
            >
              <ArrowLeft aria-hidden />
            </Button>
          ) : (
            <Link to="/welcome" aria-label="Quantara" className="flex size-11 items-center justify-center">
              <QuantaraMark title="" className="size-7 text-white" />
            </Link>
          )}
          <progress
            aria-label="Setup progress"
            max={100}
            value={Math.round(progress * 100)}
            className="h-1.5 flex-1 appearance-none overflow-hidden rounded-full bg-frame-2 [&::-moz-progress-bar]:bg-frame-accent [&::-webkit-progress-bar]:bg-frame-2 [&::-webkit-progress-value]:rounded-full [&::-webkit-progress-value]:bg-frame-accent [&::-webkit-progress-value]:transition-[width] [&::-webkit-progress-value]:duration-300"
          />
          {onSkip ? (
            <Button variant="ghost" size="sm" onClick={onSkip} disabled={busy} className="text-frame-muted hover:bg-frame-2 hover:text-frame-fg">
              Skip for now
            </Button>
          ) : null}
        </div>
      </header>
      <main className="mx-auto w-full max-w-2xl flex-1 px-5 pt-8 pb-[max(2.5rem,env(safe-area-inset-bottom))] sm:pt-14">{children}</main>
    </div>
  )
}

function Choice({ selected, onClick, title, text }: { selected: boolean; onClick: () => void; title: string; text: string }) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={cn(
        'min-h-16 rounded-[var(--radius-control)] border px-4 py-3 text-left transition-colors',
        selected ? 'border-accent bg-accent-weak' : 'border-line-strong/40 bg-surface hover:border-accent',
      )}
    >
      <span className={cn('block text-body-sm font-semibold', selected ? 'text-accent' : 'text-fg')}>{title}</span>
      <span className="mt-0.5 block text-dense text-fg-muted">{text}</span>
    </button>
  )
}

function PathCard({ icon: Icon, title, text, onClick }: { icon: typeof Compass; title: string; text: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group flex items-start gap-4 rounded-[var(--radius-panel)] border border-line bg-surface p-4 text-left transition-colors hover:border-accent sm:p-5"
    >
      <span className="flex size-11 shrink-0 items-center justify-center rounded-full border border-rule text-accent">
        <Icon aria-hidden className="size-5" strokeWidth={1.6} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[1.0625rem] font-semibold text-fg">{title}</span>
        <span className="mt-0.5 block text-dense text-fg-muted">{text}</span>
      </span>
      <ArrowRight aria-hidden className="mt-3 size-4 shrink-0 text-fg-subtle transition-transform group-hover:translate-x-0.5 group-hover:text-accent" />
    </button>
  )
}
