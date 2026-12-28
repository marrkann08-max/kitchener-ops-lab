"""Benchmark the break model against simpler and other learned models on the same backtest.

Every model sees the same point-in-time snapshots and features, is trained only on snapshots
whose window closed before the test year, and is scored on the same five windows. Ranking
(capture of next-window breaks in the riskiest 10% of length, ROC-AUC, average precision)
and calibration (observed over expected breaks, overall and by material) are reported, since
a model that ranks well but predicts the wrong number of breaks would mislead a budget.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .features import CATEGORICAL, NUMERIC
from .model import FIRST_CUTOFF, WINDOW_YEARS, BreakRateModel, baseline_scores, capture, km, snapshots

COUNTS = ["breaks_all", "breaks_5y", "breaks_2y", "nearby_breaks_10y", "nearby_breaks_3y", "breaks_per_km"]


def _design(df: pd.DataFrame) -> pd.DataFrame:
    """Numeric features with counts on a log scale; gaps are left for an imputer fitted on training data."""
    X = df[NUMERIC + CATEGORICAL].copy()
    for c in COUNTS:
        X[c] = np.log1p(X[c].clip(lower=0))
    for c in NUMERIC:
        X[c] = X[c].astype(float)
    for c in CATEGORICAL:
        X[c] = X[c].astype(str)
    return X


# The readable GLM: one age term and three break-history terms, so each effect can be read on its own.
# The full GLM also carries install year (nearly the same as age across snapshots) and overlapping break
# counts, which split one effect between near-copies and make single coefficients misleading.
READABLE = ["diameter_mm", "log_length_m", "age_years", "breaks_all", "breaks_per_km", "nearby_breaks_10y"]
MATERIAL_NAMES = {"CI": "cast iron", "DI": "ductile iron", "AC": "asbestos cement", "PVC": "PVC", "HDPE": "polyethylene"}
MIN_PIPES = 50  # a material's multiplier is listed only if at least this many distinct pipes carry it


def _linear(estimator, numeric: list[str] = NUMERIC):
    pre = ColumnTransformer([("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric),
                             ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), CATEGORICAL)])
    return make_pipeline(pre, estimator)


def fit_predict(name: str, train: pd.DataFrame, test: pd.DataFrame, seed: int = 0) -> np.ndarray:
    """Expected breaks per pipe in the test window (a probability for the logistic model)."""
    w, rate = km(train), train["future_breaks"] / km(train)
    if name == "gradient boosting":
        return BreakRateModel(random_state=seed).fit(train).expected_breaks(test)
    if name == "Poisson GLM":
        m = _linear(PoissonRegressor(alpha=1e-3, max_iter=1000))
        m.fit(_design(train), rate, poissonregressor__sample_weight=w)
        return m.predict(_design(test)) * km(test).to_numpy()
    if name == "readable GLM":
        m = readable_glm(train)
        return m.predict(_design(test)) * km(test).to_numpy()
    if name == "logistic regression":
        m = _linear(LogisticRegression(max_iter=2000))
        m.fit(_design(train), train["broke"].astype(int))
        return m.predict_proba(_design(test))[:, 1]
    if name == "random forest":
        X, Xt = _design(train), _design(test)
        fill = X[NUMERIC].median()  # learned on training snapshots only
        X[NUMERIC], Xt[NUMERIC] = X[NUMERIC].fillna(fill), Xt[NUMERIC].fillna(fill)
        for c in CATEGORICAL:
            codes = {v: i for i, v in enumerate(sorted(X[c].unique()))}
            X[c], Xt[c] = X[c].map(codes), Xt[c].map(codes).fillna(-1)
        m = RandomForestRegressor(n_estimators=150, criterion="poisson", min_samples_leaf=200, max_features=0.5,
                                  max_samples=0.5, n_jobs=-1, random_state=seed)
        m.fit(X, rate, sample_weight=w)
        return m.predict(Xt) * km(test).to_numpy()
    raise KeyError(name)


def readable_glm(train: pd.DataFrame):
    """Poisson GLM on breaks per km, weighted by length, with the READABLE inputs plus material, zone and owner."""
    m = _linear(PoissonRegressor(alpha=1e-3, max_iter=1000), READABLE)
    return m.fit(_design(train), train["future_breaks"] / km(train), poissonregressor__sample_weight=km(train))


def glm_effects(train: pd.DataFrame) -> pd.DataFrame:
    """The readable GLM's effects as break-rate multipliers for a change an engineer would name.

    Counts enter as log(1 + count), so their change is a doubling of (1 + count); materials are
    against PVC, listed only for materials on at least MIN_PIPES distinct pipes (each pipe appears
    once per snapshot, so a rarer code's multiplier rests on a handful of pipes). Pressure zone and
    owner are in the model but not listed.
    """
    pipes_per = train.groupby(train["material"].astype(str), observed=True)["pipe_id"].nunique()
    m = readable_glm(train)
    pre, glm = m[0], m[-1]
    coef = pd.Series(glm.coef_, index=pre.get_feature_names_out())
    scale = pd.Series(pre.named_transformers_["num"][-1].scale_, index=READABLE)
    log2 = np.log(2)
    changes = {"age_years": ("10 years older", 10), "diameter_mm": ("100 mm wider", 100),
               "log_length_m": ("twice as long", log2), "breaks_all": ("twice the past breaks (1 + count)", log2),
               "breaks_per_km": ("twice the past breaks per km (1 + rate)", log2),
               "nearby_breaks_10y": ("twice the breaks within 300 m in 10 years (1 + count)", log2)}
    rows = [{"input": "pipe", "change": text, "rate_ratio": float(np.exp(coef[f"num__{f}"] / scale[f] * step))}
            for f, (text, step) in changes.items()]
    mat = coef[[c for c in coef.index if c.startswith("cat__material_")]]
    mat.index = mat.index.str.replace("cat__material_", "", regex=False)
    for code, c in (mat - mat.get("PVC", 0.0)).sort_values(ascending=False).items():
        if code != "PVC" and pipes_per.get(code, 0) >= MIN_PIPES:
            rows.append({"input": "material", "change": f"{MATERIAL_NAMES.get(code, f'{code} (City code)')} instead of PVC",
                         "rate_ratio": float(np.exp(c))})
    return pd.DataFrame(rows)


MODELS = ("gradient boosting", "Poisson GLM", "readable GLM", "logistic regression", "random forest")
COUNT_MODELS = {"gradient boosting", "Poisson GLM", "readable GLM", "random forest"}
BASELINES = {"past_breaks": "past breaks on the pipe", "age": "pipe age"}


def run(pipes: pd.DataFrame, breaks: pd.DataFrame, test_cutoffs, window_years: int = WINDOW_YEARS,
        log=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Score every model and baseline on every test window.

    Returns ``(scores, calibration)``: one row per window and model with ranking metrics and
    observed/expected breaks, and one row per window, count model and material.
    """
    last = max(test_cutoffs)
    allp = snapshots(pipes, breaks, [f"{y}-01-01" for y in range(FIRST_CUTOFF, last + 1)], window_years)
    years = allp["cutoff"].dt.year
    rows, cal = [], []
    for t in test_cutoffs:
        train, test = allp[years <= t - window_years], allp[years == t].copy()
        scores = {m: fit_predict(m, train, test) for m in MODELS}
        if log:
            log(f"benchmark: {t}")
        base = baseline_scores(test)
        scores |= {label: base[col].to_numpy() for col, label in BASELINES.items()}
        for name, s in scores.items():
            test["_s"] = s
            row = {"window": t, "model": name, "capture_10pct": capture(test, "_s", (0.10,))[0.10],
                   "roc_auc": roc_auc_score(test["broke"], s), "avg_precision": average_precision_score(test["broke"], s)}
            if name in COUNT_MODELS:
                row["observed_over_expected"] = test["future_breaks"].sum() / s.sum()
                for mat, g in test.groupby(test["material"].astype(str), observed=True):
                    if g["future_breaks"].sum() >= 10:
                        cal.append({"window": t, "model": name, "material": mat, "observed": g["future_breaks"].sum(),
                                    "expected": g["_s"].sum()})
            rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(cal)


def _md(df: pd.DataFrame, fmt: dict[str, str]) -> list[str]:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" if c == cols[0] else "---:" for c in cols) + "|"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(format(r[c], fmt.get(c, "")) if pd.notna(r[c]) else "" for c in cols) + " |")
    return out


def effects_section(effects: pd.DataFrame, mean: pd.DataFrame, train_years: str) -> list[str]:
    gbm, rd = mean.at["gradient boosting", "capture"], mean.at["readable GLM", "capture"]
    pipe = effects[effects["input"] == "pipe"][["change", "rate_ratio"]]
    mat = effects[effects["input"] == "material"][["change", "rate_ratio"]]
    ci = mat.loc[mat["change"].str.startswith("cast iron"), "rate_ratio"]
    return [
        "## A model engineers can read",
        "",
        "The full GLM above also carries install year, which across snapshots is nearly the same as age, and several "
        "overlapping break counts. Near-copies split one effect between them, so its single coefficients mislead: "
        "older pipe came out as *less* likely to break. The readable GLM keeps one term for each idea (age, size, "
        "length, the pipe's own breaks, its breaks per km, breaks nearby) plus material, pressure zone and owner. "
        f"It catches {rd:.1%} of breaks in the riskiest 10% of length on average, against {gbm:.1%} for gradient "
        "boosting. Its inputs were chosen for readability after these windows had been scored, so the clean test of "
        "it is the frozen forecast in [water-main-risk.md](water-main-risk.md), scored on breaks not yet recorded.",
        "",
        f"Fitted on every snapshot whose window has closed ({train_years}), each row is how much the expected break "
        "rate per km changes with one input, the others held fixed (above 1 means more breaks):",
        "",
        *_md(pipe.rename(columns={"rate_ratio": "break rate ×"}), {"break rate ×": ".2f"}),
        "",
        *_md(mat.rename(columns={"rate_ratio": "break rate ×"}), {"break rate ×": ".2f"}),
        "",
        f"Materials on fewer than {MIN_PIPES} pipes are in the model but not listed: their multipliers rest on too few "
        "pipes to read.",
        "",
        "Material carries most of the risk" + (f": cast iron breaks about {ci.iat[0]:.1f} times as often as PVC "
                                               "of the same age, size and history" if len(ci) else "") + ". "
        "Because gradient boosting is barely ahead and this model can be checked line by line, it is the one to "
        "start from with City engineers; gradient boosting is kept as the challenger.",
        "",
    ]


def build_report(scores: pd.DataFrame, cal: pd.DataFrame, effects: pd.DataFrame | None = None,
                 train_years: str = "") -> str:
    windows = sorted(scores["window"].unique())
    mean = scores.groupby("model").agg(
        capture=("capture_10pct", "mean"), lo=("capture_10pct", "min"), hi=("capture_10pct", "max"),
        auc=("roc_auc", "mean"), ap=("avg_precision", "mean"), oe=("observed_over_expected", "mean"))
    best = scores.loc[scores.groupby("window")["capture_10pct"].idxmax(), "model"].value_counts()
    mean["windows best"] = best.reindex(mean.index).fillna(0).astype(int)
    mean = mean.sort_values("capture", ascending=False)
    table = mean.reset_index().assign(
        capture=lambda d: [f"{a:.1%} ({lo:.1%}–{hi:.1%})" for a, lo, hi in zip(d["capture"], d["lo"], d["hi"])]
    )[["model", "capture", "auc", "ap", "oe", "windows best"]].rename(columns={
        "capture": "breaks caught in top 10% of length (range)", "auc": "ROC-AUC", "ap": "avg precision",
        "oe": "observed / expected breaks"})
    per = scores.pivot(index="model", columns="window", values="capture_10pct").reindex(mean.index)
    per.columns = [str(c) for c in per.columns]
    per = per.reset_index()

    cal_g = cal.groupby(["model", "material"])[["observed", "expected"]].sum()
    cal_g["observed / expected"] = cal_g["observed"] / cal_g["expected"]
    cal_t = cal_g["observed / expected"].unstack("model").reset_index()
    gbm, glm = mean.loc["gradient boosting"], mean.loc["Poisson GLM"]
    leader = mean.index[0]
    learned = mean.loc[list(MODELS), "capture"]
    g = cal_g.xs("gradient boosting")["observed / expected"]
    over, under = list(g[g < 0.9].index), list(g[g > 1.1].index)
    return "\n".join([
        "# Water main break model: benchmark",
        "",
        f"Generated {dt.date.today().isoformat()} by `kops benchmark`.",
        "",
        "The break model in [water-main-risk.md](water-main-risk.md) is gradient boosting with a Poisson loss. "
        "This report asks whether that complexity earns its place. Every model below gets the same point-in-time "
        "features, is trained only on snapshots whose window had closed before the test year, and is scored on "
        f"the same {len(windows)} windows ({windows[0]}–{windows[-1]}, each the {WINDOW_YEARS} years after 1 January).",
        "",
        "- **Poisson GLM**: breaks per km, weighted by length (an exposure model), with counts on a log scale.",
        "- **Logistic regression**: whether the pipe breaks at all in the window; ranked per km like the others.",
        "- **Random forest**: Poisson splitting on breaks per km, weighted by length.",
        "- **Past breaks** and **pipe age**: the rules a utility might use without a model.",
        "",
        "## Ranking",
        "",
        *_md(table, {"ROC-AUC": ".3f", "avg precision": ".3f", "observed / expected breaks": ".2f"}),
        "",
        "Breaks caught in the riskiest 10% of network length, by test window:",
        "",
        *_md(per, {str(w): ".1%" for w in windows}),
        "",
        f"{leader[0].upper() + leader[1:]} catches the most on average ({mean.at[leader, 'capture']:.1%}), but "
        f"the learned models are within {(learned.max() - learned.min()) * 100:.1f} points of one another on average, "
        "and window to window they trade places. The Poisson GLM, which a reviewer can read coefficient by coefficient, is "
        f"{(gbm['capture'] - glm['capture']) * 100:.1f} points behind gradient boosting. Every learned model beats past breaks "
        f"(by at least {(learned.min() - mean.at[BASELINES['past_breaks'], 'capture']) * 100:.1f} points) and pipe age "
        f"(by at least {(learned.min() - mean.at[BASELINES['age'], 'capture']) * 100:.1f}). What helps is using the "
        "break history well, not the choice of learner. ROC-AUC counts every pipe equally, while capture weights "
        "by length the way a renewal budget does, so the two can disagree.",
        "",
        *(effects_section(effects, mean, train_years) if effects is not None else []),
        "## Calibration",
        "",
        "Observed over expected breaks, all windows together (1.00 is right; above 1 means the model expects too "
        "few). Materials with fewer than 10 breaks in a window are left out of that window.",
        "",
        *_md(cal_t, {m: ".2f" for m in COUNT_MODELS}),
        "",
        f"Over all windows, gradient boosting's observed breaks were {gbm['oe']:.2f} of what it expected. By material it "
        f"expects too many on {' and '.join(over) or 'none'} and too few on {' and '.join(under) or 'none'} (beyond ±10%). "
        "The ranking is what the renewal order uses, but a budget or break-count forecast built on these models "
        "should be rescaled to recent observed totals, as the renewal simulation does with its calibration factor.",
        "",
    ])


def write_report(path: Path = Path("reports/model-benchmark.md"), log=print) -> Path:
    from ..data import store
    from ..outputs import save_tables
    from .network import main_breaks, pipes
    from .report import TEST_CUTOFFS

    P = pipes(store.load("water_mains"))
    B = main_breaks(store.load("water_main_breaks"), P["pipe_id"])
    scores, cal = run(P, B, TEST_CUTOFFS, log=log)
    last = int(B["date"].max().year) - WINDOW_YEARS
    train = snapshots(P, B, [f"{y}-01-01" for y in range(FIRST_CUTOFF, last + 1)], WINDOW_YEARS)
    train = train[train["cutoff"] + pd.DateOffset(years=WINDOW_YEARS) <= B["date"].max()]
    years = train["cutoff"].dt.year
    effects = glm_effects(train)
    path.write_text(build_report(scores, cal, effects, f"{years.min()}–{years.max()}"), encoding="utf-8")
    save_tables({"risk_benchmark_scores": scores, "risk_benchmark_calibration": cal, "risk_glm_effects": effects},
                path.parent / "data")
    return path
