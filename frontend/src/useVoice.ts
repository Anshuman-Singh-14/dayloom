import { useEffect, useState } from 'react'
import { downloadVoice, getVoice, startListening, stopListening } from './api.ts'

const LONGEST = 60_000 // the backend stops recording after a minute too

type State = 'off' | 'asking' | 'downloading' | 'listening' | 'thinking'

/** Records speech while it is on, then hands over the text. */
export function useVoice(onText: (text: string) => void) {
  const [state, setState] = useState<State>('off')
  const [percent, setPercent] = useState(0)
  const [error, setError] = useState('')

  async function run(work: () => Promise<void>) {
    setError('')
    try {
      await work()
    } catch (problem) {
      setError((problem as Error).message)
      setState('off')
    }
  }

  const finish = () =>
    run(async () => {
      setState('thinking')
      const { text } = await stopListening()
      if (text) onText(text)
      else setError("I didn't hear anything. Try again a little closer to the microphone.")
      setState('off')
    })

  const press = () =>
    run(async () => {
      if (state === 'listening') return finish()
      const { ready, downloading } = await getVoice()
      if (!ready) return setState(downloading === null ? 'asking' : 'downloading')
      await startListening()
      setState('listening')
    })

  const download = () =>
    run(async () => {
      await downloadVoice()
      setPercent(0)
      setState('downloading')
    })

  useEffect(() => {
    if (state === 'listening') {
      const timer = setTimeout(finish, LONGEST)
      return () => clearTimeout(timer)
    }
    if (state === 'downloading') {
      const timer = setInterval(
        () =>
          run(async () => {
            const voice = await getVoice()
            if (voice.error) throw new Error(voice.error)
            setPercent(voice.downloading ?? 100)
            if (voice.ready) setState('off')
          }),
        1000,
      )
      return () => clearInterval(timer)
    }
  }, [state])

  return { state, percent, error, press, download, cancel: () => setState('off') }
}

export type Voice = ReturnType<typeof useVoice>
