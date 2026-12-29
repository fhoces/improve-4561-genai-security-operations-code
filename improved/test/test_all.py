"""Checks of the build of study 4561 on made-up files. Exit code 1 when any check fails.

    python3 test/test_all.py [--code code] [--fake test/fake] [--big test/fake-big] [--out out/checks.txt]

T1 our OLS and clustered S.E. against statsmodels; T2 sample labels against the generator's own coding; T3 matching
(hand case and brute force); T4 recovery of planted effects on a large made-up file; T5 the reduction formula;
T6 the p value step on the paper's printed Table 2 values (the only place a printed number of the paper is used).
"""
import argparse
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_fake import label  # noqa: E402  (the generator's own coding of the period rules)

LINES = []


def check(name, ok, ours, target):
    LINES.append(f"{'passed' if ok else 'failed'}\t{name}\tours={ours}\ttarget={target}")


def ensure(folder, args):
    if not os.path.exists(os.path.join(folder, "incidents.csv")):
        subprocess.run([sys.executable, os.path.join(HERE, "make_fake.py"), folder] + args, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default=os.path.join(HERE, "..", "code"))
    ap.add_argument("--fake", default=os.path.join(HERE, "fake"))
    ap.add_argument("--big", default=os.path.join(HERE, "fake-big"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.code))
    import pipeline as P
    import run_all as R
    settings = os.path.join(os.path.abspath(a.code), "settings.json")
    ensure(a.fake, ["--seed", "1"])
    ensure(a.big, ["--seed", "7", "--n-adopters", "1500", "--n-non", "3000", "--inc-median", "120",
                   "--inc-median-non", "120", "--org-sd", "0.25"])

    r = R.run(a.fake, settings, out=None, quiet=True)
    s, df, pairs, ps = r["settings"], r["df"], r["pairs"], r["ps"]
    orgs = pd.read_csv(os.path.join(a.fake, "orgs.csv"), dtype={"org_id": str})
    truth = pd.read_csv(os.path.join(a.fake, "truth.csv"), dtype={"org_id": str})

    # ---- T1 regression against statsmodels, clusters taken from the sample's org ids here
    import statsmodels.api as sm
    y, X = P.design(df, s)
    groups = pd.factorize(df["org_id"].astype(str))[0]
    sm_res = sm.OLS(y, X.values).fit(cov_type="cluster", cov_kwds={"groups": groups})
    b, se, G, n, k = P.ols_cluster(y, X.values, P.cluster_codes(df, s))
    check("T1 slopes against statsmodels (largest gap)", np.max(np.abs(b - sm_res.params)) < 1e-8,
          f"{np.max(np.abs(b - sm_res.params)):.2e}", "< 1e-8")
    check("T1 clustered S.E. by organisation against statsmodels (largest gap)",
          np.max(np.abs(se - sm_res.bse)) < 1e-8, f"{np.max(np.abs(se - sm_res.bse)):.2e}", "< 1e-8")
    nG = df["org_id"].nunique()
    check("T1 clusters = distinct organisations in the sample", r["info"]["G"] == nG, r["info"]["G"], nG)
    j = list(X.columns).index("treat_x_month3")
    from scipy import stats
    p_ind = 2 * stats.t.sf(abs(sm_res.params[j] / sm_res.bse[j]), nG - 1)
    check("T1 p value of month 3, t with G - 1 degrees of freedom", abs(r["main"]["p"] - p_ind) < 1e-10,
          f"{r['main']['p']:.3e}", f"{p_ind:.3e}")

    # ---- T7 (added by the second check): equation 1 refitted from the sample with a design built here, apart from
    # P.design, with every control the paper names (weekly fixed effects, industry, country, Box 1 metadata).
    # Catches a control left out of the design, which T1 (same design on both sides) and T4 cannot see.
    D = pd.DataFrame({"const": 1.0, "treat": df["treat"].astype(float).values}, index=df.index)
    for m in (1, 2, 3):
        D[f"m{m}"] = (df["month"] == m).astype(float)
        D[f"tm{m}"] = D[f"m{m}"] * D["treat"]
    wk = df["opened"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W-SUN").astype(str).rename("wk")
    fe = pd.get_dummies(pd.concat([wk, df["industry"].astype(str), df["country"].astype(str)], axis=1),
                        drop_first=True).astype(float)
    ctl = df[["high_severity", "n_alerts"] + ["src_" + p for p in s["products"]]].astype(float)
    D = pd.concat([D, fe, ctl], axis=1)
    D = D.loc[:, (D.std(ddof=0) > 0) | (D.columns == "const")]
    ind_fit = sm.OLS(np.log(df["ttr_min"].values), D.values).fit()
    gap7 = max(abs(ind_fit.params[list(D.columns).index(f"tm{m}")] - r["res"].set_index("month").loc[m, "beta"])
               for m in (1, 2, 3))
    check("T7 beta1 to beta3 against a refit with a design built apart (all named controls)", gap7 < 1e-8,
          f"{gap7:.2e}", "< 1e-8")

    # ---- T2 sample against the generator's labels
    ex = orgs.set_index("org_id")["copilot_executions"]
    tl = truth[truth["label"] != "drop"]
    cnt = tl.groupby(["org_id", "label"]).size().unstack(fill_value=0)
    elig_truth = {o for o in cnt.index if cnt.loc[o].get("before", 0) >= 15 and cnt.loc[o].get("after", 0) >= 15
                  and ex.get(o, 0) >= 200}
    check("T2 eligible adopters, same set as the generator's labels", set(r["eligible"]) == elig_truth,
          len(r["eligible"]), len(elig_truth))
    mine = df[df["treat"] == 1][["incident_id", "period", "month"]].astype(str)
    mine = set(map(tuple, mine.values))
    tt = tl[tl["org_id"].isin(elig_truth)][["incident_id", "label", "month"]].astype(str)
    tt = set(map(tuple, tt.values))
    check("T2 adopter incidents: same incidents, periods and months (rows that differ)", mine == tt,
          len(mine ^ tt), 0)
    inc = pd.read_csv(os.path.join(a.fake, "incidents.csv"), dtype={"org_id": str})
    import datetime as dt
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    tz = dt.timezone.utc
    want = set()
    Tmap = orgs.set_index("org_id")["copilot_first_use"]
    ctrl_inc = inc[inc["org_id"].isin(set(pairs["control_id"]))]
    by = dict(tuple(ctrl_inc.groupby("org_id")))
    for _, p in pairs.iterrows():
        T = dt.datetime.strptime(Tmap[p["adopter_id"]], fmt).replace(tzinfo=tz)
        for _, q in by.get(p["control_id"], pd.DataFrame()).iterrows():
            o = dt.datetime.strptime(q["opened_by_analyst"], fmt).replace(tzinfo=tz)
            rs = dt.datetime.strptime(q["resolved"], fmt).replace(tzinfo=tz) if isinstance(q["resolved"], str) else None
            lab, m = label(o, rs, T)
            if lab != "drop":
                want.add((p["adopter_id"], q["incident_id"], lab, str(m)))
    got = df[df["treat"] == 0][["pair_id", "incident_id", "period", "month"]].astype(str)
    got = set(map(tuple, got.values))
    check("T2 control incidents with the T of their adopter (rows that differ)", got == want, len(got ^ want), 0)
    check("T2 incidents of adopters come from adopter organisations",
          set(df.loc[df["treat"] == 1, "org_id"]) <= set(pairs["adopter_id"]), "subset", "subset")

    # ---- T3 matching
    h = P.nearest_match(["a3", "a1", "a2"], [0.50, 0.20, 0.21], ["c9", "c2", "c5", "c4"], [0.49, 0.30, 0.205, 0.215])
    got_h = list(zip(h["adopter_id"], h["control_id"]))
    want_h = [("a1", "c5"), ("a2", "c4"), ("a3", "c9")]  # a2 at .21: c5 and c4 both .005 away, tie to lower id c4
    check("T3 hand case, with replacement, ties to the lowest id", got_h == want_h, got_h, want_h)
    h2 = P.nearest_match(["a1", "a2"], [0.20, 0.21], ["c5", "c9"], [0.205, 0.9], replacement=False)
    check("T3 hand case, without replacement", list(h2["control_id"]) == ["c5", "c9"], list(h2["control_id"]),
          ["c5", "c9"])
    ctl = ps[~ps["treated"] & ps["ps"].notna()].sort_values("org_id")
    pmap = ps.set_index("org_id")["ps"]
    bad = 0
    for _, p in pairs.iterrows():
        dist = (ctl["ps"] - pmap[p["adopter_id"]]).abs().values
        best = ctl["org_id"].values[int(np.argmin(dist))]
        bad += best != p["control_id"]
    check("T3 every kept pair: the control is the nearest non-adopter (brute force)", bad == 0, bad, 0)
    check("T3 adoption time of each pair = first use of its adopter",
          bool((pairs["T"].values == pd.to_datetime(pairs["adopter_id"].map(Tmap), utc=True).values).all()),
          "equal", "equal")
    o2 = orgs.copy()
    o2["treated"] = o2["copilot_executions"].fillna(0) > 0
    Xp = P.ps_design(o2, s)
    glm = sm.GLM(o2["treated"].astype(float), Xp, family=sm.families.Binomial()).fit()
    gap = float(np.nanmax(np.abs(glm.predict(Xp).values - ps.set_index("org_id").loc[o2["org_id"], "ps"].values)))
    check("T3 propensity scores against a binomial GLM fit (largest gap)", gap < 1e-6, f"{gap:.2e}", "< 1e-6")

    # ---- T4 recovery on the large made-up file
    rb = R.run(a.big, settings, out=None, quiet=True)
    tb = json.load(open(os.path.join(a.big, "truth_params.json")))["beta"]
    for _, row in rb["res"].iterrows():
        m = int(row["month"])
        z = (row["beta"] - tb[m - 1]) / row["se"]
        check(f"T4 large file, month {m}: beta (S.E.) against planted value, |z| < 4", abs(z) < 4,
              f"{row['beta']:.4f} ({row['se']:.4f}), z={z:.2f}", tb[m - 1])
    want_red = 1 - math.exp(tb[2])
    mr = rb["main"]["reduction"]
    check("T4 large file: main number 1 - exp(beta3) within 0.03 of the planted one", abs(mr - want_red) < 0.03,
          f"{mr:.4f}", f"{want_red:.4f}")

    # ---- T5 the conversion
    check("T5 reduction(-0.5) = 1 - e^-0.5", abs(P.reduction(-0.5) - 0.393469) < 1e-6, f"{P.reduction(-0.5):.6f}",
          "0.393469")
    m3 = r["res"].set_index("month").loc[3]
    check("T5 main number = 1 - exp(beta3) of the month 3 row", abs(r["main"]["reduction"] - (1 - math.exp(m3["beta"]))) < 1e-12
          and int(r["main"]["month"]) == 3, f"{r['main']['reduction']:.6f}", f"{1 - math.exp(m3['beta']):.6f}")

    # ---- T6 the p value step on the paper's printed values (Table 2: .3013, S.E. .1806, p .0487; 89 + 88 clusters)
    beta3 = math.log(1 - 0.3013)
    p6 = P.p_value(beta3 / 0.1806, 89 + 88, s)
    check("T6 p value step on the printed month 3 estimate and S.E., 177 clusters", round(p6, 4) == 0.0487,
          f"{p6:.4f}", "0.0487")
    p6b = P.p_value(math.log(1 + 0.0301) / 0.1295, 177, s)
    check("T6 p value step on the printed month 1 estimate and S.E.", round(p6b, 4) == 0.8191, f"{p6b:.4f}", "0.8191")

    nf = sum(1 for x in LINES if x.startswith("failed"))
    LINES.append(f"{len(LINES) - nf} of {len(LINES)} checks passed. Made-up data: no number of the paper (T6 uses "
                 "the printed values of Table 2 only to test the p value step).")
    txt = "\n".join(LINES) + "\n"
    print(txt)
    if a.out:
        with open(a.out, "w") as f:
            f.write(txt)
    sys.exit(1 if nf else 0)


if __name__ == "__main__":
    main()
