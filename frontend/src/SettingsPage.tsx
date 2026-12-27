import { AppearanceFields } from './AppearanceFields.tsx'
import { BackupFields } from './BackupFields.tsx'
import { GeminiKey } from './GeminiKey.tsx'
import { HandsFreeFields } from './HandsFreeFields.tsx'
import { PriorityFields } from './PriorityFields.tsx'
import { ReminderFields } from './ReminderFields.tsx'
import { SoundFields } from './SoundFields.tsx'
import { SuggestionFields } from './SuggestionFields.tsx'
import { Switch } from './Switch.tsx'
import { TelegramFields } from './TelegramFields.tsx'
import { useAlarms } from './useAlarms.ts'
import { useGemini } from './useGemini.ts'
import type { SettingsState } from './useSettings.ts'

type Props = SettingsState & { onBack: () => void }

/** A whole page, shown instead of the tasks. Every change is saved as it is made. */
export function SettingsPage({ settings, change, error, onBack }: Props) {
  const gemini = useGemini()
  const { alarms, listAlarms } = useAlarms()
  const fields = settings && { settings, change } // null until loaded

  return (
    <main className="settings">
      <button className="quiet-button back" autoFocus onClick={onBack}>
        ← Back to tasks
      </button>
      <h2>Settings</h2>
      {error && <p role="alert">{error}</p>}
      {fields && (
        <>
          <h3>General</h3>
          <section className="card">
            <Switch
              label="Start with Windows"
              on={fields.settings.start_with_windows}
              onChange={(start_with_windows) => change({ start_with_windows })}
            />
            <Switch
              label="Check for updates every week"
              on={fields.settings.check_updates}
              onChange={(check_updates) => change({ check_updates })}
            />
            <p className="hint">Asks GitHub for the newest version number. You decide when to download it.</p>
          </section>

          <h3>Appearance</h3>
          <section className="card">
            <AppearanceFields {...fields} />
          </section>

          <h3>Reminders</h3>
          <section className="card">
            <ReminderFields {...fields} alarms={alarms} onAdded={listAlarms} />
          </section>

          <h3>Priorities</h3>
          <section className="card">
            <Switch
              label="Use priorities"
              on={fields.settings.priorities_on}
              onChange={(priorities_on) => change({ priorities_on })}
            />
            {fields.settings.priorities_on && <PriorityFields {...fields} alarms={alarms} />}
          </section>

          <h3>Hands-free</h3>
          <section className="card">
            <HandsFreeFields {...fields} />
          </section>

          <h3>Sound</h3>
          <section className="card">
            <SoundFields {...fields} />
          </section>

          <h3>Finding a free time</h3>
          <section className="card">
            <SuggestionFields {...fields} />
          </section>

          <h3>Telegram (optional)</h3>
          <section className="card">
            <TelegramFields {...fields} />
          </section>

          <h3>Backup</h3>
          <section className="card">
            <BackupFields {...fields} />
          </section>
        </>
      )}

      <h3>Gemini (optional)</h3>
      <section className="card">
        <GeminiKey {...gemini} />
      </section>
    </main>
  )
}
