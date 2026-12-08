"""Synthetic preparation runs verify configuration and audit artifacts."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from src.load_zbw import ZBW_COLUMNS
from src.pipelines.evaluate_humans import load_config, run_prepare


@pytest.fixture
def prepare_config(tmp_path):
    return {
        "series": [2.0, 3.0, 3.1], "seed": 42,
        "sample_policy": "baseline_v1", "exclude_special_show_flags": [1, 2, 3],
        "raw_path": str(tmp_path / "data/raw/zbw/deal-data.txt"),
        "output_dir": str(tmp_path / "runs"), "stages": ["prepare"], "tol": 1e-6, "bootstrap_reps": 2000,
    }


@pytest.fixture
def prepare_raw(tmp_path):
    frame = pd.DataFrame(-999, index=range(6), columns=ZBW_COLUMNS)
    frame = frame.assign(
        year=2004, month=2, day=2, show_id=[1, 1, 2, 3, 4, 5],
        series_id=[2., 2., 2.1, 3., 3.1, 2.], round=[1, 2, 1, 1, 1, 1],
        special_show=[0, 0, 0, 1, 0, 0],
        bank_offer=[-999, 1000, 1000, 1000, 1000, -999],
        decision=[-999, 0, 0, 0, 0, -999],
        case_1=[200000, 100000, 200000, 200000, 999999, 200000],
    )
    path = tmp_path / "data/raw/zbw/deal-data.txt"
    path.parent.mkdir(parents=True)
    frame.to_csv(path, sep="\t", index=False, header=False)
    return path


def test_prepare_counts_and_exclusions_reconcile(prepare_config, prepare_raw):
    run_dir = run_prepare(prepare_config, prepare_raw)
    counts = pd.read_csv(run_dir / "stage_counts.csv")
    assert counts.to_dict("list") == {
        "stage": ["raw", "series_filter", "special_show", "reconstruction", "offers"],
        "rows": [6, 5, 4, 3, 1], "shows": [5, 4, 3, 2, 1],
    }
    exclusions = pd.read_csv(run_dir / "exclusions.csv")
    assert exclusions.to_dict("list") == {
        "show_id": [2, 3, 4, 5],
        "stage": ["series_filter", "special_show", "reconstruction", "offers"],
        "reason": ["series_filter", "special_show", "reconstruction_mismatch", "no_usable_offers"],
    }
    assert len(exclusions) + counts.iloc[-1]["shows"] == counts.iloc[0]["shows"]
    assert pd.read_csv(run_dir / "sample_ids.csv").to_dict("list") == {"show_id": [1], "round": [2]}
    features = pd.read_csv(run_dir / "features.csv")
    assert len(features) == 1
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["status"] == "complete"
    assert manifest["stages"] == {"prepare": "complete"}
    assert manifest["start_time"] <= manifest["end_time"]
    assert manifest["raw_sha256"] == hashlib.sha256(prepare_raw.read_bytes()).hexdigest()
    assert manifest["config_sha256"] == hashlib.sha256((run_dir / "config.json").read_bytes()).hexdigest()
    assert run_dir.name.endswith(manifest["config_sha256"][:8])
    assert json.loads((run_dir / "config.json").read_text()) == prepare_config
    assert all(Path(path).is_file() for path in manifest["artifacts"].values())
    assert set(path.name for path in run_dir.iterdir()) == {
        "config.json", "features.csv", "exclusions.csv", "stage_counts.csv", "sample_ids.csv", "manifest.json",
    }


@pytest.mark.parametrize("key,value,message", [
    ("unknown", True, "Unknown config keys"),
    ("tol", True, "tol"),
    ("tol", "0.001", "tol"),
    ("tol", None, "tol"),
    ("tol", -1., "tol"),
    ("tol", float("inf"), "tol"),
    ("tol", float("nan"), "tol"),
    ("series", "2.0", "series"),
    ("series", [], "series"),
    ("series", [True], "series"),
    ("series", ["2.0"], "series"),
    ("series", [float("nan")], "series"),
    ("series", [float("inf")], "series"),
    ("bootstrap_rep", 100, "Unknown config keys"),
    ("bootstrap_reps", 0, "bootstrap_reps"),
    ("bootstrap_reps", -1, "bootstrap_reps"),
    ("bootstrap_reps", True, "bootstrap_reps"),
    ("bootstrap_reps", 2., "bootstrap_reps"),
    ("bootstrap_reps", None, "bootstrap_reps"),
    ("seed", -1, "seed"),
    ("seed", True, "seed"),
    ("seed", 42., "seed"),
    ("output_dir", 42, "output_dir"),
    ("output_dir", " ", "output_dir"),
    ("stages", "prepare", "stages"),
    ("stages", ["evaluate"], "stages"),
    ("stages", [], "stages"),
])
def test_config_rejects_invalid_values(tmp_path, prepare_config, key, value, message):
    prepare_config[key] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(prepare_config))
    with pytest.raises(ValueError, match=message):
        load_config(path)


@pytest.mark.parametrize("config", [[], {}, {"series": [2.]}])
def test_config_rejects_nonobject_and_missing_keys(tmp_path, config):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError, match="object|missing keys"):
        load_config(path)


def test_prepare_failure_preserves_failed_manifest(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    def fail_features(frame, *, tol):
        manifest_path, = Path(prepare_config["output_dir"]).glob("*/manifest.json")
        manifest = json.loads(manifest_path.read_text())
        assert manifest["status"] == "running"
        assert manifest["stages"] == {"prepare": "running"}
        raise ValueError("synthetic feature failure")

    monkeypatch.setattr(pipeline, "build_features", fail_features)
    with pytest.raises(ValueError, match="synthetic feature failure"):
        run_prepare(prepare_config, prepare_raw)
    manifest_path, = Path(prepare_config["output_dir"]).glob("*/manifest.json")
    manifest = json.loads(manifest_path.read_text())
    assert manifest["status"] == "failed"
    assert manifest["stages"] == {"prepare": "failed"}
    assert manifest["error"] == "synthetic feature failure"
    assert manifest["end_time"] >= manifest["start_time"]
    assert not (manifest_path.parent / "features.csv").exists()


def test_missing_raw_file_leaves_failed_manifest(prepare_config, tmp_path):
    with pytest.raises(FileNotFoundError):
        run_prepare(prepare_config, tmp_path / "absent.txt")
    manifest_path, = Path(prepare_config["output_dir"]).glob("*/manifest.json")
    manifest = json.loads(manifest_path.read_text())
    assert manifest["status"] == "failed"
    assert "absent.txt" in manifest["error"]


def test_second_prepare_run_uses_new_directory(prepare_config, prepare_raw):
    first = run_prepare(prepare_config, prepare_raw)
    original = (first / "manifest.json").read_bytes()
    second = run_prepare(prepare_config, prepare_raw)
    assert first != second
    assert (first / "manifest.json").read_bytes() == original
    assert (second / "manifest.json").is_file()


def test_prepare_collision_never_overwrites(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    instant = pipeline.datetime.now(pipeline.timezone.utc)

    class FixedDatetime:
        @staticmethod
        def now(tz):
            return instant

    monkeypatch.setattr(pipeline, "datetime", FixedDatetime)
    first = run_prepare(prepare_config, prepare_raw)
    original = (first / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        run_prepare(prepare_config, prepare_raw)
    assert (first / "manifest.json").read_bytes() == original


@pytest.mark.parametrize("error", [FileNotFoundError("git"), subprocess.CalledProcessError(1, "git")])
def test_prepare_records_unknown_git_state(prepare_config, prepare_raw, monkeypatch, error):
    import src.pipelines.evaluate_humans as pipeline

    def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr(pipeline.subprocess, "run", unavailable)
    run_dir = run_prepare(prepare_config, prepare_raw)
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["git_commit"] == manifest["dirty"] == "unknown"
    assert manifest["status"] == "complete"


def test_cli_needs_only_raw_data_and_config(tmp_path, prepare_config, prepare_raw):
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(prepare_config))
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-m", "src.pipelines.evaluate_humans", "--config", str(config_path)],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root)},
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "data/processed").exists()
    manifest_path, = Path(prepare_config["output_dir"]).glob("*/manifest.json")
    assert json.loads(manifest_path.read_text())["status"] == "complete"


@pytest.mark.parametrize("series", [[2.0], [3.0]])
def test_policy_rejects_series_overrides(prepare_config, prepare_raw, series):
    prepare_config["series"] = series
    with pytest.raises(ValueError, match="series must match sample_policy baseline_v1"):
        run_prepare(prepare_config, prepare_raw)



def test_prepare_rejects_unreconciled_rows(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    build = pipeline.build_dataset

    def changed_keys(frame):
        reconstructed, mismatches = build(frame)
        reconstructed.loc[0, "round"] = 99
        return reconstructed, mismatches

    monkeypatch.setattr(pipeline, "build_dataset", changed_keys)
    with pytest.raises(ValueError, match="show_id: stage reconstruction counts do not reconcile"):
        run_prepare(prepare_config, prepare_raw)


def test_prepare_rejects_unrecorded_mismatches(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    build = pipeline.build_dataset

    def missing_mismatch(frame):
        reconstructed, mismatches = build(frame)
        return reconstructed, mismatches.iloc[:0]

    monkeypatch.setattr(pipeline, "build_dataset", missing_mismatch)
    with pytest.raises(ValueError, match="show_id: reconstruction mismatch counts do not reconcile"):
        run_prepare(prepare_config, prepare_raw)


def test_load_audited_run_uses_selected_run_not_legacy_csv(prepare_config, prepare_raw, tmp_path, monkeypatch):
    from src.pipelines.evaluate_humans import load_audited_run

    selected = run_prepare(prepare_config, prepare_raw)
    second_config = {**prepare_config, "seed": 43}
    run_prepare(second_config, prepare_raw)
    legacy = tmp_path / "data/processed/zbw_features.csv"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("show_id,round,bank_offer,board_ev\n999,1,999,1\n")
    monkeypatch.chdir(tmp_path)

    features, config = load_audited_run(selected)

    assert features["show_id"].tolist() == [1]
    assert config == prepare_config


@pytest.mark.parametrize("status,stage_status", [("running", "running"), ("failed", "failed"), ("complete", "failed")])
def test_load_audited_run_rejects_incomplete_run(prepare_config, prepare_raw, status, stage_status):
    from src.pipelines.evaluate_humans import load_audited_run

    run_dir = run_prepare(prepare_config, prepare_raw)
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.update(status=status, stages={"prepare": stage_status})
    manifest_path.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="not a completed preparation"):
        load_audited_run(run_dir)


def test_load_audited_run_rejects_changed_config(prepare_config, prepare_raw):
    from src.pipelines.evaluate_humans import load_audited_run

    run_dir = run_prepare(prepare_config, prepare_raw)
    config_path = run_dir / "config.json"
    config_path.write_text(config_path.read_text() + "\n")

    with pytest.raises(ValueError, match="config hash does not match"):
        load_audited_run(run_dir)


def test_load_audited_run_rejects_changed_sample(prepare_config, prepare_raw):
    from src.pipelines.evaluate_humans import load_audited_run

    run_dir = run_prepare(prepare_config, prepare_raw)
    sample_ids = pd.read_csv(run_dir / "sample_ids.csv")
    sample_ids["show_id"] = 999
    sample_ids.to_csv(run_dir / "sample_ids.csv", index=False)

    with pytest.raises(ValueError, match="features do not match sample_ids"):
        load_audited_run(run_dir)


@pytest.mark.parametrize("column", ["rows", "shows"])
def test_load_audited_run_rejects_changed_counts(prepare_config, prepare_raw, column):
    from src.pipelines.evaluate_humans import load_audited_run

    run_dir = run_prepare(prepare_config, prepare_raw)
    counts_path = run_dir / "stage_counts.csv"
    counts = pd.read_csv(counts_path)
    counts.loc[counts["stage"].eq("offers"), column] += 1
    counts.to_csv(counts_path, index=False)

    with pytest.raises(ValueError, match="counts do not match stage_counts"):
        load_audited_run(run_dir)


def test_load_audited_run_missing_file_never_falls_back(prepare_config, prepare_raw, tmp_path, monkeypatch):
    from src.pipelines.evaluate_humans import load_audited_run

    selected = run_prepare(prepare_config, prepare_raw)
    run_prepare(prepare_config, prepare_raw)
    monkeypatch.chdir(tmp_path)
    (selected / "features.csv").rename(selected / "unavailable.csv")

    with pytest.raises(FileNotFoundError):
        load_audited_run(selected)


def test_decision_notebook_loads_explicit_run_and_saved_tolerance(prepare_config, prepare_raw, tmp_path, monkeypatch):
    prepare_config["tol"] = 10000.
    selected = run_prepare(prepare_config, prepare_raw)
    newer_config = {**prepare_config, "tol": 0.}
    run_prepare(newer_config, prepare_raw)
    notebook_path = Path(__file__).resolve().parents[2] / "notebooks/strategy_evaluation.ipynb"
    notebook = json.loads(notebook_path.read_text())
    namespace = {"RUN_DIR": selected}
    monkeypatch.chdir(tmp_path)

    exec(compile("".join(notebook["cells"][1]["source"]), str(notebook_path), "exec"), namespace)

    assert namespace["results"]["show_id"].tolist() == [1]
    assert namespace["results"]["ev_strategy"].tolist() == [1]
    assert namespace["run_config"]["tol"] == 10000.


def test_load_audited_run_rejects_missing_offer_stage(prepare_config, prepare_raw):
    from src.pipelines.evaluate_humans import load_audited_run

    run_dir = run_prepare(prepare_config, prepare_raw)
    counts_path = run_dir / "stage_counts.csv"
    counts = pd.read_csv(counts_path)
    counts.loc[counts["stage"].ne("offers")].to_csv(counts_path, index=False)

    with pytest.raises(ValueError, match="counts do not match stage_counts"):
        load_audited_run(run_dir)


@pytest.mark.parametrize("policy", ["unknown", "baseline_v2", "", None, 1, True, []])
def test_unknown_sample_policy_raises(prepare_config, prepare_raw, policy):
    prepare_config["sample_policy"] = policy
    with pytest.raises(ValueError, match="Unknown sample_policy"):
        run_prepare(prepare_config, prepare_raw)


@pytest.mark.parametrize("flags", [[1, 2], [1, 2, True], "1,2,3", None])
def test_policy_rejects_excluded_flag_overrides(prepare_config, prepare_raw, flags):
    prepare_config["exclude_special_show_flags"] = flags
    with pytest.raises(ValueError, match="exclude_special_show_flags must match"):
        run_prepare(prepare_config, prepare_raw)


@pytest.mark.parametrize("raw_path", [None, 42, " "])
def test_config_rejects_invalid_raw_path(prepare_config, tmp_path, raw_path):
    prepare_config["raw_path"] = raw_path
    path = tmp_path / "invalid_config.json"
    path.write_text(json.dumps(prepare_config))
    with pytest.raises(ValueError, match="raw_path must be a nonempty string"):
        load_config(path)


def test_policy_missing_special_flag_is_clean(prepare_config, prepare_raw):
    raw = pd.read_csv(prepare_raw, sep=r"\s+", names=ZBW_COLUMNS)
    raw.loc[0, "special_show"] = -999
    raw.to_csv(prepare_raw, sep="\t", index=False, header=False)

    run_dir = run_prepare(prepare_config, prepare_raw)

    assert pd.read_csv(run_dir / "features.csv")["show_id"].tolist() == [1]
    exclusions = pd.read_csv(run_dir / "exclusions.csv")
    assert 1 not in exclusions["show_id"].tolist()


def test_saved_config_contains_fully_resolved_defaults(prepare_config, prepare_raw, tmp_path):
    from src.pipelines.evaluate_humans import resolve_config

    supplied = {key: prepare_config[key] for key in ("seed", "output_dir", "stages", "tol")}
    path = tmp_path / "minimal_config.json"
    path.write_text(json.dumps(supplied))
    loaded = load_config(path)
    assert loaded == {
        **supplied, "sample_policy": "baseline_v1", "series": [2.0, 3.0, 3.1],
        "exclude_special_show_flags": [1, 2, 3], "raw_path": "data/raw/zbw/deal-data.txt", "bootstrap_reps": 2000,
    }
    original = json.loads(json.dumps(supplied))
    first = run_prepare(supplied, prepare_raw)
    resolved = {**loaded, "raw_path": str(prepare_raw)}
    second = run_prepare(resolved, prepare_raw)
    assert json.loads((first / "config.json").read_text()) == resolved
    assert (first / "config.json").read_bytes() == (second / "config.json").read_bytes()
    assert supplied == original
    assert resolve_config(resolved) == resolved
    manifest = json.loads((first / "manifest.json").read_text())
    assert manifest["sample_policy"] == {
        "name": "baseline_v1", "reconstruction_failures": "exclude_entire_show",
        "offer_selection": "observed_nonterminal_offers_through_first_deal",
    }


def test_stage_count_display_loads_verified_run(prepare_config, prepare_raw):
    from src.pipelines.evaluate_humans import load_stage_counts

    run_dir = run_prepare(prepare_config, prepare_raw)
    counts = load_stage_counts(run_dir)
    assert counts["rows"].tolist() == [6, 5, 4, 3, 1]
    assert counts["shows"].tolist() == [5, 4, 3, 2, 1]


@pytest.mark.parametrize("key", ["exclude_reconstruction_failures", "truncate_at_first_deal"])
def test_fixed_algorithm_rules_are_not_config_options(prepare_config, key, tmp_path):
    prepare_config[key] = False
    path = tmp_path / "invalid_options.json"
    path.write_text(json.dumps(prepare_config))
    with pytest.raises(ValueError, match="Unknown config keys"):
        load_config(path)


def test_human_preparation_notebook_runs_on_small_synthetic_data(prepare_config, prepare_raw, tmp_path, monkeypatch):
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    monkeypatch.setenv("MPLBACKEND", "Agg")
    root = Path(__file__).resolve().parents[2]
    config_path = tmp_path / "notebook_config.json"
    config_path.write_text(json.dumps(prepare_config))
    notebook = json.loads((root / "notebooks/human_decision_evaluation.ipynb").read_text())
    namespace = {"CONFIG_PATH": config_path}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code" and "parameters" not in cell["metadata"].get("tags", []):
            exec(compile("".join(cell["source"]), "<human preparation notebook>", "exec"), namespace)
    assert not namespace["run_dir"].exists()
    assert namespace["resolved_config"] == {
        **prepare_config, "output_dir": namespace["temp_dir"],
    }
    assert namespace["features"]["show_id"].tolist() == [1]


def test_prepare_passes_config_tolerance_to_decision_validation(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    prepare_config["tol"] = .125
    validate = pipeline.validate_decision_rows
    observed = []

    def capture(frame, tol):
        observed.append(tol)
        return validate(frame, tol=tol)

    monkeypatch.setattr(pipeline, "validate_decision_rows", capture)
    run_dir = run_prepare(prepare_config, prepare_raw)
    features = pd.read_csv(run_dir / "features.csv")
    assert observed == [.125]
    assert features["offer_above_board_max"].tolist() == [False]
    assert len(features) == 1


def test_failed_decision_validation_leaves_failed_manifest(prepare_config, prepare_raw, monkeypatch):
    import src.pipelines.evaluate_humans as pipeline

    def invalid_decisions(frame, tol):
        raise ValueError("decision: 1 rows occur after the show's first Deal")

    monkeypatch.setattr(pipeline, "validate_decision_rows", invalid_decisions)
    with pytest.raises(ValueError, match="decision: 1 rows"):
        run_prepare(prepare_config, prepare_raw)
    manifest_path, = Path(prepare_config["output_dir"]).glob("*/manifest.json")
    manifest = json.loads(manifest_path.read_text())
    assert manifest["status"] == "failed"
    assert "decision: 1 rows" in manifest["error"]
    assert not (manifest_path.parent / "features.csv").exists()
