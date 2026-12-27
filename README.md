<img src="docs/images/icon.png" width="96" alt="Dayloom's icon: a fleur-de-lis inside a thin ring">

# Dayloom

A personal planner for Windows, with an assistant called Nozick. Type or say
"dbms lab tomorrow 2 to 4 pm, remind me 30 min before", and Dayloom saves the task and reminds you
on time.

![The task list, with priorities, start and end times, and a repeating task](docs/images/list.jpg)

## What it does

- **Understands plain sentences:** dates, times, start and end, reminders, repeats and priorities.
  Its own rules do this on your PC, and it tells you when it had to guess.
- **Reminds you** with its own popup and alarm sound, with Snooze and Done. It keeps working from the
  tray.
- **Shows your week** in a calendar, brings habits back by itself, and finds a free time for tasks
  without one.
- **Listens:** press the microphone, or turn on "Hey Nozick" and don't touch anything. Speech becomes
  text on your PC.
- **Works from your phone** through your own Telegram bot (optional).
- **Keeps your data on your PC,** with a full history and daily backups. There is no account.

| The week | A reminder |
|---|---|
| ![The week view, with tasks as coloured blocks](docs/images/week.jpg) | ![A reminder popup with the buttons Snooze and Done](docs/images/popup.jpg) |

## Install it

Download `DayloomSetup.exe` from the [latest release](https://github.com/Anshuman-Singh-14/dayloom/releases/latest)
and open it. It needs 64-bit Windows 11. It installs Dayloom for your account only, so it doesn't
need an administrator, and adds it to the Start menu.

- **To update,** open the newer setup file. If Dayloom is running, it asks you to quit first.
- **To remove it,** use Installed apps in Windows Settings. Your tasks and settings stay in
  `%LOCALAPPDATA%\Dayloom`, so delete that folder too if you don't want them.
- `Dayloom.exe` is the same app without setup, if you'd rather not install anything.

Windows may warn that the publisher is unknown, because the files aren't signed. Errors are
written to `%LOCALAPPDATA%\Dayloom\dayloom.log`.

Next, read the [user guide](docs/GUIDE.md).

## Privacy

- Tasks, settings and backups are files on your PC. Recordings are never saved.
- The microphone is off, except while you record a task or if you turn on Hands-free.
- Nothing about you is sent anywhere unless you connect [Telegram](docs/GUIDE.md#telegram-optional) or
  [Gemini](docs/GUIDE.md#gemini-optional). The only other download is the speech model, after you ask
  for it.
- Once a week, when it starts, Dayloom asks GitHub for its newest version number. You can turn that off
  in Settings.

## How it fits together

| Repo | Job | Message format |
|---|---|---|
| [earshot](https://github.com/Anshuman-Singh-14/earshot) | Records speech and turns it into text | `Utterance` |
| [switchboard](https://github.com/Anshuman-Singh-14/switchboard) | Turns text into an action | `ActionResult` |
| [pingpost](https://github.com/Anshuman-Singh-14/pingpost) | Sends notifications | `Message` |
| [frostpane](https://github.com/Anshuman-Singh-14/frostpane) | Draws the glass window | None |
| dayloom | The app that joins them | |

The four modules never import dayloom or each other, so each can be used alone. Dayloom pins each
one to a version tag.

| Document | What is in it |
|---|---|
| [User guide](docs/GUIDE.md) | How to use every feature |
| [Project report](docs/REPORT.md) | How it works inside, with a diagram of each pipeline, the testing and the limits |
| [API](docs/API.md) | The requests other programs on your PC can make |
| [Plan](docs/PLAN.md) | The original plan and its 24 steps |

## Known limits

- English only, unless you connect Gemini. All times are Indian time.
- Tested on one Windows 11 PC so far. The files aren't signed.
- Monthly repeats and ranges of days ("10 to 12 jan") aren't supported.

## Develop

Needs Python 3.12 or newer and git. In the `dayloom` folder, make an environment and install Dayloom.
This downloads the four modules from their pinned tags:

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev,exe]"
python -m pytest
```

To work on a module together with Dayloom, use a second environment, so this one keeps the pinned
versions. Clone the repos side by side, install Dayloom there first, and then the module with
`pip install -e`.

Build the page once, and again whenever `frontend/` changes. This needs Node.js. It has its own tests:

```
cd frontend
npm install
npm run build
npm test
```

Then go back to the `dayloom` folder and start the app with `python -m dayloom`. Set
`DAYLOOM_DATA_DIR` to another folder first, so you don't use your real tasks.

To make `dist/Dayloom.exe`, build the page, then:

```
python build_exe.py
```

Then, to make `dist/DayloomSetup.exe` with [Inno Setup](https://jrsoftware.org/isinfo.php):

```
winget install JRSoftware.InnoSetup.7 --scope user
python build_installer.py
```

## Licence

[MIT](LICENSE). The speech model is NVIDIA's
[Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
