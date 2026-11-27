# Changelog

## 0.1.2 - 2026-11-27

- Fix: output is now UTF-8 on consoles that are not, so non-ASCII prompts no longer crash.
- The "no commits yet" error now shows the exact git command to run.
- Tests: added an empty `tests/__init__.py` so the suite runs even when another `tests` package is installed.
