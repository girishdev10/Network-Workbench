# Network Workbench

Network Workbench is a web interface for everyday networking tools. A small Python server runs on your own computer, and you use the tools from your browser. It is meant for learning and practising networking: you can see which command a set of options produces, run it, and read the result.

## Contents
1. [Features](#features)
2. [How it works](#how-it-works)
3. [Project layout](#project-layout)
4. [Setup](#setup)
5. [Ports](#ports)
6. [The tools](#the-tools)
7. [Pages](#pages)
8. [Examples](#examples)
9. [Security](#security)
10. [Online preview](#online-preview)
11. [Improvements](#improvements)
12. [Limitations](#limitations)
13. [Troubleshooting](#troubleshooting)

## Features
- Build commands from flag cards, or edit the command text yourself
- Readable netstat tables with plain-English column names, summary cards and charts
- A real terminal in the browser
- Commands that keep running while you move between pages
- File and folder upload, safe archive extraction and path suggestions
- Install commands that match your operating system
- Dark and light themes, with animations you can switch off

## How it works
    Browser (index.html)  <-- HTTP and WebSocket -->  server.py  -->  netstat, nc, ssh, tar...

- **FastAPI and Uvicorn** serve the page and the API.
- A **WebSocket** carries live output to the browser and your typing back to the program.
- Each command runs in a **pseudo-terminal**, so password prompts and Ctrl+C work.
- **xterm.js** draws the terminal in the browser.
- Each command is a **job** on the server, so leaving a page does not stop it.

## Project layout
| Path | Purpose |
|---|---|
| `server.py` | Local server: checks requests, runs commands, handles files |
| `static/index.html` | The whole web interface |
| `requirements.txt` | Python packages |
| `.gitignore` | Keeps private and generated files out of Git |
| `workspace/` | Created at run time. Commands start here; uploads and received files are stored here |
| `audit.log` | Created at run time. Times and names of started tools |

## Setup
You need macOS or Linux (on Windows, use WSL), Python 3.11.4 or newer, and internet access in the browser to load the terminal library.

    python3 -m venv .venv
    . .venv/bin/activate
    pip install -r requirements.txt
    python3 server.py

Open the full link printed in the terminal. Stop the server with Ctrl+C.

### Installing the tools
| System | Command |
|---|---|
| macOS (Homebrew) | `brew install nmap netcat` |
| macOS (MacPorts, for cryptcat) | `sudo port install cryptcat` |
| Debian, Ubuntu, Kali | `sudo apt install net-tools netcat-openbsd netcat-traditional ncat cryptcat openssh-client` |

## Ports
A port is a number that tells the computer which program should receive a connection.

**The web app** uses port 8765 by default. To change it:

    python3 server.py --port 9000
    python3 server.py -p 23456

The link looks like `http://127.0.0.1:9000/#TOKEN`:

- `127.0.0.1` means this computer only.
- `9000` is the port.
- `TOKEN` is a random password, new each time the server starts.

**Your connections** made with netcat or ncat use their own ports, separate from the web app's port.

| Range | Meaning |
|---|---|
| 1 to 1023 | Well-known ports, such as 22 (SSH), 80 (HTTP) and 443 (HTTPS). Listening may need `sudo` |
| 1024 to 49151 | Registered ports, a good choice for practice |
| 49152 to 65535 | Temporary ports |

## The tools
| Tool | What it does |
|---|---|
| netstat | Shows connections, listening ports, routes and interfaces |
| netcat | Sends and receives data over TCP or UDP |
| nc.traditional | The older netcat variant (mostly Linux) |
| cryptcat | Netcat with encryption. Always set your own key with `-k` |
| ncat | Netcat from the Nmap project, with TLS and allow or deny lists |
| SSH | Logs in to another computer securely |
| SCP | Copies files over SSH |
| tar | Creates, lists and extracts archives |

Some netstat options mean different things on macOS and Linux. Check `man netstat` if a result looks unexpected.

## Pages
- **Dashboard:** which tools are installed, and recent activity with a Clear history button.
- **Tool pages:** flag cards, command box, output and a Clear output button.
- **Terminal:** a bash shell that starts in `workspace`.
- **Running:** view or stop commands that are still active.
- **History:** commands run since the server started.
- **Settings:** theme, animations, a printable report and saved data.

## Examples
**Chat between two programs**

1. On the ncat page choose Listener, tick `-v`, enter port `4444` and execute.
2. In the Terminal page run `nc 127.0.0.1 4444`.
3. Type a message and press Enter.

**Send a file**

1. Receiver: choose Listener, enter a port, type a new file name in "Save received as" and execute.
2. Sender: click "Choose files", enter the receiver's address and port, and execute.
3. Press Stop when the transfer has finished, if the command is still running.

**See your routes**

On the netstat page tick `-r` and execute. The `default` row shows your router.

## Security
- The server listens on `127.0.0.1` only. Never expose or host `server.py` publicly.
- Every request needs the secret token, and WebSocket connections are accepted only from the app's own page.
- The terminal can do anything your user account can.
- `sudo python3 server.py` makes the web terminal root. Prefer `sudo` for single commands.
- Do not share your link or show it in screenshots.
- Closing the browser does not stop running commands.

Use these tools only on systems you own or have permission to test.

## Online preview
`static/index.html` also works on static hosting such as GitHub Pages. It shows a "Server not running" box, lets visitors explore the pages and runs nothing.

In the repository open Settings, then Pages, and deploy from the `main` branch, `/ (root)` folder. The address is `https://USERNAME.github.io/REPOSITORY/static/index.html`.

## Improvements
| Area | Before | Now |
|---|---|---|
| Output box | Often blank after changing pages | Stays visible on every tool page |
| Terminal | Arguments for one tool only | Real shell with a prompt |
| Results | Unlabelled columns | Named, explained and colour-coded |
| Running commands | Stopped when another one started | Run side by side, with Running and History pages |
| Output sharing | Same text on every tool page | Each tool shows its own |
| Files | Send and save boxes were ignored | They work, with path suggestions |
| Errors | Server traceback when a page disconnected | Handled quietly |
| Port | Fixed | Chosen with `--port` |
| Without server | A single line of text | Full preview with a warning box |
| Design | Plain | Dashboard banner, coloured cards and animations |

## Limitations
- Uploads are limited to 500 MB, and folders with very many files may fail.
- History is cleared when the server stops.
- Very long output is trimmed to its most recent part.
- Result tables are designed for netstat; other tools show messages line by line.
- Windows is supported only through WSL.

## Ideas for later
Saved SSH profiles, several terminal tabs, transfer progress bars and editable ncat access lists.

## Troubleshooting
| Problem | Fix |
|---|---|
| Permission denied after using sudo | `sudo chown -R $(whoami) .` in the project folder |
| Address already in use | Choose another port |
| Red "Server not running" box | Start `server.py` and open the link it prints |
| "Bad token" or blank tools | Use the newest link; the token changes on every start |
| Empty terminal box | Check your internet connection and reload |