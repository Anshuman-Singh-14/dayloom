import { Lily } from './Lily.tsx'

// pywebview adds this. The methods are WindowButtons in frame.py.
type WindowButtons = Record<'minimize' | 'toggle_maximize' | 'close', () => Promise<void>>
type WindowMethods = WindowButtons & { choose_folder: () => Promise<string | null> }
declare global {
  interface Window {
    pywebview?: { api: WindowMethods }
  }
}

const buttons: { action: keyof WindowButtons; label: string; icon: string }[] = [
  { action: 'minimize', label: 'Minimize', icon: 'M0 5h10' },
  { action: 'toggle_maximize', label: 'Maximize or restore', icon: 'M.5.5h9v9h-9z' },
  { action: 'close', label: 'Close to tray', icon: 'M0 0l10 10M10 0L0 10' },
]

type Props = { onHistory?: () => void; onSettings?: () => void }

/** History and Settings are left out during the first-run questions. */
export function TitleBar({ onHistory, onSettings }: Props) {
  return (
    <header>
      <Lily look="logo" className="logo" />
      <h1>Dayloom</h1>
      {onHistory && (
        <button className="quiet-button" onClick={onHistory}>
          History
        </button>
      )}
      {onSettings && (
        <button className="quiet-button" onClick={onSettings}>
          Settings
        </button>
      )}
      {buttons.map(({ action, label, icon }) => (
        <button
          key={action}
          className={`window-button ${action}`}
          aria-label={label}
          title={label}
          onClick={() => window.pywebview?.api[action]()}
        >
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <path d={icon} fill="none" stroke="currentColor" />
          </svg>
        </button>
      ))}
    </header>
  )
}
