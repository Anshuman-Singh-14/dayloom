# Dayloom API

The app's own page uses this API, and so can other programs on the same PC.

While the app runs, http://127.0.0.1:8765/docs lets you try the API in a browser.

| Request | What it does |
|---|---|
| `GET /api/tasks` | Lists tasks, soonest first |
| `POST /api/commands` | Understands a sentence, `{"text": "..."}`, and adds the task. `sure` is false when it had to guess |
| `POST /api/tasks` | Adds a task. The fields match switchboard's `ActionResult` |
| `PUT /api/tasks/{id}` | Replaces a task's details. Takes the same fields |
| `PATCH /api/tasks/{id}` | Ticks off or deletes a task with `{"done": true}` or `{"deleted": true}`. `false` undoes it |
| `GET /api/tasks/{id}/suggestion` | Suggests a free time. Add `?after=` with a time for a later one. Saves nothing |
| `POST /api/tasks/{id}/schedule` | Books an approved time, `{"start": "..."}`, or refuses if it's no longer free |
| `GET` or `PUT /api/settings` | Reads or changes the settings |
| `GET /api/gemini` | Says if Gemini is connected. The key can't be read back |
| `PUT /api/gemini` | Checks a key with Google and keeps it, `{"key": "..."}` |
| `DELETE /api/gemini` | Removes the key |
| `GET /api/voice` | Says if the speech model is ready, or how much is downloaded |
| `POST /api/voice/download` | Starts downloading the speech model |
| `POST /api/voice/start` | Turns the microphone on |
| `POST /api/voice/stop` | Turns it off and returns what was said, `{"text": "..."}`. Adds nothing |

The API listens on 127.0.0.1 only and refuses requests from other websites.
