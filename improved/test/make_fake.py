"""Made-up files that look like the records the paper describes (section 2): one row per organisation, one row
per incident, 180 days from 3 March 2024, blanks where the real files would have them (no first use for
non-adopters, no resolved time for open incidents, blank seats for products not licensed).

    python3 test/make_fake.py <out folder> [--seed 1] [--n-adopters 130] [--n-non 1200] [--inc-median 350] [--inc-median-non 300]

Made-up data. No number of the paper is used here. Planted effects are in truth_params.json; the labels that the
generator gives to each adopter incident (its own coding of the rules) are in truth.csv.
"""
import argparse
import datetime as dt
import json
import os

import numpy as np
import pandas as pd

PRODUCTS = ["mde", "mdi", "mdca", "mdo", "dlp", "sentinel", "app_governance", "entra_id", "defender_xdr"]
START = dt.datetime(2024, 3, 3, tzinfo=dt.timezone.utc)
END = dt.datetime(2024, 8, 30, tzinfo=dt.timezone.utc)


def iso(x):
    return x.strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--n-adopters", type=int, default=130)
    ap.add_argument("--n-non", type=int, default=1200)
    ap.add_argument("--inc-median", type=float, default=350)
    ap.add_argument("--inc-median-non", type=float, default=300, help="median incidents of a non-adopter")
    ap.add_argument("--org-sd", type=float, default=0.4)
    ap.add_argument("--trend-scale", type=float, default=1.0, help="multiplies the planted trends by segment")
    ap.add_argument("--beta", default="0,-0.20,-0.60", help="planted effects on log TTR, months 1, 2, 3+")
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    beta = [float(x) for x in a.beta.split(",")]
    os.makedirs(a.out, exist_ok=True)

    # ---------------- organisations
    na, nn = a.n_adopters, a.n_non
    n = na + nn
    is_ad = np.r_[np.ones(na, bool), np.zeros(nn, bool)]
    seg = np.where(is_ad, rng.choice(4, n, p=[.15, .20, .30, .35]), rng.choice(4, n, p=[.40, .30, .20, .10]))
    strat = np.where(is_ad, rng.choice(5, n, p=[.35, .25, .2, .1, .1]), rng.choice(5, n, p=[.15, .2, .25, .2, .2]))
    ind = rng.choice(18, n, p=np.r_[np.full(6, .09), np.full(12, .46 / 12)])
    cty = rng.choice(22, n, p=np.r_[.30, np.full(21, .70 / 21)])
    size = rng.normal(0, 1, n) + 0.5 * is_ad + 0.3 * seg
    orgs = pd.DataFrame({"org_id": [f"O{i:05d}" for i in rng.permutation(n) + 10000]})
    orgs["org_segment"] = [f"S{k + 1}" for k in seg]
    orgs["strategic_category"] = [f"K{k + 1}" for k in strat]
    orgs["industry"] = [f"IND{k + 1:02d}" for k in ind]
    orgs["country"] = [f"C{k + 1:02d}" for k in cty]
    first_use, execs = [], []
    for i in range(n):
        if is_ad[i]:
            day = rng.uniform(-12, 115)  # some adopters began before the data window
            first_use.append(iso(START + dt.timedelta(days=day)))
            execs.append(int(np.round(np.exp(rng.normal(np.log(700), 1.0)))) + 1)
        else:
            first_use.append("")
            execs.append("")
    orgs["copilot_first_use"] = first_use
    orgs["copilot_executions"] = execs
    for j, p in enumerate(PRODUCTS):
        lic = rng.random(n) < (0.9 if j < 4 else 0.55)
        seats = np.round(np.exp(5 + 0.8 * size + rng.normal(0, 0.7, n))).astype(int)
        orgs["seats_" + p] = np.where(lic, seats.astype(str), "")
    orgs = orgs.sort_values("org_id").reset_index(drop=True)
    is_ad_s = orgs["copilot_first_use"] != ""

    # ---------------- organisation effects on log time to resolve, trends by segment
    org_eff = rng.normal(0, a.org_sd, n) + 0.15 * np.array([int(x[1]) for x in orgs["org_segment"]])
    trend = {"S1": 0.0, "S2": 0.0, "S3": -0.002, "S4": -0.004}  # per day; adopters are mostly S3 and S4
    week_shock = rng.normal(0, 0.08, 40)
    src_p = np.array([.55, .2, .15, .35, .05, .2, .03, .25, .3])
    src_b = rng.normal(0, 0.15, len(PRODUCTS))

    rows, truth = [], []
    inc_no = 0
    window = (END - START).total_seconds()
    for i, r in orgs.iterrows():
        med = a.inc_median if is_ad_s[i] else a.inc_median_non
        k = max(3, int(np.round(np.exp(rng.normal(np.log(med), 0.8)))))
        T = dt.datetime.strptime(r["copilot_first_use"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc) \
            if is_ad_s[i] else None
        for _ in range(k):
            inc_no += 1
            if rng.random() < 0.01:
                opened = START - dt.timedelta(seconds=rng.uniform(3600, 5 * 86400))
            else:
                opened = START + dt.timedelta(seconds=rng.uniform(0, window))
            opened = opened.replace(microsecond=0)
            days = (opened - START).total_seconds() / 86400
            sev = int(rng.random() < 0.15)
            alerts = 1 + rng.poisson(2)
            src = (rng.random(len(PRODUCTS)) < src_p).astype(int)
            mu = 3.4 + org_eff[i] + a.trend_scale * trend[r["org_segment"]] * days + week_shock[int(max(days, 0) // 7)] \
                + 0.4 * sev + 0.05 * alerts + src @ src_b
            if T is not None and opened >= T:
                m = min(3, int((opened - T).total_seconds() // (30 * 86400)) + 1)
                mu += beta[m - 1]
            u = rng.random()
            if u < 0.06:
                resolved = None
            elif u < 0.18:
                resolved = opened + dt.timedelta(minutes=rng.uniform(721, 10 * 1440))
            elif u < 0.21:
                resolved = opened + dt.timedelta(seconds=rng.uniform(0, 55))
            else:
                resolved = opened + dt.timedelta(minutes=float(np.exp(rng.normal(mu, 1.0))))
            if resolved is not None:
                resolved = resolved.replace(microsecond=0)
            iid = f"INC{inc_no:08d}"
            rows.append([iid, r["org_id"], iso(opened), iso(resolved) if resolved else "", sev, alerts] + list(src))
            if T is not None:
                truth.append([iid, r["org_id"]] + list(label(opened, resolved, T)))
    cols = ["incident_id", "org_id", "opened_by_analyst", "resolved", "high_severity", "n_alerts"] + \
        ["src_" + p for p in PRODUCTS]
    inc = pd.DataFrame(rows, columns=cols)
    inc = inc.sort_values(["opened_by_analyst", "incident_id"]).reset_index(drop=True)
    inc.to_csv(os.path.join(a.out, "incidents.csv"), index=False)
    orgs.to_csv(os.path.join(a.out, "orgs.csv"), index=False)
    pd.DataFrame(truth, columns=["incident_id", "org_id", "label", "month"]).to_csv(
        os.path.join(a.out, "truth.csv"), index=False)
    with open(os.path.join(a.out, "truth_params.json"), "w") as f:
        json.dump({"beta": beta, "seed": a.seed, "n_adopters": na, "n_non": nn}, f)
    print(f"made-up files in {a.out}: {len(orgs)} organisations ({na} adopters), {len(inc)} incidents")


def label(opened, resolved, T):
    """The generator's own coding of the paper's rules (p. 4), written apart from code/pipeline.py."""
    if resolved is None or opened < START or opened >= END:
        return "drop", 0
    ttr = (resolved - opened).total_seconds() / 60
    if ttr < 1 or ttr > 720:
        return "drop", 0
    if opened + dt.timedelta(hours=12) <= T and resolved < T:
        return "before", 0
    if T <= opened < END - dt.timedelta(hours=12):
        return "after", min(3, int((opened - T).total_seconds() // (30 * 86400)) + 1)
    return "drop", 0


if __name__ == "__main__":
    main()
