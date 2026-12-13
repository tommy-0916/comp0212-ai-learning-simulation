"""Offline Bastani replication, sensitivity and leave-one-class-out comparison.

Run with Python 3.10+ and NumPy, pandas and SciPy. Use the supplied ZIP or
the authors' main_regressions folder at the pinned repository revision.
No raw microdata are exported. No network calls are made.
"""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import argparse
import hashlib
import json
import platform
import numpy as np
import pandas as pd
import scipy
from scipy.stats import t

HERE = Path(__file__).resolve().parent
REV = "2f63dae1a01d51453826fe07ef5cf6678e339588"
SOURCE = f"https://github.com/obastani/GenAICanHarmLearning/tree/{REV}/main_regressions"
SHA256 = {
    "main_analysis.R": "cc4b648ab969789e5590983f7e4f8fdcf5d83916957716df8f8bbb29d1d5449c",
    "final_data.csv": "430055b4633eaaf87879bb38eb4b1c9425b91e1d7f529029dc1883e33d91df0a",
    "problem_part2.csv": "7a6a3d95b2375435600ece0b266a83813d0a8c8689e197f6558767f1c8200745",
    "problem_part3.csv": "11bfa5753d9afea8185a724ea2ebf940a435d7d860d43be3dcfc2efd09dd191b"
}
KEY = ["Student ID", "Session"]
OUTCOMES = ["Part2Tot", "Part3Tot"]
CATEGORIES = ["teacher", "Session", "Grader", "Year"]
ARMS = ["control", "vanilla", "augmented"]
TERMS = ["GPTBase", "GPTTutor"]
NONCOMPLIERS = [("11S", 2), ("11S", 4), ("10A", 2), ("9J", 1), ("10B", 3)]
NAMES = ["Control", "GPT Base", "GPT Tutor"]


def load(path):
    raw = {}
    refs = None
    if path.is_dir():
        for name in SHA256:
            raw[name] = (path / name).read_bytes()
    else:
        prefix = "AI_Learning_Codex_Handoff/data/bastani/"
        with ZipFile(path) as z:
            for name in SHA256:
                raw[name] = z.read(prefix + "main_regressions/" + name)
            refs = pd.read_csv(BytesIO(z.read(prefix + "published_table1_effects.csv")))
    for name, data in raw.items():
        if hashlib.sha256(data).hexdigest() != SHA256[name]:
            raise ValueError("Input is not the pinned byte sequence: " + name)
    d = pd.read_csv(BytesIO(raw["final_data.csv"]))
    assert not d.duplicated(KEY).any()
    assert ((d.GPTBase == 1) == (d["Treatment arm"] == "vanilla")).all()
    assert ((d.GPTTutor == 1) == (d["Treatment arm"] == "augmented")).all()
    item_audit = {}
    for p in (2, 3):
        col = f"Part{p}Tot"
        items = pd.read_csv(BytesIO(raw[f"problem_part{p}.csv"]))
        assert not items.duplicated(KEY + ["Problem"]).any() and items.Score.notna().all()
        by_session = items.groupby(KEY).Score
        reference = d.set_index(KEY)[col].sort_index()
        reproduced = by_session.mean().sort_index()
        assert reference.index.equals(reproduced.index)
        diff = float((reference - reproduced).abs().max())
        assert diff < 1e-12
        item_audit[col] = {
            "items": len(items), "sessions": len(reference),
            "n_item_counts": {str(k): int(v) for k, v in by_session.size().value_counts().items()},
            "max_mean_difference": diff,
            "partial_credit_exists": bool((~items.Score.isin([0, 1])).any())
        }
    return d, refs, item_audit


def flow(d):
    return dict(rows=len(d), students=d["Student ID"].nunique(), classes=d.Class.nunique())


def design(d, categorical, treatment=True):
    terms = (TERMS if treatment else []) + ["gpa_prev"] + categorical
    x = pd.get_dummies(d[terms], columns=categorical, drop_first=True, dtype=float)
    x.insert(0, "intercept", 1.0)
    return x.to_numpy(dtype=float)


def regression(d, sample):
    """One-way class-cluster sandwich with HC1 and cluster correction."""
    X = design(d, CATEGORIES)
    Y = d[OUTCOMES].to_numpy(float)
    n, k = X.shape
    cluster, names = pd.factorize(d.Class)
    g = len(names)
    b, _, rank, _ = np.linalg.lstsq(X, Y, rcond=None)
    assert rank == k
    e = Y - X @ b
    V = np.linalg.inv(X.T @ X)
    correction = (n - 1) / (n - k) * g / (g - 1)
    critical = t.ppf(.975, g - 1)
    rows = []
    for outcome, contrast in [("practice", [1, 0]), ("exam", [0, 1]), ("practice_minus_exam", [1, -1])]:
        r = e @ contrast
        scores = np.zeros((g, k))
        np.add.at(scores, cluster, X * r[:, None])
        cov = correction * V @ scores.T @ scores @ V
        # Independent check using the QR influence matrix and a grouped sum.
        q, R = np.linalg.qr(X, mode="reduced")
        influence = np.linalg.solve(R, q.T) * r
        grouped = pd.DataFrame(influence.T).groupby(cluster).sum().to_numpy()
        np.testing.assert_allclose(cov, correction * grouped.T @ grouped, atol=1e-12, rtol=1e-9)
        for label, coefficients in [("GPT Base - Control", (1, 0)),
                                    ("GPT Tutor - Control", (0, 1)),
                                    ("GPT Tutor - GPT Base", (-1, 1))]:
            c = np.zeros(k)
            c[1:3] = coefficients
            estimate = c @ b @ contrast
            se = np.sqrt(c @ cov @ c)
            rows.append(dict(sample=sample, **flow(d), rank=k, outcome=outcome, comparison=label,
                             estimate=estimate, se_class_HC1=se, ci95_low=estimate-critical*se,
                             ci95_high=estimate+critical*se, t_df=g-1,
                             p_two_sided_unadjusted=2*t.sf(abs(estimate / se), g-1)))
    return rows


def heldout(d):
    """Hold out each classroom in turn. Only the training outcomes enter each fit.

    For the training-population average covariate profile, the three arm
    intercepts on the exam-score scale can be written as 1-(1-K0)*exp(-r).
    Reparameterisation has no effect on predictions. Practice is free to vary
    by arm under both specifications. This is a predictive score diagnostic.
    """
    assert d.groupby("Class")["Treatment arm"].nunique().eq(1).all()
    assert d.groupby("Student ID").Class.nunique().eq(1).all()
    rows, models = [], []
    for fold, c in enumerate(sorted(d.Class.unique()), 1):
        train, test = d[d.Class != c].copy(), d[d.Class == c].copy()
        assert set(train["Student ID"]).isdisjoint(test["Student ID"])
        assert set(train["Treatment arm"]) == set(ARMS)
        assert set(train.Year) == set(d.Year) and set(train.Session) == set(d.Session)
        # Levels are present in every training fold. No test outcomes are used.
        ct = ["Year", "Session"]
        train_x = design(train, ct, False)
        both = pd.concat([train, test], ignore_index=True)
        bound = len(train)
        Z = design(both, ct, False)
        np.testing.assert_array_equal(train_x, Z[:bound])
        zbar = train_x.mean(axis=0)
        test_z = Z[bound:].mean(axis=0)
        group = ARMS.index(test["Treatment arm"].iloc[0])
        row = dict(fold=fold, arm=NAMES[group], n_train=len(train), n_test=len(test),
                   n_train_classes=train.Class.nunique(), n_test_students=test["Student ID"].nunique())
        means = {}
        for model, target, by_arm in [("practice", "Part2Tot", True),
                                       ("exam_shared", "Part3Tot", False),
                                       ("exam_by_arm", "Part3Tot", True)]:
            x = design(train, ct, by_arm)
            beta, _, rank, _ = np.linalg.lstsq(x, train[target].to_numpy(float), rcond=None)
            assert rank == x.shape[1]
            if by_arm:
                main = beta.copy()
                main = np.delete(main, [1, 2])
                shift = np.r_[0., beta[1:3]]
            else:
                main, shift = beta, np.zeros(3)
            means[model] = zbar @ main + shift
            predicted = means[model][group] + (test_z - zbar) @ main
            assert 0 <= predicted <= 1
            row["pred_" + model] = predicted
        for model in ("exam_shared", "exam_by_arm"):
            exam = means[model]
            offset = means["practice"] - exam
            for k0 in (.15, .20):
                assert np.all((exam > k0) & (exam < 1))
                r = np.log((1 - k0) / (1 - exam))
                np.testing.assert_allclose(1 - (1 - k0)*np.exp(-r), exam)
                for m, arm in enumerate(NAMES):
                    models.append(dict(fold=fold, model=model, K0=k0, arm=arm,
                                       training_standardised_practice=means["practice"][m],
                                       training_standardised_exam=exam[m], lambda_T=r[m],
                                       control_task_offset=offset[0],
                                       excess_practice_offset=offset[m]-offset[0]))
        row.update(observed_practice=test.Part2Tot.mean(), observed_exam=test.Part3Tot.mean())
        rows.append(row)
    predictions = pd.DataFrame(rows)
    assert len(predictions) == d.Class.nunique() and predictions.n_test.sum() == len(d)
    metrics = []
    for model in ("practice", "exam_shared", "exam_by_arm"):
        target = "practice" if model == "practice" else "exam"
        error = predictions["pred_" + model] - predictions["observed_" + target]
        metrics.append(dict(model=model, folds=len(rows),
                            rmse_class=np.sqrt(np.mean(error**2)), mae_class=error.abs().mean(),
                            mean_error=error.mean()))
    e0 = predictions.pred_exam_shared - predictions.observed_exam
    e1 = predictions.pred_exam_by_arm - predictions.observed_exam
    return predictions, pd.DataFrame(models), pd.DataFrame(metrics), int((e1.abs() < e0.abs()).sum())


def run(path, out):
    raw, reference, items = load(path)
    eligible = raw[raw.Honors == 0]
    required = ["Student ID", "Class", "gpa_prev"] + OUTCOMES + TERMS + CATEGORIES
    d = eligible.dropna(subset=required).copy()
    assert flow(d) == {"rows": 2848, "students": 825, "classes": 44}
    flow_by_sample = dict(original=flow(raw), non_honours=flow(eligible), complete_cases=flow(d))
    descriptives = []
    for arm, label in zip(ARMS, NAMES):
        subset = d[d["Treatment arm"] == arm]
        descriptives.append(dict(arm=label, **flow(subset), practice=subset.Part2Tot.mean(),
                                 exam=subset.Part3Tot.mean()))
    estimates = regression(d, "ITT")
    mask = pd.MultiIndex.from_frame(d[["Class","Session"]]).isin(NONCOMPLIERS)
    estimates += regression(d[~mask], "excl_five_class_sessions")
    estimates += regression(raw.dropna(subset=required), "incl_honours")
    estimates = pd.DataFrame(estimates)
    if reference is not None:
        for _, ref in reference.iterrows():
            idx = ((estimates["sample"] == "ITT") &
                   (estimates.outcome == {"assisted_practice": "practice", "unaided_exam": "exam"}[ref.outcome]) &
                   (estimates.comparison == ref.arm + " - Control"))
            assert idx.sum() == 1
            for key, expected in (("estimate", ref.estimate), ("se_class_HC1", ref.cluster_robust_se)):
                assert abs(estimates.loc[idx, key].item() - expected) < .0005
                estimates.loc[idx, "transcribed_" + key] = expected
    pred, model, metrics, wins = heldout(d)
    out.mkdir(exist_ok=True, parents=True)
    for file, frame in [("adjusted", estimates), ("descriptive", pd.DataFrame(descriptives)),
                        ("heldout_class", pred), ("training_parameters", model), ("predictive_metrics", metrics)]:
        frame.to_csv(out / (file + ".csv"), index=False, float_format="%.12g", lineterminator="\n")
    audit = dict(input_source=SOURCE, doi="10.1073/pnas.2422633122", verified_hashes=SHA256,
                 sample_flow=flow_by_sample, item_reconciliation=items, transcribed_table_check=reference is not None,
                 max_rounding_difference_accepted=.0005, cluster_covariance_crosscheck="QR passed",
                 heldout_classes_by_arm_wins=wins, heldout_classes=len(pred),
                 versions={"python": platform.python_version(), "numpy": np.__version__,
                           "pandas": pd.__version__, "scipy": scipy.__version__})
    (out/"empirical_audit.json").write_text(json.dumps(audit, indent=2)+"\n",encoding="utf-8")
    print(estimates.loc[(estimates["sample"]=="ITT") & (estimates.outcome!="practice_minus_exam"),
          ["comparison","outcome","estimate","se_class_HC1","ci95_low","ci95_high"]].to_string(index=False))
    print(metrics.to_string(index=False))
    print(f"Arm-specific closer in {wins} of {len(pred)} test classes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path.home()/"Downloads"/"AI_Learning_Codex_Handoff.zip")
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    run(args.source, args.out)

