Google Doc: TBD

## 2026-12-04 — F1-F2 package imports and reproducible preparation

Date: 2026-12-04

Screenshots:
- screenshot: to add
  - Where: `outputs/runs/20261204T065327236716Z-3eb10085/stage_counts.csv`
  - What it does: records rows and shows from the real raw data through series,
    special-show, reconstruction, and usable-offer selection.

Learned:
- F1 — Package imports:
  Baseline commit: `b76a104b601bd6e2484d6bcce6f6471f30a2934f`.
  Branch: `feat/src-absolute-imports`. Changed project imports to `src.*`, removed
  the test path insertion, and updated module invocation in the README and subprocess
  tests. No calculation logic changed.

  Tests: 98 passed before changes; 99 passed after changes, including the new
  subprocess check of `import src.cleaner, src.build_dataset` from the project root
  with `PYTHONPATH` unset. Command: `.venv/bin/python -m pytest tests -q --confcutdir=.`.
  The isolation flag excludes the parent repository's unrelated `conftest.py`, which
  requires unavailable `helpers`. Installed the already-declared `joblib` and
  `scikit-learn` dependencies after the initial run reported 97 passed / 1 failed.

  Reproduced stage counts (rows/shows): raw **4,664/424** → cleaned **3,421/311** →
  reconstructed **3,410/310** → decision offers **2,136/291**. Command from project root:

  ```bash
  .venv/bin/python - <<'PY'
  from src.load_zbw import load_zbw
  from src.cleaner import clean
  from src.build_dataset import build_dataset
  from src.features import build_features
  raw = load_zbw()
  cleaned = clean(raw)
  reconstructed, _ = build_dataset(cleaned)
  offers = build_features(reconstructed)
  for name, frame in [('raw', raw), ('cleaned', cleaned), ('reconstructed', reconstructed), ('offers', offers)]:
      print(f'{name}: {len(frame):,}/{frame["show_id"].nunique():,}')
  PY
  ```

- F2 — Reproducible preparation command:
  Baseline commit: `b76a104b601bd6e2484d6bcce6f6471f30a2934f`; branch:
  `feat/baseline-prepare`. Previous import changes remain uncommitted. Added the
  strict preparation configuration and CLI, a keyword-only series selection in
  `clean`, and synthetic/integration audit tests. No human evaluation is implemented.

  Before this feature: **99 passed**. After this feature: **130 passed** (31 added).
  Test command: `.venv/bin/python -m pytest tests -q --confcutdir=.`; project isolation
  continues to exclude the parent repository's unrelated `helpers` dependency.

  Real-data command from project root:
  `env -u PYTHONPATH .venv/bin/python -m src.pipelines.evaluate_humans --config configs/baseline.json`.
  Run: `outputs/runs/20261204T065327236716Z-3eb10085/`; manifest status `complete`,
  Git dirty flag `true`. Verified saved config/raw SHA-256 hashes and all six artifacts.
  Rows/shows: **4,664/424 → 3,905/355 → 3,421/311 → 3,410/310 → 2,136/291**
  (raw → series filter → special-show filter → reconstruction → offers).
  Show exclusions: **69 + 44 + 1 + 19 = 133**; **424 − 133 = 291**.
  Each stage verifies retained row-key membership and exact row/show accounting.
  Exclusions record whole shows; offer selection also removes rows within retained
  shows. `sample_ids.csv` records the retained `(show_id, round)` keys.

  Preparation uses only the raw source and configuration, with no banker artifact
  or processed-data dependency. The seed is preserved in the config; preparation
  uses no randomness. Invalid configurations fail before creating a run directory;
  processing exceptions leave a failed manifest. UTC timestamps include microseconds;
  directories are created with `exist_ok=False`, and collisions cannot overwrite runs.
  This completes the requested preparation feature, not the broader research milestones.

Next:
- Continue the documented baseline work and review human-decision results before
  adding optional complexity. Paper and Google Doc work can follow code work.

## 2026-12-06 — Code review: human-analysis priorities and deferred issues

Date: 2026-12-06

Screenshots:
- screenshot: to add
  - Where: `src/strategies/ev_strategy.py`, `src/build_dataset.py`,
    `src/features.py`, `notebooks/strategy_evaluation.ipynb`, and banker pipelines.
  - What it does: read-only inspection and in-memory reproduction of findings;
    no production code or sample-policy changes.

Learned:
- Test command: `.venv/bin/python -m pytest tests -q --confcutdir=.`;
  **130 passed**. Existing tests do not cover all findings below.
- Human-analysis priority, confirmed sample-policy issue: `build_dataset` rejects
  all of show 336 for a missing prize at round 11, although Deal was accepted at
  round 8. An in-memory reconstruction of its first eight rounds succeeds with
  eight valid offers. Its accepted offer is 30,000 and reconstructed EV is
  30,083.333333. This is evidence to review the whole-show exclusion policy,
  not permission to change the frozen 2,136/291 baseline or proof of game rules.
- Human-analysis priority, confirmed validation bug: `apply_ev_strategy` only
  checks missing values. String offer "90" and EV "100" produce Deal because
  comparison is lexical; infinity and negative monetary values are also accepted.
  The validated baseline is numeric and finite, so these reproductions do not
  establish corruption of its existing recommendations.
- Human-analysis priority, confirmed workflow mismatch: the decision notebook
  reads `data/processed/zbw_features.csv`; the new preparation command writes
  `outputs/runs/<run>/features.csv`. It can fail when only audited runs exist or
  read stale data when the old CSV exists. The notebook also calculates summaries
  directly rather than being a thin interface to analysis functions.
- Lower-priority human-analysis edge case: `build_features` accepts EV differences
  under NumPy's default `isclose`, whereas the EV rule uses an exact comparison.
  Board [1,3], stored EV 2.00001, and offer 2.000005 pass feature validation but
  recommend No Deal; using the board mean recommends Deal. A complete real-data
  check found **zero** recommendation differences between stored EV and the
  freshly computed board means over the 2,136 offer rows.
- Deferred optional-model correctness: feature generation uses missing skew for
  two-prize/constant boards, while simulation uses zero. There are 91 two-prize
  offer rows in the baseline and no constant boards. A median-imputing banker
  model can therefore receive different training and simulation inputs; this
  does not enter the simple EV rule or preparation sample selection.
- Deferred optional-model correctness: training's fallback `board_stats` uses
  `skew(..., bias=False)` versus `bias=True` in features/simulation. For [1,2,10]
  these return 1.6523167403 and 0.6745554845 respectively. The fallback is used
  when board-statistic columns are missing, so its impact is path-dependent.
- Deferred duplication/validation: board parsing/statistics occur in three paths.
  Training fallback silently removes nonfinite prizes: [1,inf,3] becomes a
  two-prize board; the core feature parser rejects it. Shared code is warranted
  when revisiting the banker/simulation paths, not as an immediate broad refactor.
- Deferred duplication: both banker training and sequential evaluation implement
  `grouped_split`. They currently produce identical train/validation/test show
  sets on the baseline; no present split disagreement was found. Independently
  filtering their input tables could change the membership later.
- Deferred optional-evaluation issue: `choose_states` samples rounds evenly when
  limited, but `comparison_tables` takes unweighted averages and labels the cohort
  representative. Those averages need not represent the full eligible population.
  The full-sample `--max-decisions 0` path avoids this particular sampling issue.
- Deferred placeholder: `notebooks/exploratory_analysis.ipynb` is a tracked,
  zero-byte file and cannot be opened as a valid notebook. It does not feed the
  preparation command or the implemented EV strategy.

Next:
- Review human-analysis priorities first: post-Deal reconstruction exclusion,
  EV input validation, and connecting decision analysis to an explicit audited run.
  Review EV/tolerance consistency before accepting external feature tables.
- Preserve the existing frozen baseline until a sample-policy change is explicitly
  approved and documented. Defer banker/simulation consolidation and placeholder
  notebook cleanup. Paper and research Google Doc work remain deferred by request.
- No commits or pushes were made.

EV input validation follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `src/strategies/ev_strategy.py`, `tests/test_ev_strategy.py`,
    `tests/integration/test_pipeline.py`, `data/raw/zbw/readme.rs.txt`.
  - What it does: validates EV inputs without altering records, reconstructing
    missing offers, changing the sample, or changing the exact tie rule.

Learned:
- The quoted "90" versus "100" bug was a synthetic reproduction, not a pair of
  corrupt values found in the source. The function compared strings lexically
  because it checked missingness but did not validate numeric dtypes.
- Raw source SHA-256:
  `d51d0343c3f32e3fc2244b62e9903f62a0cfea8a5a0222ca8e702855c7e9715d`.
  `readme.rs.txt` explicitly defines -999 as N/A or missing, not a negative offer.
  Across 4,664 source rows, bank_offer has **1,512 -999 markers**, **0 other
  negatives**, **0 infinities**, and **0 zero offers**. Parsed values contain
  **0 string cells**. The loader replaces -999 with missing values; its resulting
  object dtype reflects missing-value representation, not string corruption.
- Missing offers: 1,161 occur after the first recorded Deal; 350 occur in shows
  without a recorded Deal and have no recorded decision on those rows; one is
  show 375, round 1, with No Deal recorded. Show 375 has a special-show flag in
  another round and is already excluded by whole-show cleaning. These observations
  do not justify estimating or filling any unavailable actual offer.
- Loaded raw: 4,664 rows / 424 shows, 1,512 missing offers. Cleaned: 3,421/311,
  1,109 missing offers. Reconstructed: 3,410/310, 1,106 missing offers and 291
  missing EVs, all on empty terminal boards. The offer-feature sample is unchanged
  at **2,136/291**, with **0 strings, missing, infinite, negative, or zero values**
  in either bank_offer or board_ev. Both columns are float64. The existing saved
  audited features CSV has the same clean counts; no legacy processed feature
  file currently exists.
- Recomputed every feature-row EV from its reconstructed remaining board:
  maximum absolute difference is **0**. Reconstruct EV as the board mean through
  the existing pipeline; unavailable actual offers must remain missing. No data
  reconstruction changes were necessary for this fix.
- `apply_ev_strategy` now requires real numeric dtypes, rejects boolean/complex
  inputs, and rejects missing, nonfinite, or negative amounts. Errors identify
  the column and row count. It never coerces strings, fills values, or drops rows.
  Zero is valid for the standalone nonnegative-money rule, and exact ties remain
  Deal. Numeric and pandas nullable-numeric inputs preserve their values/index.
- Added 26 synthetic validation cases and two integration cases (in-memory and
  saved CSV). Both real-data cases compare recommendations with freshly computed
  remaining-board means. Before: **130 passed**. After: **158 passed**.
  Command: `.venv/bin/python -m pytest tests -q --confcutdir=.`.
- Audit reproduction from project root (read-only, no new dataset files):

```bash
.venv/bin/python - <<'PY'
import numpy as np
import pandas as pd
from src.load_zbw import load_zbw, ZBW_COLUMNS
from src.cleaner import clean
from src.build_dataset import build_dataset
from src.features import build_features
source = pd.read_csv('data/raw/zbw/deal-data.txt', sep=r'\s+', header=None, names=ZBW_COLUMNS)
raw = load_zbw()
cleaned = clean(raw)
reconstructed, _ = build_dataset(cleaned)
features = build_features(reconstructed)
print('raw -999 offer markers:', source.bank_offer.eq(-999).sum())
for stage, frame in [('raw', raw), ('cleaned', cleaned), ('reconstructed', reconstructed), ('features', features)]:
    print(stage, len(frame), frame.show_id.nunique())
    for col in ['bank_offer', 'board_ev']:
        if col not in frame:
            continue
        values = frame[col]
        numbers = pd.to_numeric(values, errors='coerce').to_numpy(dtype=float, na_value=np.nan)
        print(col, 'dtype', values.dtype, 'strings', values.map(lambda x: isinstance(x, str)).sum(),
              'missing', values.isna().sum(), 'infinite', np.isinf(numbers).sum(),
              'negative', (numbers < 0).sum(), 'zero', (numbers == 0).sum())
print('max EV difference:', abs(features.board_ev - features.board_list.map(lambda b: sum(b) / len(b))).max())
PY
```

Next:
- EV input validation is fixed; baseline recommendations and sample membership
  are unchanged. Continue reviewing separately authorized human-analysis issues.
  Tolerance consistency and the other deferred findings were not changed.
- No commits or pushes made; earlier uncommitted features remain preserved.

Audited notebook input and tolerance follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `notebooks/strategy_evaluation.ipynb`, `src/features.py`,
    `src/strategies/ev_strategy.py`, `src/pipelines/evaluate_humans.py`, and tests.
  - What it does: explicitly selects a completed preparation run and uses its
    saved absolute tolerance for decision comparisons.

Learned:
- The user selected **0.000001 currency units** as the absolute money tolerance;
  offers within this distance below EV are ties and recommend Deal. Relative
  tolerance is zero. `tol` is now required/validated in the saved preparation
  configuration; `configs/baseline.json` records `tol: 0.000001`.
- `build_features` rejects board-EV discrepancies larger than the configured
  absolute tolerance, then explicitly uses the reconstructed board mean for
  nonempty boards with existing finite EVs. Missing values remain missing.
  The offer/EV ratio check uses the same configured numeric tolerance.
  Canonical board means prevent tolerated stored-EV rounding from moving the
  subsequent decision boundary. No invalid large discrepancy is corrected silently.
- `apply_ev_strategy` uses the same absolute tolerance with zero relative slack.
  The earlier exact-only tie behavior is superseded by the user's near-tie rule.
  Tests cover exact and near ties, outside-tolerance offers, large monetary
  scales, the earlier 2.00001-vs-2.0 failure, and tolerated rounding near a boundary.
- `load_audited_run` reads only the explicitly supplied run directory. It checks
  completed preparation status, the config hash, sample IDs, and offer row/show
  counts. There is no fallback to an old processed CSV or an automatically chosen
  newer run. Missing/failed/inconsistent runs raise errors.
- The notebook's first cell explicitly selects
  `outputs/runs/20261207T043323202515Z-0efb7300/`. It displays that run and its
  saved tolerance, then passes the tolerance into the EV rule. Old cached outputs
  and fixed numerical interpretation text were removed. The rejection label now
  describes the EV rule's recommendation, which can include a near-tie below EV.
- The prior audited run predates the required `tol` key and remains untouched.
  To analyze with the new rule, generate a new run and select its path explicitly;
  no tolerance is silently guessed for an old run.
- Baseline reproduction command:
  `env -u PYTHONPATH .venv/bin/python -m src.pipelines.evaluate_humans --config configs/baseline.json`.
  New run status: complete. Compared with the December 4 audited features:
  **2,136 offers / 291 shows**, identical `(show_id, round)` membership,
  maximum EV difference **0**, and **0 changed EV recommendations**.
- Before these fixes: **158 passed**. After: **192 passed** (34 additional test
  cases). Command: `.venv/bin/python -m pytest tests -q --confcutdir=.`.
  Synthetic notebook-loading tests select an older run while a newer run and
  legacy data exist, verify saved tolerance use, and reject inconsistent audits.
- Executed every notebook code cell in order with Matplotlib's Agg backend:
  completed on all 2,136 rows / 291 shows; agreement 86.70%, 169 accepted-below-EV
  disagreements and 115 rejections when the EV rule recommends Deal. These are
  descriptive reproductions, not monetary-loss or causal estimates.
  Installed Matplotlib into the local virtual environment to execute the plotting
  code already present in the notebook; no dependency manifest was changed.
- Full notebook smoke reproduction from project root (does not save cached outputs):

```bash
.venv/bin/python - <<'PY'
import json
import os
from pathlib import Path
import tempfile
with tempfile.TemporaryDirectory(prefix='dond-mpl-') as cache:
    os.environ['MPLCONFIGDIR'] = cache
    os.environ['MPLBACKEND'] = 'Agg'
    notebook = json.loads(Path('notebooks/strategy_evaluation.ipynb').read_text())
    namespace = {}
    for i, cell in enumerate(notebook['cells']):
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), f'<notebook cell {i}>', 'exec'), namespace)
    print('NOTEBOOK_SMOKE_COMPLETE', len(namespace['results']), namespace['results'].show_id.nunique())
PY
```

Next:
- These two fixes are complete. Existing sample exclusions, banker/simulation
  duplication, and the other deferred review findings remain unchanged.
- No commits or pushes made; prior uncommitted work is preserved.

F1-F2 research documentation and baseline_v1 follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `outputs/runs/20261207T045516965031Z-301703f4/stage_counts.csv` and
    the baseline preparation audit section in `notebooks/human_decision_evaluation.ipynb`.
  - What it does: shows the unchanged real-data stage counts alongside the
    fully resolved configuration for the named sample policy.

Learned:
- Read AGENTS.md (Coding standard and Research documentation), RESEARCH_PLAN.md,
  and RESEARCH_APPROACH.md. Neither `.claude/skills/testing.rules.md` nor
  `notebook.rules.md` exists in this checkout. Kept the already-present Research
  documentation block, added the dated professor-feedback entry, and linked it
  from the plan's Working sequence. The earlier prompt's block placeholder was
  interpreted as referring to the existing Research documentation text.
- Branch: `feat/feat/baseline-prepare`, created from `feat/baseline-prepare` with
  all previous uncommitted work preserved. No commits or pushes made.
- Reorganized the two December 4 F1-F2 records into one daily skeleton while
  preserving their complete factual text, commands, commit hashes, branch names,
  counts, test results, and limitations. Google Doc: TBD remains at the top.
- Config audit: `sample_policy` defaults to `baseline_v1`; it resolves to
  `series: [2.0, 3.0, 3.1]` and `exclude_special_show_flags: [1, 2, 3]`.
  Both resolved lists are saved in config.json. Unknown policy names and conflicting
  series/flag overrides raise. Missing special_show flags remain clean unless
  another round in that show has an excluded flag. This supersedes the earlier
  F2 ability to supply an arbitrary series subset through the pipeline config;
  the actual baseline sample is unchanged.
- Remaining explicit parameters: `seed: 42` (saved but unused because preparation
  is deterministic), `tol: 0.000001`, `output_dir: outputs/runs`, and
  `stages: [prepare]`. `raw_path` is also configurable, defaulting to
  `data/raw/zbw/deal-data.txt`; the explicit run_prepare raw_path argument wins
  and the actual input path is saved. No input path remains hard-coded in the CLI.
- The policy name, series, excluded flags, and raw path are resolved before
  hashing/saving. Core seed/output/stages/tolerance settings remain required.
  Tests verify that minimal input and an explicit fully resolved input save
  identical config.json bytes, including every default, without mutating inputs.
- Reconstruction-failure exclusion and first-Deal truncation remain fixed code
  behavior, not configurable options. The manifest describes them as
  `reconstruction_failures: exclude_entire_show` and
  `offer_selection: observed_nonterminal_offers_through_first_deal` under sample_policy.
  Tests reject attempts to introduce algorithm-switch configuration keys.
- Registered superslow in pytest.ini. Initial fast command (before registering
  the marker): `.venv/bin/python -m pytest tests -q -m 'not slow and not integration' --strict-markers --confcutdir=.`;
  **184 passed, 8 deselected**. Final command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`;
  **204 passed, 9 deselected**. Added 20 fast cases. Required project isolation
  continues to exclude the parent repository's unrelated helpers configuration.
- Integration command:
  `.venv/bin/python -m pytest tests/integration/test_pipeline.py -q --strict-markers --confcutdir=.`;
  **9 passed**, including one new full-table/sample-ID equality test. No frozen
  expected count was changed. Across both tiers, **213 tests passed**.
- Real-data command:
  `env -u PYTHONPATH .venv/bin/python -m src.pipelines.evaluate_humans --config configs/baseline.json`.
  Run `outputs/runs/20261207T045516965031Z-301703f4/` completed. Its features.csv
  and sample_ids.csv are byte-for-byte identical to the pre-policy run
  `outputs/runs/20261207T043323202515Z-0efb7300/`: **2,136 offers / 291 shows**.
  Counts remain raw 4,664/424 → series filter 3,905/355 → special-show filter
  3,421/311 → reconstruction 3,410/310 → offers 2,136/291.
  features.csv SHA-256:
  `e2d51cb4b8f2eaccb4161ecc777d66cbee1bb75b3a8f9b51cdc51d0fc8b3ba0d`;
  sample_ids.csv SHA-256:
  `90e39760e1115dbff5f2fb3f679965b30b94a0b19273f8231b45da5eb9b97eef`.
- Added ONE baseline preparation audit section to the human-decision notebook.
  Its cells only configure a path, call src functions, and display configuration
  and counts; it contains no analysis calculations. Added configs/smoke.json as
  required by the existing documentation rules. It uses the same small source
  dataset/policy and changes only the output destination, not sample membership.
  Whole-notebook smoke execution on the real source completed in **1.34 seconds**,
  with output redirected to a temporary directory and deleted automatically.
  The saved configuration equaled the resolved smoke configuration. A fast
  notebook test independently executes the same cells on six synthetic rows.

Next:
- This documentation/config-audit feature is complete. Future research changes
  should extend the daily skeleton and use the resolved configuration signature.
- Keep paper and research Google Doc work deferred as requested. Do not change
  reconstruction exclusions, first-Deal truncation, or other deferred bugs as
  part of this feature. No unrelated code was changed during this task.

## 2026-12-07 — F3 data anomaly inspection

Date: 2026-12-07

Screenshots:
- screenshot: to add
  - Where: `notebooks/human_decision_evaluation.ipynb`, Data anomalies section.
  - What it does: displays raw round fields joined to reconstructed boards, the
    series starting boards, accepted offers above the maximum, and exact EV ties.

Learned:
- Checked out `feature/prepare-and-validate-baseline` from the existing branch,
  preserving all earlier uncommitted features. This is the shared branch for the
  intended commit. No commits or pushes made.
- Read project instructions and research documents; neither optional testing.rules.md
  nor notebook.rules.md exists at the applicable checkout locations. F3 changes
  only the notebook, notebook tests, and this log. Data and src logic are untouched.
- Input: `data/raw/zbw/deal-data.txt`, SHA-256
  `d51d0343c3f32e3fc2244b62e9903f62a0cfea8a5a0222ca8e702855c7e9715d`.
  The source README identifies bank_offer, decision, and case_1 through case_6,
  and defines -999 as missing/not applicable. Notebook raw views use the existing
  loader, which represents these markers as missing; raw source bytes are unchanged.
- For every inspected show, the notebook displays all raw rounds with their
  reconstructed remaining boards. All cases use `STANDARD_BOARD` via BOARDS[2.0],
  BOARDS[3.0], or BOARDS[3.1], displayed in the notebook. All inspected shows have
  special_show=0 throughout. The README's series-3.1 distinction concerns Supercase
  amounts and does not establish a different ordinary board for these cases.
- Important correction to the feature prompt: shows 219/8, 50/6, and 2/6 have
  accepted offers ABOVE EV but BELOW the maximum remaining prize. Only show 4/9
  is an accepted-above-maximum record in the current baseline.

| Case | Source line | Series board | Raw offer / decision | Reconstructed board / EV | Classification and recommendation |
|---|---:|---|---|---|---|
| Show 4, round 9 | 42 | STANDARD_BOARD, series 2.0 | 400 / Deal | [2,25]; EV 13.5; max 25; offer/EV 29.6296296 | Unresolved data-error candidate, not proven: FLAG and retain pending independent verification. |
| Show 219, round 8 | 2450 | STANDARD_BOARD, series 3.0 | 200 / Deal | [2,25,250]; EV 92.3333333; max 250 | Genuine/source-consistent above-EV offer; KEEP. |
| Show 50, round 6 | 545 | STANDARD_BOARD, series 2.0 | 4,000 / Deal | [5,75,100,150,7500]; EV 1,566; max 7,500 | Genuine/source-consistent above-EV offer; KEEP. |
| Show 2, round 6 | 17 | STANDARD_BOARD, series 2.0 | 1,250 / Deal | [1,2,100,250,2000]; EV 470.6; max 2,000 | Genuine/source-consistent above-EV offer; KEEP. |

- Show 4's raw round 9 opens 1,500, followed by openings of 25 and 2 in rounds
  10 and 11. These support the reconstructed final pair. The raw offer itself is
  already 400, so reconstruction did not manufacture the overbid. No source rule
  establishing a mandatory offer cap, alternative board, or special payment was
  found in the local documentation. An actual generous offer cannot be ruled out;
  labeling this a confirmed data error would exceed the evidence. Do not guess
  a replacement such as 4, or exclude the record merely because it is unusual.
- Show 219 round 8 opens 750, followed by 25, 2, and 250. Show 50 round 6 opens
  5,000, followed by 150, 7,500, 75, 100, and 5. Show 2 round 6 opens 10,000,
  followed by 250, 2, 1, 100, and 2,000. These raw prize inventories support the
  respective reconstructed boards. Favorable accepted offers should remain
  visible in signed monetary comparisons; above EV alone is not a data error.
- All eight EXACT ties are genuine/source-consistent arithmetic. The source offer
  equals the reconstructed mean, including nonconstant two-, three-, and five-prize
  boards. This diagnostic intentionally uses exact equality, not isclose or the
  0.000001 decision tolerance. Recommendation: KEEP every tie. No confirmed
  rule-difference case was identified. Here "genuine" means consistent with the
  supplied records and reconstruction, not independently verified episode footage.

| Show / round | Source line | Series | Offer = EV | Remaining board | Raw decision | Recommendation |
|---|---:|---:|---:|---|---|---|
| 33 / 6 | 358 | 2.0 | 6,700 | [500,3000,5000,10000,15000] | Deal | Keep |
| 122 / 8 | 1339 | 2.0 | 7,500 | [5000,7500,10000] | No Deal | Keep |
| 279 / 9 | 3111 | 3.0 | 80 | [10,150] | No Deal | Keep |
| 284 / 9 | 3166 | 3.0 | 30,000 | [10000,50000] | Deal | Keep |
| 314 / 8 | 3495 | 3.0 | 400 | [50,150,1000] | No Deal | Keep |
| 342 / 9 | 3804 | 3.0 | 200 | [150,250] | No Deal | Keep |
| 360 / 9 | 4002 | 3.1 | 6 | [2,10] | Deal | Keep |
| 406 / 9 | 4508 | 3.1 | 1,000 | [500,1500] | No Deal | Keep |

- Three exact ties were accepted and five rejected. The EV benchmark recommends
  Deal at equality, but these disagreements alone do not establish irrationality
  or a causal effect. The anomaly investigation changes no sample membership.
- Notebook preparation now uses TemporaryDirectory and loads features, resolved
  config, and stage counts into memory before automatic cleanup. The anomaly
  section calls existing loaders/reconstruction functions and uses existing
  DataFrame joins/queries only as evidence views; it adds no calculation functions
  or new src logic. No magics or new dependencies were introduced.
- Added `tests/test_notebooks.py`: two fast smoke cases execute code cells using
  json/exec and the smoke configuration, redirected to three synthetic source
  rows. They cover recorded offers, a genuine synthetic exact tie, empty tie
  tables, absent requested case IDs, and a no-offer sample. Tests also check that
  temporary runs are removed, no persistent output directory is created, and the
  input bytes are unchanged. Adapted the existing notebook test to the new
  temporary-run lifecycle rather than changing production code.
- Before F3: **204 fast passed, 9 deselected**. After F3: **206 fast passed,
  9 deselected**. Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
- Executed the entire notebook against configs/baseline.json: **2.92 seconds**,
  **2,136 offers / 291 shows**, eight exact ties, one accepted-above-maximum row,
  and the temporary run was removed. No new real-data result was frozen in tests.
  Reproduction from the project root:

```bash
.venv/bin/python - <<'PY'
import contextlib
import io
import json
from pathlib import Path
notebook = json.loads(Path('notebooks/human_decision_evaluation.ipynb').read_text())
namespace = {'CONFIG_PATH': Path('configs/baseline.json')}
with contextlib.redirect_stdout(io.StringIO()):
    for i, cell in enumerate(notebook['cells']):
        if cell['cell_type'] == 'code' and 'parameters' not in cell['metadata'].get('tags', []):
            exec(compile(''.join(cell['source']), f'<human notebook cell {i}>', 'exec'), namespace)
print(namespace['features'].shape, namespace['exact_ties'][['show_id', 'round']])
print('temporary run removed:', not namespace['run_dir'].exists())
PY
```

Next:
- Keep the existing baseline and document show 4's flag when interpreting results.
  Seek independent episode/source clarification before correction or exclusion;
  consider a separately authorized sensitivity comparison later.
- F3 is complete. No source/data fixes, cleanup purge, paper work, or Google Doc
  changes were performed. No commits or pushes made.

F4 decision-row validation follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `notebooks/human_decision_evaluation.ipynb`, Decision-row validation section.
  - What it does: calls the new validator with the saved tolerance and displays
    flagged rows without excluding them. Show 4/9 remains deferred for investigation.

Learned:
- Worked on `feature/prepare-and-validate-baseline`. Read AGENTS.md, the research
  plan and approach, and checked the optional rules locations; neither rules file
  exists. The user's instruction to flag show 4/9 for later review agrees with
  F3's flag-and-retain recommendation; no exclusion approval was needed or sought.
- Added `src/evaluation/__init__.py` and
  `src/evaluation/human_decisions.py::validate_decision_rows(df, tol=TOL)`.
  TOL is imported from the existing shared EV tolerance constant. The preparation
  pipeline calls this validator immediately after build_features, passing the
  configuration's tol explicitly, before writing any feature artifacts.
- Required fields: show_id, series_id, round, decision, bank_offer, board_list,
  board_ev, n_remaining. Every row-level failure reports its column and affected
  row count. Missing columns report all missing names and the input row count;
  duplicate-key counts include all involved rows. Sorting is checked within each
  show, so chronologically ordered interleaved shows are valid and retain order.
- Validates finite/nonnegative offers and EV, decision in {0,1}, positive integral
  rounds/cardinalities, nonmissing/hashable show IDs and finite numeric identifiers,
  real numeric column dtypes, nonempty lists of finite nonnegative real prizes,
  mean/EV agreement under absolute tol with rtol=0, board lengths, duplicate keys,
  chronological order, and the absence of rows after the first recorded Deal.
  Boolean decision indicators are allowed; boolean money and complex amounts are
  rejected. Zero-prize nonempty lotteries are valid; an empty input with the full
  required schema returns an empty bool flag column.
- Boundary assumption: board_list contains in-memory lists, tuples, or one-dimensional
  NumPy arrays, not serialized CSV strings. No implicit parsing, coercion, sorting,
  repair, or dropping occurs. The notebook uses the existing feature builder on
  reconstructed rounds before calling the validator; it does not invent a new
  parser or recalculate validation logic in a cell.
- Type guards use Series operations; board means/maxima and invalid-prize counts
  use flattened prize arrays, bincount, and indexed NumPy reductions. There is
  exactly one groupby call/pass, for round differences. First Deals use factorized
  IDs and minimum.at, without another grouped pass. Time and space are O(n+p) for
  n rows and p prize entries, i.e. linear in total input size and O(n) in rows for
  the game's bounded prize boards. There is no row-wise apply, iterrows, or sorting.
  A scaled-mean fallback avoids overflow for large but finite prize values.
- The returned copy adds bool offer_above_board_max using strict offer > maximum.
  This is a descriptive flag, including tiny excesses; tolerance is used to
  validate EV agreement, not to hide possible overbids. Flagged rows are NEVER
  dropped, and input/index/other columns are preserved. The pipeline's CSV gains
  this intentional column; sample_ids.csv and all earlier feature values remain
  unchanged, verified by the integration table comparison.
- Added 98 synthetic validator cases covering every requested failure category,
  row counts, null/nonreal values, duplicate indices, interleaved shows, precision
  boundaries, huge values, zero boards, nullable columns, empty frames, and flag
  retention. Added two pipeline tests for configured-tolerance propagation and
  failure-manifest behavior. Notebook smoke tests now also check computed flags.
- Before F4: **206 fast passed, 9 deselected**. After: **306 fast passed,
  9 deselected**. Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  Integration command:
  `.venv/bin/python -m pytest tests/integration/test_pipeline.py -q --strict-markers --confcutdir=.`;
  **9 passed**. Across both tiers, **315 tests passed**; 100 new fast cases.
- Executed the full notebook using configs/baseline.json: **3.35 seconds**,
  **2,136 rows / 291 shows**, and the only flagged row is **show 4, round 9**, offer
  **400**, EV **13.5**, with remaining board [2,25]. Both the in-memory validator
  output and the reloaded pipeline CSV show its bool flag as true. It was retained.
  The temporary run was removed. No new real-data outcome was frozen in tests.
  Reproduce using the F3 whole-notebook command above; inspect
  `namespace['validated_decisions']` and its offer_above_board_max column.

Next:
- F4 is complete. Keep show 4/9 flagged for later independent source clarification;
  do not correct or exclude it on current evidence. No other deferred issue,
  cleanup purge, paper, or Google Doc work was included.
- No commits or pushes made; prior feature work remains uncommitted.

F5 Offer/EV by round follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `notebooks/human_decision_evaluation.ipynb`, Offer/EV by round section.
  - What it does: displays pooled and series-by-round count/mean/median/std/q25/q75
    and one linear-scale boxplot, with all observed ratios and outliers retained.

Learned:
- Read the project instructions and research documents; neither optional testing
  nor notebook rules file exists in the applicable checkout locations. Worked on
  `feature/prepare-and-validate-baseline`. No commits or pushes made.
- Added offer_ev_by_round(df) in src/evaluation/human_decisions.py. Output is ONE
  table with columns scope, series_id, round, count, mean, median, std, q25, q75.
  scope=round pools series (series_id is missing by design); scope=series_round
  identifies series-specific groups. Each scope covers the same observations;
  counts must not be added across scopes. This uses the proposed single-table
  interface as the explicit implementation assumption.
- Two labeled copies of the input feed one groupby/agg call. No model is fitted.
  Std is the sample standard deviation (ddof=1); singleton groups retain NaN std.
  Quartiles use linear interpolation. Runtime is O(n log n) for grouped quartiles
  and O(n) space. Empty input, including a schema-free empty frame, returns the
  documented columns. Nonempty input requires finite real numeric series_id,
  positive integral round, and finite nonnegative offer_ev_ratio. Missing/invalid
  ratios raise with column/row counts rather than being silently dropped.
- Added a plotting helper returning one Matplotlib figure, keeping presentation
  out of notebook calculation cells. Empty inputs return an empty labeled plot.
  Zero ratios and flagged overbids are retained. Added matplotlib>=3.7 to
  requirements.txt, the only new declared dependency authorized for F5; it was
  already installed in the local environment for earlier notebook verification.
- Added ONE notebook section whose code only calls src summary/plot functions.
  Existing notebook smoke tests now check summary counts in each scope and the
  single figure, with Agg and temporary Matplotlib caches for headless execution.
- Preliminary: pooled medians rise from 0.128155 in round 1 to 1.001085 in round 9.
  Early offers are typically substantially below board EV and later observed
  offers are closer to EV. The round-9 mean (1.347500) and std (3.005110) are
  sensitive to the retained show-4/9 ratio of 29.629630; the median is more
  representative of the center here. The outlier is visible on the full linear
  plot and compresses the other boxes; no clipping or exclusion was applied.

| Round | Count | Mean | Median | Std | q25 | q75 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 291 | 0.162036 | 0.128155 | 0.102870 | 0.086812 | 0.222619 |
| 2 | 291 | 0.279910 | 0.255302 | 0.100711 | 0.208789 | 0.343652 |
| 3 | 291 | 0.349293 | 0.324938 | 0.112829 | 0.277401 | 0.414861 |
| 4 | 288 | 0.491897 | 0.463943 | 0.136247 | 0.420350 | 0.553570 |
| 5 | 274 | 0.619280 | 0.580272 | 0.172424 | 0.528355 | 0.669814 |
| 6 | 250 | 0.759648 | 0.702673 | 0.263286 | 0.633601 | 0.855400 |
| 7 | 210 | 0.860712 | 0.809848 | 0.239734 | 0.723614 | 0.952962 |
| 8 | 150 | 0.973912 | 0.906883 | 0.290501 | 0.799002 | 1.104950 |
| 9 | 91 | 1.347500 | 1.001085 | 3.005110 | 0.933333 | 1.142857 |

- Preliminary series differences: round-1 medians are 0.099895 (2.0), 0.169747
  (3.0), and 0.229320 (3.1); round-9 medians are 1.037487, 1.028571, and 0.999999,
  respectively. The full 27-row series table is reproducible in the notebook.
  These are descriptive, offer-weighted summaries, not causal effects of round
  or series. Later rounds select contestants who have continued playing and have
  different sample sizes. No uncertainty intervals or individual risk preferences
  were estimated. These preliminary numbers are not newly frozen in tests.
- Before F5: **306 fast passed, 9 deselected**. After: **338 fast passed,
  9 deselected** (32 added cases). Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  New cases include a hand-computed six-row table, singleton std, both empty
  schemas, missing/invalid fields, zero/flagged-ratio retention, and observed/empty
  boxplots. Existing notebook tests were extended for the new section.
- Executed the complete notebook using configs/baseline.json: **2,136 rows / 291
  shows**, nine pooled groups and 27 series groups. Saved the figure to a temporary
  PNG (17,388 bytes) to verify rendering, then removed the temporary files.
  Execution took **20.88 seconds**, including cold Matplotlib font-cache setup.
  Preparation artifacts were automatically removed as before. Config remains
  baseline_v1, seed 42, tol 0.000001; no sample, input data, or pipeline output
  schema changed for F5. Reproduce with the F3 whole-notebook command and inspect
  namespace['offer_ev_summary'] and namespace['offer_ev_figure']; set MPLBACKEND=Agg
  and a temporary MPLCONFIGDIR for headless plot rendering.

Next:
- F5 is complete. Keep show 4/9 flagged for deferred verification and retain it
  in these preliminary descriptive summaries.
- Regressions, offset models, banker fitting, uncertainty estimation, cleanup,
  paper, and Google Doc work remain outside this feature. No commits or pushes.

E1 decision comparison follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `notebooks/human_decision_evaluation.ipynb`, E1 decisions section.
  - What it does: displays counts and rates for all four observed/recommended
    decision cells and one offer/EV-ratio boxplot by actual contestant decision.

Learned:
- Read AGENTS.md, RESEARCH_PLAN.md, and RESEARCH_APPROACH.md and checked the
  optional rules locations; neither rules file exists. Worked on the existing
  `feature/prepare-and-validate-baseline` branch. No commits or pushes made.
- Added compare_decisions(df, tol), which validates F4 in-memory decision rows and
  delegates recommendations to apply_ev_strategy with the supplied tolerance.
  The EV strategy already implements tolerance ties and rejects negative,
  nonfinite, and missing money, so its source did not need another modification.
  Existing strategy tests remain green. Comparison retains the input columns,
  order, index, and flagged rows, adding/recomputing ev_strategy and cell in a copy.
- Cells are agree_deal, agree_no_deal, accept_below_ev, and reject_above_ev.
  Exact equality and offers within tol below EV recommend Deal. Consequently the
  required reject_above_ev label also covers rejection at equality or a near tie;
  it denotes rejection when the EV benchmark recommends Deal, not necessarily a
  strictly greater offer. Neither disagreement category is characterized as a
  decision error. Invalid rows raise instead of being repaired or dropped.
- The user selected ONE summary table. summarize_decisions returns scopes overall,
  round, series, and series_round. Each row includes offers/shows denominators,
  four cell counts and rates, disagreement_count, offer_weighted_disagreement_rate,
  and mean_within_show_disagreement_rate. The latter is computed only overall;
  other scope rows carry NaN in that field. Rates for the four cells sum to one
  within each nonempty group. Scope counts overlap and must not be pooled.
- The offer-weighted disagreement rate is total disagreements / observed offers.
  The overall mean-within-show rate first computes each show's disagreement
  fraction, then averages those fractions with one equal weight per eligible
  observed show. Shows without observed eligible offers are not invented as
  zero-rate shows. These are distinct descriptive estimands.
- Unit evidence: a six-row sample with show lengths 3, 1, and 2 has cell counts
  [1,2,2,1] in the stated order and three disagreements. Offer weighting gives
  3/6 = 0.5; the mean within-show rate is (2/3 + 0 + 1/2)/3 = 7/18. Tests also
  verify subgroup denominators/rates, absent cells with zero counts, tolerance
  ties (including a nondefault tolerance), invalid inputs/labels/grouping keys,
  duplicate keys, row-order-independent summaries, empty frames, and plots.
- Empty comparisons preserve typed ev_strategy/cell columns and produce an empty
  summary with the documented schema; no zero denominator or invented mean rate
  is emitted. A zero-EV row can still be compared and counted while its undefined
  offer/EV ratio remains NaN. Ratio plotting requires finite available ratios and
  raises rather than silently omitting undefined ratios. The current baseline
  has no such undefined plot inputs. Flagged overbids are retained in comparisons
  and all summaries.
- Added ONE E1 decisions notebook section calling src functions only. Plotting is
  implemented in a src helper using the existing Matplotlib dependency, with all
  outliers retained. The notebook describes the tolerance-label convention,
  separate weighting schemes, and limits on interpretation. No regressions,
  expected-shortfall evaluation, bootstrap, or new dependency was introduced.
- Preliminary real-data results, baseline_v1 / seed 42 / tol 0.000001:
  **2,136 observed offers across 291 eligible shows**. Total agreement is 1,852
  offers (86.7041%); total disagreement is **284 offers (13.2959%)**. The mean of
  within-show disagreement fractions is approximately **13.97%**, compared with
  approximately **13.30%** under offer weighting.

| Cell | Count | Offer-weighted rate |
|---|---:|---:|
| agree_deal | 72 | 0.033708 |
| agree_no_deal | 1,780 | 0.833333 |
| accept_below_ev | 169 | 0.079120 |
| reject_above_ev | 115 | 0.053839 |

| Round | Offers | Disagreements | Rate |
|---:|---:|---:|---:|
| 1 | 291 | 0 | 0.000000 |
| 2 | 291 | 0 | 0.000000 |
| 3 | 291 | 4 | 0.013746 |
| 4 | 288 | 17 | 0.059028 |
| 5 | 274 | 29 | 0.105839 |
| 6 | 250 | 51 | 0.204000 |
| 7 | 210 | 74 | 0.352381 |
| 8 | 150 | 69 | 0.460000 |
| 9 | 91 | 40 | 0.439560 |

| Series | Offers | Shows | Disagreements | Offer-weighted rate |
|---:|---:|---:|---:|---:|
| 2.0 | 910 | 127 | 121 | 0.132967 |
| 3.0 | 772 | 106 | 111 | 0.143782 |
| 3.1 | 454 | 58 | 52 | 0.114537 |

- The full 40-row summary includes the 27 joint series-by-round groups. Higher
  late-round disagreement is a descriptive pattern among surviving observed
  games, not an identified effect of round, a utility inconsistency, or expected
  monetary loss. Future offers and explicit risk preferences can matter.
- Show 4/9 remains flagged and included; it maps to agree_deal (actual accepted
  offer 400 versus EV 13.5). Its source interpretation remains deferred.
- Before this feature: **338 fast passed, 9 deselected**. After: **386 fast passed,
  9 deselected** (48 added cases). Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  Existing notebook smoke tests now assert E1 table counts and the single figure
  on both three-row and no-offer synthetic inputs. No real research outcome was
  newly frozen in tests.
- Executed the full notebook against configs/baseline.json: **20.91 seconds**,
  including cold font-cache setup; all 2,136 comparison rows were retained.
  Verified plot rendering via a temporary PNG (15,245 bytes), then removed it and
  the preparation artifacts. Reproduce with the existing whole-notebook command;
  inspect namespace['decision_comparison'], namespace['decision_summary'], and
  namespace['decision_figure']. No source data, sample selection, configuration,
  preparation pipeline output, or saved EV-strategy implementation was changed.

Next:
- This E1 comparison feature is complete. Expected monetary shortfalls,
  uncertainty, utility sensitivity, and causal identification remain separate
  work; disagreement alone is not evidence for those conclusions.
- Keep show 4/9 flagged for later source verification. Leave cleanup, paper,
  Google Doc, and other deferred code work untouched. No commits or pushes made.

E1 tie/comparator/stake patch follow-up (same day):

Screenshots:
- screenshot: to add
  - Where: `notebooks/human_decision_evaluation.ipynb`, updated E1 decisions section.
  - What it does: displays the by-round table FIRST, pooled table SECOND, then the
    existing decision plot; comparator agreement, tie counts, and gap quantiles
    appear together with cell counts and undefined-stake counts.

Learned:
- Read the required project documents and checked the optional rules locations;
  neither optional file exists. Continued on `feature/prepare-and-validate-baseline`.
  No commits, pushes, new dependencies, source-data edits, or exclusions made.
- compare_decisions now adds bool is_tie using |offer - EV| <= configured tol.
  The label reject_above_ev is superseded by **reject_at_or_above_ev** in current
  code, tests, and notebook. Historical entries above preserve the earlier label.
  Summary input must use newly generated comparison rows; the old label raises
  instead of being silently reinterpreted.
- Added relative_stake = |offer - EV| / EV as a per-row dimensionless distance.
  Division uses an explicit positive-EV mask; EV=0 returns NaN without division
  warnings or errors. No gap is clamped or replaced with zero. The summary reports
  each disagreement cell's valid and undefined stake counts, median, q25, and q75
  (linear interpolation). Groups without defined stakes retain NaN statistics.
- Summary reports tie counts for ALL four cells, plus EV agreement and fixed
  always-No-Deal agreement on the SAME observed offers. Both agreement rates use
  the scope's offer denominator, including the pooled and by-round rows. The
  existing overall mean-within-show disagreement rate is unchanged.
- Stake quantiles are calculated from original row-level distances separately
  inside each scope/cell. No relative stake is summed across rounds, and pooled
  quantiles are not sums or averages of round-level quantiles. Counts can sum;
  these diagnostic distances do not represent cumulative game losses.
- Preliminary pooled comparator: **always-No-Deal agreement 88.7172%**
  (1,895 / 2,136) versus **EV agreement 86.7041%** (1,852 / 2,136), commonly rounded
  to **88.7% vs 86.7%**. The fixed comparator benefits from No Deal being the more
  common observed choice. Greater choice agreement is NOT evidence of greater
  expected winnings, rationality, or sequential optimality; no hypothetical paths
  after Deal were generated and no policy payout comparison was performed.

| Round | Offers | EV agreement | Always-No-Deal agreement |
|---:|---:|---:|---:|
| 1 | 291 | 1.000000 | 1.000000 |
| 2 | 291 | 1.000000 | 1.000000 |
| 3 | 291 | 0.986254 | 0.989691 |
| 4 | 288 | 0.940972 | 0.951389 |
| 5 | 274 | 0.894161 | 0.912409 |
| 6 | 250 | 0.796000 | 0.840000 |
| 7 | 210 | 0.647619 | 0.714286 |
| 8 | 150 | 0.540000 | 0.606667 |
| 9 | 91 | 0.560440 | 0.549451 |

- Preliminary: the pooled comparator ordering does not hold in every round;
  EV agreement is slightly higher in round 9. Later-round observations remain a
  selected sample. No intervals or significance claims were added.
- Eight tolerance ties were found in the current baseline, matching the earlier
  exact-tie records: **3 inside agree_deal (of 72)** and **5 inside
  reject_at_or_above_ev (of 115)**; the other two cells have zero ties. The five
  tied rejections have zero relative gap despite being benchmark disagreements.
  Total category counts and recommendations are unchanged by the label patch.

| Disagreement cell | Defined stakes | Undefined stakes | Median | q25 | q75 |
|---|---:|---:|---:|---:|---:|
| accept_below_ev | 169 | 0 | 0.235193 | 0.140252 | 0.361120 |
| reject_at_or_above_ev | 115 | 0 | 0.120000 | 0.045436 | 0.271792 |

- Preliminary interpretation: the median below-EV accepted offer has a gap of
  approximately 23.5% of board EV; the median rejected EV-recommended offer has
  an absolute gap of 12.0%. These are observed state-level distances, not realized
  lost money, full-policy regret, or an additive measure across rounds.
- Hand-computed six-row comparator tests verify 3/6 always-No-Deal matches and
  3/6 EV matches, then 4/6 EV matches after changing one offer while the fixed
  comparator remains 3/6. Stake tests use distances 1 and 0.25 in different rounds:
  pooled median 0.625, q25 0.4375, q75 0.8125, rather than a sum of 1.25.
  Zero-EV rows stay in choice counts but receive undefined stake counts and NaN
  quantiles. Tests also cover inclusive tie boundaries above/below EV, invalid
  flags/stakes/currencies, the renamed cell, empty schema, and notebook order.
- Before patch: **386 fast passed, 9 deselected**. After: **415 fast passed,
  9 deselected** (29 added cases). Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
- Executed the complete notebook with configs/baseline.json in **20.82 seconds**,
  including cold font-cache setup, and rendered the E1 figure to a temporary PNG.
  The sample remains **2,136 rows / 291 shows**. Show 4/9 stays flagged, retained,
  and classified agree_deal. Temporary preparation and plot artifacts were removed.
  Reproduce with the existing whole-notebook command and inspect
  namespace['decision_comparison'] and namespace['decision_summary'].

Next:
- The E1 patch is complete. Keep the comparator result explicitly preliminary.
  Preserve the distinction between matching observed choices and evaluating
  expected monetary outcomes. Show 4/9 remains deferred for source verification.
- No other feature, model, cleanup, paper, or Google Doc work was included;
  no commits or pushes made.

E2 follow-up — accepted-offer shortfalls (2026-12-07)

Screenshots:
- Accepted-offer summary for all shows and excluding flagged accepted rows;
  signed-shortfall histogram and signed shortfalls by acceptance round.
  - Where: notebooks/human_decision_evaluation.ipynb / E2 accepted-offer shortfalls.
  - What it does: calls src functions on the configured, validated baseline;
    compares identical summary groups across the two samples, retaining outliers
    and negative signed values. Both plots show all accepted shows. Screenshot: to add.

Learned:
- Implemented accepted_offer_shortfalls(df, tol) and summarize_shortfalls(sf) in
  src/evaluation/human_decisions.py. Following the user's clarified API, the
  returned frame has one row per observed eligible show, including accepted bool,
  show/series identifiers, acceptance round, accepted offer, board EV, signed,
  positive and relative shortfalls, below_ev and the F4 above-board-max flag.
  Never-accepting shows have NaN acceptance fields and shortfalls, not zero losses;
  acceptance-only boolean flags are missing for them. The frame can support F8's
  proposed numerator shortfall.where(accepted, 0) and denominator accepted.
- Signed shortfall is EV minus offer; positive shortfall is max(signed, 0).
  Relative shortfall is signed / EV and NaN for EV <= 0. Below EV requires
  signed > configured tol; ties are not below. Positive-only means condition on
  positive > 0, including small positive gaps inside tolerance; all-accepted means
  include genuine zero positive gaps. No winsorization or data correction.
- Decision validation enforces the first-Deal boundary; duplicate acceptances are
  rejected rather than silently truncated. The input is the eligible decision
  sample: never-accepting counts cannot identify shows with no usable offer rows
  that preparation already excluded.
- Long summaries report sample, group_by (all/series/round), group, accepted n,
  signed mean/median/sample standard deviation, share below EV, mean positive
  shortfall over positives and over all accepted shows, median relative shortfall,
  NaN-relative count, and separate never_accepting_shows. Round means acceptance
  round. The separate never count is defined overall and by series; it is NaN
  by acceptance round, since never-acceptors have no such round. Both sensitivity
  samples keep that original count: removing a flagged acceptance does not turn
  it into a never-acceptor. Each group appears in both samples; groups emptied by
  flag removal have n=0, counts=0 and NaN estimates, never fabricated observations.
  A singleton has NaN signed_std. An empty accepted sample has undefined means
  and rates. All means/medians are computed from original accepted rows per group.
- Preliminary baseline: **291 eligible shows = 241 accepted + 50 never accepted**.
  Among acceptors **169/241 (70.1245%)** accepted below EV. No accepted baseline
  relative shortfall is undefined. The remaining baseline decision sample stays
  **2,136 offers / 291 shows**; no preparation, configuration or output artifacts changed.

| Preliminary pooled sample | Accepted n | Signed mean | Signed median | Signed std | Share below EV | Mean positive / positives | Mean positive / all accepted | Median relative | NaN relative | Never accepted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 241 | 4975.105680 | 2922 | 6695.661117 | 0.701245 | 7463.839067 | 5233.978433 | 0.150617 | 0 | 50 |
| excluding_flagged | 240 | 4997.445704 | 2946 | 6700.647592 | 0.704167 | 7463.839067 | 5255.786676 | 0.151524 | 0 | 50 |

- Flag sensitivity removes only **show 4, round 9**, whose signed gap is
  **13.5 - 400 = -386.5**. It stays flagged and included in the main sample;
  independent source verification remains deferred. This authorized sensitivity
  analysis does not correct or exclude it from preparation.
- Preliminary acceptance-round pattern: mean signed gap is 10,906.74 at round 3
  (n=3), 13,832.22 at round 4 (n=14), 11,038.57 at round 5 (n=24), 6,397.19 at
  round 6 (n=40), 4,468.34 at round 7 (n=60), 2,887.66 at round 8 (n=59), and
  325.45 at round 9 (n=41). Round 9 median signed gap is -147.50. These groups
  contain different selected shows and do not establish a within-show trend.
- Interpreting board EV as a counterfactual expected final prize assumes equally
  likely remaining prizes. These accepted-state monetary gaps are not realized
  lost winnings, earnings under an alternative sequential policy, causal effects,
  or proof of irrationality. No post-Deal paths, risk-preference model, uncertainty
  intervals or claims about never-acceptors' unobserved acceptance gaps were added.
- Tests: hand-computed five-show frame (six rows) covers a flagged negative gap,
  exact tie, zero EV, never acceptance, and positive gap; checks both denominators,
  singleton spread, emptied flagged-only groups, unchanged unflagged series, and
  immutable input. Additional cases cover tolerance boundaries without clipping,
  no/empty acceptances, duplicate Deals, zero-EV positive offers, missing/invalid
  summary fields, rejection of zero-filled never-acceptor fields, and both figures.
  Existing notebook smoke tests now exercise E2 with offers and without offers.
- Before: **415 fast passed, 9 deselected**. After: **458 fast passed, 9 deselected**
  (**43 added cases**, plus extended existing notebook assertions). Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  The project confcutdir avoids unrelated parent-repository conftest dependencies.
  The nine non-fast tests were not rerun for E2.
- Executed the complete notebook using configs/baseline.json with MPLBACKEND=Agg
  in **10.92 seconds**, including cold font-cache setup. Reproduce by extracting
  its JSON code cells, skipping the parameters-tagged cell, and executing them
  with CONFIG_PATH=Path('configs/baseline.json'); inspect show_shortfalls and
  shortfall_summary. Both new figures rendered successfully to temporary PNGs;
  preparation and rendered artifacts were removed after verification.

Next:
- E2 is complete; keep results preliminary, without intervals. Follow-on uncertainty
  work can consume the same eligible-show frame as requested; it is not included here.
- Show 4/9 source verification, paper/Google Doc work and the pre-commit purge
  remain deferred. No commits or pushes made; work remains on
  feature/prepare-and-validate-baseline.

E2 review follow-up — gaps and bugs (2026-12-07)

Screenshots:
- Existing E2 tables and figures, reproduced after validation fixes; screenshot: to add.
  - Where: notebooks/human_decision_evaluation.ipynb / E2 accepted-offer shortfalls.
  - What it does: the existing notebook exercises the corrected shortfall boundary;
    no additional results section or changed estimates was needed.

Learned:
- Reproduced a series-attribution bug using a synthetic show with series 2 on its
  first row and series 3 at Deal: accepted_offer_shortfalls silently assigned the
  acceptance to series 2. It now rejects every row of a show with conflicting
  series identifiers before selecting show metadata. Never-acceptors are checked too.
- Reproduced incomplete summary validation: dropping bank_offer or board_ev was
  accepted; replacing a defined relative shortfall with NaN inflated its undefined
  count; changing positive shortfall to 100 changed the reported mean without error.
  The summary now requires both source columns, checks finite nonnegative accepted
  offers/EV, checks signed/positive/relative arithmetic with the shared TOL constant
  (absolute tolerance, no relative tolerance), and requires relative NaN exactly
  when EV <= 0 among accepted shows. Never-acceptors remain undefined and separate.
- Added a sign-consistency check rejecting below_ev=True for a negative or zero
  signed gap. The original below_ev flag remains authoritative for positive gaps:
  summarize_shortfalls has no tolerance argument and must preserve a custom tol
  used by accepted_offer_shortfalls. It cannot infer that threshold from the gap
  alone. No new configuration or alternative tie rule was introduced.
- Added **16 regression cases** for conflicting series in accepting/never-accepting
  shows, missing source columns, invalid source amounts, corrupted arithmetic,
  incorrect relative NaN/zero handling, and impossible below-EV flags.
- Baseline fast tests before review: **458 passed, 9 deselected**. After review:
  **474 passed, 9 deselected**, using
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  Also ran the previously deselected real-data integration tier:
  `.venv/bin/python -m pytest tests -q -m integration --strict-markers --confcutdir=.`:
  **9 passed, 474 deselected**. Together these cover all **483 collected cases**.
- Re-executed the whole notebook against configs/baseline.json with MPLBACKEND=Agg
  and verified temporary preparation artifacts were removed. No conflicting
  series or invalid shortfall arithmetic occurred in the current baseline.
  Preliminary results are unchanged: **291 eligible / 241 accepted / 50 never**;
  all-sample mean signed gap **4975.105680**, median **2922**, below-EV share
  **0.701245**; excluding flagged show 4/9, mean **4997.445704**, median **2946**,
  below-EV share **0.704167**. No intervals or new causal claims.

Next:
- Review is limited to E2 shortfalls and its immediate validation/notebook path;
  it does not establish that the entire repository is free of defects.
- Show 4/9 source verification, uncertainty analysis, Google Doc/paper and the
  pre-commit purge remain deferred. Only human_decisions.py, its unit tests and
  this log were changed for the review; no commits or branch changes.

F7 edge-case confirmation follow-up (2026-12-07)

Screenshots:
- Existing E2 summary and plots; screenshot: to add.
  - Where: notebooks/human_decision_evaluation.ipynb / E2 accepted-offer shortfalls.
  - What it does: documents the clarified empty-group contract and passes configured
    tol into shortfall summary validation; baseline numerical results are unchanged.

Learned:
- Moved the show/series consistency guard into shared decision-row validation,
  after column/type/finite checks and before the first-Deal boundary. This F7
  correction now rejects conflicts before or after the first Deal with a series_id
  error. It examines all rows supplied to validation, without truncating them.
  It cannot inspect rows already removed upstream before the frame was supplied.
- Missing series_id is invalid, never ignored: a single NaN raises with column
  and offending-row count, regardless of its position within a show.
- summarize_shortfalls(sf, tol=TOL) now accepts an optional explicit tolerance;
  the notebook passes config['tol']. Validation recomputes EV minus offer with
  absolute atol=tol and rtol=0; tests cover inside, exactly on and outside the
  tolerance boundary. Existing one-argument calls remain supported.
- Accepted signed/positive gaps must be finite and nonmissing. Accepted relative
  shortfalls must be NaN exactly for EV <= 0; negative EV is rejected separately,
  so zero EV is the valid undefined case. All never-accepting shortfalls and
  acceptance fields must remain NaN; zero filling raises, as previously tested.
- User clarified the empty-group contract: keep overall n=0 rows so the separate
  never-accepting count remains visible; omit empty series/round groups. This
  supersedes the earlier F7 choice to retain n=0 rows for every empty group.
  Filtering an absent group returns zero rows with the full summary schema.
  n=1 still has NaN sample standard deviation. Notebook wording was updated.
- A count-identity regression makes the never-acceptor's series disappear from
  the accepted-only summaries and removes a flagged-only acceptance round from
  excluding_flagged. For each sample, overall accepted n plus never-accepting
  count equals that sample's eligible shows; series/round accepted n sums still
  reconcile. Omitting a group does not silently remove a never-acceptor from
  the overall count.
- Summary validation occurs before the excluding_flagged filter. A valid above-
  board-max offer is a flag, not an invalid amount; it remains in the main sample.
  An invalid flagged row must still raise at the input boundary, rather than have
  its defect hidden by sensitivity filtering. Tests cover both cases explicitly.
- Split the public validated summary entry point from internal
  _summarize_shortfalls_validated. The latter only aggregates and can be reused
  after a future bootstrap entry point validates once. A test verifies one
  validation call and two subsequent aggregation calls with none. No bootstrap,
  per-draw validation switch, new dependency, or F8/F9 calculation was implemented.
- Added **17 cases**. Fast tests before: **474 passed, 9 deselected**; after:
  **491 passed, 9 deselected**, using
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  Integration tier: **9 passed, 491 deselected**, using
  `.venv/bin/python -m pytest tests -q -m integration --strict-markers --confcutdir=.`.
  Together all **500 collected cases** passed in the two tiers.
- Executed the complete notebook on configs/baseline.json. Preliminary baseline
  remains **291 eligible / 241 accepted / 50 never**. All-sample mean signed gap
  **4975.105680**, median **2922**, below-EV share **0.701245**; excluding flagged
  mean **4997.445704**, median **2946**, share **0.704167**. No intervals or causal
  claims added, and temporary preparation artifacts were removed.

Next:
- These guards and edge cases belong to F7. F8/F9 should validate at their entry
  boundary and use the aggregation-only path within resampling loops.
- Source verification for show 4/9, paper/Google Doc and the pre-commit purge remain
  deferred. No commits or branch changes. Only human_decisions.py, its unit tests,
  the existing notebook E2 section and this progress entry changed in this follow-up.

Before F8 — series × acceptance-round counts (2026-12-07)

Screenshots:
- Accepted-show counts cross-tabulated by series and acceptance round, for all
  shows and excluding flagged show 4; screenshot: to add.
  - Where: notebooks/human_decision_evaluation.ipynb / E2 / Series × acceptance-round counts.
  - What it does: displays sample composition using pandas crosstab on F7's
    existing per-show frame. It changes no production function or sample rule.

Learned:
- Adopted wording: "The expected-value gap at acceptance is concentrated among
  shows that accept in rounds 3–6." These are different selected groups, not
  evidence that waiting changes a contestant's outcome or that a factor causes
  earlier acceptance. Rounds 3 and 4 (3 and 14 acceptors) are descriptive only.
  The signed mean remains the headline monetary estimand. Positive-part means
  cannot be interpreted as net losses.
- The user requested a notebook-only composition table with no function change;
  the pandas count display is a narrow exception to src-only notebook calculations.
  No src function, dependency or configuration changed. Zeros are counts of absent
  accepted shows, not zero-filled individual monetary gaps.

| Sample | Series | Round 3 | Round 4 | Round 5 | Round 6 | Round 7 | Round 8 | Round 9 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 2.0 | 0 | 9 | 11 | 17 | 31 | 31 | 13 |
| all | 3.0 | 1 | 5 | 9 | 20 | 19 | 17 | 17 |
| all | 3.1 | 2 | 0 | 4 | 3 | 10 | 11 | 11 |
| excluding_flagged | 2.0 | 0 | 9 | 11 | 17 | 31 | 31 | 12 |
| excluding_flagged | 3.0 | 1 | 5 | 9 | 20 | 19 | 17 | 17 |
| excluding_flagged | 3.1 | 2 | 0 | 4 | 3 | 10 | 11 | 11 |

- In each sample, **18/21 cells are below 20**, including two zero cells. Only
  series 2.0 / rounds 7 and 8 (31 each) and series 3.0 / round 6 (20) meet F9's
  planned min_group_n=20 size rule. Meeting that count rule alone does not guarantee
  a reliable interval; no intervals were computed or enabled here.
- Marginal all-sample counts are unchanged: rounds 5–9 have 24, 40, 60, 59, 41
  acceptors, and series totals are 112, 88, 41. In excluding_flagged, round 9 is
  40 and series 2.0 is 111; the remaining marginals are unchanged. Both samples
  meet the planned size threshold for rounds 5–9 and all three series.
- Extended the existing notebook smoke test, with offers and without offers, to
  check axis names, pooled count reconciliation (3/2 in the synthetic sensitivity
  samples), the synthetic cell counts, and the empty table. No new test cases.
  Fast suite before and after: **491 passed, 9 deselected**. Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
- Executed the complete notebook with configs/baseline.json, MPLBACKEND=Agg.
  Counts sum to **241 accepted / 240 excluding_flagged**, and the temporary
  preparation directory was removed. Existing E2 monetary results are unchanged.

Next:
- F8/F9 remain unimplemented. Apply configured min_group_n=20 when implementing
  F9; do not infer interval eligibility for sparse series × round cells from
  the larger marginal counts. Keep early-round results descriptive.
- No commit or push for this notebook addition. Existing planning documents and
  unrelated workspace changes remain untouched.

F8 — show-level bootstrap engines and pooled E2 wrapper (2026-12-07)

Screenshots:
- Pooled E2 estimates and percentile intervals; screenshot: to add.
  - Where: notebooks/human_decision_evaluation.ipynb / F8 pooled E2 show-bootstrap uncertainty.
  - What it does: calls make_indices and bootstrap_e2 from src, using the saved
    configuration and the complete F7 eligible-show frame. No calculation logic
    was added to the notebook's new section beyond the empty-population branch.

Learned:
- Added src/evaluation/uncertainty.py: make_indices(n_shows, reps, seed),
  bootstrap_ratio(num, den, idx), bootstrap_median(values, mask, idx), and the
  user-approved bootstrap_e2(sf, idx, tol=TOL) wrapper. BootstrapResult is an
  immutable NamedTuple with fields estimate, lower, upper, dropped. Estimates
  are original-sample statistics, never averages of the bootstrap draws.
- Indices use a local np.random.default_rng(seed), with replacement and exactly
  n_shows positions per draw. Paired methods can reuse the same idx without
  mutation; columns/positions must refer to the same eligible-show order.
  An index matrix must match the frame length; a physically filtered sensitivity
  frame needs matching indices. No new paired-difference statistic was implemented.
- Fixed percentile method: linear 2.5th/97.5th percentiles of valid draws. Ratios
  count zero-denominator draws as dropped; medians count draws with no masked
  accepting shows. All-dropped cases return NaN bounds with dropped=reps, even
  when the original statistic is defined. Undefined original statistics stay NaN.
- E2 wrapper validates the original F7 frame once, validates shared indices once,
  and calls aggregation kernels without repeating full input validation per
  statistic or draw. It returns only signed_mean, signed_median, share_below_ev
  as three DataFrame rows. F9 must reuse this wrapper rather than duplicate E2.
- Arrays cover ALL **291 eligible shows**, not only 241 acceptors. The signed-mean
  numerator uses np.where(accepted, signed_shortfall, 0), denominator accepted;
  NaN * 0 is deliberately avoided. Those computational zeros do not replace
  undefined never-acceptor shortfalls in the source table. Median uses the accepted
  mask and original values. Below-EV share uses the existing F7 tolerance flag.
- Median draws use show multiplicity counts, original values sorted once, and
  cumulative counts to locate both middle observations; even counts average
  those two values exactly as np.median. No per-draw sorting or show expansion.
- Calculations, index validation and index dtype conversion are chunked over
  replicates, with a fixed temporary-array element budget. The required shared
  index matrix still occupies O(B*n) storage. Ratio time is O(B*n); median time
  O(n log n+B*n); temporary working space O(C*n+B). Chunk size does not change
  results and is not an experimental parameter. No new dependency or artifact.
- bootstrap_reps is now a validated config/signature key: **2000 baseline**, **100
  smoke**, resolved default **2000** for older/minimal configs. Invalid counts and
  unknown/misspelled keys raise; saved config contains the resolved value. Seeds
  must be nonnegative integers, as required by default_rng. This key is already
  implemented for F8 and must not be independently reintroduced by F9.
- The CLI still runs preparation only; adding bootstrap_reps changes configuration
  hashes but not feature values, samples, stage counts or artifact names. F9's
  evaluate stage and group eligibility rule are not implemented here.
- Zero eligible shows raise in make_indices; notebook skips F8 for that empty
  population. Eligible all-never-accepting shows are retained, yielding undefined
  E2 estimates/bounds and dropped=reps for all three statistics.

| Preliminary pooled E2 statistic | Estimate | Percentile lower (2.5%) | Percentile upper (97.5%) | Dropped |
|---|---:|---:|---:|---:|
| signed mean (currency units) | 4975.105680 | 4154.939767 | 5833.898351 | 0 |
| signed median (currency units) | 2922.000000 | 1433.000000 | 3775.250000 | 0 |
| share below EV (fraction) | 0.701245 | 0.640816 | 0.757946 | 0 |

- Baseline configuration uses seed **42**, **2000** replicates; idx shape
  **(2000, 291)**. Acceptor counts range from **218 to 261** across those draws,
  confirming that the denominator varies. Original statistics remain F7's
  values. The entire baseline notebook ran and its temporary preparation folder
  was removed; indices and result tables remain in memory, not extra run files.
- Interpretation remains conditional on the eligible sample and the stated
  uniform remaining-prize benchmark. Show-resampling intervals describe sampling
  variation under exchangeable-show assumptions; they do not resolve selection,
  reconstruction error, risk preferences, realized winnings, or causal effects.
  No E1/group intervals or claims about the effect of waiting were introduced.
- Tests include immutable fields, identity indices reproducing original statistics,
  repeated shows counted twice, local seeded determinism, one-show degenerate
  intervals, zero-denominator/empty-mask and all-dropped cases, varied acceptance
  denominators, chunk equivalence, readonly unsigned indices, shared paired indices,
  input validation and overflow rejection. **200 random small cases** compare
  every per-draw median and its resulting interval exactly against brute-force
  np.median on explicitly resampled values, covering even/odd counts and ties.
- Wrapper tests check one validation call, the original F7 estimates, all-never
  populations and excluding_flagged frames. New real-data integration compares
  all three wrapper estimates with F7 for both all and excluding_flagged frames;
  interval endpoints are not frozen. Notebook smoke checks only F8 shape,
  deterministic recomputation and the empty-population branch, not fixed endpoints.
- Fast suite before: **491 passed, 9 deselected**. After: **758 passed, 10 deselected**
  (**267 new fast cases**). Command:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=.`.
  Integration tier: **10 passed, 758 deselected** (**1 new integration case**), using
  `.venv/bin/python -m pytest tests -q -m integration --strict-markers --confcutdir=.`.
  Both tiers cover **768 collected cases**. git diff --check passed.

Next:
- F8 is complete. F9 should call bootstrap_e2 with shared aligned indices and add
  its evaluate stage, E1/group intervals and configured minimum-group size rule.
  The 2000-draw pooled intervals are preliminary; smoke's 100 draws test execution.
- Show 4/9 source verification, Google Doc/paper, pre-commit purge and unrelated
  workspace changes remain deferred. No commits or pushes for F8; work remains
  on feature/prepare-and-validate-baseline.


F8 test review follow-up (2026-12-07)

Screenshots:
- Fast-suite duration profile and collection review; screenshot: to add.
  - Where: tests/unit/test_uncertainty.py and tests/test_notebooks.py; pytest terminal output.
  - What it does: preserves all 200 median comparisons inside one test, reports
    the failing seed, removes duplicate notebook shape/statistic-list assertions
    implied by frame equality, and adds direct missing boundary/calculation checks.

Learned:
- F8 was committed separately as fcecfd0b before this follow-up. The user approved
  only the 200-case loop consolidation, notebook duplicate removal, RNG reference
  removal and missing coverage. Existing validation parametrizations, same-seed
  repeatability, independent bootstrap behaviors and the real-data regression
  test remain. No production code, dependencies or experiment settings changed.
- Removed the direct default_rng reference-stream equality; same-seed equality,
  different-seed inequality and shape checks remain. No stream snapshot was moved
  to the slow tier. A temporary injected assertion confirmed the loop reports
  `seed=0: injected failure`; no extra test or artifact was saved for this check.
- Added 14 parametrized/individual cases: seven invalid-index wrapper cases, one
  empty-wrapper population, three median value rank/dtype errors, two distinct
  median overflow paths (draw versus original estimate), and a hand-computed
  ratio with nonbinary denominators, partial draw dropping and percentile bounds.
  The uncertainty file passes all 75 cases in 0.47s.
- Profiling command, unchanged before/after:
  `.venv/bin/python -m pytest tests -q -m 'not slow and not superslow and not integration' --strict-markers --confcutdir=. -p no:cacheprovider --durations=15`.
  Before: **758 passed, 10 deselected in 36.46s**. After: **573 passed, 10 deselected
  in 37.64s**. These are single-run observations, not evidence of a speedup.
- Before's largest calls: notebook smoke with offers 17.73s; CLI 1.73s;
  optimized-Python duplicate validation 1.48s. Remaining top-15 calls range from
  0.35s to 0.60s. After's largest calls: same notebook 19.03s; CLI 1.74s;
  optimized-Python validation 1.49s. The randomized median cases were absent
  from the pre-change top 15. The notebook dominates elapsed time; consolidating
  collection does not remove any of the 200 median computations.
- Collection command:
  `.venv/bin/python -m pytest tests --collect-only -qq --confcutdir=. -p no:cacheprovider`.
  Total **768 -> 583**; fast **758 -> 573**, integration **10 -> 10**.
  Reviewed files: uncertainty **260 -> 75**, evaluation **75 -> 75**, notebook
  **2 -> 2**, integration pipeline **10 -> 10**. Net reduction is 199 merged
  cases offset by 14 added cases; other test files are unchanged.

- Required full-suite check: `.venv/bin/python -m pytest tests -q --confcutdir=. -p no:cacheprovider`
  completed with **583 passed in 37.94s**. `git diff --check` passed; the project
  diff contains only the two test files and this extension of today's entry.

Next:
- Keep the approved follow-up in its own commit after F8. No push; F9, paper/Google
  Doc and unrelated workspace changes remain deferred. Google Doc stays TBD.
