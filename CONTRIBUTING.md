# Contributing to tidyfiles

Thanks for helping improve tidyfiles. This project stays small on purpose: a safe folder organizer with preview, apply, and undo.

## Setup

Python 3.9 or newer is required. Runtime code uses only the standard library.

```bash
git clone https://github.com/ZubinMehta1111111/tidyfiles.git
cd tidyfiles
python -m venv .venv
```

On Unix:

```bash
source .venv/bin/activate
python -m pip install -e .
```

On Windows:

```bash
.venv\Scripts\activate
python -m pip install -e .
```

## Tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

Please add or update tests for any behavior change. Tests should use temporary directories and must not touch the real home directory or filesystem root except to confirm those paths are refused.

## Pull requests

1. Keep changes focused. Skip features that are not needed for organizing a folder and undoing that work.
2. Do not add runtime dependencies.
3. Preserve the safety rules: preview by default, never delete or overwrite files, and keep undo working after an interrupted run.
4. Run the test suite before opening a pull request.

## Code style

Match the existing layout: small modules, type hints, and clear error messages. Prefer the standard library over new tools.
