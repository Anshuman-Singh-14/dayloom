import { useState, type SubmitEvent } from 'react'
import type { GeminiState } from './useGemini.ts'

/** Connects or disconnects Gemini. Used in Settings and in the first-run questions. */
export function GeminiKey({ connected, busy, error, connect, disconnect }: GeminiState) {
  const [key, setKey] = useState('')

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    await connect(key)
    setKey('')
  }

  if (connected) {
    return (
      <div className="gemini connected">
        Gemini is connected
        <button className="quiet-button" disabled={busy} onClick={disconnect}>
          Remove key
        </button>
      </div>
    )
  }
  return (
    <form className="gemini" onSubmit={submit}>
      <p>
        Gemini helps with sentences Dayloom isn't sure about, like “call mom in the evening”. Those sentences, even
        simple ones like “buy milk”, are sent to Google. On its free plan, Google may use them to improve its products.
      </p>
      <p>
        <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
          Get a key from Google AI Studio
        </a>
        , then paste it here. It's stored encrypted on this PC.
      </p>
      <div>
        <input
          type="password"
          aria-label="Gemini key"
          placeholder="Gemini key"
          autoComplete="off"
          value={key}
          onChange={(event) => setKey(event.target.value)}
        />
        <button disabled={busy || !key.trim()}>{busy && key ? 'Checking…' : 'Connect'}</button>
      </div>
      {error && <p role="alert">{error}</p>}
    </form>
  )
}
