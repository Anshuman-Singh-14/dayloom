import { useEffect, useState } from 'react'
import { answerPopup, getPopups, getSettings, type Popup as Shown, type Priority } from './api.ts'
import { Lily } from './Lily.tsx'
import { Priorities, PriorityMark } from './Priority.tsx'
import { show } from './useSettings.ts'

/** The window in the corner of the screen. The backend opens and closes it. */
export function Popup() {
  const [popups, setPopups] = useState<Shown[]>([])
  const [priorities, setPriorities] = useState<Priority[]>([])

  useEffect(() => {
    const look = async () => {
      try {
        const settings = await getSettings() // again each time, to follow the sliders
        show(settings)
        setPriorities(settings.priorities_on ? settings.priorities : [])
        setPopups(await getPopups())
      } catch {
        // the next try may work
      }
    }
    look()
    const timer = setInterval(look, 500)
    return () => clearInterval(timer)
  }, [])

  function answer(popup: Shown, value: string | null) {
    setPopups(popups.filter((other) => other !== popup))
    answerPopup(popup.id, value).catch(() => {})
  }

  return (
    <Priorities value={priorities}>
      <div className="popups">
        {/* The newest is on top. The window grows upwards, so the others stay where they were. */}
        {[...popups].reverse().map((popup) => (
          <section key={popup.id} className={popup.nozick ? 'nozick' : undefined} aria-live="assertive">
            {popup.nozick && <Lily look={popup.nozick} />}
            <button className="quiet-button dismiss" aria-label="Dismiss" title="Dismiss" onClick={() => answer(popup, null)}>
              ×
            </button>
            <h2>{popup.title}</h2>
            <p>
              {popup.body}
              <PriorityMark id={popup.priority} />
            </p>
            <div className="answers">
              {popup.buttons.map(({ label, value }) => (
                <button key={value} onClick={() => answer(popup, value)}>
                  {label}
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>
    </Priorities>
  )
}
