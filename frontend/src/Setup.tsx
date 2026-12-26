import { useEffect, useRef, useState } from 'react'
import type { Settings } from './api.ts'
import { AppearanceFields } from './AppearanceFields.tsx'
import { GeminiKey } from './GeminiKey.tsx'
import { Lily } from './Lily.tsx'
import { PriorityFields } from './PriorityFields.tsx'
import { ReminderFields } from './ReminderFields.tsx'
import { SuggestionFields } from './SuggestionFields.tsx'
import { Switch } from './Switch.tsx'
import { useAlarms } from './useAlarms.ts'
import { useGemini } from './useGemini.ts'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void; error: string }

/** The screens shown the first time Dayloom opens. They change the same settings as the Settings page. */
export function Setup({ settings, change, error }: Props) {
  const [step, setStep] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const gemini = useGemini()
  const { alarms, listAlarms } = useAlarms()
  const fields = { settings, change }

  useEffect(() => heading.current?.focus(), [step]) // so a screen reader reads each new screen

  const steps = [
    {
      title: 'Welcome to Dayloom',
      about: 'First, pick a look. You can see it change behind this page.',
      content: <AppearanceFields {...fields} />,
    },
    {
      title: 'Reminders',
      about: 'They open in the corner of your screen with a sound, as long as Dayloom is running.',
      content: (
        <>
          <Switch
            label="Start with Windows"
            on={settings.start_with_windows}
            onChange={(start_with_windows) => change({ start_with_windows })}
          />
          <ReminderFields {...fields} alarms={alarms} onAdded={listAlarms} />
        </>
      ),
    },
    {
      title: 'Priorities',
      about: 'Mark what matters most, for example by adding “high priority” to a task. Each can have its own sound.',
      content: (
        <>
          <Switch
            label="Use priorities"
            on={settings.priorities_on}
            onChange={(priorities_on) => change({ priorities_on })}
          />
          {settings.priorities_on && <PriorityFields {...fields} alarms={alarms} />}
        </>
      ),
    },
    {
      title: 'Finding a free time',
      about: 'Dayloom can suggest a time for tasks without one. When should it look, and how long do they usually take?',
      content: <SuggestionFields {...fields} />,
    },
    {
      title: 'Add Gemini? (optional)',
      about: "Dayloom works without it. If you skip this, you won't be asked again, and nothing is sent to Google.",
      content: <GeminiKey {...gemini} />,
    },
  ]
  const { title, about, content } = steps[step]
  const last = step === steps.length - 1
  const finish = () => change({ setup_done: true })

  return (
    <section className="setup" aria-label="Set up Dayloom">
      {step === 0 && <Lily look="sun" className="welcome" />}
      <small>
        Step {step + 1} of {steps.length}
      </small>
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      <p>{about}</p>
      {error && <p role="alert">{error}</p>}
      <div className="card">{content}</div>
      <div className="steps">
        {step > 0 && (
          <button className="quiet-button" onClick={() => setStep(step - 1)}>
            Back
          </button>
        )}
        {!(last && gemini.connected) && (
          <button className="quiet-button" onClick={finish}>
            {last ? 'Do it later in Settings' : 'Do the rest later in Settings'}
          </button>
        )}
        {!last && <button onClick={() => setStep(step + 1)}>Next</button>}
        {last && gemini.connected && <button onClick={finish}>Start planning</button>}
      </div>
    </section>
  )
}
