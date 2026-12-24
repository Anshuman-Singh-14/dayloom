import { createContext, useContext } from 'react'
import type { Priority } from './api.ts'

/** The priorities to choose from. Empty while they are turned off. */
export const Priorities = createContext<Priority[]>([])

export function usePriority(id: string | null): Priority | undefined {
  return useContext(Priorities).find((priority) => priority.id === id)
}

/** The name with a dot in its colour, or nothing. */
export function PriorityMark({ id }: { id: string | null }) {
  const priority = usePriority(id)
  if (!priority) return null
  return (
    <span className="priority">
      <span style={{ background: priority.color }} />
      {priority.name}
    </span>
  )
}
