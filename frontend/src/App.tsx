import { useEffect, useState, type SubmitEvent } from 'react'
import { addTask, listTasks, type Task } from './api.ts'
import { formatDue } from './formatDue.ts'

export default function App() {
  const [tasks, setTasks] = useState<Task[] | null>(null) // null until loaded
  const [text, setText] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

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
    try {
      await addTask(text)
      setText('')
      await reload()
    } catch (problem) {
      setError(`Couldn't save that. ${(problem as Error).message}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <main>
      <h1>Dayloom</h1>
      <form onSubmit={submit}>
        <input
          autoFocus
          aria-label="New task"
          placeholder="What do you need to do?"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <button disabled={saving || !text.trim()}>Add</button>
      </form>
      {error && <p role="alert">{error}</p>}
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
  )
}
