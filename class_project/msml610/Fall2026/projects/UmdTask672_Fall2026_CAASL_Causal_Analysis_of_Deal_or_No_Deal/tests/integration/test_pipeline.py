"""Validate sample counts against the checked-in ZBW data."""

from pathlib import Path
import numpy as np
import pytest

from src.analysis import run_analysis
from src.build_dataset import build_dataset
from src.cleaner import clean
from src.features import build_features
from src.load_zbw import load_zbw


pytestmark = [pytest.mark.integration, pytest.mark.slow]


@pytest.fixture(scope="module")
def pipeline_stages():
    project_root = Path(__file__).resolve().parents[2]
    raw = load_zbw(project_root / "data/raw/zbw/deal-data.txt")
    cleaned = clean(raw)
    reconstructed, mismatches = build_dataset(cleaned)
    offers = build_features(reconstructed)
    return raw, cleaned, reconstructed, mismatches, offers


def test_cleaning_and_reconstruction_counts(pipeline_stages):
    raw, cleaned, reconstructed, mismatches, offers = pipeline_stages
    assert len(raw) == 4664
    assert cleaned["show_id"].nunique() == 311
    assert reconstructed["show_id"].nunique() == 310
    assert set(mismatches["show_id"]) == {336}
    assert len(offers) == 2136
    assert offers["show_id"].nunique() == 291
    assert offers["decision"].notna().all()
    first_deal = reconstructed.loc[reconstructed["decision"].eq(1)].groupby(
        "show_id"
    )["round"].min()
    deal_round = offers["show_id"].map(first_deal)
    assert (deal_round.isna() | offers["round"].le(deal_round)).all()
    assert offers["n_remaining"].gt(0).all()
    for values in reconstructed.groupby("show_id")["n_remaining"].apply(list):
        assert values == sorted(values, reverse=True)


def test_no_contaminated_shows_in_final_output(pipeline_stages):
    raw, cleaned, _, _, offers = pipeline_stages
    contaminated = set(raw.loc[raw["special_show"].isin([1, 2, 3]), "show_id"])
    assert cleaned["special_show"].eq(0).all()
    assert set(offers["show_id"]).isdisjoint(contaminated)


def test_normalized_luck_coverage(pipeline_stages):
    _, _, reconstructed, _, offers = pipeline_stages
    assert offers["luck_undefined"].equals(offers["normalized_luck"].isna())
    model_df = offers.loc[~offers["luck_undefined"]]
    assert len(model_df) == 1845
    assert model_df["normalized_luck"].notna().all()
    assert np.isfinite(model_df["normalized_luck"]).all()
    # Games absent from the offer sample have no recorded banker offers.
    excluded = set(reconstructed["show_id"]) - set(offers["show_id"])
    assert len(excluded) == 19
    assert reconstructed.loc[reconstructed["show_id"].isin(excluded), "bank_offer"].isna().all()


@pytest.mark.filterwarnings("ignore:normalized_luck is positive:RuntimeWarning")
def test_real_data_analysis_converges(pipeline_stages):
    result = run_analysis(pipeline_stages[-1])
    assert result.mle_retvals["converged"]
    assert result.cov_type == "cluster"
    assert result.nobs == 1845
    assert np.isfinite(result.params).all()
    assert np.isfinite(result.bse).all()


@pytest.fixture(scope="module")
def prepared_baseline(tmp_path_factory):
    from src.pipelines.evaluate_humans import run_prepare

    root = Path(__file__).resolve().parents[2]
    config = {
        "series": [2.0, 3.0, 3.1], "seed": 42,
        "output_dir": str(tmp_path_factory.mktemp("baseline")), "stages": ["prepare"], "tol": 1e-6,
    }
    return run_prepare(config, root / "data/raw/zbw/deal-data.txt")


def test_prepare_real_data_reconciliation_identity(prepared_baseline, pipeline_stages):
    import pandas as pd

    counts = pd.read_csv(prepared_baseline / "stage_counts.csv").set_index("stage")
    exclusions = pd.read_csv(prepared_baseline / "exclusions.csv")
    raw, cleaned, reconstructed, _, offers = pipeline_stages
    series_rows = raw.loc[raw["series_id"].isin([2., 3., 3.1])]
    frames = [raw, series_rows, cleaned, reconstructed, offers]
    stages = ["raw", "series_filter", "special_show", "reconstruction", "offers"]
    for before, after, stage in zip(frames, frames[1:], stages[1:]):
        excluded = exclusions.loc[exclusions["stage"].eq(stage), "show_id"]
        assert set(before["show_id"]) == set(after["show_id"]) | set(excluded)
        assert set(after["show_id"]).isdisjoint(excluded)
        removed_rows = before.merge(after[["show_id", "round"]], how="left", indicator=True, on=["show_id", "round"])["_merge"].eq("left_only").sum()
        assert len(before) == len(after) + removed_rows
        assert counts.loc[stage, "rows"] == len(after)
        assert counts.loc[stage, "shows"] == after["show_id"].nunique()
    assert counts.loc["raw", "shows"] == counts.loc["offers", "shows"] + len(exclusions)
    sample_ids = pd.read_csv(prepared_baseline / "sample_ids.csv")
    pd.testing.assert_frame_equal(sample_ids, offers[["show_id", "round"]].reset_index(drop=True), check_dtype=False)


def test_prepare_regression_2136_offers_291_shows(prepared_baseline):
    import pandas as pd

    features = pd.read_csv(prepared_baseline / "features.csv")
    assert len(features) == 2136
    assert features["show_id"].nunique() == 291


@pytest.mark.parametrize("source", ["memory", "csv"])
def test_ev_validation_preserves_real_board_mean_decisions(pipeline_stages, prepared_baseline, source):
    import pandas as pd
    from src.strategies.ev_strategy import apply_ev_strategy

    features = pipeline_stages[-1]
    if source == "csv":
        features = pd.read_csv(prepared_baseline / "features.csv")
    original = features.copy(deep=True)
    board_means = pipeline_stages[-1]["board_list"].map(np.mean).to_numpy()
    expected = (features["bank_offer"].to_numpy() >= board_means).astype(int)

    result = apply_ev_strategy(features)

    np.testing.assert_array_equal(result["ev_strategy"].to_numpy(), expected)
    pd.testing.assert_frame_equal(features, original)


def test_baseline_v1_preserves_feature_table_and_sample_ids(prepared_baseline, pipeline_stages):
    expected = pipeline_stages[-1]
    expected = expected.assign(offer_above_board_max=expected["bank_offer"] > expected["board_max"])
    assert (prepared_baseline / "features.csv").read_text() == expected.to_csv(index=False)
    assert (prepared_baseline / "sample_ids.csv").read_text() == expected[["show_id", "round"]].to_csv(index=False)


def test_e2_bootstrap_estimates_match_f7_on_real_eligible_shows(pipeline_stages):
    from src.evaluation.human_decisions import accepted_offer_shortfalls, summarize_shortfalls
    from src.evaluation.uncertainty import bootstrap_e2, make_indices

    sf = accepted_offer_shortfalls(pipeline_stages[-1])
    for frame in (sf, sf.loc[~sf.offer_above_board_max.fillna(False)]):
        result = bootstrap_e2(frame, make_indices(len(frame), 100, 42)).set_index("statistic")
        expected = summarize_shortfalls(frame).query('sample == "all" and group_by == "all"').iloc[0]
        np.testing.assert_allclose(
            result.loc[["signed_mean", "signed_median", "share_below_ev"], "estimate"],
            expected[["signed_mean", "signed_median", "share_below_ev"]].to_numpy(dtype=float),
            rtol=0, atol=1e-6,
        )
