// pywebview adds this. The methods are WindowButtons in frame.py.
type WindowButtons = Record<'minimize' | 'toggle_maximize' | 'close', () => Promise<void>>
declare global {
  interface Window {
    pywebview?: { api: WindowButtons }
  }
}

const buttons: { action: keyof WindowButtons; label: string; icon: string }[] = [
  { action: 'minimize', label: 'Minimize', icon: 'M0 5h10' },
  { action: 'toggle_maximize', label: 'Maximize or restore', icon: 'M.5.5h9v9h-9z' },
  { action: 'close', label: 'Close to tray', icon: 'M0 0l10 10M10 0L0 10' },
]

/** onSettings is left out during the first-run questions. */
export function TitleBar({ onSettings }: { onSettings?: () => void }) {
  return (
    <header>
      <svg className="logo" viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" rx="14" fill="#2a1248" />
        <path d="M14 37a18 18 0 0 1 36 0z" fill="#ff5fa8" />
        <path d="M10 40h44v5H10z" fill="#b26bff" />
      </svg>
      <h1>Dayloom</h1>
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
