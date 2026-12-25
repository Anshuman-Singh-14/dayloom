import { useEffect, useRef, useState } from 'react'
import { getSettings, saveSettings, type Settings } from './api.ts'

/** Hands the settings to index.css, which does the drawing. */
export function show({ translucent, transparency, tint }: Settings) {
  const root = document.documentElement
  root.classList.toggle('translucent', translucent)
  root.style.setProperty('--transparency', `${transparency}%`)
  root.style.setProperty('--tint', `${tint / 100}`)
}

/** Loads the settings, and saves them soon after each change. */
export function useSettings() {
  const [settings, setSettings] = useState<Settings | null>(null) // null until loaded
  const [error, setError] = useState('')
  const saving = useRef<number>(undefined)
  const latest = useRef<Settings | null>(null) // a slow task, like adding a sound, may still hold older ones

  useEffect(() => {
    getSettings().then(
      (loaded) => {
        latest.current = loaded
        setSettings(loaded)
        show(loaded)
      },
      () => setError("Couldn't load your settings."),
    )
  }, [])

  function change(part: Partial<Settings>) {
    if (!latest.current) return
    const next = { ...latest.current, ...part }
    latest.current = next
    setSettings(next)
    show(next)
    setError('')
    // A slider changes many times while it is dragged. Save once it rests.
    clearTimeout(saving.current)
    saving.current = window.setTimeout(() => {
      saveSettings(next).catch(() => setError("Couldn't save that setting."))
    }, 200)
  }

  return { settings, change, error }
}

export type SettingsState = ReturnType<typeof useSettings>
