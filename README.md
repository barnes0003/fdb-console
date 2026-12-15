# fdb-console

One page that shows where all your [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) requests stand, and which ones need you next.

![The dashboard, with made-up companies](assets/screenshot.png)

f-ck_data_brokers writes and tracks the deletion requests. fdb-console reads what it recorded and turns it into a dashboard you open in your browser. It is a separate, unofficial companion, and you need that tool set up first.

## Good to know first

- **It only reads the tool's data.** It never changes `state.json`.
- **The page runs nothing.** Its buttons copy a command, and you paste it into PowerShell yourself.
- **The page is a snapshot.** Run the command again to refresh it.
- **The finished page holds your real data**, such as which companies you wrote to. It is saved in your user folder, not here. Don't share it.
- It is made for Windows and PowerShell. It needs Python 3.8 or newer and nothing else.

## Use it

Run these from the folder you cloned this into.

Build the dashboard and open it:

```powershell
python fdb_console.py
```

The first time, it asks where `fuck_data_brokers.py` is, so the copy buttons can use its full path. It remembers the answer.

Add a note to a request, then rebuild the page:

```powershell
python fdb_console.py note req-1a2b3c4d "they sent a removal link"
```

The page can write that command for you: click a company, type the note and press "Copy note command". Characters that PowerShell can misread appear as codes such as `%27`, and turn back into normal text when the note is saved.

Build without opening the page, for example on a schedule:

```powershell
python fdb_console.py --no-open
```

## What's on the page

- **Totals**, and how many brokers you haven't written to yet.
- **Needs you:** what to do next, grouped by the kind of work.
- **All requests:** sort, search, or filter by stage. Click a company for its history and your notes.

Under each company is your reference for that request (`req-...`). "Their number" is the broker's own case number, and stays blank until a reply gives one.

## Where your files are

Everything is in `%USERPROFILE%\.fdb-console\`:

| File | What it is |
|---|---|
| `notes.json` | Your notes. The only file here worth backing up. |
| `settings.json` | Where the tool is. Delete it to be asked again. |
| `dashboard.html` | The page. It is replaced on every build. |

The tool's data is read from `%USERPROFILE%\.fuck_data_brokers\`, or from the folder in `FDB_HOME` if you set that.

## If the tool changes

fdb-console doesn't use the tool's code, so updating the tool shouldn't break it. A stage it doesn't know appears under its raw name, marked "new stage". The stage names, commands and waiting times it knows are in `fdbc/rows.py`.

## Run the tests

```powershell
python -m unittest
```

They use made-up data and temporary folders, never your real files. One of them fails if something that looks personal is about to be added to this repository.

## License

[MIT](LICENSE)
