"""Show-level percentile bootstrap engines with bounded temporary draw arrays."""

from numbers import Integral
from typing import NamedTuple

import numpy as np
import pandas as pd

from src.evaluation.human_decisions import (
    ACCEPTED, BELOW_EV, SIGNED_SHORTFALL, _validate_shortfalls,
)
from src.strategies.ev_strategy import TOL


MAX_CHUNK_ELEMENTS = 262144
PERCENTILES = (2.5, 97.5)


class BootstrapResult(NamedTuple):
    """Immutable original estimate, percentile bounds and dropped-draw count."""

    estimate: float
    lower: float
    upper: float
    dropped: int


def _positive_integer(value: int, name: str) -> None:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value <= 0:
        raise ValueError(f"{name}: must be a positive integer")


def make_indices(n_shows: int, reps: int, seed: int) -> np.ndarray:
    """Return shared show draws; O(reps * n_shows) time and storage."""
    _positive_integer(n_shows, "n_shows")
    _positive_integer(reps, "reps")
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed: must be a nonnegative integer")
    return np.random.default_rng(seed).integers(0, n_shows, size=(reps, n_shows), dtype=np.intp)


def _vector(values: np.ndarray, name: str, *, allow_bool: bool = False) -> np.ndarray:
    array = np.asarray(values)
    if array.ndim != 1:
        raise ValueError(f"{name}: {array.size} rows must form a one-dimensional array")
    if array.dtype.kind not in ("biuf" if allow_bool else "iuf"):
        raise ValueError(f"{name}: {len(array)} rows must have a real numeric dtype")
    return array.astype(float, copy=False)


def _reject(name: str, invalid: np.ndarray, reason: str) -> None:
    count = int(np.count_nonzero(invalid))
    if count:
        raise ValueError(f"{name}: {count} rows {reason}")


def _indices(idx: np.ndarray, n_shows: int) -> np.ndarray:
    _positive_integer(n_shows, "n_shows")
    array = np.asarray(idx)
    if array.ndim != 2 or array.shape[0] == 0 or array.shape[1] != n_shows:
        raise ValueError(f"idx: must have shape (positive reps, {n_shows})")
    if array.dtype.kind not in "iu":
        raise ValueError(f"idx: {len(array)} rows must have an integer dtype")
    invalid_rows = np.zeros(len(array), dtype=bool)
    chunk_size = max(1, MAX_CHUNK_ELEMENTS // n_shows)
    for start in range(0, len(array), chunk_size):
        chunk = array[start:start + chunk_size]
        invalid_rows[start:start + len(chunk)] = ((chunk < 0) | (chunk >= n_shows)).any(axis=1)
    _reject("idx", invalid_rows, "contain out-of-range show indices")
    return array


def _result(estimate: float, draws: np.ndarray) -> BootstrapResult:
    valid = ~np.isnan(draws)
    _reject("draws", np.isinf(draws), "overflowed; rescale the input values")
    if np.isinf(estimate):
        raise ValueError("estimate: 1 rows overflowed; rescale the input values")
    lower, upper = np.percentile(draws[valid], PERCENTILES, method="linear") if valid.any() else (np.nan, np.nan)
    return BootstrapResult(float(estimate), float(lower), float(upper), int((~valid).sum()))


def bootstrap_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> BootstrapResult:
    """Return the original ratio and fixed 2.5/97.5 percentile bounds.

    Dropped counts zero-denominator draws; all dropped gives NaN bounds.
    O(B*n) time, O(C*n+B) working space, plus the supplied O(B*n) indices.
    """
    num = _vector(num, "num", allow_bool=True)
    den = _vector(den, "den", allow_bool=True)
    if len(num) != len(den):
        raise ValueError(f"den: {len(den)} rows must match num length {len(num)}")
    _reject("num", ~np.isfinite(num), "must be finite; use zero for unselected shows")
    _reject("den", ~np.isfinite(den) | (den < 0), "must be finite and nonnegative")
    idx = _indices(idx, len(num))
    return _bootstrap_ratio_validated(num, den, idx)


def _bootstrap_ratio_validated(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> BootstrapResult:
    total_num, total_den = num.sum(), den.sum()
    if not np.isfinite(total_num) or not np.isfinite(total_den):
        raise ValueError("num, den: 1 rows overflowed during summation; rescale the inputs")
    estimate = total_num / total_den if total_den > 0 else np.nan
    draws = np.full(len(idx), np.nan)
    chunk_size = max(1, MAX_CHUNK_ELEMENTS // len(num))
    for start in range(0, len(idx), chunk_size):
        indices = idx[start:start + chunk_size].astype(np.intp, copy=False)
        numerator, denominator = num[indices].sum(axis=1), den[indices].sum(axis=1)
        _reject("num, den", ~np.isfinite(numerator) | ~np.isfinite(denominator), "overflowed during draw summation")
        np.divide(numerator, denominator, out=draws[start:start + len(indices)], where=denominator > 0)
    return _result(estimate, draws)


def bootstrap_median(values: np.ndarray, mask: np.ndarray, idx: np.ndarray) -> BootstrapResult:
    """Return the original masked median and fixed 2.5/97.5 percentile bounds.

    Dropped counts draws with no masked (accepting) shows; all dropped gives NaN bounds.
    O(n log n+B*n) time, O(C*n+B) work, plus the supplied O(B*n) indices.
    """
    values = _vector(values, "values")
    mask = np.asarray(mask)
    if mask.ndim != 1 or len(mask) != len(values) or mask.dtype.kind != "b":
        raise ValueError(f"mask: must be a boolean vector with {len(values)} rows")
    _reject("values", np.isinf(values) | (mask & np.isnan(values)), "must be finite for masked shows; NaN allowed only outside mask")
    idx = _indices(idx, len(values))
    return _bootstrap_median_validated(values, mask, idx)


def _bootstrap_median_validated(values: np.ndarray, mask: np.ndarray, idx: np.ndarray) -> BootstrapResult:
    selected = np.flatnonzero(mask)
    order = selected[np.argsort(values[selected], kind="stable")]
    sorted_values = values[order]
    estimate = np.median(sorted_values) if len(order) else np.nan
    draws = np.full(len(idx), np.nan)
    if not len(order):
        return _result(estimate, draws)
    chunk_size = max(1, MAX_CHUNK_ELEMENTS // len(values))
    for start in range(0, len(idx), chunk_size):
        indices = idx[start:start + chunk_size].astype(np.intp, copy=False)
        offsets = np.arange(len(indices), dtype=np.intp)[:, None] * len(values)
        counts = np.bincount(
            (indices + offsets).ravel(), minlength=len(indices) * len(values),
        ).reshape(len(indices), len(values))
        cumulative = counts[:, order].cumsum(axis=1)
        totals = cumulative[:, -1]
        valid = totals > 0
        cumulative, totals = cumulative[valid], totals[valid]
        if not len(totals):
            continue
        left = (cumulative > ((totals - 1) // 2)[:, None]).argmax(axis=1)
        right = (cumulative > (totals // 2)[:, None]).argmax(axis=1)
        medians = sorted_values[left].copy()
        even = totals % 2 == 0
        medians[even] = (sorted_values[left[even]] + sorted_values[right[even]]) / 2
        draws[start:start + len(indices)][valid] = medians
    return _result(estimate, draws)


def bootstrap_e2(sf: pd.DataFrame, idx: np.ndarray, tol: float = TOL) -> pd.DataFrame:
    """Validate once and bootstrap E2; shared idx columns follow the eligible sf row order."""
    _validate_shortfalls(sf, tol=tol)
    idx = _indices(idx, len(sf))
    accepted = sf[ACCEPTED].to_numpy(dtype=bool)
    values = sf[SIGNED_SHORTFALL].to_numpy(dtype=float, na_value=np.nan)
    numerator = np.where(accepted, values, 0.)
    denominator = accepted.astype(float)
    below = sf[BELOW_EV].fillna(False).to_numpy(dtype=float)
    results = {
        "signed_mean": _bootstrap_ratio_validated(numerator, denominator, idx),
        "signed_median": _bootstrap_median_validated(values, accepted, idx),
        "share_below_ev": _bootstrap_ratio_validated(below * denominator, denominator, idx),
    }
    return pd.DataFrame([
        {"statistic": name, **result._asdict()} for name, result in results.items()
    ])
