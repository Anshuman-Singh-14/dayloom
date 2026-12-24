import { useEffect, useState } from 'react'
import { connectGemini, disconnectGemini, getGemini, type GeminiStatus } from './api.ts'

/** Whether Gemini is connected, and ways to change that. */
export function useGemini() {
  const [connected, setConnected] = useState<boolean | null>(null) // null until loaded
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run(work: () => Promise<GeminiStatus>) {
    setBusy(true)
    setError('')
    try {
      setConnected((await work()).connected)
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    run(getGemini)
  }, [])

  return {
    connected,
    busy,
    error,
    connect: (key: string) => run(() => connectGemini(key)),
    disconnect: () => run(disconnectGemini),
  }
}

export type GeminiState = ReturnType<typeof useGemini>
