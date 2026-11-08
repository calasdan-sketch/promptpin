"""Project configuration (``promptpin.yaml``) and path helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_FILENAME = "promptpin.yaml"
LOCK_FILENAME = "promptpin.lock"
STATE_DIRNAME = ".promptpin"
DB_FILENAME = "state.db"
DEPLOY_LOCK_FILENAME = "deploy.lock"


@dataclass
class Config:
    prompts_dir: str = "prompts"
    envs: list[str] = field(default_factory=lambda: ["dev", "staging", "production"])
    log_sample_rate: float = 1.0
    auto_commit_deploys: bool = True
    # env -> [{"suite", "metric", "min"}]: recorded evals a deploy requires
    deploy_gates: dict[str, list[dict]] = field(default_factory=dict)
    # target env -> source env: target only accepts the SHA currently pinned in source
    promote_from: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, repo_root: Path) -> Config:
        path = repo_root / CONFIG_FILENAME
        if not path.exists():
            return cls()
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError(f"{CONFIG_FILENAME}: top-level document must be a mapping")
        sample_rate = float(data.get("log_sample_rate", 1.0))
        if not 0.0 <= sample_rate <= 1.0:
            raise ValueError(f"{CONFIG_FILENAME}: log_sample_rate must be between 0 and 1")
        return cls(
            prompts_dir=str(data.get("prompts_dir", "prompts")),
            envs=list(data.get("envs", ["dev", "staging", "production"])),
            log_sample_rate=sample_rate,
            auto_commit_deploys=bool(data.get("auto_commit_deploys", True)),
            deploy_gates=_parse_gates(data.get("deploy_gates") or {}),
            promote_from=_parse_promote_from(data.get("promote_from") or {}),
        )

    def dump(self) -> str:
        return yaml.safe_dump(
            {
                "prompts_dir": self.prompts_dir,
                "envs": self.envs,
                "log_sample_rate": self.log_sample_rate,
                "auto_commit_deploys": self.auto_commit_deploys,
            },
            sort_keys=False,
        )


def _parse_gates(raw: object) -> dict[str, list[dict]]:
    where = f"{CONFIG_FILENAME}: deploy_gates"
    if not isinstance(raw, dict):
        raise ValueError(f"{where} must map env -> list of {{suite, metric, min}}")
    gates: dict[str, list[dict]] = {}
    for env, items in raw.items():
        if not isinstance(items, list):
            raise ValueError(f"{where}.{env} must be a list of {{suite, metric, min}}")
        gates[str(env)] = []
        for g in items:
            ok = (
                isinstance(g, dict)
                and isinstance(g.get("suite"), str)
                and isinstance(g.get("metric"), str)
                and isinstance(g.get("min"), (int, float))
                and not isinstance(g.get("min"), bool)
            )
            if not ok:
                raise ValueError(
                    f"{where}.{env}: each gate needs suite (text), metric (text), min (number);"
                    f" got {g!r}"
                )
            gates[str(env)].append(
                {"suite": g["suite"], "metric": g["metric"], "min": float(g["min"])}
            )
    return gates


def _parse_promote_from(raw: object) -> dict[str, str]:
    ok = isinstance(raw, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw.items()
    )
    if not ok:
        raise ValueError(
            f"{CONFIG_FILENAME}: promote_from must map target env -> source env,"
            " e.g. {production: staging}"
        )
    return dict(raw)


def state_dir(repo_root: Path) -> Path:
    return repo_root / STATE_DIRNAME


def db_path(repo_root: Path) -> Path:
    return state_dir(repo_root) / DB_FILENAME


def deploy_lock_path(repo_root: Path) -> Path:
    return state_dir(repo_root) / DEPLOY_LOCK_FILENAME


def ensure_state_dir(repo_root: Path) -> Path:
    d = state_dir(repo_root)
    d.mkdir(parents=True, exist_ok=True)
    return d
