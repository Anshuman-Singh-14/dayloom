import { useEffect, useState } from 'react'
import { getAlarms } from './api.ts'
import { GeminiKey } from './GeminiKey.tsx'
import { PriorityFields } from './PriorityFields.tsx'
import { ReminderFields } from './ReminderFields.tsx'
import { SoundFields } from './SoundFields.tsx'
import { SuggestionFields } from './SuggestionFields.tsx'
import { useGemini } from './useGemini.ts'
import type { SettingsState } from './useSettings.ts'

const sliders = [
  { name: 'blur', label: 'Blur' },
  { name: 'transparency', label: 'Transparency' },
  { name: 'tint', label: 'Tint' },
] as const

type Props = SettingsState & { onBack: () => void }

/** A whole page, shown instead of the tasks. Every change is saved as it is made. */
export function SettingsPage({ settings, change, error, onBack }: Props) {
  const gemini = useGemini()
  const [alarms, setAlarms] = useState<string[]>([]) // the user's own sound files
  const listAlarms = async () => setAlarms(await getAlarms())

  useEffect(() => {
    listAlarms().catch(() => {}) // the jingle can still be chosen
  }, [])

  const toggle = (name: 'start_with_windows' | 'translucent' | 'priorities_on', label: string) => (
    <label>
      {label}
      <input
        type="checkbox"
        role="switch"
        checked={settings?.[name] ?? false}
        disabled={!settings}
        onChange={(event) => change({ [name]: event.target.checked })}
      />
    </label>
  )

  return (
    <main className="settings">
      <button className="quiet-button back" autoFocus onClick={onBack}>
        ← Back to tasks
      </button>
      <h2>Settings</h2>
      {error && <p role="alert">{error}</p>}

      <h3>General</h3>
      <section className="card">{toggle('start_with_windows', 'Start with Windows')}</section>

      <h3>Appearance</h3>
      <section className="card">
        {toggle('translucent', 'Translucent window')}
        {settings?.translucent &&
          sliders.map(({ name, label }) => (
            <label key={name}>
              {label}
              <output>{settings[name]}</output>
              <input
                type="range"
                min={0}
                max={100}
                value={settings[name]}
                onChange={(event) => change({ [name]: event.target.valueAsNumber })}
              />
            </label>
          ))}
      </section>

      <h3>Reminders</h3>
      <section className="card">
        {settings && (
          <ReminderFields settings={settings} change={change} alarms={alarms} onAdded={listAlarms} />
        )}
      </section>

      <h3>Priorities</h3>
      <section className="card">
        {toggle('priorities_on', 'Use priorities')}
        {settings?.priorities_on && <PriorityFields settings={settings} change={change} alarms={alarms} />}
      </section>

      <h3>Sound</h3>
      <section className="card">{settings && <SoundFields settings={settings} change={change} />}</section>

      <h3>Finding a free time</h3>
      <section className="card">{settings && <SuggestionFields settings={settings} change={change} />}</section>

      <h3>Gemini (optional)</h3>
      <section className="card">
        <GeminiKey {...gemini} />
      </section>
    </main>
  )
}
