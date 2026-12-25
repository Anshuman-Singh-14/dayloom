import { useState } from 'react'
import type { NewTask, Task } from './api.ts'
import { EditTask } from './EditTask.tsx'
import { FindTime } from './FindTime.tsx'
import { formatDue } from './formatDue.ts'
import { PriorityMark } from './Priority.tsx'

type Props = {
  task: Task
  onDone: (done: boolean) => void
  onDelete: () => void
  onEdit: (edited: NewTask) => Promise<void>
  onBooked: () => Promise<void>
}

export function TaskRow({ task, onDone, onDelete, onEdit, onBooked }: Props) {
  const [editing, setEditing] = useState(false)
  const [finding, setFinding] = useState(false)
  const done = task.done_at !== null

  if (editing) {
    return (
      <li>
        <EditTask task={task} onSave={onEdit} onClose={() => setEditing(false)} />
      </li>
    )
  }
  if (finding) {
    return (
      <li>
        <FindTime task={task} onBooked={onBooked} onClose={() => setFinding(false)} />
      </li>
    )
  }
  return (
    <li className={done ? 'done' : undefined}>
      <input
        type="checkbox"
        title="Mark as done"
        aria-label={`Finished: ${task.title}`}
        checked={done}
        onChange={(event) => onDone(event.target.checked)}
      />
      {done ? (
        <span className="title">{task.title}</span>
      ) : (
        <button className="title" title="Edit" onClick={() => setEditing(true)}>
          {task.title}
        </button>
      )}
      <PriorityMark id={task.priority} />
      {!done && !task.has_time && task.repeat_days.length === 0 && (
        <button className="undo" onClick={() => setFinding(true)}>
          Find a time
        </button>
      )}
      <span className="due">{formatDue(task)}</span>
      <button className="delete" aria-label={`Delete ${task.title}`} title="Delete" onClick={onDelete}>
        <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
          <path d="M0 0l10 10M10 0L0 10" stroke="currentColor" />
        </svg>
      </button>
    </li>
  )
}
