# KnightNudge setup

This guide covers local development setup: Python dependencies, the Lichess
puzzle dataset, Stockfish, configuration, and starting the app. For system
design, see [Architecture](ARCHITECTURE.md); for product goals, see
[Project requirements](PROJECT.md).

## Requirements

- Python 3.11 or newer: [python.org/downloads](https://www.python.org/downloads/)
- Stockfish is required for chess-engine analysis. Puzzle practice and the
  rest of the app can be used without it.

The app and tests do not require an LLM or API key. The LLM settings are
reserved for a future integration.

## Install KnightNudge

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
```

If PowerShell blocks virtual-environment activation, use Command Prompt and
activate with `.venv\Scripts\activate.bat`, or run the commands below using
`.venv\Scripts\python.exe` instead of `python`.

## Download and import the Lichess puzzle dataset

1. Download
   [`lichess_db_puzzle.csv.zst`](https://database.lichess.org/lichess_db_puzzle.csv.zst)
   from the official [Lichess open database](https://database.lichess.org/).
2. Put the downloaded file in `data/puzzles/`.
3. Install the small Python decompression dependency:

   ```powershell
   python -m pip install zstandard
   ```

4. Decompress the archive into the CSV format expected by the importer:

   ```powershell
   @'
   from pathlib import Path
   import zstandard

   source = Path("data/puzzles/lichess_db_puzzle.csv.zst")
   target = Path("data/puzzles/lichess_db_puzzle.csv")
   with source.open("rb") as compressed, target.open("wb") as csv_file:
       zstandard.ZstdDecompressor().copy_stream(compressed, csv_file)
   '@ | python
   ```

5. Import the CSV into KnightNudge's SQLite database:

   ```powershell
   python -m src.puzzles.import_cli data/puzzles/lichess_db_puzzle.csv
   ```

The import can take a while and needs disk space for both the compressed
download and the extracted CSV. Both files are local data and should not be
committed. Lichess publishes the dataset under
[CC0](https://creativecommons.org/publicdomain/zero/1.0/).

To save a report of invalid CSV rows, add an error-report path:

```powershell
python -m src.puzzles.import_cli `
  data/puzzles/lichess_db_puzzle.csv `
  --errors data/puzzles/import_errors.csv
```

## Install Stockfish

1. Download the build for your operating system from the
   [official Stockfish download page](https://stockfishchess.org/download/).
2. Extract the archive and locate the Stockfish executable (for Windows, it
   is usually `stockfish.exe`).
3. Either add its folder to `PATH`, or configure its full path as described
   below.

Stockfish is not bundled with KnightNudge. If you redistribute Stockfish,
follow the license included with its distribution.

## Configure and run

Copy the example environment file and edit the Stockfish path:

```powershell
Copy-Item .env.example .env
```

In `.env`, set `STOCKFISH_PATH` to the executable's full path. For example:

```dotenv
STOCKFISH_PATH='C:\Tools\Stockfish\stockfish.exe'
```

You can leave `STOCKFISH_PATH` blank if the executable is already on `PATH`.
The default SQLite database path is `data/knightnudge.sqlite3`; change
`KNIGHTNUDGE_DATABASE_PATH` in `.env` to use another file.

Start the app from the repository root:

```powershell
python -m uvicorn src.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. The
database is created automatically. The puzzle import command uses the same
default database path.

## Run tests

```powershell
python -m pytest
```

Tests use temporary databases and mocked engine communication. They do not
require the puzzle dataset, Stockfish, or network access.
