"""Deploy gates (required recorded evals) and the promotion rule."""

import pytest

from promptpin import deploys, gitutil, statedb
from promptpin.cli import main
from promptpin.config import Config
from promptpin.errors import DeployError
from tests.conftest import CLASSIFIER_V2, commit_prompt, release

GATES = "deploy_gates:\n  production:\n    - {suite: nightly, metric: accuracy, min: 0.9}\n"


def _gated(repo, extra=""):
    (repo / "promptpin.yaml").write_text(GATES + extra, encoding="utf-8")
    release(repo, "classifier", "v1")
    return gitutil.resolve_prompt_ref(repo, "classifier", "v1")[0]


def _eval(repo, sha, value, metric="accuracy", suite="nightly"):
    conn = statedb.connect(repo)
    try:
        statedb.record_eval(
            conn,
            prompt="classifier",
            ref="v1",
            resolved_sha=sha,
            suite=suite,
            dataset_sha="ds",
            metric=metric,
            value=value,
            recorded_by="t",
        )
    finally:
        conn.close()


def test_missing_eval_blocks_with_exact_command(prompt_repo, capsys):
    _gated(prompt_repo)
    assert main(["--repo", str(prompt_repo), "deploy", "classifier@v1", "--env", "production"]) == 1
    err = capsys.readouterr().err
    assert "nightly" in err and "accuracy" in err
    assert "promptpin eval record --prompt classifier --ref v1 --suite nightly" in err
    assert "production" not in deploys.read_lock(prompt_repo)


def test_passing_eval_deploys(prompt_repo):
    sha = _gated(prompt_repo)
    _eval(prompt_repo, sha, 0.93)
    assert deploys.deploy(prompt_repo, "classifier", "v1", "production")["sha"] == sha


def test_latest_failing_eval_blocks_even_if_older_passed(prompt_repo):
    sha = _gated(prompt_repo)
    _eval(prompt_repo, sha, 0.95)
    _eval(prompt_repo, sha, 0.85)
    with pytest.raises(DeployError, match="0.85"):
        deploys.deploy(prompt_repo, "classifier", "v1", "production")


def test_other_suite_or_metric_does_not_count(prompt_repo):
    sha = _gated(prompt_repo)
    _eval(prompt_repo, sha, 0.99, suite="smoke")
    _eval(prompt_repo, sha, 0.99, metric="f1")
    with pytest.raises(DeployError, match="missing"):
        deploys.deploy(prompt_repo, "classifier", "v1", "production")


def test_ungated_env_deploys_freely(prompt_repo):
    _gated(prompt_repo)
    assert deploys.deploy(prompt_repo, "classifier", "v1", "staging")["sha"]


def test_override_deploys_and_records_reason(prompt_repo, capsys):
    _gated(prompt_repo)
    code = main(
        [
            "--repo",
            str(prompt_repo),
            "deploy",
            "classifier@v1",
            "--env",
            "production",
            "--override-gate",
            "hotfix, evals tomorrow",
        ]
    )
    assert code == 0
    pin = deploys.read_lock(prompt_repo)["production"]["classifier"]
    assert "gate override: hotfix, evals tomorrow" in pin.note
    capsys.readouterr()
    main(["--repo", str(prompt_repo), "history", "--env", "production"])
    assert "gate override: hotfix, evals tomorrow" in capsys.readouterr().out
    main(["--repo", str(prompt_repo), "audit", "--prompt", "classifier"])
    assert "gate override: hotfix, evals tomorrow" in capsys.readouterr().out


def test_empty_override_reason_rejected(prompt_repo):
    _gated(prompt_repo)
    with pytest.raises(DeployError, match="reason"):
        deploys.deploy(prompt_repo, "classifier", "v1", "production", override_gate="  ")


@pytest.mark.parametrize(
    "bad",
    [
        "deploy_gates: [1]\n",
        "deploy_gates:\n  production: {suite: s}\n",
        "deploy_gates:\n  production:\n    - {suite: s, metric: m}\n",
        "deploy_gates:\n  production:\n    - {suite: s, metric: m, min: high}\n",
    ],
)
def test_bad_gate_config_rejected(tmp_path, bad):
    (tmp_path / "promptpin.yaml").write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError, match="deploy_gates"):
        Config.load(tmp_path)


PROMOTE = "promote_from:\n  production: staging\n"


def _promo_repo(repo):
    (repo / "promptpin.yaml").write_text(PROMOTE, encoding="utf-8")
    release(repo, "classifier", "v1")
    deploys.deploy(repo, "classifier", "v1", "staging")
    commit_prompt(repo, "classifier", CLASSIFIER_V2, "v2 text")
    release(repo, "classifier", "v2")


def test_production_requires_sha_pinned_in_staging(prompt_repo):
    _promo_repo(prompt_repo)
    with pytest.raises(DeployError, match="staging"):
        deploys.deploy(prompt_repo, "classifier", "v2", "production")
    deploys.deploy(prompt_repo, "classifier", "v1", "production")  # v1 is in staging
    deploys.deploy(prompt_repo, "classifier", "v2", "staging")
    assert deploys.deploy(prompt_repo, "classifier", "v2", "production")["sha"]


def test_promotion_without_any_staging_pin_blocks(prompt_repo):
    (prompt_repo / "promptpin.yaml").write_text(PROMOTE, encoding="utf-8")
    release(prompt_repo, "classifier", "v1")
    with pytest.raises(DeployError, match="not pinned in 'staging'"):
        deploys.deploy(prompt_repo, "classifier", "v1", "production")


def test_promotion_override_records_reason(prompt_repo):
    _promo_repo(prompt_repo)
    deploys.deploy(prompt_repo, "classifier", "v2", "production", override_gate="staging is down")
    pin = deploys.read_lock(prompt_repo)["production"]["classifier"]
    assert "gate override: staging is down" in pin.note


@pytest.mark.parametrize("bad", ["promote_from: staging\n", "promote_from:\n  production: [a]\n"])
def test_bad_promote_from_rejected(tmp_path, bad):
    (tmp_path / "promptpin.yaml").write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError, match="promote_from"):
        Config.load(tmp_path)
