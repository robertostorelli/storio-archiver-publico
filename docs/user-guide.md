# Storio-Archiver user guide

This guide covers Storio-Archiver 3.0.0, from 3.0.0-rc.1 on. It is for the people who run the app every
day: the people who write folders to tape, check the queue and follow the result. You do not need to know
how to program.

The pictures in this guide come from a test Storio-Archiver, with no real P5 and no real spreadsheet.
Folder names, the IP address and the data folder are examples.

Storio-Archiver shows its screens in Portuguese or in English. This guide quotes the English screens.
Some texts stay in Portuguese in both languages, because they are data or come from the log: the status
values in the spreadsheet (`Processar`, `Concluido` and the others), the log lines and the terminal
messages. This guide shows them as they are and explains what they mean.

## Contents

1. [What is Storio-Archiver](#1-what-is-storio-archiver)
2. [Installing on Windows and Mac](#2-installing-on-windows-and-mac)
3. [First launch and setup](#3-first-launch-and-setup)
4. [The screen](#4-the-screen)
5. [Recording](#5-recording)
6. [Scan](#6-scan)
7. [P5 monitor](#7-p5-monitor)
8. [Log](#8-log)
9. [Settings and Help](#9-settings-and-help)
10. [Network access](#10-network-access)
11. [Command line](#11-command-line)
12. [Quitting and single instance](#12-quitting-and-single-instance)
13. [Common problems](#13-common-problems)
14. [Glossary](#14-glossary)

---

## 1. What is Storio-Archiver

Storio-Archiver writes folders to LTO tape through Archiware P5. It uses a Google spreadsheet as its
queue:

1. Someone marks a folder in the spreadsheet with the status `Processar` ("process").
2. Storio-Archiver reads the spreadsheet, checks the folder on disk and asks P5 to write it.
3. It follows the P5 job to the end and writes the result in the spreadsheet (`Concluido`, `Erro` and
   others).

It also compares folders with the P5 catalog and with the spreadsheet (the **Scan**), so you know what is
already on tape and what is still missing.

### What changed from Bufalos Archiver

Storio-Archiver is the new name and the new version of Bufalos Archiver. The talk with P5, the spreadsheet
reading, the scan and the scheduler work **the same way**. The same `config.ini` works for both.

What changes for you:

- The screen is new, with the Storio brand. It opens in its own window and also in a web browser, even
  from another computer or a phone, with a password.
- Everything is available in Portuguese and in English.
- The «Stop» button stops the recording safely. Bufalos did not have this button.
- The log is more complete and has its own page, with search and a file ready for support.
- The three known risks of Bufalos now show on screen as warnings (see
  [section 5](#recording-warnings) and [section 6](#scan-warning-pend-01)).
- The app keeps its files in its own data folder, and no longer next to the program.
- It runs on Windows and on Mac.

---

## 2. Installing on Windows and Mac

### Where to download

The programs are on the project's GitHub **Releases** page, one `.zip` per system for each version
(test builds are also under *Actions* > «Executáveis» > *Artifacts* for 7 days). There are three
packages:

| Package | For which computer |
|---|---|
| `Storio-Archiver-windows` | Windows 10 or 11, 64-bit |
| `Storio-Archiver-mac-apple-silicon` | Mac with an Apple chip (M1 or later) |
| `Storio-Archiver-mac-intel` | Mac with an Intel processor |

Download the package for your computer and unzip it. You do not need to install Python or any other
program.

Each package also has `config.ini.example` (a template with every key) and `LEIA-ME.txt` (a short
summary of what you need to run it). The real `config.ini` and the Google `.json` key are not in the
package because they hold passwords: import them from Bufalos (section 3) or put both next to the
program (portable mode).

### Windows

1. Unzip the `Storio-Archiver` folder to a fixed place, for example `C:\Storio-Archiver`.
2. The folder has two programs:
   - `Storio-Archiver.exe`: opens the window. This is the one you use every day.
   - `storio-archiver-cli.exe`: the same app for the terminal (see [section 11](#11-command-line)).
3. Double-click `Storio-Archiver.exe`.
   First unblock the downloaded files: right-click the `.zip` > *Properties* > *Unblock*, or run
   `Get-ChildItem -Recurse | Unblock-File` in PowerShell inside the folder. Otherwise the app window
   does not open and the app falls back to the browser.
4. **SmartScreen warning.** The first time, Windows may show «Windows protected your PC». Click *More
   info* and then *Run anyway*. This happens because the app does not have a digital signature yet.
5. **Firewall.** If you turn on network access ([section 10](#10-network-access)), Windows asks if the app
   may use the network. Allow it on **private networks**.
6. **WebView2.** The app window uses the *Microsoft Edge WebView2 Runtime*. It comes with Windows 11 and
   with an up-to-date Windows 10. If the window opens blank, see [section 13](#13-common-problems).

To create a shortcut, right-click `Storio-Archiver.exe` and choose *Send to* → *Desktop (create
shortcut)*.

### Mac

1. Unzip the package. You get `Storio-Archiver.app`.
2. Drag `Storio-Archiver.app` to the *Applications* folder.
3. **Gatekeeper.** The first time, do **not** double-click. Right-click (or Control-click)
   `Storio-Archiver.app` and choose *Open*. When the Mac asks, click *Open* again. The Mac asks this
   because the app is not signed yet. After that, open it as usual.
   - If the Mac does not offer *Open*, go to *System Settings* → *Privacy & Security* and click *Open
     Anyway* in the message about Storio-Archiver.
4. **Local network.** The first time the app reaches P5 or a network volume, the Mac asks if
   Storio-Archiver may find devices on the local network. Click *Allow*. Without this, the app cannot
   talk to P5. If you said no by mistake, turn it on again in *System Settings* → *Privacy & Security* →
   *Local Network*.
5. **Volumes.** The Mac may also ask for permission to read network or external volumes. Allow it: the
   app needs to read the folders it will write to tape.

The Mac terminal program is inside the app:
`Storio-Archiver.app/Contents/MacOS/storio-archiver-cli`.

---

## 3. First launch and setup

### Data folder

Storio-Archiver keeps all of its own files in a **data folder**: the `config.ini`, the Google key, the
`.env` file and the logs.

| System | Data folder |
|---|---|
| Windows | `%APPDATA%\Storio-Archiver` (for example `C:\Users\operador\AppData\Roaming\Storio-Archiver`) |
| Mac | `~/Library/Application Support/Storio-Archiver` |

To see the folder in use, open **Settings** → the «This device» block. The «Open folder» button opens the
folder in File Explorer or in Finder.

The app picks the data folder in this order:

1. The `--data-dir FOLDER` option on the command line.
2. The `STORIO_ARCHIVER_HOME` environment variable.
3. **Portable mode**: if there is a `config.ini` next to the program, that folder becomes the data
   folder. On Windows, it is the folder that holds `Storio-Archiver.exe`. On Mac, it is the folder that
   holds `Storio-Archiver.app`. Use this to carry the app and its settings on a USB drive, for example.
4. The user folder, from the table above.

Opening the app does not write anything to `config.ini`. The app only creates the data folder and the
`logs` folder.

### No settings file

On the first launch there is no `config.ini` yet. The pages show the «Settings file not found» warning,
and the recording buttons do not start anything. You have two ways forward.

**Way 1: import from Bufalos.** This is the easiest one if Bufalos already runs on this computer.

1. Open **Settings**.
2. In the «Import from Bufalos» block, type the Bufalos Archiver folder or the path of its `config.ini`.
3. Click «Import from Bufalos».
4. Close Storio-Archiver and open it again.

The import copies the `config.ini`, the Google key it names and the `.env` file, if there is one. It
**does not overwrite anything**: if the data folder already has a `config.ini`, you see «There is already a
config.ini in the data folder. Nothing was imported.». Wait for the recording and the scan to finish
before you import. The block only shows while there is no `config.ini`.

**Way 2: copy by hand.** Copy the project's `config.ini.example` to the data folder with the name
`config.ini`, replace the example values and copy the Google key to the same folder. Then close the app
and open it again.

### How config.ini is read

- The section name (`[P5]`, `[Web]`...) does not matter: a key works in any section. If the same key shows
  up twice, the last one wins.
- Upper and lower case do not matter in key names (`ID` = `id`).
- A missing key uses the default.
- A key that is present and empty: in the keys inherited from Bufalos, it means empty (in a yes or no
  key, it means "no"). In the new Storio-Archiver keys, it uses the default.
- Yes or no: the keys inherited from Bufalos accept `true`, `1` or `yes`. The new keys and
  `scheduler_enabled` also accept `on`. Any other text means "no".
- A number that is not valid (for example `ssh_port = abc`) uses the default, and the log records a
  warning.
- To write `%` in a value, write `%%`.
- Comments only on their own line, starting with `#` or `;`.
- The app reads `config.ini` when it opens. If you edit the file by hand, close the app and open it
  again. What you change on screen is saved right away, and only the changed line is touched (comments
  and order stay as they were).

> `config.ini` holds passwords. Do not send this file by email or to the code repository. For support,
> use «Export for support» ([section 8](#8-log)): it carries the settings with the passwords masked.

### config.ini keys

**P5 (tape server).**

| Key | What it does | Default |
|---|---|---|
| `ip` | Address of the Archiware P5 server. | an IP inherited from Bufalos: always fill it in |
| `user` | P5 user. | `administrador` |
| `password` | P5 password. | empty |
| `volume` | Path, on the P5 server, that matches the network drive used in the spreadsheet. The app replaces the drive (for example `Y:`) with this path when it talks to P5. | a volume inherited from Bufalos: always fill it in |
| `nsdchat_path` | Path of `nsdchat` on this computer, to talk to P5 without SSH. Empty: the app looks for it. | empty |
| `use_ssh` | `true`: talks to P5 over SSH. `false`: uses the `nsdchat` on this computer. | `false` |
| `ssh_host` | SSH address. | the value of `ip` |
| `ssh_port` | SSH port. | `22` |
| `ssh_user` | SSH user. | the value of `user` |
| `ssh_password` | SSH password. | the value of `password` |
| `ssh_key_path` | SSH private key (optional). | empty |
| `ssh_use_sudo` | Inherited from Bufalos. It changes nothing today (PEND-28). | `false` |
| `ssh_nsdchat_path` | Path of `nsdchat` on the server. | `/usr/local/aw/bin/nsdchat` |
| `ssh_use_awsock` | `true`: signs in to P5 with user and password through `awsock`. | `true` |
| `p5_plan_id` | **New.** Number of the P5 archive plan. | `10002` |
| `p5_client` | **New.** Name of the P5 client used to query the catalog. | `localhost` |
| `name` | Inherited from Bufalos. The app does not use it. | empty |

**Google spreadsheet.**

| Key | What it does | Default |
|---|---|---|
| `ID` | Spreadsheet ID: the part of the address between `/d/` and `/edit`. | empty |
| `Page` | Name of the spreadsheet tab used as the queue. | a name inherited from Bufalos: always fill it in |
| `json` | File with the Google key (service account). The names `credentials_path`, `credentials` and `json_path` also work. If there is more than one, the first one filled in wins, in this order: `credentials_path`, `credentials`, `json_path`, `json`. A relative path starts from the folder of `config.ini`. | empty |
| `email`, `ingest_json` | For information only. The app does not use them. | empty |
| `processar_Logado` | `true`: the queue also includes rows with status `Logado`. The screen changes this key. | `false` |

**General and scheduler.**

| Key | What it does | Default |
|---|---|---|
| `debug` | Debug mode: shows «Simulate recording», «Simulate writing to the sheet» and the P5 monitor. | `false` |
| `scheduler_enabled` | Turns on the scheduler. **Watch out:** the default is on. When it is on, the app starts the real recording by itself when it opens ([section 5](#scheduler)). | `true` |
| `scheduler_start` | Start of the recording window, as `HH:MM`. | `21:00` |
| `scheduler_end` | End of the recording window, as `HH:MM`. | `06:00` |

**New in Storio-Archiver** (Bufalos ignores these keys).

| Key | What it does | Default |
|---|---|---|
| `web_port` | Port of the local server behind the screen. If it is busy, the app uses another free one. | `8765` |
| `web_lan_access` | Lets other computers on the network open the screen, with a password. | `false` |
| `web_lan_allow_control` | Lets people who come in over the network also start, stop, scan and add to the spreadsheet. | `false` |
| `web_password_hash` | The network access password, stored scrambled. Create it on screen; do not edit it by hand. | empty |
| `web_https` | Uses HTTPS for network access, with a certificate made on this computer. | `false` |
| `web_language` | Default screen language: `pt-BR` or `en-US`. | `pt-BR` |
| `web_ui_scale` | Interface size: `90`, `100`, `115`, `130` or `150`. | `100` |
| `log_level_ingest` | Lowest level written to `ingest.log`. | `DEBUG` |
| `log_level_jsonl` | Lowest level written to `logs/storio-archiver.jsonl`. | `DEBUG` |
| `log_level_transcript` | Lowest level written to `logs/p5-transcricao.log`. | `DEBUG` |
| `log_max_mb` | Largest size of each log file, in MB (1 to 10240). | `10` |
| `log_backups` | How many old copies of each log to keep (0 to 1000). | `10` |
| `path_map_<letter>` | **Mac only.** Tells where the spreadsheet's network drive is mounted on this Mac. Example: `path_map_y = /Volumes/EXEMPLO` turns `Y:\01_CLIENTE` into `/Volumes/EXEMPLO/01_CLIENTE`. Ignored on Windows. | none |

The log levels, from the most detailed to the most serious, are: `TRACE`, `DEBUG`, `INFO`, `SUCCESS`,
`WARNING`, `ERROR` and `CRITICAL`.

> **On Mac, set up `path_map`.** The spreadsheet uses Windows paths, like `Y:\01_CLIENTE\PROJETO`. The
> Mac has no `Y:` drive. Without `path_map_y`, the app cannot find the folders and the recording fails at
> the local read step.

### Google credential

The app writes to the spreadsheet with a Google **service account**:

1. Put the service account `.json` file in the data folder.
2. Write its name in the `json` key of `config.ini` (for example `json = credenciais-google.json`).
3. In the spreadsheet, click *Share* and give **Editor** access to the service account email (the address
   that ends in `iam.gserviceaccount.com`, found inside the `.json` file).

If the service account fails, the app tries the Google sign-in in the web browser (only in the window on
this computer, never over the network). If everything fails, it reads the public spreadsheet as
**read-only**: it reads the queue but cannot write anything. This is dangerous (see the
[PEND-03](#recording-warnings) warning).

### The .env file and environment variables

You can put a `.env` file in the data folder. The app reads it when it opens, without overwriting what the
system environment already has. Only the `.env` in the data folder counts.

| Variable | What it is for | Default |
|---|---|---|
| `GOOGLE_APPLICATION_CREDENTIALS` | Google key file, when `config.ini` does not name one. | empty |
| `LTO_WRITE_SPEED_MB` | Estimated write speed (MB/s), used to work out the time left. | `120.0` |
| `LTO_FILE_OVERHEAD` | Extra margin per file used in the same estimate. | `0.05` |
| `NSDCHAT_PATH` | Path of the local `nsdchat`, if `config.ini` does not give one. | empty |
| `PYTHON_DOTENV_DISABLED` | `1` makes the app ignore the `.env` file. | empty |
| `STORIO_ARCHIVER_HOME` | Picks the data folder. It only works in the system environment, not in `.env` (the `.env` lives inside the data folder). | empty |

---

## 4. The screen

![The Recording page, with the menu on the left](img/en/gravacao.png)

### Menu

The menu is on the left. At the top are the Storio brand, «Archiver» and the version. Just below, the
«Access» box shows:

- who you are: «This computer», «Network, view only» or «Network, with control»;
- the connection dot: «Live» when the screen gets news right away;
- the state of P5 (local or SSH) and of the scheduler.

The pages are: **Recording**, **Scan**, **P5 monitor** (only in debug mode), **Log**, **Settings** and
**Help**. At the bottom of the menu are «Show the shortcuts» and the language.

### Rail and drawer

The menu changes with the window width:

- Wide window: full menu.
- Narrow window (below about 1100 px): the menu becomes a **rail** of icons, in the same order as the
  full menu. At the bottom of the rail, «PT» and «EN» switch the language.
- Phone: the menu becomes a **drawer**. Tap the button at the top to open it; tap outside it or press Esc
  to close it.

![Window at 800×600: the menu becomes a rail of icons](img/en/gravacao-800x600.png)

![On a phone, the menu opens as a drawer](img/en/menu-390x844.png)

The window does not get smaller than 800×600. On 4K, 8K and ultrawide monitors, the blocks grow and have
a maximum width.

### Language

There are two places to switch the language:

- **Bottom of the menu** («Português · English»): switches only this browser or this window. The choice
  is kept for one year.
- **Settings** → «Interface» → «Language» → «Save»: switches the app's default language (it writes
  `web_language` to `config.ini`) and the language of this browser.

### Interface size

In **Settings** → «Interface» → «Interface size», choose 90%, 100%, 115%, 130% or 150% and click «Save».
It only applies to whoever uses the app on this computer. Over the network, use the browser zoom (Ctrl +
and Ctrl −, or Cmd + and Cmd − on Mac).

### Keyboard shortcuts

Press `?` on any page, or click «Show the shortcuts» in the menu.

![The «Keyboard shortcuts» dialog](img/en/atalhos.png)

| Key | What it does |
|---|---|
| `?` | Show the shortcuts |
| `g` then `g` | Go to Recording |
| `g` then `v` | Go to Scan |
| `g` then `l` | Go to Log |
| `g` then `c` | Go to Settings |
| `g` then `a` | Go to Help |
| `g` then `m` | Go to P5 monitor (only in debug mode) |
| `/` | Go to search (the folders field in Scan or the search in Log) |
| `Esc` | Close the dialog or the drawer |
| `↑` `↓` `PageUp` `PageDown` | Move between table rows |
| `Home` `End` | First and last row |
| `Space` `Enter` | Select or unselect the row |

The letters come from the Portuguese page names (`v` for Varredura, `c` for Configurações, `a` for
Ajuda), and they are the same in English. Single-key shortcuts do not work while you type in a field. To
turn them off, uncheck «Single-key shortcuts on» in the dialog. Shortcuts need JavaScript.

### Warning bars that may show at the top

| Bar | What it means |
|---|---|
| «Disconnected from the server, trying again…» | The screen lost contact with the app. It tries again by itself. |
| «No connection with Storio-Archiver…» | 30 s went by with no answer. Values are marked «Out of date». Use «Try now» or wait. |
| «Settings file not found» | There is no `config.ini` in the data folder ([section 3](#no-settings-file)). |
| «Part of this page could not be read right now…» | Part of the screen did not load. The values may be old; the details are in the log. |

The screen also works without JavaScript: each action reloads the page, and the «Refresh» link takes the
place of the live updates.

---

## 5. Recording

Recording is the start page. It writes the folders in the spreadsheet queue to tape and shows the
progress.

### The queue

The app processes the rows of the configured tab (`Page`) whose status is:

- `Processar` ("process");
- `AutoLogagem` (rows that the Scan added);
- `Logado` ("logged"), only when «Process Logado» is checked.

Upper and lower case do not matter. For each item, the status in the spreadsheet goes through these
values (they stay in Portuguese):

| Status | When |
|---|---|
| `Processando` | The item started. |
| `Concluido` | The job finished well in P5. |
| `Concluido com Alerta` | The job finished with a warning in P5. |
| `Erro` | The folder, the tape, the submission or the job failed. |
| `erro` (lower case) | The path in the row is empty or not valid. |
| `Estado não identificado` | P5 did not say how the job ended: it went more than 3 minutes without telling the state, did not answer the final query or answered an unknown code. |

The P5 Job ID goes to the `Job ID` column.

### The buttons

The buttons are in the «Actions» block (see the picture in [section 4](#4-the-screen)).

| Button | What it does | Who sees it |
|---|---|---|
| «Start real recording» | Writes to real tape and updates the spreadsheet. Asks for confirmation. With the scheduler on, the name changes (see below). | People with control |
| «Stop» | Asks the running recording to stop. While waiting for the scheduler, it shows as «Cancel schedule». | People with control |
| «Simulate recording» | Does everything without writing to tape and without changing the spreadsheet. | In debug mode |
| «Simulate writing to the sheet» | Simulates the tape, but writes to the spreadsheet **for real**. Asks for confirmation. | In debug mode, only on this computer |
| «Process Logado» | Adds the `Logado` rows to the queue. It takes effect right away, even for the running recording. | People with control |
| «Quit» | Closes the app ([section 12](#12-quitting-and-single-instance)). | Only in the window on this computer |

When you click any start button, the app first saves the times in the «From» and «To» fields.

The main button changes its name with the scheduler:

| The button says | When |
|---|---|
| «Start real recording» | Scheduler off: recording starts now and goes through the queue once. |
| «Schedule recording (starts at 21:00)» | Scheduler on and outside the window: the app waits for the window and records by itself. |
| «Start real recording (inside the window)» | Scheduler on and already inside the window: recording starts now and goes on until the window ends. |

### Start the real recording

1. Check in the spreadsheet that the queue is right.
2. Click «Start real recording».
3. Read the confirmation and click «Start real recording».

![The real recording confirmation](img/en/gravacao-confirmar-real.png)

If the spreadsheet is read-only, the confirmation has one more warning and the button becomes «Start
anyway» ([PEND-03](#recording-warnings)).

The app keeps the computer awake while it records.

### Simulate

With debug mode on ([section 9](#9-settings-and-help)), use «Simulate recording» to practice or to check the queue.
The simulation reads the spreadsheet and the folders, but does not talk to P5, does not write to tape and
does not change the spreadsheet. The job shows as `99999` with the label «SIMULATION/DRYRUN (safe)».

«Simulate writing to the sheet» writes `Processando`, job `99999` and `Concluido` to the spreadsheet **for
real**. **Use it only with a test tab** in the `Page` key of `config.ini`. On the production tab, the rows
would look recorded when they are not.

![The confirmation of the simulation that writes to the spreadsheet](img/en/gravacao-confirmar-planilha.png)

### Current item and steps

![A simulation in progress](img/en/gravacao-simulando.png)

The «Current item» block shows the folder name, the state sentence and the ring with the percentage. The
label in the corner tells the phase: «Idle», «Preparing», «Recording», «Waiting for the scheduler» and
others. The steps for each item are:

1. **Connection**: the app checks that P5 answers.
2. **Spreadsheet**: it reads the queue.
3. **Local read**: it counts the files and the size of the folder on disk.
4. **Tape**: it checks the tape and the space in P5.
5. **Submission**: it asks P5 to write and gets the job number.
6. **Recording**: it follows the job to the end.
7. **Completion**: it writes the result to the spreadsheet.

If a step fails, it turns red and the bar at the bottom says «Step that failed».

### The numbers

| Number | What it shows |
|---|---|
| «Overall progress» | Items done, total and percentage of the run. |
| «Size / files» | Size and number of files of the current item. |
| «Write speed» | MB/s of the job. Outside the scheduler window it shows «On hold (scheduled)». |
| «Time left» | Estimate for the current item. While on hold, it shows when the next check will be. |

### Final result

At the end, a bar shows at the top of the page. It stays until someone clicks «Dismiss».

![The «Process finished» bar](img/en/gravacao-resultado.png)

| Bar | When |
|---|---|
| «Process finished» | The run ended. It shows the items archived and the errors. |
| «Nothing pending» | The queue was empty. |
| «Recording stopped» | Someone clicked «Stop». |
| «Critical error» | An error kept the process from going on. |

### Stop

Click «Stop». The app **never** cuts a job in the middle:

- If an item is recording, you see «It will stop after this item.». The app follows the job to the end,
  writes the result to the spreadsheet and then stops.
- If the app is between items, you see «Stopping at the next safe point...». It stops in a few seconds.
- If the app is waiting for the scheduler window, the button is called «Cancel schedule» and the message
  says «Schedule cancelled. The app will not record until you schedule again.».

At the end you see «Recording stopped». Nothing starts again by itself until the next time the app opens.
«Stop» does not cancel a job that is already in P5.

### Process Logado

Check «Process Logado» to add the rows with status `Logado` to the queue. The app writes
`processar_Logado` to `config.ini` right away, and the console shows a `[CONFIG]` line.

### Scheduler

The scheduler limits recording to a **time window**, for example from 21:00 to 06:00. Turning the
scheduler on is only the rule; **what records is the scheduled recording**. The «Scheduler» block always
tells you where things stand, in a sentence at the top:

| The sentence says | What it means |
|---|---|
| «Off: recording only starts when you click Start real recording.» | Nothing happens by itself. |
| «On, but nothing scheduled: click Schedule recording.» | The box is on, but **nothing will be recorded**. Click «Schedule recording». |
| «Scheduled: starts today at 21:00 (in 5 h 12 min).» | All good: the app will record by itself on time. Leave the app open. |
| «Recording in the window, until 06:00 (3 h left).» | Inside the window, recording the queue. |
| «In the window, until 06:00: queue empty, the app checks the sheet again every 5 minutes.» | The queue is done; the app watches the sheet until the window ends. |
| «Stopping: …» | Someone asked it to stop. |

Below the sentence is the 24-hour **timeline**: the painted part is the window (in two pieces when it
crosses midnight) and the yellow line is the current time. Next to it, the length, such as «9 h, crosses
midnight».

![The Scheduler block with a scheduled recording](img/en/gravacao-agendador.png)

**Schedule the recording.**

1. Check «Scheduler on».
2. Type the start in «From» and the end in «To», as `HH:MM`, or click «Night 21:00–06:00» or «Early hours
   00:00–06:00» to fill both.
3. Click «Save». The box and the times are written to `config.ini` together; nothing is written before
   that.
4. If no recording is running, the app asks «Schedule the live recording?» and shows the window. It is a
   real recording in P5, so the confirmation is the same as «Start real recording» (with the extra warning
   if the spreadsheet is read-only).
   - «Schedule recording»: the app waits for the window and records the queue items by itself. The
     sentence becomes «Scheduled: starts …».
   - «Only save, do not schedule»: the scheduler stays on, but nothing is recorded. The sentence warns
     «On, but nothing scheduled».

![The question «Schedule the live recording?»](img/en/gravacao-agendador-programar.png)

With a recording already scheduled, changing the times only saves: the app uses the new times at the next
check (every 5 seconds).

**Turn the scheduler off.** Uncheck «Scheduler on» and click «Save». If a scheduled recording is waiting
for the window, the app asks «Turn off the scheduler?»:

- «Cancel the schedule»: nothing is recorded until you schedule again.
- «Turn off and record now»: the real recording starts **right away**, without waiting for the window
  (what Bufalos did without asking). Asks for the extra warning if the spreadsheet is read-only.
- «Back»: changes nothing.

If an item is already recording, turning it off only saves: the queue goes on without waiting for the
window.

Without JavaScript, the questions show up as a confirmation page with the same buttons.

Tips for the time fields: `9` becomes `09:00` when you leave the field; `21h30` becomes `21:30`; the up
and down arrows change the hour or the minute; Enter saves. A wrong time, like `25:00`, turns red with the
hint «Use HH:MM, from 00:00 to 23:59.» and is not saved.

How the window works:

- **The window can cross midnight.** From `21:00` to `06:00` means from 9 pm today to 6 am tomorrow. With
  «From» equal to «To», the window lasts all day.
- The time is checked **before each item**. An item that starts at 05:55 goes to the end, even after
  06:00; then the app waits for the next window.
- When the queue ends, the app does not stop: it watches the spreadsheet inside the window and writes
  whatever shows up.
- With the scheduler off, the app goes through the queue once and ends.
- A wrong time typed by hand in `config.ini` makes the scheduler allow recording at any hour (PEND-37).
  Save the times on screen, which checks the format.

**Automatic start.** If the scheduler is on and there is a `config.ini`, the app also schedules the
recording **by itself** when it opens, once per launch, with no confirmation, as Bufalos did. The console
shows `[AGENDADOR 24/7] O agendador está ATIVO...` ("the scheduler is ON") and the page shows «This
recording was started by the scheduler on its own, in real mode.». If you cancel it, it only comes back
when you schedule again or the next time the app opens. This applies to the window and to `--server`,
never to `--cli` or `--scan`.

**Testing (debug mode).** On this computer, in debug mode, the block shows the box «Ignore the scheduler
in this simulation»: the next simulation runs outside the window.

Over the network, people who can only watch see the sentence and the timeline, with no box, fields or
buttons.

### Log console

The console shows what the app records while it runs, right away. The log lines are in Portuguese. Use
«Pause» to read calmly: new lines are kept and the counter shows how many arrived. «Resume» shows all of
them, in order.

![The scheduler, the console and the loaded settings](img/en/gravacao-console.png)

Below the console, the «Settings loaded» block shows the P5 IP, the volume, the SSH connection, the
spreadsheet tab and the spreadsheet ID (masked: only the start shows).

### Recording warnings

The app inherited some risky behaviors from Bufalos. They were kept, but now the screen warns you.

**Inferred Job ID (PEND-02).** Sometimes P5 does not return a clean number after the submission. The app
then looks for a number in the answer and uses it as the Job ID, as Bufalos did. That number may be wrong.
When this happens, the «Inferred Job ID» bar shows, with one line per item. **Check these jobs in P5
before you trust the result.**

**Read-only spreadsheet (PEND-03).** If the app cannot sign in to Google with the key, it reads the public
spreadsheet and cannot write. The red «Read-only spreadsheet» bar shows. The tape recording happens, but
the spreadsheet does not get `Processando`, the Job ID or the final status. With the scheduler on, **the
same item may be recorded again** in every cycle. What to do:

1. Click «Stop».
2. Check the Google key and how the spreadsheet is shared ([section 3](#google-credential)).
3. Close the app and open it again.

The app only finds out about this mode after the first spreadsheet read. The extra confirmation does not
show on the first start after the app opens, nor on the automatic start.

---

## 6. Scan

The Scan compares folders with the P5 catalog and with the spreadsheet. Use it before recording, to know
what is missing, and before deleting an original, to check that it is on tape.

![The Scan page after a scan](img/en/varredura-resultado.png)

### Run a scan

1. In «Folders to compare», paste a base folder (for example `Y:\01_CLIENTE`) or folder paths, one per
   line. Use Ctrl+V in the field or the «Paste» button.
2. Choose the «Scan first-level subfolders» checkbox:
   - **checked**: the app lists each subfolder of the pasted folder (each subfolder is a project);
   - **unchecked**: each pasted path is already the project folder.
3. Click «Scan and compare».

The «Progress» bar moves and the four cards show «Total», «Already archived or logged», «Pending» and «In
the sheet». «Clear» empties the field. In debug mode, «See P5 commands» opens the P5 monitor.

Only one scan or one add runs at a time. While it runs, the table is locked.

### The table

![The «Comparison result» table](img/en/varredura-tabela.png)

| Column | What it shows |
|---|---|
| «Sel.» | Whether the row is selected: `[✓]` selected, `[ ]` not selected. Click to select or unselect it. |
| «Folder / project» | Folder name. |
| «P5 status» | `Logged` (with the tapes, if any), `Not logged` or `P5 error: ...`. |
| «Sheet status» | The row status in the spreadsheet, or `Not in the sheet` if the folder is not there. |
| «Archive date» | Date of the archive. |
| «Archive size» | Size in the P5 archive. `(Planilha)` means the number came from the spreadsheet. |
| «Tape / job» | Tapes or Job ID. |
| «Source size» | Size of the folder on disk. |
| «Full path (Windows)» | The folder path. |

The row color helps you read, and the status text always goes with it:

- **green**: already archived or logged;
- **yellow**: not archived yet;
- **red**: error in the P5 query.

Click a column title to sort; click again to reverse. All nine columns only show on wide screens (about
1800 px or more). On smaller screens, like a 1366 px laptop, the less important columns hide and show up
in «Details», below the name of each folder. On a phone, the table becomes a list of cards.

With many folders, the table is split into pages. Use «Previous» and «Next», below it.

![The Scan page on a phone](img/en/varredura-390x844.png)

With the keyboard: go into the table with Tab, use the arrows to change rows and Space or Enter to select.

### Selection

After the scan, the folders that are not archived yet come already selected, **including the ones that are
already in the spreadsheet** with `Processar`. The «Selected: X / Y» counter keeps track. The selection
buttons replace the whole selection:

| Button | What stays selected |
|---|---|
| «Select not logged in P5» | Only what is not archived. |
| «Select not in the spreadsheet» | Only what is not in the spreadsheet. |
| «Select all» | Everything. |
| «Clear selection» | Nothing. |

### Export and copy

- «Export CSV» downloads the table as a `.csv` file that opens in Excel with the accents right.
- «Copy as table» copies the table so you can paste it in Excel or in the spreadsheet, already in
  columns. You see «Table copied.».

### Add to the spreadsheet

1. Select the folders. First, use «Select not in the spreadsheet» so you do not repeat rows that are
   already in the spreadsheet.
2. Click «Add selected to the spreadsheet».
3. Confirm with «Add».

![The add confirmation](img/en/varredura-confirmar-inclusao.png)

The folders go into the spreadsheet with status `AutoLogagem`, today's date and the size. They become part
of the Recording queue. At the end you see «AutoLogagem done». The app **does not check** whether the
folder is already in the spreadsheet: if it is, the row is duplicated.

### Scan warning (PEND-01)

The page always shows this warning: «"Logado" here means P5 returned an identifier for the folder. That
does not prove it is in the catalog.».

The app inherited this rule from Bufalos: P5 only has to return an identifier for the folder to show as
`Logged`. It has not been proven yet, on a real P5, that this only happens with archived folders. `Logged`
rows with no tape and no date get the «no tape or date» label. **Before you delete any original, check the
folder in P5 itself**, mainly the ones marked «no tape or date».

---

## 7. P5 monitor

The P5 monitor shows the talk with Archiware P5. It is a diagnostic tool: it only shows in debug mode.

![The P5 monitor](img/en/monitor.png)

| Block | What it shows |
|---|---|
| «Archiware P5 status in real time» | The current action, the server and the volume, the last activity and the active job. It updates every second. |
| «Latest generated commands (Tcl / nsdchat)» | The last commands sent to P5. «Copy Tcl commands» copies the text. |
| «Latest P5 answer (stdout)» | What P5 answered. |
| «Recent command history» | The earlier commands. |

Passwords show masked. In a simulation nothing is sent to P5, so the command blocks stay empty. To keep
the whole talk, use the `logs/p5-transcricao.log` file ([section 8](#8-log)).

---

## 8. Log

The Log page shows the history of what the app recorded, with the newest lines first.

![The Log page](img/en/log.png)

### Filter

1. In «File», choose `ingest.log` or an old copy of it.
2. In «Level», choose a level or «All».
3. In «Search», type a word (the `/` shortcut takes you to this field).
4. Click «Filter».

Each page has 500 lines. Use «Previous» and «Next». The history only updates live on the first page of
`ingest.log`, with no filter; with a filter you see «Live only without a filter». «Pause» and «Resume»
work as in the Recording console. The `TRACE` level only shows in debug mode.

### Log level

The «Log level» block changes how much detail each destination keeps. Use it to look into a problem, and
then go back to normal.

1. In «Destination», choose «ingest.log file», «JSONL file», «P5 transcript» or «Screen» (the console and
   the Log page).
2. In «Level», choose the level.
3. In «For how long», choose «Until the app closes», «15 minutes», «1 hour» or «4 hours».
4. Check «Keep in config.ini» if you want the level to stay the next times the app opens.
5. Click «Apply».

With a time limit, you see «Back to {level} at {time}» and the level goes back by itself to the default
of that destination. «Back to the default now» undoes it right away. This block also shows in Settings.

### The log files

All of them are in the data folder:

| File | What it keeps |
|---|---|
| `ingest.log` | The main log, with the same line format as Bufalos: `dd-mm-aaaa - hh-mm-ss -> [NÍVEL] mensagem \| [DEV: detalhes]` (day-month-year, time, level, message, details). |
| `logs/storio-archiver.jsonl` | The same events, one per line, in JSON, with more fields. It is for support. |
| `logs/p5-transcricao.log` | Each batch of commands sent to P5 and its answer, with the passwords masked. |
| `logs/falhas.log` | Only gets content if the app crashes because of an internal system fault: the stack of every thread at the moment of the crash. |

If the app closes without going through «Quit» (crash, forced close, power loss), the next start logs
the warning «A sessão anterior não terminou normalmente» (the previous session did not end normally),
with the time of the last record and, if any, the fault from `falhas.log`. While the app is open, every
5 minutes it writes «App ativo» (threads and memory), which shows until when it was working. «Export
for support» includes `falhas.log`.

When a file goes over `log_max_mb`, it becomes a numbered copy (`ingest.log.1` and so on) and the app
starts a new one. `log_backups` copies are kept.

### Copy the whole log

The «Copy the whole log» button (on the Log page and at the top of the Recording console) copies the
whole current `ingest.log`, with passwords already masked, so you can paste it wherever you need
(Ctrl+V). Over the network without HTTPS, or when copying is not allowed, the app opens a page with
the log in a box: select all and copy.

### Export for support

Click «Export for support» (only on this computer). The app downloads a file named
`storio-archiver-suporte-AAAAMMDD-HHMMSS.zip` (year, month, day, hour, minute, second) with:

- the three logs and their old copies, with the passwords masked;
- `configuracao.txt`: the settings in use, with passwords and the spreadsheet ID masked;
- `versao.txt`: the version and the system.

The `.zip` does **not** carry `config.ini`, the Google key or any password. This is the file you send to
support.

---

## 9. Settings and Help

The page shows the settings in use and what you can change on screen. People who come in over the network
see the values, with no forms and no folder paths.

![The Settings page](img/en/configuracoes.png)

| Block | What it has |
|---|---|
| «This device» | Version, mode (Window, Server or Command line), data folder, settings file and logs folder. «Open folder» opens the data folder. The label says «Settings loaded» or «No settings file». |
| «Import from Bufalos» | Only shows when there is no `config.ini` ([section 3](#no-settings-file)). |
| «Interface» | «Language» and «Interface size», with «Save» ([section 4](#4-the-screen)). |
| «Debugging» | «Debug mode», with «Save». It shows «Simulate recording» and the P5 monitor. It takes effect right away. |
| «Network», «Password» and «HTTPS» | Network access ([section 10](#10-network-access)). |
| «Log level» | The same block as on the Log page ([section 8](#log-level)). |
| «Other keys» | P5 IP, volume, SSH connection, spreadsheet tab and ID, scheduler times and port. To change them, edit `config.ini` and open the app again. |

![The Network, Password, HTTPS and Log level blocks](img/en/configuracoes-rede.png)

If the app cannot write to `config.ini` (a read-only file, for example), you see «Applied now, but
config.ini could not be written: it lasts only until the app closes.».

### Help

The **Help** page brings, from inside the app:

| Block | What it has |
|---|---|
| «Contents» | Links to each part of the page and to each section of the guide. |
| «User guide» | This guide, with the pictures, in the screen language. In Portuguese, the Portuguese manual shows. If the English guide is missing, the Portuguese manual shows, with a warning. |
| «What is new» | What changed in each version. The version in use comes open, with the «Version in use» label. The list of changes is written only in Portuguese. |
| «This Storio-Archiver» | Version, mode, access and data folder. On this computer, also the «Export for support» button ([section 8](#export-for-support)). |
| «Keyboard shortcuts» | The same list as the shortcuts dialog ([section 4](#keyboard-shortcuts)). |

If you see «User guide not found», the installation is incomplete: download Storio-Archiver again.

![The Help page](img/en/ajuda.png)

---

## 10. Network access

With network access, another computer or a phone on the same network opens the Storio-Archiver screen in
a web browser. It is off by default.

### Turn it on

Do everything on the computer where the app is installed:

1. In **Settings** → «Password», type the password in «New password» and in «Repeat the password» (8
   characters or more) and click «Create password». You see «Password created.».
2. In «Network», check «Allow network access» and click «Save».
3. Close Storio-Archiver and open it again. Turning network access on or off only takes effect the next
   time the app opens.
4. On Windows, allow the app in the firewall on **private networks**. On Mac, allow local network access.
5. In «Network», «Address for the other computer» shows the address, for example
   `http://192.0.2.10:8765`.
6. On the other computer, open that address in a web browser and sign in with the password.

![The «Sign in» page, seen from another computer](img/en/entrar-senha.png)

Without a password, the app refuses to turn on network access, and the sign-in page says «The access
password has not been created yet».

![The «Sign in» page when there is no password yet](img/en/entrar.png)

To change the password, type the new one and click «Change password». Anyone connected over the network
must sign in again. «Remove password» closes the door: without a password, nobody signs in over the
network.

### View only and control

Network access starts as **view only**: the person sees Recording, Scan, Log, Settings and Help live
(and the P5 monitor, in debug mode), but sees no action buttons. The «Access» box shows «Network, view only» and the «View only» label.

![Recording seen over the network, in view only](img/en/gravacao-somente-acompanhar.png)

For the other computer to also start, stop, scan and add to the spreadsheet, check «Allow control over the
network» and click «Save». This takes effect right away, without opening the app again: people already
connected over the network get (or lose) the buttons. Turn on HTTPS before that.

Even with control, these actions work **only** on the app's own computer: password, network, HTTPS, debug
mode, log level, default language and size, opening the folder, importing from Bufalos, exporting for
support, quitting, «Simulate writing to the sheet» and «Ignore the scheduler in this simulation».

### HTTPS and the certificate warning

Without HTTPS, the password and what shows on screen travel over the network unencrypted. The app shows
the «Unencrypted connection» bar to people who come in over the network.

1. In «HTTPS», check «Use HTTPS on the network» and click «Save».
2. Close the app and open it again.
3. The address for the other computer becomes `https://`, on the next port (for example `8766`). The
   `http://` address stops answering over the network. The window on this computer stays the same.
4. On the other computer, the browser warns that the certificate is not trusted. This is expected: the
   app made the certificate itself. Open the certificate details in the browser and compare the
   **SHA-256** fingerprint with the one in «Certificate fingerprint (SHA-256)», in Settings. If they
   match, accept and go on.

If the fingerprints do not match, do not go in: the address may not be your Storio-Archiver.

### Session

Over the network, the session ends after 30 minutes without use or 12 hours in total. Then you see «Your
session expired» and you just sign in again. To leave earlier, use «Sign out», at the bottom of the menu.
After several wrong passwords, the sign-in page asks you to wait a few seconds.

### Phone

On a phone, the menu becomes a drawer, the blocks stack one below the other and the Scan table becomes a
list of cards.

![Recording on a phone](img/en/gravacao-390x844.png)

---

## 11. Command line

The terminal program does the same as the screen, with the same arguments as Bufalos. Use it for
automation or for tests. Its messages are in Portuguese.

| System | How to call it |
|---|---|
| Windows | `storio-archiver-cli.exe`, inside the app folder |
| Mac | `Storio-Archiver.app/Contents/MacOS/storio-archiver-cli` |

The examples below show only `storio-archiver-cli`.

### Safety rule: the test tab

`--sheet` writes to the spreadsheet for real, and `--live` writes to tape. To test, create **a test tab**
in the spreadsheet: copy the header of the production tab, add one or two small folders and change
`Page = ...` in `config.ini` to that tab. Go back to the production tab only at the end.

### Modes and options

| Option | What it does |
|---|---|
| (none) | Opens the window. Without its own window, it opens in the web browser. |
| `--cli` | Runs the recording in the terminal, with no screen. With no other option, it is a **simulation**: it does not write to tape or change the spreadsheet. |
| `--live` | With `--cli`: **real** recording. It writes to tape and updates the spreadsheet. |
| `--dryrun` | With `--cli`: simulation (the same as passing nothing). With `--scan`: the scan uses test rules; it is only for testing the app. |
| `--sheet` | With `--cli`: simulates the tape, but writes to the spreadsheet **for real** (`Processando`, job `99999`, `Concluido`). It also accepts `-sheet` and `--dryrun-sheet`. Only on the test tab. |
| `--ignore-schedule` | With `--cli`: ignores the scheduler and starts right away. |
| `--scan PATH` | Scans the path and shows the table in the terminal. In this mode the app does not really query the P5 catalog, as in Bufalos (PEND-09): for the P5 column, use the Scan page on screen. |
| `--auto-add` | With `--scan`: adds the folders that are not logged to the spreadsheet, with status `AutoLogagem`. Careful: since `--scan` does not query P5, folders that are already on tape also go in (PEND-09). |
| `--server` | Runs with no window. The screen is available in the web browser. |
| `--port N` | Port of the local server (the default is `web_port`). |
| `--no-browser` | Does not open the web browser by itself. |
| `--data-dir FOLDER` | Uses another data folder ([section 3](#data-folder)). |
| `--selftest` | Checks that the app starts and answers, shows `autoteste: ok` ("self-test: ok") and exits. |
| `--version` | Shows the version and exits. |
| `-h`, `--help` | Shows the help for the options. |

If you pass more than one `--cli` mode, this order wins: `--sheet`, then `--live`, then simulation.
`--scan` comes before `--cli`.

### Examples

Simulate the queue now, without waiting for the scheduler:

```text
storio-archiver-cli --cli --ignore-schedule
```

Simulate while writing to the test tab:

```text
storio-archiver-cli --cli --sheet --ignore-schedule
```

Record for real, following the scheduler:

```text
storio-archiver-cli --cli --live
```

Compare a base folder with the spreadsheet (without changing anything):

```text
storio-archiver-cli --scan "Y:\01_CLIENTE"
```

With `--auto-add` at the end, the folders that are not in the spreadsheet go into it as `AutoLogagem`.
Use it only if you already know that none of them is on tape.

Run with no window, with the screen in the web browser:

```text
storio-archiver-cli --server --no-browser
```

With `--server`, the terminal shows the address with a sign-in code («Para entrar neste computador: ...»,
"to sign in on this computer"). Open that address on this computer to sign in without a password. To
quit, press Ctrl+C.

### Stop in the terminal

With `--cli`, press Ctrl+C **once**: the app stops at the next safe point, without cutting the running
job, and shows «PROCESSAMENTO INTERROMPIDO A PEDIDO» ("processing stopped on request"). A second Ctrl+C
quits right away.

### Exit codes

| Code | When |
|---|---|
| `0` | It finished. (As in Bufalos, also after a «Critical error» in the flow.) |
| `1` | Error: the data folder could not be prepared, or the app had an unexpected error. |
| `3` | `--server` with the app already open on the same data folder. |
| `130` | Stopped by Ctrl+C: both the safe stop of the first Ctrl+C and the immediate quit of the second. |

> `--cli` and `--scan` do not check whether the app is already open. **Do not run `--cli` while the window
> is recording** on the same data folder: there would be two recordings at the same time.

---

## 12. Quitting and single instance

### Quit

- **In the window:** close the window or click «Quit», in the «Actions» block of Recording.
- The «Quit» button always opens the «Quit Storio-Archiver?» page. Confirm with «Quit».
- Closing the window with no recording running closes the app right away.
- With a recording running, both ways show «Quit Storio-Archiver?» with a warning. If you quit, the app stops following the job
  and the spreadsheet does not get the final status (the row stays as `Processando`). The job already
  sent to P5 stays there. «Cancel» takes you back to Recording.
- **With `--server` and `--cli`:** press Ctrl+C in the terminal.

After quitting, the last line of `ingest.log` says «Storio-Archiver encerrado» ("Storio-Archiver
closed").

### Single instance

Only one Storio-Archiver runs per data folder. If you open the app again while it is already open, it does
not open another one: a window shows, linked to the one that was already open. Closing that second window
does not quit the app. With `--server`, the second launch says «O Storio-Archiver já está aberto nesta
pasta de dados.» ("Storio-Archiver is already open on this data folder") and exits with code 3.

---

## 13. Common problems

| Symptom | Likely cause | What to do |
|---|---|---|
| Recording fails at the «Connection» step. | Wrong P5 IP, user or password; P5 turned off; network blocked. | Check `ip`, `user` and `password`. See if the P5 server answers on the network. Turn on debug mode and look at the P5 monitor and at `logs/p5-transcricao.log`. |
| SSH fails. | `use_ssh = true` with wrong SSH data, a closed port or `nsdchat` in another place on the server. | Check `ssh_host`, `ssh_port`, `ssh_user`, `ssh_password` or `ssh_key_path`, and `ssh_nsdchat_path`. Test SSH with another program. Keep in mind: the app accepts the server key without checking it (PEND-16). |
| Without SSH, the app cannot find `nsdchat`. | P5 is not installed on this computer, or it is in another folder. | Fill in `nsdchat_path` or use SSH. |
| Red «Read-only spreadsheet» bar. | The Google key is missing or wrong, or the spreadsheet was not shared with the service account. | Click «Stop». Check the `json` key and the file in the data folder. Share the spreadsheet as Editor with the service account email. Close the app and open it again. |
| «Nothing pending» while the spreadsheet has rows. | Wrong tab in `Page`, or a status other than `Processar`/`AutoLogagem`. | Check `Page` in «Settings loaded» and the status text. For `Logado`, check «Process Logado». |
| «Settings file not found». | There is no `config.ini` in the data folder. | Import from Bufalos or copy the file ([section 3](#no-settings-file)). Check the folder in «This device». |
| Recording started by itself when the app opened. | Scheduler on (the default is on). | This is the automatic start. Click «Cancel schedule» if you did not want it. To stop it from happening, uncheck «Scheduler on», click «Save» and choose «Cancel the schedule». |
| I turned the scheduler on and nothing was recorded. | The box is on but nothing is scheduled. | Look at the sentence in the Scheduler block. If it says «On, but nothing scheduled», click «Schedule recording». |
| It stays in «Waiting for the scheduler». | The time is outside the From/To window. | Wait for the window, change the times or turn off the scheduler. |
| On Mac, the folder is not found at «Local read». | `path_map_<letter>` is missing for the spreadsheet drive, or the volume is not mounted. | Mount the volume in Finder and set, for example, `path_map_y = /Volumes/EXEMPLO`. |
| The screen opens on another port, not 8765. | Another program was using the port. | Nothing to do on this computer: the window gets in by itself. For the network, use the address in «Address for the other computer», or free the port and open the app again. For a fixed port, change `web_port`. |
| Yellow card «P5 waiting for a tape», 0 % and «Stalled: no tape». | P5 asks for a writable tape from the pool («Volumes required in pool …» in the job report) and the tape in the drive does not fit. | Load into the named drive a tape from that pool with free space (or a new tape labeled for the pool), or resolve the request in the P5 console. The app keeps waiting and does not cancel the job. |
| Yellow card «P5 waiting for a free drive» and «Stalled: drive busy». | P5 says «Cannot obtain stream»: all drives of the pool are busy with another job. | Check in P5 which job or task is using the drive and wait for it to end (or cancel it in P5). The app keeps waiting and does not cancel the job. |
| `LOG-SSH-IDLE` line (warning) in the log. | The SSH server closed the idle connection. | Nothing to do: the app reconnects on the next query. |
| Blank page on Windows. | The *Microsoft Edge WebView2 Runtime* is missing. | Install the WebView2 Runtime from the Microsoft website and open the app again. Meanwhile, the app opens in the default web browser. |
| The Mac says the app cannot be opened. | The app is not signed (Gatekeeper). | Right-click → *Open*, or *System Settings* → *Privacy & Security* → *Open Anyway* ([section 2](#mac)). |
| The Mac does not connect to P5. | Local network permission was denied. | *System Settings* → *Privacy & Security* → *Local Network*: turn on Storio-Archiver. |
| The other computer cannot open the address. | Network access is off, the app was not reopened, the firewall is blocking, or the computers are on different networks. | Check «Network» in Settings, open the app again, allow it in the firewall on private networks and use the address shown. |
| The browser warns that the certificate is not trusted. | It is the app's own certificate (HTTPS). | Compare the SHA-256 fingerprint with the one in Settings and accept ([section 10](#https-and-the-certificate-warning)). |
| «Too many attempts. Wait...» | Wrong password several times. | Wait the time shown and try again. |
| «Your session expired». | 30 minutes without use over the network, or 12 hours in total. | Sign in again. |
| Opening the app again does not open a second, separate window. | Single instance. | This is expected ([section 12](#single-instance)). |
| The «Inferred Job ID» bar showed up. | P5 did not return a clean number. | Check the job in P5 before you trust the result ([section 5](#recording-warnings)). |
| The row ended as `Estado não identificado`. | P5 did not say how the job ended. | Check the job in P5 itself and fix the status in the spreadsheet. |
| The spreadsheet has repeated rows after «Add». | The folders were already in the spreadsheet. | Delete the repeated rows. Next time, use «Select not in the spreadsheet» first. |

If the problem goes on, use «Export for support» ([section 8](#export-for-support)) and send the `.zip`.

---

## 14. Glossary

| Term | What it is |
|---|---|
| **Archiware P5** | The program that controls writing to tape. Storio-Archiver only tells it what to write. |
| **LTO** | The type of magnetic tape used to keep the material. |
| **Job** | A recording task in P5. Each job has a number, the Job ID. |
| **Archive plan** | The P5 rule that says where and how to write (`p5_plan_id`). |
| **Catalog** | The P5 list of everything already archived. |
| **nsdchat** | The P5 program that takes commands. The app uses it over SSH or on this computer. |
| **SSH** | A safe way to send commands to another computer over the network. |
| **awsock** | The way the app signs in to P5 with user and password. |
| **Queue** | The spreadsheet rows with status `Processar`, `AutoLogagem` (and `Logado`, if asked). |
| **AutoLogagem** | Status of the rows that the Scan added to the spreadsheet. |
| **Logado (Logged)** | A folder that shows as archived in P5 or as done in the spreadsheet. |
| **Simulation (dry run)** | A practice run: it does not write to tape or change the spreadsheet. |
| **Debug mode** | Diagnostic mode: it shows the simulation and the P5 monitor. |
| **Scheduler** | The rule that limits recording to a time window. |
| **Data folder** | The folder where the app keeps `config.ini`, the Google key and the logs. |
| **Portable mode** | When `config.ini` sits next to the program and that folder becomes the data folder. |
| **Service account** | The Google account, in a `.json` file, that the app uses to write to the spreadsheet. |
| **HTTPS** | An encrypted connection over the network. |
| **Fingerprint (SHA-256)** | A code that identifies the HTTPS certificate. It lets you check that you are on the right app. |
| **PEND-xx** | A behavior inherited from Bufalos that was kept and waits for the project owner's decision. The list is in `docs/pendencias.md`. |
