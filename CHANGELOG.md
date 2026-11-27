# Changelog

## 0.1.4 - 2026-11-27

- `promptpin deploy` printed the pinned ref twice ("pinned greeter@promptpin/greeter@v1"); it now prints "pinned greeter@v1" (same fix in the gate-blocked message). History still records the full tag name.
- Import order fixed; ruff format applied to src and tests.

## 0.1.3 - 2026-11-27

- New: `promptpin --version`.
- Docs: the serving-log example now writes to `.promptpin/state.db`, the file
  `promptpin log stats` reads. The old example wrote to `./state.db`, so stats showed 0 events.

## 0.1.2 - 2026-11-27

- Fix: output is now UTF-8 on consoles that are not, so non-ASCII prompts no longer crash.
- The "no commits yet" error now shows the exact git command to run.
- Tests: added an empty `tests/__init__.py` so the suite runs even when another `tests` package is installed.
