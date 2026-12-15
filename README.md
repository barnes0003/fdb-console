# fdb-console

One page that shows where all your [f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) requests stand, and which ones need you next.

![The dashboard, with made-up companies](assets/screenshot.png)

f-ck_data_brokers writes and tracks the deletion requests. fdb-console turns what it recorded into a dashboard, with buttons that run the tool for you. It is a separate, unofficial companion, and you need that tool set up first.

## Good to know first

- **It never sends email.** You read and send the letters yourself. The tool's `send` and `auto` commands can't be run from the page.
- **"Mark as sent" and "It demands ID" can't be undone.** The tool has no way back, so those buttons ask first.
- **It runs on your computer only.** Other devices can't reach it, other websites can't press its buttons, and the page loads nothing from the internet. The tool it runs does go online for some jobs, such as reading a broker's form.
- **It never writes to the tool's data itself.** Only the tool changes `state.json`, through its own commands.
- **The page shows your real data**, such as which companies you wrote to. Take care with screenshots.
- It is made for Windows. It needs Python 3.8 or newer and nothing else.

## Set it up

Run this from the folder you cloned this into:

```powershell
python fdb_console.py icon
```

It asks where `fuck_data_brokers.py` is, remembers the answer, and puts an **fdb-console** icon on your desktop. If you move this folder later, run it again.

## Use it

1. Double-click the icon. The dashboard opens in your browser.
2. Press buttons. The page updates after each one.
3. Close the tab. The program behind it stops about 15 seconds later.

To open it without the icon, run `python fdb_console.py`.

## What's on the page

- **Totals**, and how many brokers you haven't written to yet. The buttons beside them write the next letters or forms, as many as you ask for.
- **Needs you:** what to do next, grouped by the kind of work.
- **All requests:** sort, search, or filter by stage. Click a company for its history, your notes and its own buttons.

| Button | What it does |
|---|---|
| Open send page, Open forms page | Opens the page the tool made, where your letters or forms are ready |
| Mark as sent | Records that you sent it. "Mark all as sent" does a whole group |
| Check the form | Shows what a broker's form asks for. It can take a while |
| It demands ID | Records that their form wants your ID, and says what to do instead |
| Write the reminders, See where to complain | Both do the same: write every reminder that is due, and say where to complain about the rest |
| Read this reply | Paste a broker's reply, and see how the tool reads it and what comes next |
| Save number | Keeps the broker's own case number |
| Save note, Delete | Your own notes on a request |

The tool's answers are shown in its own words, so they sometimes mention commands that a button here already covers.

Under each company is your reference for that request (`req-...`). "Their number" is the broker's own case number, and stays blank until a reply gives one or you add it.

## Where your files are

Everything is in `%USERPROFILE%\.fdb-console\`:

| File | What it is |
|---|---|
| `notes.json` | Your notes. The only file here worth backing up. |
| `settings.json` | Where the tool is. Delete it to be asked again. |
| `running.json` | Only there while the dashboard is open. |

The tool's data is read from `%USERPROFILE%\.fuck_data_brokers\`, or from the folder in `FDB_HOME` if you set that.

## If the tool changes

fdb-console runs the tool's commands but doesn't use its code. A stage it doesn't know appears under its raw name, marked "new stage". The stage names and waiting times it knows are in `fdbc/rows.py`, and the commands it runs are in `fdbc/actions.py`.

## Run the tests

```powershell
python -m unittest
```

They use made-up data and temporary folders, never your real files. Some run the real tool on a copy of the made-up data, and are skipped unless its folder, `f-ck_data_brokers`, is in the same place as the folder that holds this one. One test fails if something that looks personal is about to be added to this repository.

## License

[MIT](LICENSE)
