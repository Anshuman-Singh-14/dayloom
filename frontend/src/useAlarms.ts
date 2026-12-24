import { useEffect, useState } from 'react'
import { getAlarms } from './api.ts'

/** The user's own sound files, and a way to look for new ones. */
export function useAlarms() {
  const [alarms, setAlarms] = useState<string[]>([])
  const listAlarms = async () => setAlarms(await getAlarms())

  useEffect(() => {
    listAlarms().catch(() => {}) // the jingle can still be chosen
  }, [])

  return { alarms, listAlarms }
}
