// The parts of the backend's Task model that the page uses.
export type Task = {
  id: string
  title: string
  due_at: string | null
  has_time: boolean
}

// sure is false when Dayloom had to guess part of the sentence.
export type CommandResult = { task: Task; sure: boolean }

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options)
  const body = await response.json().catch(() => null)
  if (response.ok) return body
  // The backend explains problems with a sentence in "detail".
  const reason = typeof body?.detail === 'string' ? body.detail : `Error ${response.status}`
  throw new Error(reason)
}

export function listTasks(): Promise<Task[]> {
  return request('/api/tasks')
}

export function sendCommand(text: string): Promise<CommandResult> {
  return request('/api/commands', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
}
