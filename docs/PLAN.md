# Dayloom plan

You are building Dayloom, a personal planner for Windows with an assistant called Nozick. Eventually it will have a calendar, habits, voice wake word, WhatsApp sync and auto-scheduling. Right now we are building ONLY a walking skeleton.

## GOAL

I type "dbms lab tomorrow 4 pm, remind me 30 min before". It is parsed, saved, shown in the app window, and a Windows popup fires on time.

## HOW TO WORK

- Do one step at a time. After each step, run the tests, tell me how to check it myself, then STOP and wait for me to say "continue".
- Start with step 1 only.
- Check current library docs instead of relying on memory.
- If something here is wrong or won't work, tell me before changing the design.
- Keep code small and readable. No features beyond the current step.
- Explain things simply. I'm a CSE student and want to understand the code.

## ENVIRONMENT

- This is a Local session in the Claude desktop app, on Windows with PowerShell 5.1 and Node 26. I have the same folder open in VS Code for reading only.
- This folder is a workspace, NOT a git repo. Don't run git init here and don't use worktrees.
- Use the shared Python 3.12 venv: `.\.venv\Scripts\python.exe`. The system default is 3.15, so never use plain "python" or "py".

## GITHUB

- Use the gh CLI, already logged in as Anshuman-Singh-14 over HTTPS with repo and workflow scopes. No GitHub connector is needed.
- If git push asks for a login, stop and suggest "gh auth setup-git". Never ask me for a token or print one.
- Before creating repos, check that the four names are free on my account, show me the exact commands, and wait for my yes.
- That yes covers creating the repos and pushing step 1, including CI fixes. In later steps, show me a summary and ask before pushing. Never force-push or delete a repo.

## REPOS

Four folders here, each its own GitHub repo: public, MIT licence.

- switchboard: text in, action out. Generic core where apps register actions, plus an optional "planner" pack for tasks and reminders.
- pingpost: one send() function with swappable channels. Windows popup first.
- earshot: voice module. For now only its interface and a fake version that emits typed text. No audio.
- dayloom: the app. FastAPI, SQLite, React + Vite + TypeScript, pywebview, pystray.

## RULES

- switchboard, pingpost and earshot never import from dayloom or from each other.
- dayloom depends on them through GitHub URLs pinned to version tags, never bare package names, because those names may belong to others on PyPI.
- For local work, install dayloom first, then the three modules in editable mode so the local copies win.
- Never commit secrets, .env files, databases or personal data.

## MESSAGE FORMATS

Typed models, documented in each README.

- earshot emits: `{text, source, timestamp}`
- switchboard returns: `{action, title, due_at, has_time, reminder_offsets_min, duration_min, confidence, raw_text}`
- pingpost accepts: `{channel, title, body, buttons}`

## BEHAVIOUR

- Pass the current time and timezone into the parser so tests are repeatable.
- Store times in UTC. Display in Asia/Kolkata. Include the tzdata package.
- "at 4" with no am/pm: choose the next 4 o'clock between 07:00 and 22:00 and lower the confidence.
- "at least half an hour before" means a 30 minute reminder.
- A date with no time sets has_time to false.
- The database is the source of truth for reminders. Check for due ones every few seconds instead of holding timers in memory.
- A reminder missed while the app was closed fires once at next launch, marked as missed. No reminder fires twice.
- Use UUIDs, updated_at and deleted_at on records so sync can be added later.
- Store the database in `%LOCALAPPDATA%\Dayloom`.
- The API listens on 127.0.0.1 only and rejects requests from other origins.
- Closing the window hides it to the tray. Quit is in the tray menu. Only one copy can run.

## STEPS

1. Create the four repos with README, MIT licence, .gitignore, pyproject.toml, one real test each, and GitHub Actions CI (Windows runner for pingpost and dayloom). Tag the three modules v0.0.1. Save this whole plan as dayloom/docs/PLAN.md, and write a short CLAUDE.md in this workspace folder with the rules above. Done when CI passes on all four.
2. switchboard: add a task, with an optional reminder. Done when at least 20 varied sentences pass as tests.
3. pingpost: Windows popup. Done when a test command shows one.
4. dayloom backend: database, API, reminder checker. Done when a reminder survives a restart.
5. dayloom window: command box, task list, tray icon. Done when closing the window keeps it running.
6. Join everything and pin the new module versions. Done when the goal sentence works end to end.

Steps 1 to 6 are finished. These were added afterwards:

7. Manage tasks: edit, tick off, and delete with Undo. Done when a finished or deleted task's reminder no longer fires.
8. Dependable reminders: start with Windows (a switch in Settings), and Snooze and Done buttons on popups. Done when a reminder fires after a restart without opening Dayloom.
9. Calendar view: day and week. Done when the week shows correctly and clicking a task edits it.
10. Habits: repeating items. Done when a habit comes back by itself and can be ticked off each day.
11. Auto-scheduling: suggest a free time for tasks without one. Done when it never double-books and every suggestion needs approval.
12. Installer: a setup file with a Start menu entry. Done when it installs, updates and uninstalls without losing tasks.
13. Voice: press a button and say a task, understood on this PC. Done when the words land in the command box to check before adding. No wake word yet.
14. Gemini, optional: help with sentences the rules aren't sure about. Done when it can be connected in the first setup or later in Settings, and everything works without it.
15. Alarms: reminders by default, in Dayloom's own popup, with a jingle or the user's own sound. Done when the popup stays until the sound ends or it is dismissed.
16. Priorities: optional levels the user can add to, each with its own sound. Done when they can be turned off without losing anything.
17. First-time setup: short screens for the look, reminders, priorities, free time and Gemini. Done when every screen can be skipped and changed later in Settings.
18. History: a permanent record of every action, with a page to search it. Done when a task can be followed from start to end, even after it was edited or deleted.
19. Daily backups: the last 7, in a folder the user picks, with the whole history as a file. Done when restoring one brings the tasks back and loses no history.
20. Telegram, optional: add tasks from the phone with a message or a voice note, and get reminders there. Chosen over WhatsApp, which needs a second phone number and an online server. Done when only the user's own chat is listened to, and everything works without it.
21. Wake word: say "Hey Nozick" and then the task, without touching anything. This completes step 13. Done when it is off by default, listens only on this PC, and every added task can be undone.
22. The user's own wake word: change the name by typing or recording it, and learn how the user says it. Done when 5 recordings are enough, and none of them is saved.
23. Sync between the PC and Telegram: a pinned list with the open tasks, and reminders that match on both sides. Chosen over Google Calendar, an online database and an Android app. Done when a change on either side shows on the other within seconds, also after Dayloom was closed.
24. "Nozick, edit": correct a task by voice while the popup about it is showing. Done when only what is mentioned changes, and other talk is ignored.

## NOT NOW

Calendar view, first-run setup, settings panel, habits, auto-slotting, sync, WhatsApp, Gemini, real voice, installer.

---

Begin by checking the environment, then give me a short plan for step 1 and the repo commands. Don't create anything until I say yes.
