# MTR Arrival Alarm

Terminal prototype that estimates your train's progress on a direct Tuen Ma Line (TML) journey and warns you before your destination. It uses station-level MTR Next Train API estimates, so the train and position are inferred, not confirmed. See [doc/proposal.md](doc/proposal.md), [doc/high-level-design.md](doc/high-level-design.md) and [doc/detailed-design.md](doc/detailed-design.md).

## Setup (Windows PowerShell)

The project uses the existing `.venv` (Python 3.13). Tools are invoked through its interpreter, so activation is not needed. Python 3.10+ is declared in `pyproject.toml`; only 3.13 has been tested.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

If `.venv` has no pip, run `.\.venv\Scripts\python.exe -m ensurepip --upgrade` first. To create an environment from scratch: `python -m venv .venv`.

## Run

```powershell
.\.venv\Scripts\python.exe -m mtr_alarm
```

Enter start and destination station codes (for example `TAW` and `HUH`), press Enter when you are on the train, and keep the terminal open. Polling is every 30 seconds; Ctrl+C stops it.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m ruff check mtr_alarm tests
.\.venv\Scripts\python.exe -m ruff format --check mtr_alarm tests
```

Tests use fake transport, input/output and clock; they need no network access.
