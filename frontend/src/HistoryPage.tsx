import { useEffect, useState } from 'react'
import { getHistory, type History } from './api.ts'
import { formatDay, formatTime } from './formatDue.ts'

const PAGE = 100

/** A whole page with everything that ever happened to the tasks, newest first. */
export function HistoryPage({ onBack }: { onBack: () => void }) {
  const [search, setSearch] = useState('')
  const [day, setDay] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [history, setHistory] = useState<History | null>(null) // null until loaded
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true // an answer that arrives after the next question is ignored
    // Wait until the typing rests.
    const timer = setTimeout(() => {
      getHistory(search, day, limit).then(
        (found) => {
          if (!current) return
          setHistory(found)
          setError('')
        },
        (problem) => current && setError(`Couldn't load the history. ${problem.message}`),
      )
    }, 150)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [search, day, limit])

  const days = Object.entries(Object.groupBy(history?.entries ?? [], ({ at }) => formatDay(at)))

  return (
    <main className="history">
      <button className="quiet-button back" onClick={onBack}>
        ← Back to tasks
      </button>
      <h2>History</h2>
      <div className="filters">
        <input
          type="search"
          autoFocus
          aria-label="Search by task name"
          placeholder="Search by task name"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setLimit(PAGE)
          }}
        />
        <input
          type="date"
          aria-label="Only this day"
          value={day}
          onChange={(event) => {
            setDay(event.target.value)
            setLimit(PAGE)
          }}
        />
      </div>
      {error && <p role="alert">{error}</p>}
      {history && days.length === 0 && (
        <p className="empty">{search || day ? 'Nothing found.' : 'Nothing has happened yet.'}</p>
      )}
      {days.map(([name, entries]) => (
        <section key={name}>
          <h3>{name}</h3>
          <ul className="card">
            {entries!.map(({ id, at, action, title, details }) => (
              <li key={id}>
                <time dateTime={at}>{formatTime(at)}</time>
                <div>
                  <strong>{action}</strong> {title}
                  {details && <small>{details}</small>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {history?.more && (
        <button className="quiet-button more" onClick={() => setLimit(limit + PAGE)}>
          Show older
        </button>
      )}
    </main>
  )
}
