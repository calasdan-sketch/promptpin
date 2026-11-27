<!-- Image URLs are absolute on purpose: GitHub resolves relative paths, PyPI does not. -->
![promptpin: Git-native prompt versions, pins and deploys.](https://raw.githubusercontent.com/calasdan-sketch/promptpin/master/docs/brand/promptpin-banner.png)

**Keep your prompts as files in your own git repo: versions are commits and tags, and deployments are pins in a committed `promptpin.lock`.**

```bash
pip install promptpin && promptpin init
```

Needs Python 3.9 or newer and git. Local-first: no server, no vendor database, nothing on your request hot path. Run it inside a git repo.

```text
$ promptpin init
wrote promptpin.yaml
wrote example prompts\greeter.yaml
wrote .gitignore

next steps:
  1. edit prompts/greeter.yaml, then: git add -A && git commit -m 'add greeter'
  2. promptpin release greeter            # tags promptpin/greeter@v1
  3. promptpin deploy greeter@v1 --env staging
$ promptpin validate
all prompts valid
$ promptpin release greeter
released greeter@v1 → promptpin/greeter@v1 (06d43c4)
  model=gpt-4o-mini params={'temperature': 0.7}
deploy it: promptpin deploy greeter@v1 --env <env>
$ promptpin deploy greeter@v1 --env production
pinned greeter@promptpin/greeter@v1 → 06d43c4 on production
  previous: (none — first deploy)
  model=gpt-4o-mini
  committed promptpin.lock as 79c4fed
$ promptpin status
## production
  greeter                  v1           06d43c4  gpt-4o-mini        by demo 2026-11-27T20:28:01Z
$ promptpin history --env production
2026-11-27 20:28 UTC  production   greeter              promptpin/greeter@v1     → 06d43c4 by demo
```

*Real output from a throwaway repo (also in [docs/brand/demo-transcript.txt](https://github.com/calasdan-sketch/promptpin/blob/master/docs/brand/demo-transcript.txt)). The `init` step also printed its next-steps list, so you can follow along without this README.*

- **Versions are git.** A prompt is one file in `prompts/`; a release is a namespaced tag like `promptpin/greeter@v1`; `git blame` is your audit trail.
- **Deploys are pins.** `promptpin deploy` writes the resolved SHA into `promptpin.lock` per environment. `rollback` re-pins the previous SHA. Optional gates can require recorded eval scores first.
- **Serving is a file.** Your app loads an exported bundle (hash-checked against the pin) and can log which SHA served each request.

[![PyPI](https://img.shields.io/pypi/v/promptpin)](https://pypi.org/project/promptpin/)
![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/pypi/pyversions/promptpin)

---

## Limits up front

- Eval scores are recorded evidence, not proof; the deploy ledger and eval store are local to one machine (`.promptpin/state.db`).
- No hosted UI, no prompt composition, no automatic eval runs, no RBAC.
- Secret scanning in `validate` is a best-effort heuristic. The serving log has no automatic rotation.

The full list is under [Limitations (honest)](#limitations-honest).

## Why not Langfuse / PromptLayer / Maxim?

They're good tools — but your prompts live in *their* database. Langfuse
self-hosted still means Postgres + ClickHouse + workers to operate, and
versions are created via their UI/API. (Humanloop's users learned the hard
way in September 2025: when the vendor shuts down, your version history goes
with it.)

promptpin's bet: **the registry is the git repo you already have.**
Prompt changes go through PR review. `git log -p promptpin.lock` *is* your
deployment history. `git blame prompts/classifier.yaml` *is* your audit
trail. Your app reads a pinned bundle file at startup — no fetch, no cache
TTL, no 2am "why is production serving the wrong prompt."

## Concepts

| Concept | Implementation |
|---|---|
| Prompt | One file in `prompts/`: `<name>.yaml` or `<name>.md` (frontmatter + Markdown) |
| Version | Git commit SHA (the truth); human name = tag `promptpin/<name>@v3` |
| Release | `promptpin release <name>` creates the next version tag |
| Deploy | `promptpin deploy <name>@v3 --env production` pins the resolved SHA into the committed `promptpin.lock` |
| Rollback | `promptpin rollback <name> --env production` re-pins the previous SHA |
| Serving | App loads a `promptpin export` bundle; logs which SHA served each request |

## Quickstart

```bash
promptpin init                                   # scaffold config + example prompt
# edit prompts/greeter.yaml, then:
git add -A && git commit -m "tune greeter"
promptpin release greeter                        # → promptpin/greeter@v1
promptpin deploy greeter@v1 --env staging        # pin v1 to staging
promptpin deploy greeter@v1 --env production --note "looks good in staging"
```

### The 9am question: "why did accuracy drop?"

```bash
promptpin diff summarizer v12 v13
```

Three panels: **template** (unified diff), **config** (model/params/variables
changes), and **recorded evals** — scores attached to each version, shown with
their suite and dataset provenance. The eval panel is labeled what it is:
*recorded measurements, not proof the prompt change caused them.*

```bash
# attach eval evidence (suite + dataset are required provenance)
promptpin eval record --prompt summarizer --ref v13 \
  --suite nightly --dataset-sha 9f2c... \
  --metric accuracy=0.91 --metric latency_p50_ms=180
```

### Deploy gates: no eval evidence, no deploy

```yaml
# promptpin.yaml
deploy_gates:
  production:
    - {suite: nightly, metric: accuracy, min: 0.9}
```

`promptpin deploy` to `production` now requires a recorded eval for that
prompt at the exact SHA being deployed. The **latest** record per
(suite, metric) must be at or above `min`: a newer failing score blocks even
if an older one passed. Missing evidence blocks too, and the error prints the
`promptpin eval record` command to run. Exit code is 1.

`--override-gate "reason"` deploys anyway. The reason is stored in the deploy
ledger and the lock-file note, so it shows up in `history` and `audit`.
`rollback` does not check gates: it restores a pin the env already had.

To stop deploys that skip staging, add a promotion rule:

```yaml
promote_from:
  production: staging
```

`production` then only accepts the SHA that is **currently** pinned in
`staging` for that prompt (per `promptpin.lock`). Earlier staging pins do not
count. The same `--override-gate "reason"` escape hatch applies.

Gates check recorded evidence; they cannot prove the evidence is real (see
Limitations). Evals live in the local `.promptpin/state.db`, so the gate only
sees evals recorded on the machine that runs the deploy.

### Runtime: serve pinned prompts, log what served

```bash
# at build time: export the pinned templates for an env
promptpin export --env production --out ./prompt-bundle
# bundle ./prompt-bundle with your app — no git needed at runtime
```

```python
from promptpin import load_bundle, render_template, log_serve

bundle = load_bundle("./prompt-bundle")          # hash-checked against the pin
p = bundle["classifier"]
text = render_template(p["template"], ticket_text=ticket)

response = llm.chat(model=p["model"], **p["params"], messages=[{"role": "user", "content": text}])

log_serve(".promptpin/state.db", prompt="classifier", sha=p["sha"],
          model=p["model"], request_id=req.id, latency_ms=elapsed_ms)
```

`log_serve` runs inline: each call opens the database, inserts one row and
commits. Measured with `python tests/bench_log_serve.py` on a Windows 11
desktop SSD (Python 3.11, SQLite 3.53): about 5 ms p50 and 6-7 ms p95 per
call. Your numbers depend on disk and OS; measure before putting it on a hot
path, and use `sample_rate` to log a fraction of requests. It never raises on
storage errors and waits at most ~50 ms for a locked database: it warns and
returns `False`, so a logging problem cannot break the request.

`promptpin log stats` reads `.promptpin/state.db` inside the repo it is run from,
so that is the path used above. If your app runs elsewhere, log to a file there and
copy it to that path before running the stats command; promptpin does not collect it for you.

```bash
promptpin log stats --prompt classifier --env production --since 24h
# which SHA served how many requests, avg latency, error rate per version
```

### Everyday commands

```bash
promptpin list                        # prompts + latest released version
promptpin versions classifier          # all released versions
promptpin show classifier@v2 --var ticket_text="login broken"
promptpin status                      # what's pinned where
promptpin history --env production    # deploy ledger
promptpin validate                    # schema + variable + secret checks (CI-friendly)
promptpin audit --prompt classifier   # git history + deploys: who changed what
promptpin lock --env production --out manifest.yaml   # minimal runtime manifest
```

## Prompt file format

`prompts/classifier.yaml`:

```yaml
name: classifier
description: Ticket classifier
model: gpt-4o-mini
params:
  temperature: 0.2
  max_tokens: 200
variables:
  - ticket_text
template: |
  Classify this ticket: {{ticket_text}}
  Reply with one of: bug, feature, question.
```

Or Markdown, for domain experts who don't want YAML blocks —
`prompts/summarizer.md`:

```markdown
---
name: summarizer
model: gpt-4o-mini
params:
  temperature: 0.5
variables:
  - text
---
Summarize in one sentence:

{{text}}
```

## Configuration (`promptpin.yaml`)

```yaml
prompts_dir: prompts
envs: [dev, staging, production]
log_sample_rate: 1.0        # 0..1 — sample the serving log before writing
auto_commit_deploys: true   # commit promptpin.lock on deploy (set false in CI)
```

Local state lives in `.promptpin/` (gitignored): `state.db` (deploy ledger,
evals, serving log) and the deploy mutex.

## Limitations (honest)

- **Eval scores are evidence, not proof.** Nothing stops someone recording a
  fake score — the defense is mandatory provenance (`--suite`,
  `--dataset-sha`, recorder identity), append-only history, and visible
  record counts, not prevention. `diff` never claims causation.
- **Serving log has no automatic rotation.** Use `log_sample_rate < 1` and
  `promptpin log prune --older-than 30d`. At 1.0 sampling and high traffic,
  `state.db` will grow — plan retention consciously.
- **The deploy ledger is local.** `history`/`rollback` see deploys made on
  *this* machine (`.promptpin/state.db`). The committed `promptpin.lock` is
  the cross-machine source of truth; rollback across machines means deploying
  the SHA you see in `status`.
- **Cross-machine same-env deploy races** resolve via git merge on
  `promptpin.lock`, not via locking. Different-env concurrent deploys merge
  cleanly; same-env conflicts surface as a normal merge conflict.
- **`latest` and branch deploys are allowed but flagged mutable.** The pin is
  frozen at the deploy-time SHA, but prefer tags/SHAs for production.
- **Secret scanning is a best-effort heuristic** (`validate` warns on
  obvious patterns). It will miss things. Use pre-commit hooks for real
  secret hygiene, and never commit secrets in prompts.
- **No prompt composition** (sub-prompt includes), no hosted UI, no
  automatic eval runs, no multi-repo sharing, no RBAC. The CLI and the lock
  file are the interface.
- If a branch and a tag share a name, git's own ref-ambiguity rules apply.

## Development

```bash
pip install -e ".[dev]"
pytest          # ~90 s: it runs real git and SQLite
ruff check src tests
ruff format --check src tests
```
