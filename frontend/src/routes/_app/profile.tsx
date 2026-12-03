import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { CircleCheck, RotateCcw, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { FromQuantara, FromYou, Scale } from '@/components/investor/consultation'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, Skeleton } from '@/components/ui/primitives'
import { profileQuery, useAssessProfile, type ProfileAssessment } from '@/lib/domain'
import { formatIsoDate } from '@/lib/format'

export const Route = createFileRoute('/_app/profile')({
  component: ProfilePage,
})

type Question = NonNullable<ProfileAssessment['next_questions']>[number]

/**
 * A short conversation driven by the profiling rules (backward chaining): Quantara asks only the
 * question its rules still need, so the number of questions depends on your answers.
 */
function Consultation({ onDone }: { onDone: () => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [history, setHistory] = useState<Array<{ q: Question; label: string }>>([])
  const [result, setResult] = useState<ProfileAssessment | null>(null)
  const assess = useAssessProfile()
  const { mutate } = assess

  useEffect(() => {
    mutate({ answers: {}, save: false }, { onSuccess: setResult })
  }, [mutate])

  const restart = () => {
    setAnswers({})
    setHistory([])
    mutate({ answers: {}, save: false }, { onSuccess: setResult })
  }
  const answer = (q: Question, value: string, label: string) => {
    const next = { ...answers, [q.id]: value }
    setAnswers(next)
    setHistory((h) => [...h, { q, label }])
    mutate({ answers: next, save: false }, { onSuccess: setResult })
  }

  if (assess.isError && !result) return <ErrorState error={assess.error} title="Couldn't start the questions" />
  if (!result) return <Skeleton className="h-48 w-full" />

  const q = result.status === 'needs_input' ? result.next_questions[0] : undefined
  return (
    <div className="space-y-4">
      <FromQuantara>
        <p className="text-body-sm text-fg">
          A few quick questions about your money and how you feel about ups and downs. I only ask what I need, often just
          two or three.
        </p>
      </FromQuantara>
      {history.map(({ q: hq, label }) => (
        <div key={hq.id} className="space-y-4">
          <FromQuantara>
            <p className="text-body-sm text-fg">{hq.text}</p>
          </FromQuantara>
          <FromYou>{label}</FromYou>
        </div>
      ))}
      {q ? (
        <FromQuantara>
          <fieldset disabled={assess.isPending}>
            <legend className="text-body font-medium text-fg">{q.text}</legend>
            <p className="mt-1 text-dense text-fg-muted">{q.help}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {q.options.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  onClick={() => answer(q, o.value, o.label)}
                  className="rounded-full border border-border-strong/50 bg-bg px-4 py-2 text-left text-dense font-medium text-fg hover:border-accent hover:bg-accent-weak hover:text-accent"
                >
                  {o.label}
                </button>
              ))}
            </div>
            <p className="mt-3 text-caption text-fg-subtle">Why I ask: {q.why}</p>
          </fieldset>
        </FromQuantara>
      ) : (
        <FromQuantara>
          <h2 className="font-display text-[1.9rem] leading-tight">Suggested profile: {result.profile_label}</h2>
          <p className="mt-1 text-body-sm text-fg-muted">{result.profile_text}</p>
          <div className="mt-4 max-w-md">
            <Scale current={result.profile_label} caption={`Suggested profile ${result.profile_label ?? ''} on the five-step scale`} />
          </div>
          <p className="mt-4 text-dense font-semibold text-fg">Why</p>
          <ul className="mt-1 space-y-1">
            {result.reasons.map((r) => (
              <li key={r} className="flex gap-2 text-dense text-fg-muted">
                <CircleCheck aria-hidden className="mt-0.5 size-3.5 shrink-0 text-positive" /> {r}
              </li>
            ))}
          </ul>
          {result.conflicts.length > 0 ? (
            <>
              <p className="mt-3 text-dense font-semibold text-fg">Worth knowing</p>
              <ul className="mt-1 space-y-2">
                {result.conflicts.map((c) => (
                  <li key={c} className="flex gap-2 text-dense text-fg-muted">
                    <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0 text-warning" /> {c}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          <p className="mt-3 text-caption text-fg-subtle">{result.assumption}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button variant="primary" disabled={assess.isPending} onClick={() => mutate({ answers, save: true }, { onSuccess: onDone })}>
              Use this profile
            </Button>
            <Button disabled={assess.isPending} onClick={restart}>
              Answer again
            </Button>
          </div>
          {assess.isError ? <ErrorState error={assess.error} title="Couldn't save your profile" /> : null}
        </FromQuantara>
      )}
      {q && history.length > 0 ? (
        <div className="flex justify-center">
          <Button variant="ghost" size="sm" onClick={restart}>
            <RotateCcw aria-hidden /> Start again
          </Button>
        </div>
      ) : null}
    </div>
  )
}

function Aside() {
  return (
    <aside className="space-y-4">
      <Panel className="overflow-hidden">
        <img src="/art/map.webp" alt="" className="engraving h-36 w-full object-cover" />
        <div className="p-5">
          <p className="eyebrow">Why it matters</p>
          <p className="mt-2 font-display text-[1.5rem] leading-tight">Your profile sets the limits.</p>
          <p className="mt-2 text-dense text-fg-muted">
            Quantara uses it to judge whether a portfolio swings too much, holds too much in one place or keeps too little
            cash for you. It never changes anything by itself.
          </p>
        </div>
      </Panel>
      <Panel className="p-5">
        <p className="eyebrow">How it is decided</p>
        <ol className="mt-3 space-y-3 text-dense text-fg-muted">
          <li>
            <span className="font-semibold text-fg">Comfort with falls.</span> What you would do after a drop.
          </li>
          <li>
            <span className="font-semibold text-fg">Room to recover.</span> When you need the money, and whether you have a
            cushion.
          </li>
          <li>
            <span className="font-semibold text-fg">The more careful wins.</span> Your profile is the more careful of the two.
          </li>
        </ol>
      </Panel>
    </aside>
  )
}

function ProfilePage() {
  const q = useQuery(profileQuery)
  const [retaking, setRetaking] = useState(false)
  return (
    <>
      <PageHeader
        title="Your investor profile"
        description="A short conversation about your money and your comfort with ups and downs. Quantara uses the result to check your portfolios."
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="max-w-2xl">
          {q.isError ? (
            <ErrorState error={q.error} title="Couldn't load your profile" />
          ) : q.isPending ? (
            <Skeleton className="h-48 w-full" />
          ) : q.data && !retaking ? (
            <Panel className="p-6">
              <p className="eyebrow">You are a</p>
              <h2 className="mt-1 font-display text-[3rem] leading-none">{q.data.profile_label} investor</h2>
              <p className="mt-2 text-body-sm text-fg-muted">{q.data.profile_text}</p>
              <div className="mt-5 max-w-md">
                <Scale current={q.data.profile_label} caption={`Your profile ${q.data.profile_label} on the five-step scale`} />
              </div>
              <p className="mt-5 text-dense font-semibold text-fg">Because</p>
              <ul className="mt-1 space-y-1">
                {q.data.reasons.map((r) => (
                  <li key={r} className="flex gap-2 text-dense text-fg-muted">
                    <CircleCheck aria-hidden className="mt-0.5 size-3.5 shrink-0 text-positive" /> {r}
                  </li>
                ))}
              </ul>
              <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                <Button onClick={() => setRetaking(true)}>Answer the questions again</Button>
                <p className="text-caption text-fg-subtle">Last updated {formatIsoDate(q.data.updated_at)}</p>
              </div>
            </Panel>
          ) : (
            <Consultation onDone={() => setRetaking(false)} />
          )}
        </div>
        <Aside />
      </div>
    </>
  )
}
