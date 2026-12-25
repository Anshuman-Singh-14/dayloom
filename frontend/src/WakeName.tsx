import { useState } from 'react'
import { changeWakeName, forgetRecordings, learnVoice, recordWakeName, type EarsStatus } from './api.ts'

type Props = { ears: EarsStatus; onChange: (ears: EarsStatus) => void }
type Step = 'closed' | 'naming' | 'recording'

/** Changes the name Dayloom listens for, by typing it or by saying it a few times. */
export function WakeName({ ears, onChange }: Props) {
  const [step, setStep] = useState<Step>('closed')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState('') // what it is doing
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function run(doing: string, work: () => Promise<void>) {
    setBusy(doing)
    setError('')
    setMessage('')
    try {
      await work()
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy('')
    }
  }

  const start = (name: string) =>
    run('One moment…', async () => {
      onChange(await forgetRecordings())
      setName(name)
      setStep('recording')
    })

  const save = () =>
    run('Learning the name… This takes about 15 seconds.', async () => {
      onChange(await changeWakeName(name))
      setStep('closed')
      setMessage('Done. If it misses you, teach it your voice too.')
    })

  const record = () =>
    run('Speak now…', async () => {
      const now = await recordWakeName()
      onChange(now)
      if (now.recorded < now.needed) return
      setBusy('Learning your voice… This can take half a minute.')
      const { recognised } = await learnVoice(name)
      setStep('closed')
      setMessage(`Done. It now recognises ${recognised} of your ${now.needed} recordings.`)
    })

  const spoken = name.trim() ? `“${name.trim()}”` : 'the new name'
  return (
    <>
      <div className="backup-row">
        <div>
          Name
          <small>
            “{ears.name}”{ears.knows_voice && ', in your voice'}
          </small>
        </div>
        {step === 'closed' && (
          <div className="buttons">
            <button className="quiet-button" disabled={!!busy} onClick={() => start(ears.name)}>
              Teach it my voice
            </button>
            <button
              className="quiet-button"
              onClick={() => {
                setName('')
                setMessage('')
                setError('')
                setStep('naming')
              }}
            >
              Change
            </button>
          </div>
        )}
      </div>
      {step === 'naming' && (
        <form
          className="wake-name"
          onSubmit={(event) => {
            event.preventDefault()
            save()
          }}
        >
          <p className="hint">
            Two words work best, like “Hey Max”. You can also leave this empty and record it: then Dayloom writes the
            name down itself.
          </p>
          <input
            autoFocus
            aria-label="New name"
            placeholder="New name"
            maxLength={40}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <div className="buttons">
            <button disabled={!!busy || !name.trim()}>Save</button>
            <button type="button" className="quiet-button" disabled={!!busy} onClick={() => start(name)}>
              Record it
            </button>
            <button type="button" className="quiet-button" disabled={!!busy} onClick={() => setStep('closed')}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {step === 'recording' && (
        <div className="wake-name">
          <p className="hint">
            Press Record and say {spoken} once. Do this {ears.needed} times, the way you normally say it: some close,
            some from further away. Recordings are only used to learn, and never saved.
          </p>
          <div className="buttons">
            <button disabled={!!busy} onClick={record}>
              Record {Math.min(ears.recorded + 1, ears.needed)} of {ears.needed}
            </button>
            <button
              className="quiet-button"
              disabled={!!busy}
              onClick={() => run('One moment…', async () => onChange(await forgetRecordings())).then(() => setStep('closed'))}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {(busy || message) && (
        <p className="hint" aria-live="polite">
          {busy || message}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  )
}
