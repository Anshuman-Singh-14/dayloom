import { useEffect, useState } from 'react'
import { getBackups, makeBackup, openBackups, restoreBackup, type Backups, type Settings } from './api.ts'
import { formatDay, formatTime } from './formatDue.ts'
import { Switch } from './Switch.tsx'

type Props = { settings: Settings; change: (part: Partial<Settings>) => void }

const describe = (at: string) => `${formatDay(at)}, ${formatTime(at)}`

/** Daily backups, where they go, and going back to one. */
export function BackupFields({ settings, change }: Props) {
  const [status, setStatus] = useState<Backups | null>(null) // null until loaded
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [chosen, setChosen] = useState('') // the backup to go back to
  const [sure, setSure] = useState(false)

  useEffect(() => {
    // Settings are saved a moment after a change, so look again to see the new folder.
    const look = () => getBackups().then(setStatus, () => {}) // the next try may work
    look()
    const timer = setInterval(look, 1000)
    return () => clearInterval(timer)
  }, [])

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function chooseFolder() {
    const folder = await window.pywebview?.api.choose_folder()
    if (folder) change({ backup_folder: folder })
  }

  const backups = status?.backups ?? []
  const last = backups.find((backup) => !backup.before_restore)
  const target = backups.find((backup) => backup.name === chosen)
  const problem = error || status?.problem

  return (
    <>
      <Switch label="Back up every day" on={settings.backups_on} onChange={(backups_on) => change({ backups_on })} />
      <div className="backup-row">
        <div>
          Folder
          <small>{status?.folder}</small>
          {!settings.backup_folder && (
            <small>This is on the same PC. Pick a OneDrive folder or a USB drive to be safe if the PC breaks.</small>
          )}
        </div>
        <button className="quiet-button" onClick={() => run(chooseFolder)}>
          Change
        </button>
      </div>
      <div className="backup-row">
        <div>
          Last backup
          <small>{last ? describe(last.made_at) : status && 'None yet'}</small>
        </div>
        <button
          className="quiet-button"
          disabled={busy}
          onClick={() => run(async () => setStatus(await makeBackup()))}
        >
          Back up now
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
      <div className="backup-row">
        <select
          aria-label="Backup to go back to"
          value={target ? chosen : ''}
          disabled={backups.length === 0}
          onChange={(event) => {
            setChosen(event.target.value)
            setSure(false)
          }}
        >
          <option value="">Go back to a backup…</option>
          {backups.map(({ name, made_at, before_restore }) => (
            <option key={name} value={name}>
              {describe(made_at)}
              {before_restore && ' (before going back)'}
            </option>
          ))}
        </select>
        <button className="quiet-button" disabled={!target || busy} onClick={() => setSure(true)}>
          Restore
        </button>
      </div>
      {sure && target && (
        <div className="sure" role="alertdialog" aria-label="Restore this backup?">
          <p>
            Your tasks and settings will be as they were on {describe(target.made_at)}. What you have now is saved
            first, so you can undo this. Your history is kept.
          </p>
          <button
            disabled={busy}
            onClick={() =>
              run(async () => {
                await restoreBackup(target.name)
                location.reload() // everything on the page may be different now
              })
            }
          >
            {busy ? 'Restoring…' : 'Restore it'}
          </button>
          <button className="quiet-button" autoFocus onClick={() => setSure(false)}>
            Cancel
          </button>
        </div>
      )}
      <div className="actions">
        <button className="quiet-button" onClick={() => run(openBackups)}>
          Open folder
        </button>
        <small>It also has history.csv, which opens in Excel.</small>
      </div>
    </>
  )
}
