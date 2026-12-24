import type { Voice } from './useVoice.ts'

export function VoiceButton({ state, press }: Voice) {
  const listening = state === 'listening'
  const label = listening ? 'Stop and write it down' : 'Speak a task'
  return (
    <button
      type="button"
      className="microphone"
      aria-label={label}
      title={label}
      aria-pressed={listening}
      disabled={state === 'thinking' || state === 'downloading'}
      onClick={press}
    >
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <rect x="5.5" y="1" width="5" height="8.5" rx="2.5" fill="currentColor" />
        <path d="M3 7.5a5 5 0 0 0 10 0M8 12.5V15" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
    </button>
  )
}

/** Says what the microphone is doing, below the text box. */
export function VoiceNotice({ state, percent, error, download, cancel }: Voice) {
  if (error) return <p role="alert">{error}</p>
  if (state === 'listening') return <p role="status">Listening… Press the microphone again when you're done.</p>
  if (state === 'thinking') return <p role="status">Writing it down…</p>
  if (state === 'downloading') return <p role="status">Getting voice ready… {percent}%. You can keep using Dayloom.</p>
  if (state === 'asking') {
    return (
      <div role="status">
        To understand speech, Dayloom needs a one-time download of 646 MB. After that it works offline, and your voice
        never leaves this PC. It understands English.
        <div>
          <button onClick={download}>Download</button>
          <button className="quiet-button" onClick={cancel}>
            Not now
          </button>
        </div>
      </div>
    )
  }
  return null
}
