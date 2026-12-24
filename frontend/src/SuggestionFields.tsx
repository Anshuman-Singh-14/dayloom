import type { Settings } from './api.ts'
import { formatLength } from './editing.ts'
import { formatHour } from './formatDue.ts'

const hours = Array.from({ length: 25 }, (_, hour) => hour) // 24 is the midnight that ends the day
const lengths = [15, 30, 45, 60, 90, 120, 180]

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** How to suggest free times. Used in Settings and in the first-run questions. */
export function SuggestionFields({ settings, change }: Props) {
  const { suggest_from_hour: from, suggest_until_hour: until, usual_length_min: length } = settings
  const fields = [
    { name: 'suggest_from_hour', label: 'Suggest from', value: from, choices: hours.filter((h) => h < until), format: formatHour },
    { name: 'suggest_until_hour', label: 'Until', value: until, choices: hours.filter((h) => h > from), format: formatHour },
    { name: 'usual_length_min', label: 'Usual task length', value: length, choices: lengths, format: formatLength },
  ]
  return fields.map(({ name, label, value, choices, format }) => (
    <label key={name}>
      {label}
      <select value={value} onChange={(event) => change({ [name]: Number(event.target.value) })}>
        {choices.map((choice) => (
          <option key={choice} value={choice}>
            {format(choice)}
          </option>
        ))}
      </select>
    </label>
  ))
}
