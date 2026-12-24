type Props = { label: string; on: boolean; onChange: (on: boolean) => void }

/** An on/off setting with its name. */
export function Switch({ label, on, onChange }: Props) {
  return (
    <label>
      {label}
      <input type="checkbox" role="switch" checked={on} onChange={(event) => onChange(event.target.checked)} />
    </label>
  )
}
