import { useEffect, useState } from 'react'
import { getSoundDevices, type Settings, type SoundDevices } from './api.ts'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** Which microphone and speaker to use. */
export function SoundFields({ settings, change }: Props) {
  const [devices, setDevices] = useState<SoundDevices | null>(null) // null until loaded
  const [error, setError] = useState('')

  useEffect(() => {
    getSoundDevices().then(setDevices, () => setError("Couldn't list your sound devices."))
  }, [])

  const fields = [
    { name: 'microphone', label: 'Microphone', value: settings.microphone, choices: devices?.microphones },
    { name: 'speaker', label: 'Speaker for reminders', value: settings.speaker, choices: devices?.speakers },
  ]
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {fields.map(({ name, label, value, choices }) => (
        <label key={name}>
          {label}
          <select className="device" value={value} onChange={(event) => change({ [name]: event.target.value })}>
            <option value="">Same as Windows</option>
            {/* Keep an unplugged choice in the list, so it is used again once it is back. */}
            {value && !choices?.includes(value) && (
              <option value={value}>{choices ? `${value} (not connected)` : value}</option>
            )}
            {choices?.map((choice) => (
              <option key={choice}>{choice}</option>
            ))}
          </select>
        </label>
      ))}
    </>
  )
}
