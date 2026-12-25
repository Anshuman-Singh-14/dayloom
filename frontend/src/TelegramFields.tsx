import { useEffect, useState, type SubmitEvent } from 'react'
import { connectTelegram, disconnectTelegram, getTelegram, type Settings, type TelegramStatus } from './api.ts'
import { Switch } from './Switch.tsx'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

/** Connects the user's own Telegram bot: first its key, then a code sent from their phone. */
export function TelegramFields({ settings, change }: Props) {
  const [status, setStatus] = useState<TelegramStatus | null>(null) // null until loaded
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (busy) return // an old answer could arrive after the new one
    let current = true
    const look = () => getTelegram().then((now) => current && setStatus(now), () => {}) // the next try may work
    look()
    const timer = setInterval(look, 2000) // notices when the code has arrived
    return () => {
      current = false
      clearInterval(timer)
    }
  }, [busy])

  async function run(work: () => Promise<TelegramStatus>) {
    setBusy(true)
    setError('')
    try {
      setStatus(await work())
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    await run(() => connectTelegram(key))
    setKey('')
  }

  if (!status) return null
  if (!status.bot) {
    return (
      <form className="gemini" onSubmit={submit}>
        <p>
          Add tasks from your phone by sending a message or a voice note, and see your tasks and reminders there too.
          It works while Dayloom is running on this PC. Telegram can read what is in a chat with a bot.
        </p>
        <ol>
          <li>
            In Telegram, open{' '}
            <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">
              @BotFather
            </a>{' '}
            and send <b>/newbot</b>.
          </li>
          <li>Choose any name, then a username that ends in “bot”.</li>
          <li>Copy the key it gives you and paste it here. It's stored encrypted on this PC.</li>
        </ol>
        <div>
          <input
            type="password"
            aria-label="Telegram bot key"
            placeholder="Telegram bot key"
            autoComplete="off"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <button disabled={busy || !key.trim()}>{busy ? 'Checking…' : 'Connect'}</button>
        </div>
        {error && <p role="alert">{error}</p>}
      </form>
    )
  }
  return (
    <>
      <div className="backup-row">
        <div>
          {status.code ? 'One more step' : 'Telegram is connected'}
          <small>@{status.bot}</small>
        </div>
        <button className="quiet-button" disabled={busy} onClick={() => run(disconnectTelegram)}>
          Remove
        </button>
      </div>
      {status.code ? (
        <div className="gemini">
          <p>
            Open @{status.bot} on your phone, press Start, and send it this code. It shows the bot that it's you, so
            it ignores everyone else.
          </p>
          <p className="code">{status.code}</p>
        </div>
      ) : (
        <Switch
          label="Send reminders to Telegram"
          on={settings.telegram_reminders}
          onChange={(telegram_reminders) => change({ telegram_reminders })}
        />
      )}
      {(error || status.problem) && <p role="alert">{error || status.problem}</p>}
    </>
  )
}
