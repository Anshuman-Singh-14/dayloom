# Dayloom user guide

How to use each part of Dayloom. To install it, see the [README](../README.md#install-it). For how it
works inside, see the [project report](REPORT.md).

- [Adding and editing tasks](#adding-and-editing-tasks)
- [Settings](#settings)
- [Speaking a task](#speaking-a-task)
- [Hands-free: "Hey Nozick"](#hands-free-hey-nozick)
- [Habits](#habits)
- [Finding a free time](#finding-a-free-time)
- [Telegram (optional)](#telegram-optional)
- [Gemini (optional)](#gemini-optional)
- [History](#history)
- [Backups](#backups)
- [How reminders work](#how-reminders-work)

## Adding and editing tasks

Type a sentence such as "dbms lab tomorrow 4 pm, remind me 30 min before" and press **Add**. If
Dayloom had to guess something, it asks whether it got it right. Type "2 to 4 pm" for a task with a
start and an end.

Click a task to edit it, tick it when it's finished, or press × to delete it. A deleted task can be
brought back with Undo for a few seconds.

**Day** and **Week** show your tasks as a calendar. Click one to edit it. Tasks with a date but
no time are at the top of their day, and tasks without a date are only in the list. A task is
drawn from its due time, for as long as its duration, or 40 minutes if it's shorter or has none.

Closing the window hides it to the tray and reminders keep working. Click the tray icon to
open it again, or right-click it and choose Quit to stop. Only one copy can run at a time, so
starting Dayloom again shows the window of the copy that is running.

The first time it opens, Dayloom shows five short screens: the look, reminders, priorities, finding a
free time, and [Gemini](#gemini-optional). You can leave them at any point and change everything later.

### What you can write

| To say | Examples |
|---|---|
| A day | `today`, `friday`, `next monday`, `25 dec`, `5-1-2027`, `in 3 days` |
| A time | `4 pm`, `16:30`, `noon`, `half past 7`, `in 20 minutes` |
| A start and an end | `2 to 4 pm`, `from 9:30 to 11 am`, `for 2 hours` |
| A reminder | `remind me 30 min before`, `but remind me 5 min prior`, `meeting at 6:30 pm, remind me at 6:25`, `don't remind me` |
| A timer or alarm | `set a timer for 10 minutes`, `set an alarm for 6 am` |
| A repeat | `every monday`, `mon wed fri`, `daily`, `on weekdays` |
| A priority | `high priority` |

Dates are day first. Monthly repeats, "every other day" and "every 8 hours" aren't supported.

## Settings

Settings has these choices:

- **Check for updates every week** asks GitHub for the newest version number when Dayloom starts. If
  there is a newer one, a popup offers **Download**, which opens its page in your browser. Nothing is
  installed by itself, and nothing about you or your tasks is sent.
- **Start with Windows** opens Dayloom hidden in the tray when you sign in, so reminders work
  without opening it yourself. If you turn Dayloom off under Startup apps in Task Manager,
  that wins over this switch.
- **Translucent window** has sliders for blur, transparency and tint. It needs Windows 11.
  With blur at 0 the glass is clear. Windows only blurs by a fixed amount, so values in between
  mix the blurred picture with the sharp one.
- **Remind me about tasks with a time** adds a reminder when you don't mention one. Write
  "don't remind me" to leave it out for one task.
- **Alarm sound** is a 4 second jingle until you add your own sound, which can be any length.
  Dayloom keeps a copy in `%LOCALAPPDATA%\Dayloom\sounds`.
- **Keep reminders until I dismiss them** leaves the popup open after the sound has ended.
- **Use priorities** shows a priority on tasks, in the calendar and on popups. It starts with Low,
  Medium and High. You can rename, recolour, remove and add them, and give each its own sound.
  Choose one when you edit a task, or write "high priority" in the sentence. Turning priorities
  off only hides them.
- **Microphone** and **Speaker for reminders** follow Windows until you choose a device. If the
  chosen one isn't connected, the one Windows uses takes over.
- **Suggest from**, **Until** and **Usual task length** are used by [Find a time](#finding-a-free-time).

The choices are saved in `settings.json` next to the database.

## Speaking a task

Press the microphone next to the text box, say a task, and press it again. The words appear in
the box so you can check them. Nothing is added until you press **Add**.

- The first time, it asks to download a speech model (646 MB) to `%LOCALAPPDATA%\Dayloom\voice`.
  After that it works offline.
- Your voice stays on this PC, and recordings are never saved. The microphone is only on while the
  button is red, for a minute at most, unless you use Hands-free.
- It understands English only.
- The model uses about 850 MB of memory, so it's released after 5 minutes without use. The next
  time takes a few seconds longer.

The model is [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) by NVIDIA,
[converted to ONNX](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx) by istupakov and
used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Hands-free: "Hey Nozick"

Turn on **Settings > Hands-free**, then say "Hey Nozick, remind me about dbms lab in 30 minutes" in
one go, or pause after the name until **Listening…** appears. When you stop talking, the task is
added. A popup shows it for 15 seconds, with **Undo**.

![Nozick's popup after adding a task, with the fleur-de-lis and an Undo button](images/nozick.jpg)

- **To correct a task,** say "Nozick, edit" while its popup is showing, and then what should change:
  "at 6 pm", "tomorrow", "call it os lab" or "remind me 1 hour before". The rest stays the same. A
  sentence you begin before the popup goes away still counts.
- **To remove a task you didn't want,** say "Nozick, remove it" while its popup is showing. Later, say
  "Hey Nozick, remove the last task": that is the one you added last. A popup shows what was removed,
  with **Undo**.
- **If it misses you,** choose **Teach it my voice** and say the name 5 times. It writes down how the
  name sounds in your voice, and listens for that too. The recordings are then thrown away.
- **To use another name,** choose **Change** and type it, or record it 5 times. Two words work best,
  like "Hey Max". For a typed name, Windows' own voices say it silently to learn how it sounds.
- It's off until you turn it on, and the microphone is then on for as long as Dayloom is running.
  Windows shows its microphone symbol in the taskbar.
- Everything happens on this PC. Sound from before "Hey Nozick" is forgotten after 5 seconds, and
  nothing is saved. If you use Gemini, it may get the text of a sentence, as when you type it.
- It needs the same speech model as the microphone button, and takes about 6% of one processor core.
- It listens for 5 seconds after the name, and stops after a pause of 1.3 seconds.
- It can mishear, or wake up by mistake, for example because of a video. If that happens often, look at
  the name under **Settings > Hands-free**. An ordinary word like "music" is a bad one.

## Habits

Type a repeat, such as "gym every monday 7 am", "vitamins daily at 9 pm" or "stretch on weekdays
8 am". You can also pick the days when you edit a task.

- After midnight, a habit comes back on its next day, ready to tick off again.
- A day you ticked stays under Finished. A day you didn't is dropped, so they don't pile up.
- Editing a habit changes it from then on. Deleting it stops it.
- In the calendar, days it will come back on have a dashed border.
- A reminder can't be earlier than the midnight when the habit comes back, so a daily habit can't
  remind you a day before.

## Finding a free time

Tasks without a time have a **Find a time** button in the list. Dayloom suggests a free time, and
nothing is saved until you press **Use it**.

- It looks over the next two weeks, between the hours you chose (9 am to 9 pm at first). A task with a date stays on that date.
- It avoids every unfinished task that has a time, including the days a habit will come back on.
- A task without a length counts as your usual length (1 hour at first). Type "for 2 hours" or
  "2 to 4 pm" to set one.
- The time is checked again when you approve it, so it can't be booked twice.
- Habits don't get suggestions, because the time would have to be free on every day they repeat.

## Telegram (optional)

Add tasks from your phone with a message or a voice note, and get your reminders there too. It uses
your own bot, which is free:

1. In Telegram, send `/newbot` to [@BotFather](https://t.me/BotFather) and answer its two questions.
2. Paste the key it gives you under **Settings > Telegram**.
3. Open your new bot on your phone and send it the code Dayloom shows. Everyone else is ignored.

Then send something like "set a reminder for dbms lab in 30 minutes". The bot replies with the task
it added and an **Undo** button. Reminders have **Snooze** and **Done**, like the popup.

The PC and the chat stay the same:

- **Your tasks** are in one pinned message, sorted by day. It changes silently, within a few seconds
  of any change on the PC or the phone.
- **Reminders** show what happened to them. Finish, snooze, change or delete a task on the PC, and
  its reminder in the chat says so. Press a button in the chat, and the popup on the PC closes.

- It works while Dayloom is running on your PC. Telegram keeps messages for up to 24 hours, so ones
  sent while it was off are added later, and the pinned list stays as it was until then. "In 30
  minutes" counts from when you sent it.
- Voice notes are turned into text on your PC, need the speech model, and can be up to a minute long.
- Telegram can read messages sent to bots, so don't send anything secret. Your key is stored
  encrypted and isn't in the backups.

## Gemini (optional)

Dayloom understands sentences with its own rules, on this PC. If you add a key for Google's Gemini,
it also gets help when the rules aren't sure, e.g. "call mom in the evening" or "kal subah gym".
You always see what it understood, so you can correct it.

To use it, get a key from [Google AI Studio](https://aistudio.google.com/apikey) and paste it
under **Settings > Gemini**. **Remove key** turns it off again.

- **What is sent:** only sentences the rules aren't sure about, and the current date and time. That
  includes simple tasks without a date, such as "buy milk". Without a key, nothing is sent.
- **What Google does with it:** on the free plan, Google may use it to
  [improve its products](https://ai.google.dev/gemini-api/docs/pricing).
- **Your key** is encrypted by Windows for your account, in `%LOCALAPPDATA%\Dayloom\gemini.key`.
- If you're offline or over the free limit, the rules are used as before.
- If the rules are sure but wrong, Gemini isn't asked. Edit the task instead.

## History

**History**, next to Settings, shows everything that happened to your tasks: added, changed, reminded,
snoozed, finished, not done, deleted. Search by name, or pick a day.

- Entries are never changed or deleted. They're in the same database as the tasks.
- Each one keeps the details from that moment. A change shows both, such as "Due: 4 pm → 6 pm".
- After updating from 0.8.0 or older, it starts with what was known: when tasks were finished,
  deleted or reminded about.

## Backups

Once a day, Dayloom saves your tasks, history, settings and sounds as a zip file. It keeps the last
7 days. Under **Settings > Backup** you can choose the folder, back up now, or go back to a backup.

- At first they're in `%LOCALAPPDATA%\Dayloom\backups`. That helps after a mistake, but not if the PC
  breaks. For that, choose a folder that is also stored somewhere else, such as OneDrive or a USB
  drive. Anyone who can open that folder can read your tasks.
- Going back to a backup first saves what you have now, so it can be undone. History is only added
  to, and a reminder that already rang doesn't ring again.
- `history.csv` in the same folder has the whole history and opens in Excel. If it's open during a
  backup, it's updated the next time.
- Your Gemini key isn't included, because it only works on this PC. The speech model isn't either.

**On a new PC:** install Dayloom, choose the same folder, and pick a backup to go back to.

## How reminders work

- Reminders appear in Dayloom's own popup in the bottom right corner, with an alarm. It closes when
  the sound ends, but stays for at least 3 seconds. Closing it stops the sound. **Snooze** reminds
  you again in 10 minutes, and **Done** ticks the task off.
- The popup follows the same translucent, blur, transparency and tint settings as the main window.
- Popups don't use Windows notifications, so they also appear and ring during Do Not Disturb, and
  aren't kept in the notification centre.
- Tasks and reminders live in `%LOCALAPPDATA%\Dayloom\dayloom.db`. Set
  `DAYLOOM_DATA_DIR` to use another folder while developing.
- Every 5 seconds the app asks the database which reminders are due. No timers are kept
  in memory, so closing the app loses nothing.
- A reminder is marked as fired just before it is shown, so it can never fire twice. If
  the app crashes between the two, that reminder is lost.
- A reminder is marked as missed if it came due while the app was closed, or was noticed
  more than a minute late, e.g. after the laptop slept.
- Finished and deleted tasks don't remind you. Deleted tasks are only hidden, not erased,
  so Undo can work.
- Editing a task only replaces the reminders that changed, so fixing a typo never repeats one.
- If a reminder's time has already passed when you add the task, it fires straight away.
