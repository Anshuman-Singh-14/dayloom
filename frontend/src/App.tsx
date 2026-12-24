import { useEffect, useState, type SubmitEvent } from 'react'
import { changeTask, editTask, listTasks, sendCommand, type NewTask, type Task } from './api.ts'
import { formatDue } from './formatDue.ts'
import { TaskRow } from './TaskRow.tsx'
import { TitleBar } from './TitleBar.tsx'

export default function App() {
  const [tasks, setTasks] = useState<Task[] | null>(null) // null until loaded
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [guess, setGuess] = useState<Task | null>(null) // a task to double-check
  const [deleted, setDeleted] = useState<Task | null>(null) // can still be undone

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
    if (!deleted) return
    const timer = setTimeout(() => setDeleted(null), 8000)
    return () => clearTimeout(timer)
  }, [deleted])

  async function change(task: Task, what: { done?: boolean; deleted?: boolean }) {
    setError('')
    setGuess(null)
    try {
      await changeTask(task.id, what)
      setDeleted(what.deleted ? task : null)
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
      setText('')
      if (!sure) setGuess(task)
      await reload()
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <TitleBar />
      <main>
        <form onSubmit={submit}>
          <input
            autoFocus
            aria-label="New task"
            placeholder="dbms lab tomorrow 4 pm, remind me 30 min before"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button disabled={saving || !text.trim()}>Add</button>
        </form>
        {error && <p role="alert">{error}</p>}
        {guess && (
          <p role="status">
            I had to guess. Is this right? {guess.title}, {formatDue(guess)}
          </p>
        )}
        {deleted && (
          <p role="status">
            Deleted “{deleted.title}”.{' '}
            <button className="undo" onClick={() => change(deleted, { deleted: false })}>
              Undo
            </button>
          </p>
        )}
        {planned?.length === 0 && <p className="empty">Nothing planned yet.</p>}
        <ul>{planned?.map(row)}</ul>
        {finished.length > 0 && (
          <details>
            <summary>Finished ({finished.length})</summary>
            <ul>{finished.map(row)}</ul>
          </details>
        )}
      </main>
    </>
  )
}
