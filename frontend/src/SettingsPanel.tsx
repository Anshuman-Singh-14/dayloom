import { useState } from 'react'
import { SuggestionFields } from './SuggestionFields.tsx'
import type { SettingsState } from './useSettings.ts'

const switches = [
  { name: 'start_with_windows', label: 'Start with Windows' },
  { name: 'translucent', label: 'Translucent window' },
] as const

const sliders = [
  { name: 'transparency', label: 'Transparency' },
  { name: 'tint', label: 'Tint' },
] as const

export function SettingsPanel({ settings, change, error }: SettingsState) {
  const [open, setOpen] = useState(false)

  return (
    <div className="settings-corner">
      <button className="quiet-button" aria-expanded={open} onClick={() => setOpen(!open)}>
        Settings
      </button>
      {open && (
        <section className="settings" aria-label="Settings">
          {switches.map(({ name, label }) => (
            <label key={name}>
              {label}
              <input
                type="checkbox"
                role="switch"
                checked={settings?.[name] ?? false}
                disabled={!settings}
                onChange={(event) => change({ [name]: event.target.checked })}
              />
            </label>
          ))}
          {settings?.translucent &&
            sliders.map(({ name, label }) => (
              <label key={name} className="slider">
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
          {settings && <SuggestionFields settings={settings} change={change} />}
          {error && <p role="alert">{error}</p>}
        </section>
      )}
    </div>
  )
}
