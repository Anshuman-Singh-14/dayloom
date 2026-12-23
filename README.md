# Dayloom

A personal planner for Windows, with an assistant called Nozick.

**Status:** skeleton. There is no app to run yet. The full plan is in
[docs/PLAN.md](docs/PLAN.md).

## How it fits together

| Repo | Job | Message format |
|---|---|---|
| [earshot](https://github.com/Anshuman-Singh-14/earshot) | Captures what you say (typed text for now) | `Utterance` |
| [switchboard](https://github.com/Anshuman-Singh-14/switchboard) | Turns text into an action | `ActionResult` |
| [pingpost](https://github.com/Anshuman-Singh-14/pingpost) | Sends notifications | `Message` |
| dayloom | The app that joins them | |

The three modules never import dayloom or each other. Dayloom pins each one to a
version tag on GitHub. Each module's README documents its format.

## Develop

Needs Python 3.12 or newer and git, in a virtual environment. Clone all four repos
side by side, then run these from the folder that contains them:

```
python -m pip install -e "./dayloom[dev]"
python -m pip install -e ./switchboard -e ./pingpost -e ./earshot
python -m pytest dayloom
```

The order matters. The first command downloads the pinned modules from GitHub; the
second replaces them with your local copies. If you reinstall dayloom later, run the
second command again.

## Licence

MIT
