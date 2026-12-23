// The parts of the backend's Task model that the page uses.
export type Task = {
  id: string
  title: string
  due_at: string | null
  has_time: boolean
}

async function request<T>(options?: RequestInit): Promise<T> {
  const response = await fetch('/api/tasks', options)
  if (!response.ok) throw new Error(`Dayloom answered with error ${response.status}`)
  return response.json()
}

export function listTasks(): Promise<Task[]> {
  return request()
}

export function addTask(title: string): Promise<Task> {
  return request({
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
}
