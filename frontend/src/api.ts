// The parts of the backend's Task model that the page uses.
export type Task = {
  id: string
  title: string
  due_at: string | null
  has_time: boolean
  duration_min: number | null
  repeat_days: number[] // 0 is Monday; empty if it doesn't repeat
  priority: string | null // the id of a Priority in Settings
  done_at: string | null
  reminders: { offset_min: number }[]
}

// What the backend's NewTask model accepts.
export type NewTask = Pick<Task, 'title' | 'due_at' | 'has_time' | 'duration_min' | 'repeat_days' | 'priority'> & {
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

export type Priority = {
  id: string
  name: string
  color: string // like #ff0000
  alarm: string | null // null means the usual alarm sound, and empty means Dayloom's jingle
}

// blur, transparency and tint go from 0 to 100, and hours from 0 to 24.
export type Settings = {
  start_with_windows: boolean
  check_updates: boolean // once a week, when Dayloom starts
  translucent: boolean
  blur: number
  transparency: number
  tint: number
  microphone: string // empty means the one Windows uses
  speaker: string
  alarm: string // empty means Dayloom's jingle
  usual_reminder_min: number | null // null means no reminder
  keep_popups: boolean
  priorities_on: boolean
  priorities: Priority[]
  hands_free: boolean // listen for "Hey Nozick"
  telegram_reminders: boolean
  backups_on: boolean
  backup_folder: string // empty means next to the database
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

// action and details are already in words.
export type History = {
  entries: { id: string; at: string; action: string; title: string; details: string }[]
  more: boolean // there are older ones
}

/** day is like "2026-12-24", or empty for every day. */
export function getHistory(search: string, day: string, limit: number): Promise<History> {
  const query = new URLSearchParams({ search, limit: `${limit}`, ...(day && { day }) })
  return request(`/api/history?${query}`)
}

export type EarsStatus = {
  listening: boolean
  problem: string | null
  name: string // what it listens for
  knows_voice: boolean // it has learned how this user says it
  recorded: number // recordings made so far, of the ones it needs
  needed: number
}

export function changeWakeName(name: string): Promise<EarsStatus> {
  return send('PUT', '/api/ears/name', { name })
}

export function recordWakeName(): Promise<EarsStatus> {
  return request('/api/ears/recordings', { method: 'POST' })
}

export function forgetRecordings(): Promise<EarsStatus> {
  return request('/api/ears/recordings', { method: 'DELETE' })
}

/** Learns from the recordings. An empty name is filled in with what it hears. */
export function learnVoice(name: string): Promise<{ recognised: number }> {
  return send('POST', '/api/ears/learn', { name })
}

export function getEars(): Promise<EarsStatus> {
  return request('/api/ears')
}

export type TelegramStatus = {
  bot: string | null // its name, once there is a key
  code: string | null // what must still be sent to the bot
  problem: string | null
}

export function getTelegram(): Promise<TelegramStatus> {
  return request('/api/telegram')
}

export function connectTelegram(key: string): Promise<TelegramStatus> {
  return send('PUT', '/api/telegram', { key })
}

export function disconnectTelegram(): Promise<TelegramStatus> {
  return request('/api/telegram', { method: 'DELETE' })
}

export type Backups = {
  folder: string
  backups: { name: string; made_at: string; before_restore: boolean }[] // newest first
  problem: string | null // why the last daily backup failed
}

export function getBackups(): Promise<Backups> {
  return request('/api/backups')
}

export function makeBackup(): Promise<Backups> {
  return request('/api/backups', { method: 'POST' })
}

export function restoreBackup(name: string): Promise<void> {
  return send('POST', '/api/backups/restore', { name })
}

export function openBackups(): Promise<void> {
  return request('/api/backups/open', { method: 'POST' })
}

export type SoundDevices = { microphones: string[]; speakers: string[] }

export function getSoundDevices(): Promise<SoundDevices> {
  return request('/api/sound-devices')
}

export function getAlarms(): Promise<string[]> {
  return request('/api/alarms')
}

/** Returns the name it was saved under. */
export function addAlarm(file: File): Promise<string> {
  return request(`/api/alarms?name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file })
}

export type Popup = {
  id: string
  title: string
  body: string
  buttons: { label: string; value: string }[]
  priority: string | null
  nozick: 'listening' | 'speaking' | null // set when it's from the assistant, and not a reminder
}

export function getPopups(): Promise<Popup[]> {
  return request('/api/popups')
}

/** value is the clicked button's, or null for just closing it. */
export function answerPopup(id: string, value: string | null): Promise<void> {
  return send('POST', `/api/popups/${id}`, { value })
}

export function testPopup(priority?: string): Promise<void> {
  return request(`/api/popups/test${priority ? `?priority=${encodeURIComponent(priority)}` : ''}`, { method: 'POST' })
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
