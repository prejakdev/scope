# SCOPE

Username reconnaissance from the terminal.

Developed by prejak.

## About

SCOPE searches for a username across public platforms and lists the profiles it finds, organized by category. A search covers popular sites by default and thousands of sites with `--full`.

- Results grouped in a single terminal panel
- Local search history
- Reports in HTML, TXT and JSON
- Layout adapted to desktop and mobile terminals

## Installation

Requires Python 3.12 or later and Git.

### Windows

```powershell
git clone https://github.com/prejakdev/scope.git
cd scope
py -m venv .venv
.venv\Scripts\activate
pip install -e .
```

### Linux and macOS

```sh
git clone https://github.com/prejakdev/scope.git
cd scope
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Android (Termux)

```sh
pkg install python git libxml2 libxslt clang make cmake libjpeg-turbo zlib freetype
git clone https://github.com/prejakdev/scope.git
cd scope
pip install -e .
```

## Quick start

```sh
scope s username
scope export
```

If the `scope` command is not found, use `python -m scope`.

## Commands

### Search

| Command | Description |
|---|---|
| `scope s NAME` | Search popular sites |
| `scope s NAME --full` | Search every available site |
| `scope s NAME -c social` | Search one category |
| `scope s NAME -p github` | Search one site |
| `scope s NAME -d` | Show all results, including misses and errors |
| `scope s NAME --no-cache` | Ignore cached results |
| `scope s NAME --no-save` | Do not save the search |

Categories: `social`, `development`, `communities`, `gaming`, `media`, `professional`, `publishing`, `messaging`, `creative`, `other`.

### History

| Command | Description |
|---|---|
| `scope h` | List saved searches |
| `scope h -n 50` | List more searches |
| `scope show ID` | Open a saved search |
| `scope rm ID` | Delete a saved search |
| `scope rm --all` | Delete all history |

### Reports

| Command | Description |
|---|---|
| `scope export` | HTML report of the latest search |
| `scope export ID` | HTML report of a saved search |
| `scope export ID -f txt` | Text report |
| `scope export ID -f json` | JSON report |
| `scope export ID -f all` | All formats |

### Sites

| Command | Description |
|---|---|
| `scope ls` | Catalog summary |
| `scope ls NAME` | Find a site |
| `scope ls -c gaming` | List one category |
| `scope i ID` | Show site details |
| `scope test ID` | Test a site |

### System

| Command | Description |
|---|---|
| `scope` | Show all commands |
| `scope cfg` | Show settings |
| `scope version` | Show the version |

## Configuration

Settings are read from `~/.config/scope/config.toml`, or from the path in `SCOPE_CONFIG`. On Windows, write paths in single quotes.

| Key | Default | Description |
|---|---|---|
| `concurrency` | `10` | Parallel requests, from 1 to 50 |
| `timeout` | `10` | Seconds per request, from 1 to 120 |
| `retries` | `2` | Retries for failed requests, from 0 to 2 |
| `cache_ttl` | `3600` | Seconds a result is reused, from 0 to 86400 |
| `data_dir` | `~/.local/share/scope` | Folder for history, cache and reports |

## Privacy

History and reports are stored on your device. The username you search is sent to the sites being checked.

## License

MIT
