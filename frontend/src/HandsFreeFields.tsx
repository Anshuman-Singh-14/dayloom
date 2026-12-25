import { useEffect, useState } from 'react'
import { downloadVoice, getEars, getVoice, type EarsStatus, type Settings, type VoiceStatus } from './api.ts'
import { Switch } from './Switch.tsx'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** Listening for "Hey Nozick", and the speech model it needs. */
export function HandsFreeFields({ settings, change }: Props) {
  const [ears, setEars] = useState<EarsStatus | null>(null) // null until loaded
  const [voice, setVoice] = useState<VoiceStatus | null>(null)
  const [error, setError] = useState('')
  const on = settings.hands_free

  useEffect(() => {
    if (!on) return
    const look = () => {
      getEars().then(setEars, () => {}) // the next try may work
      getVoice().then(setVoice, () => {})
    }
    look()
    const timer = setInterval(look, 1000)
    return () => clearInterval(timer)
  }, [on])

  const download = () => downloadVoice().catch((problem: Error) => setError(problem.message))

  return (
    <>
      <Switch label="Listen for “Hey Nozick”" on={on} onChange={(hands_free) => change({ hands_free })} />
      <p className="hint">
        Say “Hey Nozick, remind me about dbms lab in 30 minutes”, and the task is added. The microphone stays on while
        Dayloom is running. What it hears stays on this PC and is never saved.
      </p>
      {on && voice && !voice.ready && (
        <div className="backup-row">
          <div>
            {voice.downloading === null ? 'One more step' : `Getting voice ready… ${voice.downloading}%`}
            <small>To understand speech, Dayloom needs a one-time download of 646 MB.</small>
          </div>
          {voice.downloading === null && (
            <button className="quiet-button" onClick={download}>
              Download
            </button>
          )}
        </div>
      )}
      {on && ears?.listening && (
        <p className="hint" aria-live="polite">
          ● Listening now
        </p>
      )}
      {on && (error || voice?.error || ears?.problem) && <p role="alert">{error || voice?.error || ears?.problem}</p>}
    </>
  )
}
