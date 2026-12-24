import type { Settings } from './api.ts'
import { SuggestionFields } from './SuggestionFields.tsx'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** The questions asked the first time Dayloom opens. */
export function Setup({ settings, change }: Props) {
  return (
    <section className="panel setup" aria-label="Set up Dayloom">
      <h2>Welcome to Dayloom</h2>
      <p>Dayloom can find a free time for your tasks. When should it look, and how long do they usually take?</p>
      <SuggestionFields settings={settings} change={change} />
      <p>You can change these later in Settings.</p>
      <button autoFocus onClick={() => change({ setup_done: true })}>
        Start planning
      </button>
    </section>
  )
}
