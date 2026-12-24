import { useState } from 'react'
import type { Settings } from './api.ts'
import { GeminiKey } from './GeminiKey.tsx'
import { SuggestionFields } from './SuggestionFields.tsx'
import { useGemini } from './useGemini.ts'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** The questions asked the first time Dayloom opens. */
export function Setup({ settings, change }: Props) {
  const [step, setStep] = useState<'times' | 'gemini'>('times')
  const gemini = useGemini()

  if (step === 'times') {
    return (
      <section className="panel setup" aria-label="Set up Dayloom">
        <h2>Welcome to Dayloom</h2>
        <p>Dayloom can find a free time for your tasks. When should it look, and how long do they usually take?</p>
        <SuggestionFields settings={settings} change={change} />
        <p>You can change these later in Settings.</p>
        <button autoFocus onClick={() => setStep('gemini')}>
          Next
        </button>
      </section>
    )
  }
  return (
    <section className="panel setup" aria-label="Set up Gemini">
      <h2>Add Gemini? (optional)</h2>
      <p>Dayloom works without it. If you skip this, you won't be asked again, and nothing is sent to Google.</p>
      <GeminiKey {...gemini} />
      <button className={gemini.connected ? undefined : 'quiet-button later'} onClick={() => change({ setup_done: true })}>
        {gemini.connected ? 'Start planning' : 'Do it later in Settings'}
      </button>
    </section>
  )
}
