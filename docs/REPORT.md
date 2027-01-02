# Dayloom project report

This report describes Dayloom 1.1: what it is for, how it is built, how each part works, how it was
tested, and what it can't do. To learn how to use it, read the [user guide](GUIDE.md).

1. [Summary](#1-summary)
2. [Goal and requirements](#2-goal-and-requirements)
3. [Architecture](#3-architecture)
4. [The pipelines](#4-the-pipelines)
5. [Data](#5-data)
6. [Security and privacy](#6-security-and-privacy)
7. [Design decisions](#7-design-decisions)
8. [Testing](#8-testing)
9. [Build and release](#9-build-and-release)
10. [Problems and what they taught](#10-problems-and-what-they-taught)
11. [Limits and future work](#11-limits-and-future-work)

## 1. Summary

Dayloom is a personal planner for Windows. You write or say a sentence, such as "dbms lab tomorrow 2
to 4 pm, remind me 30 min before", and it becomes a task with a date, a start, an end and a reminder.
The assistant is called Nozick.

Everything needed for that runs on the user's PC: understanding the sentence, turning speech into
text, the database and the reminders. Two optional services add to it. Telegram brings the planner to
the phone, and Google's Gemini helps with sentences the rules can't read.

The work started on 23 December 2026 with a small version that did one sentence from start to end.
Each later step added one feature to a program that already worked, in 11 releases before 1.0.

## 2. Goal and requirements

The first goal was one sentence working from start to end: typed, understood, saved, shown, and
reminded about on time. These rules shaped everything after it:

| Requirement | How it is met |
|---|---|
| A reminder must survive a restart | The database holds them, and no timers are kept in memory |
| No reminder fires twice | Finding and marking it happen in one database command |
| The user must be able to trust the result | Each result has a confidence, and the app says when it guessed |
| Private by default | No account. Nothing is sent unless the user connects a service |
| Parts can be reused | Four modules that know nothing about Dayloom |
| Mistakes can be undone | Undo, a permanent history, and daily backups |

## 3. Architecture

Dayloom is five Python packages, each in its own repository. The four modules never import Dayloom or
each other. Three of them share simple, typed messages. The fourth, frostpane, draws the glass window.

```mermaid
flowchart LR
    User((User)) -->|types or clicks| Page[React page]
    User -->|speaks| Earshot[earshot<br>speech to text]
    Phone[Telegram chat] <-->|messages| App
    Page <-->|HTTP on this PC| App[dayloom<br>FastAPI app]
    Frostpane[frostpane<br>glass window] --- Page
    Earshot -->|Utterance| App
    App -->|sentence and time| Switchboard[switchboard<br>text to action]
    Switchboard -->|ActionResult| App
    App <--> DB[(SQLite)]
    App -->|Message| Pingpost[pingpost<br>notifications]
    Pingpost --> Popup[Reminder popup]
```

| Message | Fields | Meaning |
|---|---|---|
| `Utterance` | text, source, timestamp | What was said, and when |
| `ActionResult` | title, due_at, has_time, reminder_offsets_min, duration_min, repeat_days, confidence and others | What the sentence means |
| `Message` | channel, title, body, buttons | What to show the user |

### What runs inside the app

Dayloom is one program with several threads. The window needs the main thread, so everything else runs
in the background.

| Part | Job | How often |
|---|---|---|
| Window and tray | Show the page. Closing it only hides it | – |
| Server | Answer the page's requests | On demand |
| Reminder checker | Find due reminders, bring back habits | Every 5 seconds |
| Backups | Make today's backup if there is none | Every minute |
| Telegram, two threads | Receive messages, and keep the chat up to date | Waits for messages, and looks for changes every 2 seconds |
| Hands-free | Listen for the wake word, if turned on | All the time |

### Technology

| Area | Used |
|---|---|
| Backend | Python 3.12, FastAPI, uvicorn, pydantic, SQLite |
| Page | React 19, TypeScript, Vite |
| Window | pywebview (Microsoft Edge WebView2), pystray for the tray icon |
| Speech | NVIDIA Parakeet TDT 0.6B v2 through onnx-asr, and sherpa-onnx for the wake word |
| Installer | PyInstaller and Inno Setup |
| Tests | pytest, Vitest, GitHub Actions |

## 4. The pipelines

### 4.1 From a sentence to a task

All ways to add a task end in the same function, `run_command` in
[commands.py](../src/dayloom/commands.py). So a typed sentence, a spoken one and a Telegram message are
understood in the same way.

```mermaid
flowchart TD
    A[Sentence] --> B[Take out the priority]
    B --> C[switchboard's rules]
    C --> D{Confidence<br>at least 0.9?}
    D -->|yes| G[Check the values]
    D -->|no| E{Gemini connected?}
    E -->|no| G
    E -->|yes| F[Ask Gemini<br>keep the rules' answer if it fails]
    F --> G
    G --> H[Add the usual reminder<br>if none was mentioned]
    H --> I[(Save)]
    I --> J[Show the task, and<br>say if it was a guess]
```

switchboard doesn't use machine learning. Each step looks for one kind of thing and cuts it out of the
sentence. **What is left at the end is the title.** For "dbms lab tomorrow 2 to 4 pm, remind me 30 min
before":

| Step | Finds | What is left |
|---|---|---|
| Reminder | 30 minutes before | dbms lab tomorrow 2 to 4 pm |
| Day | tomorrow | dbms lab 2 to 4 pm |
| Start and end | 14:00, for 120 minutes | dbms lab |
| Title | dbms lab | |

The confidence starts at 0.95 and is multiplied by 0.7 for each guess. "At 4" without am or pm is one
guess: it means the next 4 o'clock between 7 am and 10 pm. One guess gives 0.66, which is below 0.9, so
the app asks "I had to guess. Is this right?"

The current time is passed in rather than read from the clock. The same input therefore always gives
the same answer, which makes the rules easy to test.

### 4.2 From a saved reminder to a popup

```mermaid
flowchart TD
    A[Every 5 seconds] --> B["Mark due reminders as fired<br>and get them, in one UPDATE"]
    B --> C{Any?}
    C -->|no| A
    C -->|yes| D[Write it in the history]
    D --> E[pingpost sends the message]
    E --> F[Popup and alarm sound]
    D --> G[Telegram, if connected]
    F --> H{Answer}
    H -->|Snooze| I[Same reminder,<br>10 minutes later]
    H -->|Done| J[Task finished]
    H -->|none| K[Closes when the sound ends]
    I --> A
```

- **After a restart** nothing needs to be loaded, because the next check finds what is due.
- **A missed reminder** came due while the app was closed, or was noticed more than a minute late. It
  is shown once, with "Missed" in front.
- **Never twice:** a reminder is marked just before it is shown. If the app crashes between the two,
  that reminder is lost. The alternative was to risk showing it twice.

### 4.3 From speech to text

```mermaid
flowchart LR
    A[Press the<br>microphone] --> B[Record at<br>16,000 samples a second]
    B --> C[Press again]
    C --> D[Parakeet model<br>on this PC]
    D --> E[Numbers as digits:<br>five p.m. to 5 p.m.]
    E --> F[Words appear in<br>the text box]
    F --> G[User checks,<br>then presses Add]
```

The model is a 646 MB download, made only after the user agrees. Each file is checked against a known
SHA-256 value. It uses about 850 MB of memory, so it is released after 5 minutes without use.

### 4.4 Hands-free: "Hey Nozick"

A small model listens for the name, and the large one only runs after it was heard. That is why
listening all day takes about 6% of one processor core.

```mermaid
flowchart TD
    A[Microphone] --> B[Small wake word model]
    B -->|not the name| C[Forget sound<br>after 5 seconds]
    B -->|the name| D[Record until<br>1.3 seconds of quiet]
    D --> E[Large speech model]
    E --> F[Same steps as a typed sentence]
    F --> G[Popup: Added, with Undo<br>for 15 seconds]
    G -->|Nozick, edit at 6 pm| H[Change only what was said]
    H --> G
```

- **Another name** needs no training. The wake word model looks for a list of spellings, so a new name
  is only a new list.
- **Learning a voice** works the same way. The user says the name 5 times, and Dayloom adds the
  spellings the model heard. The recordings are then thrown away.
- **"Nozick, edit"** only works while the popup about the task is showing. Other talk is ignored.
- **"Hey Nozick, remove the last task"** works at any time. Only a whole sentence like that removes
  something, so "remove the old files tomorrow" is still a task.

### 4.5 Telegram

The PC asks Telegram for new messages, so nothing on the internet has to reach the PC, and no server is
needed.

```mermaid
sequenceDiagram
    participant P as Phone
    participant T as Telegram
    participant D as Dayloom on the PC
    D->>T: Any new messages? (waits up to 25 s)
    P->>T: dbms lab tomorrow 4 pm
    T->>D: The message
    D->>D: Understand and save the task
    D->>T: Added, with an Undo button
    T->>P: The reply
    Note over D: Every 2 seconds: has anything changed?
    D->>T: Update the pinned list and old reminders
    T->>P: The new list
```

- **Only the user:** anyone can write to a bot. Dayloom shows a code, and only the chat that sends it is
  listened to.
- **Same on both sides:** Dayloom works out what the chat should show, compares it with what it shows,
  and changes only the difference. It doesn't matter which side made the change.
- **Voice notes** are turned into text on the PC.
- **While the PC is off,** Telegram keeps messages for up to 24 hours. "In 30 minutes" counts from when
  the message was sent.

### 4.6 Habits

A habit is a task with days it repeats on. After midnight, Dayloom makes a new task for its next day
and moves the repeat to it. Because the repeat moves, a habit can't come back twice. A day that was
ticked off stays under Finished. A day that wasn't is dropped, and recorded as "Not done".

### 4.7 Finding a free time

Dayloom looks at every 15 minutes within the hours the user chose, for the next two weeks. The first
start where the whole task fits without touching another one is suggested. Days on which a habit will
come back count as taken. When the user accepts, the time is checked again behind a lock, so two tasks
can't get the same one.

### 4.8 Backups

```mermaid
flowchart LR
    A[Once a day] --> B[Copy the database<br>while it is in use]
    B --> C[Zip it with the<br>settings and sounds]
    C --> D[Test the zip]
    D --> E[Give it its real name]
    E --> F[Write history.csv]
    F --> G[Keep the last 7 days]
```

The file only gets its real name after it was tested, so a half-written one never counts as a backup.
Going back to a backup first saves the present state, keeps the whole history, and doesn't repeat
reminders that already rang.

## 5. Data

```mermaid
erDiagram
    TASKS ||--o{ REMINDERS : has
    TASKS ||--o{ HISTORY : "is recorded in"
    TASKS {
        text id PK
        text title
        text due_at "UTC"
        int has_time
        int duration_min
        text repeat_days "0 is Monday"
        text priority
        text updated_at
        text done_at
        text deleted_at
    }
    REMINDERS {
        text id PK
        text task_id FK
        text fire_at "UTC"
        int offset_min
        text fired_at
        int missed
        text updated_at
        text deleted_at
    }
    HISTORY {
        text id PK
        text at "UTC"
        text task_id
        text action
        text task "details then, as JSON"
        text before "details before a change"
    }
```

- **Times are saved in UTC** and shown in Indian time.
- **Nothing is erased.** Deleting sets `deleted_at`, which is what makes Undo possible.
- **History entries are only added.** Each one keeps the details from that moment, and is saved in the
  same transaction as the change it describes.
- **Older databases** get the missing columns when a newer version opens them.

Everything is in `%LOCALAPPDATA%\Dayloom`:

| File or folder | What it holds |
|---|---|
| `dayloom.db` | Tasks, reminders and history |
| `settings.json` | The user's choices |
| `sounds`, `backups`, `voice` | Alarm sounds, daily backups, the speech model |
| `gemini.key`, `telegram.key` | The keys, encrypted by Windows for this account |
| `dayloom.log` | Errors |

## 6. Security and privacy

| Risk | Protection |
|---|---|
| Another computer reaches the app | It listens on 127.0.0.1 only |
| A website in the user's browser calls the app | Requests from other origins are refused |
| Someone copies the key files | Windows encrypts them for this account (DPAPI). They aren't in the backups |
| A key ends up in a log | Addresses with keys are never logged, and a key can't be read back through the API |
| A stranger writes to the Telegram bot | Only the chat that sent the code is listened to |
| A download is damaged or replaced | The speech model's files are checked with SHA-256 |
| A crash while saving | Settings and keys are written to a new file, which then replaces the old one |

What leaves the PC:

- **GitHub:** once a week, a request for the newest version number, with nothing about the user in it.
  A switch in Settings turns it off.
- **Telegram,** if connected: the open tasks, reminders and replies. Telegram can read messages with bots.
- **Gemini,** if connected: only sentences the rules aren't sure about, with the current date and time. On the free
  plan, Google may use them to improve its products.

Programs that run under the same Windows account can use the local API and read the database. Dayloom
doesn't protect against those.

## 7. Design decisions

| Decision | Instead of | Why |
|---|---|---|
| Own rules for sentences | A language model for everything | Works offline and at once, can be tested, and knows when it guessed |
| The database as the source of reminders | A timer for each reminder | Nothing is lost when the app closes |
| An own popup | Windows notifications | A custom sound of any length, priorities, the same look, and it also rings during Do Not Disturb |
| Speech model on the PC | An online service | Private, free, and works offline |
| Telegram | WhatsApp | WhatsApp needs a second phone number and an online server |
| PC and Telegram kept the same | An Android app or an online database | No server or account to run |
| Suggested times need approval | Planning automatically | The user stays in control |
| Four separate modules | One large program | Each has one job, can be tested alone, and can be used elsewhere |

## 8. Testing

| Part | Automatic tests |
|---|---|
| dayloom | 354 |
| dayloom's page | 27 |
| switchboard | 182 |
| earshot | 28 |
| pingpost | 11 |
| frostpane | 22 |
| **Total** | **624** |

- **GitHub runs the tests** of each repository after every push. Dayloom's run on a clean Windows
  machine, with the modules' published versions.
- **Online services are replaced** by small local servers in the tests, so no real key or account is
  needed.
- **The finished files are tested before each release:** installing, updating from the version before
  with its data, and uninstalling without losing tasks.
- **A full review before 1.0** read nearly all of the code, tried about 110 everyday sentences and
  about 3,000 random ones, and used the app like a user would. It found 16 problems, which were fixed.

Not covered: the app has only been used on one PC, the speech features were checked with few voices,
and there is no automatic test that clicks through the real window.

## 9. Build and release

```mermaid
flowchart LR
    A[npm run build<br>makes the page] --> B[PyInstaller<br>Dayloom.exe]
    B --> C[Inno Setup<br>DayloomSetup.exe]
    C --> D[Test the exact files]
    D --> E[Push, and wait<br>for GitHub's tests]
    E --> F[Publish with<br>SHA-256 values]
```

Each module has its own version tags, and Dayloom names the exact ones it uses. An update to a module
therefore can't change Dayloom by surprise. The modules are installed from GitHub addresses, because
their names on PyPI may belong to someone else.

| Version | What it added |
|---|---|
| 0.1.0 | The first goal: one sentence from start to end, tray, glass look |
| 0.2.0 – 0.7.0 | Editing and Undo, start with Windows, Snooze and Done, calendar, habits, free times, installer |
| 0.8.0 | Voice, Gemini, own popups with alarm sounds, priorities |
| 0.9.0 | The full first-time setup, history, backups |
| 0.10.0 | Telegram |
| 0.11.0 | "Hey Nozick", other wake words, "Nozick, edit", sync with Telegram |
| 1.0.0 | Start and end times, timers and alarms, the fixes from the full review, this documentation |
| 1.1.0 | The fleur-de-lis: a new icon in every size, and a symbol for Nozick |
| 1.2.0 | A wake word without blind spots, a reminder time for one event, a weekly look for updates, the glass as its own module |
| 1.3.0 | "Nozick, remove the last task". It no longer wakes up at "hear the music" after learning "hey music", and one misheard word can't become the name |

## 10. Problems and what they taught

- **Silent mistakes are worse than errors.** "Gym mon wed fri" once became a task on Friday only, with
  no warning. It now repeats on all three days, and the app asks if that is right. When the rules can't
  be certain, saying so matters more than being right most of the time.
- **Test at every moment, not only once.** The wake word was sometimes missed, and it looked like the
  tray's fault. The model restarts its clock every 1.6 seconds in a silence, and a name said just then
  was lost. Saying it after silences of every length showed the pattern. Four overlapping listeners
  fixed it.
- **A small case can break the next day.** A habit added shortly before it was due kept wrong reminders
  on all later days. Late reminders are now saved with their real distance and only marked as fired.
- **Two threads can undo each other's work.** Disconnecting Telegram could be followed by another
  thread writing the key back. Saving and removing it now share a lock.
- **Saving a file isn't one action.** A power cut could leave half a settings file. Writing a new file
  and then swapping it is safe.
- **Windows picks the icon that fits.** The first icon file stopped at 64 pixels, so large views showed a
  tiny picture in an empty tile. The file now has seven sizes, and the small ones are a simpler drawing.
- **Speech is less exact than text.** The model may write "Edith" for "edit" or "knows it" for
  "Nozick". Comparing how similar the words are works better than expecting an exact match.

## 11. Limits and future work

**Limits**

- The rules understand English only. Gemini can help with other languages.
- All times are Indian time.
- Monthly repeats, "every other day", "every 8 hours" and ranges of days aren't supported.
- Telegram only works while the PC is on and Dayloom is running.
- A changed wake word isn't part of the backups.
- The files aren't signed, so Windows may warn about an unknown publisher.
- It has only been tested on one Windows 11 PC.

**Ideas for later**

- More kinds of repeats, and tasks that last several days
- Other time zones
- An Android app
- Signed files and automatic updates
