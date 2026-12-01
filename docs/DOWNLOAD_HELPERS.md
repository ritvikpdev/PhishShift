# Helping with the PhishShift download (parts 2 and 3)

Thank you for helping. This guide is written for anyone; no programming knowledge is needed.

## What you are doing, in two sentences

The project needs a list of ordinary web pages from Common Crawl, a free public archive of the web.
Common Crawl only lets each internet connection download slowly, so the work is split over three
computers on **different internet connections**, and you run one third of it.

**Is it safe?** Yes. The program only contacts two public services (Common Crawl's index files and
the Tranco list of popular websites). It never opens or visits any website from the lists. Nothing
leaves your computer except the result files you upload yourself.

## What you need

- A computer (Mac, Windows or Linux) on **your own internet connection**: not the same Wi-Fi as
  Ritvik's computer, or the split does not help.
- About **5 GB** of free disk space.
- About **13 to 15 hours** of running time in total. It can be paused and resumed at any time.
- Your **part number** (2 or 3) from Ritvik, and access to the shared folder.

## Your crawls

| Part | Crawls (one result file each) | Snapshot months |
|---|---|---|
| 2 | `CC-MAIN-2025-43`, `CC-MAIN-2025-05`, `CC-MAIN-2026-34` | Oct 2025, Jan 2025, Aug 2026 |
| 3 | `CC-MAIN-2026-47`, `CC-MAIN-2025-18`, `CC-MAIN-2026-08` | Nov 2026, Apr 2025, Feb 2026 |

(Part 1, on Ritvik's computer, is `CC-MAIN-2024-42`, `CC-MAIN-2026-21`, `CC-MAIN-2025-30`.)

## Step 1: Install Python 3.15 and git (one time)

- **Python 3.15:** download it from [python.org/downloads](https://www.python.org/downloads/).
  On Windows, tick **"Add python.exe to PATH"** in the installer.
- **git:** Mac: it is offered automatically the first time you type `git` in Terminal. Windows:
  download it from [git-scm.com](https://git-scm.com/download/win) and keep the default options.

## Step 2: Get the code (one time)

Open **Terminal** (Mac/Linux) or **PowerShell** (Windows) and type, one line at a time:

```bash
git clone https://github.com/ritvikpdev/PhishShift.git
cd PhishShift
git checkout build
```

## Step 3: Set it up (one time, a few minutes)

Mac or Linux:
```bash
make venv
```
Windows:
```powershell
py -3.15 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Step 4: Put the two starter files in place

From the shared folder, download these two files (Ritvik uploads them once his first crawl is done):

| File | Size | Put it in (inside the `PhishShift` folder) |
|---|---|---|
| `CC-MAIN-2024-42.parquet` | about 7 MB | `data/interim/benign/urls/` |
| `panel.parquet` | about 60 KB | `data/interim/benign/` |

Create the folders first:

Mac or Linux: `mkdir -p data/interim/benign/urls`
Windows: `mkdir data\interim\benign\urls`

Then move each file into its folder. The first file tells the program which websites to look up;
the second is the list of websites, which lets the program check that you work from exactly the
same list as Ritvik. Everything else (Common Crawl's index files, the Tranco list) the program
downloads by itself.

## Step 5: Run your part

Replace `2` with your part number. Leave the window open and the computer plugged in.

Mac (the word `caffeinate` keeps the Mac awake while it runs):
```bash
caffeinate -i make fetch-part PART=2
```
Linux:
```bash
make fetch-part PART=2
```
Windows (first set *Settings > System > Power* so the PC never sleeps while plugged in):
```powershell
.venv\Scripts\python -m scripts.run_04_fetch_benign --part 2
```

You will see a stream of messages. Lines such as `retry 1/8 ... (HTTP 503 ...)` are **normal**:
Common Crawl is saying "slow down", and the program waits and tries again on its own.

**Keep the laptop open and plugged in.** A closed laptop goes to sleep and the download pauses.

**Do not change `config.yaml`.** In particular, the line starting `network:` must say
`backoff_base_sec: 2.0`, and the line below it `max_gap_sec: 5.0`. Larger values make it about
ten times slower. If you see `host gap 60.00s` in the messages, these values were changed: stop
with Ctrl+C, fix them, and run the same command again.

If Common Crawl keeps refusing one piece, the program pauses for 5 minutes (`restart 1/100 in
300 s`) and carries on by itself.

**If it stops anyway** (the Wi-Fi dropped, the window closed): run the same command again. It
continues where it stopped; nothing already downloaded is lost.

To count pieces downloaded so far (it should grow by several hundred an hour):
Mac/Linux: `find data/interim/http_cache -type f | wc -l`
Windows: `(Get-ChildItem data\interim\http_cache -Recurse -File).Count`

To see how far it is, run `make fetch-status` (Mac/Linux) or
`.venv\Scripts\python -m scripts.run_04_fetch_benign --status` (Windows).

## Step 6: Upload the results

Each time one of your crawls finishes, a file named like `CC-MAIN-2025-43.parquet` appears in
`data/interim/benign/urls/`. Upload **your part's three files** (see the table above) to the shared
folder; you can upload each one as soon as it appears. Do not upload `CC-MAIN-2024-42.parquet`
back. When everything is finished, also upload `data/interim/benign/fetch_summary_part2.csv` (or
`_part3`).

The files list addresses of ordinary public pages on popular websites. Please keep the shared
folder private.

## If something goes wrong

| Message | What to do |
|---|---|
| `Missing ... CC-MAIN-2024-42.parquet` | Step 4: put the starter file in `data/interim/benign/urls/` |
| `python3.15: command not found` or `py -3.15` fails | Step 1: install Python 3.15 |
| `panel.parquet differs ...` | Run `git pull` in the `PhishShift` folder, then try again; if it persists, tell Ritvik |
| Anything else that stops it | Run the same command again; if it keeps failing, send Ritvik the last 20 lines |

## For Ritvik (part 1)

1. This Mac runs part 1 (`make fetch-part PART=1`, already started).
2. Upload `data/interim/benign/urls/CC-MAIN-2024-42.parquet` and `data/interim/benign/panel.parquet`
   to the shared folder (crawl 1 finished at 22:50 UTC on Nov 30), push the `build` branch, and tell
   parts 2 and 3 to start.
3. Copy every uploaded result file into `data/interim/benign/urls/` here; `make fetch-status` shows
   when all 9 are in. Then the final run can start (`benign.source: panel`).
