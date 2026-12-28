---
name: try-app
description: Run the real lexifluent desktop app on a throwaway copy of the library, click through it and take screenshots. Use when asked to run, start, try or screenshot the app, or to confirm that a change works in the running app and not only in tests.
---

# Try the app

`sandbox.py` copies the library's catalogs and `drive.py` opens the real app on that copy. The user's catalogs are
only read, though SQLite may refresh its small `-shm` and `-wal` files beside them. In the copy, AI accounts, automatic
downloads and reminders are off. While the app runs, `drive.py` blocks internet access, other programs, the credential
store, sound and writes outside the copy.

Never start `lexifluent.pyw` on the real library for a trial: it prepares exercises by itself, which costs money, and
every click changes the user's learning history. Do not use `ai_profiles.save` to clear accounts either. It also deletes
their API keys from the system credential store.

## Steps

Pick a new folder outside the library, such as one in the scratchpad. Commands are for PowerShell at the project root.

```powershell
$py = ".\.venv\Scripts\python.exe"; $skill = ".claude\skills\try-app"; $sb = "<new folder>"
& $py "$skill\sandbox.py" make $sb
```

Add `--audio` for the sound quiz and dictation, which need the saved recordings. Those can exceed 1 GB, so check free
space first.

Start the app as a background task. It stops when the shell that owns it ends, so do not start it in a thread job.

```powershell
& $py "$skill\drive.py" $sb
```

Then send commands. Each one runs inside the app, and names it defines remain available to the next.

```powershell
'print(win().windowTitle()); print("\n".join(buttons())); print(shot("start"))' | & $py "$skill\sandbox.py" send $sb
```

Look at the screenshots, not only the text. When finished, quit through the app and delete the copy:

```powershell
'leave()' | & $py "$skill\sandbox.py" send $sb
& $py "$skill\sandbox.py" remove $sb
```

`app.log` in the copy holds console output, Qt messages, exceptions and everything that was blocked. Read it before
removing the copy. A normal quit leaves `[driver] exit 0` near the end.

## Commands

| Command | Use |
|---|---|
| `tab(i)` | Main tab: 0 library, 1 vocabulary, 2 practice, 3 exercise settings, 4 settings, 5 AI, 6 resources, 7 activity trace |
| `click(modes()[i])` | Open a practice mode, Progress or Activity from the sidebar |
| `reuse_rounds()` | Open the saved unfinished rounds instead of asking AI for newer ones |
| `page()`, `texts(root)`, `buttons(root)` | Read what is on screen |
| `click("text", root)`, `enter("text")` | Press a button, or type into the answer box |
| `query(sql, …)`, `db()` | Confirm what was saved |
| `switch_pair()` | Open the next language pair |
| `shot(name)` | Save a screenshot in `shots\` |

## Things to know

- A click happens after its command returns. Wait about a second, then read the page in the next command.
- A saved round can reopen on its last correction. Press Continue before typing the next answer.
- Button texts follow the interface language saved in the library.
- Without AI, many modes say that the round could not be prepared. That is expected. After opening Practice, call
  `reuse_rounds()`, and report that normal round loading was not tested.
- Written answers that need AI stay "waiting for correction".
- To tell a new fault from an old one, run the same steps in an older version: extract `git archive <tag>` into its own
  folder, copy this skill into it, and use a second sandbox.
- Say plainly what the block kept from being tested: AI, new speech, downloads and playback.
