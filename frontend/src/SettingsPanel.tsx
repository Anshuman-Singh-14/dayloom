import { useEffect, useRef, useState } from 'react'
import { getSettings, saveSettings, type Settings } from './api.ts'

/** Hands the settings to index.css, which does the drawing. */
function show({ translucent, transparency, tint }: Settings) {
  const root = document.documentElement
  root.classList.toggle('translucent', translucent)
  root.style.setProperty('--transparency', `${transparency}%`)
  root.style.setProperty('--tint', `${tint / 100}`)
}

const switches = [
  { name: 'start_with_windows', label: 'Start with Windows' },
  { name: 'translucent', label: 'Translucent window' },
] as const

const sliders = [
  { name: 'transparency', label: 'Transparency' },
  { name: 'tint', label: 'Tint' },
] as const

export function SettingsPanel() {
  const [open, setOpen] = useState(false)
  const [settings, setSettings] = useState<Settings | null>(null) // null until loaded
  const [error, setError] = useState('')
  const saving = useRef<number>(undefined)

  useEffect(() => {
    getSettings().then(
      (loaded) => {
        setSettings(loaded)
        show(loaded)
      },
      () => setError("Couldn't load your settings."),
    )
  }, [])

  function change(part: Partial<Settings>) {
    if (!settings) return
    const next = { ...settings, ...part }
    setSettings(next)
    show(next)
    setError('')
    // A slider changes many times while it is dragged. Save once it rests.
    clearTimeout(saving.current)
    saving.current = window.setTimeout(() => {
      saveSettings(next).catch(() => setError("Couldn't save that setting."))
    }, 200)
  }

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
          {error && <p role="alert">{error}</p>}
        </section>
      )}
    </div>
  )
}
