// The parts of the backend's Task model that the page uses.
export type Task = {
  id: string
  title: string
  due_at: string | null
  has_time: boolean
  duration_min: number | null
  repeat_days: number[] // 0 is Monday; empty if it doesn't repeat
  done_at: string | null
  reminders: { offset_min: number }[]
}

// What the backend's NewTask model accepts.
export type NewTask = Pick<Task, 'title' | 'due_at' | 'has_time' | 'duration_min' | 'repeat_days'> & {
  reminder_offsets_min: number[]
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

function send<T>(method: string, path: string, body: unknown): Promise<T> {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

// transparency and tint go from 0 to 100, and hours from 0 to 24.
export type Settings = {
  start_with_windows: boolean
  translucent: boolean
  transparency: number
  tint: number
  suggest_from_hour: number
  suggest_until_hour: number
  usual_length_min: number
  setup_done: boolean
}

export function getSettings(): Promise<Settings> {
  return request('/api/settings')
}

export function saveSettings(settings: Settings): Promise<Settings> {
  return send('PUT', '/api/settings', settings)
}

export type GeminiStatus = { connected: boolean }

export function getGemini(): Promise<GeminiStatus> {
  return request('/api/gemini')
}

export function connectGemini(key: string): Promise<GeminiStatus> {
  return send('PUT', '/api/gemini', { key })
}

export function disconnectGemini(): Promise<GeminiStatus> {
  return request('/api/gemini', { method: 'DELETE' })
}

// downloading is a percentage, or null when nothing is being downloaded.
export type VoiceStatus = { ready: boolean; downloading: number | null; error: string | null }

export function getVoice(): Promise<VoiceStatus> {
  return request('/api/voice')
}

export function downloadVoice(): Promise<VoiceStatus> {
  return request('/api/voice/download', { method: 'POST' })
}

export function startListening(): Promise<void> {
  return request('/api/voice/start', { method: 'POST' })
}

export function stopListening(): Promise<{ text: string }> {
  return request('/api/voice/stop', { method: 'POST' })
}

export function listTasks(): Promise<Task[]> {
  return request('/api/tasks')
}

export function sendCommand(text: string): Promise<CommandResult> {
  return send('POST', '/api/commands', { text })
}

export function editTask(id: string, edited: NewTask): Promise<Task> {
  return send('PUT', `/api/tasks/${id}`, edited)
}

// start is null when there is no free time.
export type Suggestion = { start: string | null; duration_min: number }

export function suggestTime(id: string, after?: string): Promise<Suggestion> {
  const query = after ? `?after=${encodeURIComponent(after)}` : ''
  return request(`/api/tasks/${id}/suggestion${query}`)
}

export function scheduleTask(id: string, start: string): Promise<Task> {
  return send('POST', `/api/tasks/${id}/schedule`, { start })
}

export function changeTask(id: string, change: { done?: boolean; deleted?: boolean }): Promise<void> {
  return send('PATCH', `/api/tasks/${id}`, change)
}
