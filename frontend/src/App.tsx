import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import { changeTask, editTask, listTasks, sendCommand, type NewTask, type Task } from './api.ts'
import { Calendar } from './Calendar.tsx'
import { UsualReminder } from './EditTask.tsx'
import { formatDue } from './formatDue.ts'
import { HistoryPage } from './HistoryPage.tsx'
import { Lily } from './Lily.tsx'
import { Priorities } from './Priority.tsx'
import { SettingsPage } from './SettingsPage.tsx'
import { Setup } from './Setup.tsx'
import { TaskRow } from './TaskRow.tsx'
import { TitleBar } from './TitleBar.tsx'
import { useSettings } from './useSettings.ts'
import { useVoice } from './useVoice.ts'
import { VoiceButton, VoiceNotice } from './Voice.tsx'

const views = [
  ['list', 'List'],
  ['day', 'Day'],
  ['week', 'Week'],
] as const

export default function App() {
  const settings = useSettings()
  const box = useRef<HTMLInputElement>(null)
  const voice = useVoice((heard) => {
    // Only fill in the box, so the words can be checked before anything is added.
    setText((typed) => `${typed} ${heard}`.trim())
    box.current?.focus()
  })
  const [page, setPage] = useState<'tasks' | 'history' | 'settings'>('tasks')
  const [view, setView] = useState<'list' | 'day' | 'week'>('list')
  const [tasks, setTasks] = useState<Task[] | null>(null) // null until loaded
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [guess, setGuess] = useState<Task | null>(null) // a task to double-check
  const [undo, setUndo] = useState<{ task: Task; what: 'done' | 'deleted' } | null>(null) // the last change

  async function reload() {
    setTasks(await listTasks())
  }

  useEffect(() => {
    reload().catch((problem) => setError(`Couldn't load your tasks. ${problem.message}`))
  }, [])

  // A popup's Done button changes tasks too, so look again every few seconds.
  useEffect(() => {
    const timer = setInterval(() => reload().catch(() => {}), 5000) // the next try may work
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    if (!undo) return
    const timer = setTimeout(() => setUndo(null), 8000)
    return () => clearTimeout(timer)
  }, [undo])

  async function change(task: Task, what: { done?: boolean; deleted?: boolean }) {
    setError('')
    setGuess(null)
    try {
      await changeTask(task.id, what)
      setUndo(what.deleted ? { task, what: 'deleted' } : what.done ? { task, what: 'done' } : null)
      await reload()
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  async function edit(task: Task, edited: NewTask) {
    await editTask(task.id, edited) // the edit form shows any problem
    setGuess(null)
    await reload()
  }

  const row = (task: Task) => (
    <TaskRow
      key={task.id}
      task={task}
      onDone={(done) => change(task, { done })}
      onDelete={() => change(task, { deleted: true })}
      onEdit={(edited) => edit(task, edited)}
      onBooked={reload}
    />
  )
  const planned = tasks?.filter((task) => !task.done_at)
  const finished = tasks?.filter((task) => task.done_at) ?? []

  async function submit(event: SubmitEvent) {
    event.preventDefault() // a form normally reloads the page
    if (!text.trim() || saving) return
    setSaving(true)
    setError('')
    setGuess(null)
    try {
      const { task, sure } = await sendCommand(text)
      setText((now) => (now === text ? '' : now)) // the next task may already be half typed
      if (!sure) setGuess(task)
      await reload()
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setSaving(false)
    }
  }

  if (settings.settings?.setup_done === false) {
    return (
      <>
        <TitleBar />
        <main>
          <Setup settings={settings.settings} change={settings.change} error={settings.error} />
        </main>
      </>
    )
  }
  // Clicking the open page's button again goes back to the tasks.
  const open = (name: 'history' | 'settings') => () => setPage(page === name ? 'tasks' : name)
  const titleBar = <TitleBar onHistory={open('history')} onSettings={open('settings')} />
  if (page !== 'tasks') {
    const back = () => setPage('tasks')
    return (
      <>
        {titleBar}
        {page === 'history' ? <HistoryPage onBack={back} /> : <SettingsPage {...settings} onBack={back} />}
      </>
    )
  }
  const { priorities_on, priorities, usual_reminder_min } = settings.settings ?? {}
  return (
    <Priorities value={(priorities_on && priorities) || []}>
      <UsualReminder value={usual_reminder_min ?? null}>
        {titleBar}
        <main className={view === 'list' ? undefined : 'wide'}>
          <form onSubmit={submit}>
            <input
              ref={box}
              autoFocus
              aria-label="New task"
              placeholder="dbms lab tomorrow 4 pm, remind me 30 min before"
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
            <VoiceButton {...voice} />
            <button disabled={saving || !text.trim()}>Add</button>
          </form>
          <VoiceNotice {...voice} />
          <nav aria-label="View">
            {views.map(([name, label]) => (
              <button key={name} className="quiet-button" aria-pressed={view === name} onClick={() => setView(name)}>
                {label}
              </button>
            ))}
          </nav>
          {error && <p role="alert">{error}</p>}
          {guess && (
            <p role="status">
              I had to guess. Is this right? {guess.title}, {formatDue(guess)}
            </p>
          )}
          {undo && (
            <p role="status">
              {undo.what === 'done' ? 'Finished' : 'Deleted'} “{undo.task.title}”.{' '}
              <button className="undo" onClick={() => change(undo.task, { [undo.what]: false })}>
                Undo
              </button>
            </p>
          )}
          {view === 'list' ? (
            <>
              {planned?.length === 0 && (
                <p className="empty">
                  <Lily />
                  Nothing planned yet.
                </p>
              )}
              <ul>{planned?.map(row)}</ul>
              {finished.length > 0 && (
                <details>
                  <summary>Finished ({finished.length})</summary>
                  <ul>{finished.map(row)}</ul>
                </details>
              )}
            </>
          ) : (
            <Calendar tasks={tasks ?? []} view={view} onEdit={edit} />
          )}
        </main>
      </UsualReminder>
    </Priorities>
  )
}
