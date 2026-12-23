import { useEffect, useState, type SubmitEvent } from 'react'
import { listTasks, sendCommand, type Task } from './api.ts'
import { formatDue } from './formatDue.ts'
import { TitleBar } from './TitleBar.tsx'

export default function App() {
  const [tasks, setTasks] = useState<Task[] | null>(null) // null until loaded
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [guess, setGuess] = useState<Task | null>(null) // a task to double-check

  async function reload() {
    setTasks(await listTasks())
  }

  useEffect(() => {
    reload().catch((problem) => setError(`Couldn't load your tasks. ${problem.message}`))
  }, [])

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
        {tasks?.length === 0 && <p className="empty">Nothing planned yet.</p>}
        <ul>
          {tasks?.map((task) => (
            <li key={task.id}>
              <span className="title">{task.title}</span>
              <span className="due">{formatDue(task)}</span>
            </li>
          ))}
        </ul>
      </main>
    </>
  )
}
