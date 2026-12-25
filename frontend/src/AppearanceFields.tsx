import type { CSSProperties } from 'react'
import type { Settings } from './api.ts'
import { Switch } from './Switch.tsx'

const sliders = [
  { name: 'blur', label: 'Blur' },
  { name: 'transparency', label: 'Transparency' },
  { name: 'tint', label: 'Tint' },
] as const

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** Solid or glass, and how the glass looks. */
export function AppearanceFields({ settings, change }: Props) {
  return (
    <>
      <Switch label="Translucent window" on={settings.translucent} onChange={(translucent) => change({ translucent })} />
      {settings.translucent &&
        sliders.map(({ name, label }) => (
          <label key={name}>
            {label}
            <output>{settings[name]}</output>
            <input
              type="range"
              min={0}
              max={100}
              value={settings[name]}
              style={{ '--value': settings[name] / 100 } as CSSProperties}
              onChange={(event) => change({ [name]: event.target.valueAsNumber })}
            />
          </label>
        ))}
    </>
  )
}
