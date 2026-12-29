"""Steps of the build for study 4561 (Bono, Grana and Xu 2024, arXiv 2411.03116 v2), written from the paper.

Section 2 and 2.1 of the paper: propensity score matching of Copilot adopters to non-adopters, then a
difference-in-differences regression of log time to resolve (equation 1), reported as 1 - exp(beta_t).
Every open choice is read from settings.json (see log/frozen.txt for the reasons).
"""
import numpy as np
import pandas as pd

MIN = pd.Timedelta(minutes=1)


# ---------------------------------------------------------------- loading
def load(inputs_dir, s):
    import os
    paths = {k: os.path.join(inputs_dir, v) for k, v in s["files"].items()}
    for k, p in paths.items():
        if not os.path.exists(p):
            raise SystemExit(f"STOP: input file missing: {p} ({k}). The authors' records are private; see inputs/README.txt.")
    co, ci = s["columns_orgs"], s["columns_incidents"]
    orgs = pd.read_csv(paths["orgs"], dtype={co["org_id"]: str})
    inc = pd.read_csv(paths["incidents"], dtype={ci["org_id"]: str, ci["incident_id"]: str})
    seat_cols = {co["seats_prefix"] + p: "seats_" + p for p in s["products"]}
    src_cols = {ci["source_prefix"] + p: "src_" + p for p in s["products"]}
    need_o = [co[k] for k in ("org_id", "org_segment", "strategic_category", "industry", "country",
                              "copilot_first_use", "copilot_executions")] + list(seat_cols)
    need_i = [ci[k] for k in ("incident_id", "org_id", "opened", "resolved", "high_severity", "n_alerts")] + list(src_cols)
    for name, df, need in (("orgs", orgs, need_o), ("incidents", inc, need_i)):
        miss = [c for c in need if c not in df.columns]
        if miss:
            raise SystemExit(f"STOP: columns missing in {name}: {miss}")
    orgs = orgs.rename(columns={co[k]: k for k in co if k != "seats_prefix"}).rename(columns=seat_cols)
    inc = inc.rename(columns={ci[k]: k for k in ci if k != "source_prefix"}).rename(columns=src_cols)
    orgs["copilot_first_use"] = pd.to_datetime(orgs["copilot_first_use"], utc=True)
    inc["opened"] = pd.to_datetime(inc["opened"], utc=True)
    inc["resolved"] = pd.to_datetime(inc["resolved"], utc=True)
    if orgs["org_id"].duplicated().any():
        raise SystemExit("STOP: org_id repeated in the orgs file")
    if inc["incident_id"].duplicated().any():
        raise SystemExit("STOP: incident_id repeated in the incidents file")
    return orgs, inc


# ---------------------------------------------------------------- incidents: time to resolve and its limits
def clean_incidents(inc, s, log):
    """Section 2 (TTR = resolved - opened by an analyst) and 2.1 (resolved within 12 hours; minimum time)."""
    d = inc.copy()
    n0 = len(d)
    d = d[d["resolved"].notna()]
    log.append(("incidents in file", n0))
    log.append(("dropped: unresolved (blank resolved time)", n0 - len(d)))
    start, end = pd.Timestamp(s["data_start"]), pd.Timestamp(s["data_end"])
    n1 = len(d)
    d = d[(d["opened"] >= start) & (d["opened"] < end)]
    log.append(("dropped: opened outside the data window", n1 - len(d)))
    d["ttr_min"] = (d["resolved"] - d["opened"]) / MIN
    n2 = len(d)
    d = d[(d["ttr_min"] >= s["ttr_min_minutes"]) & (d["ttr_min"] <= s["ttr_max_minutes"])]
    log.append((f"dropped: time to resolve outside [{s['ttr_min_minutes']}, {s['ttr_max_minutes']}] minutes", n2 - len(d)))
    if s["outcome"] == "log":
        n3 = len(d)
        d = d[d["ttr_min"] > 0]
        log.append(("dropped: time to resolve of zero (no log)", n3 - len(d)))
    return d


# ---------------------------------------------------------------- periods and months, for a given adoption time
def label_periods(d, T, s):
    """p. 4: before = closed before T and opened at least 12h before T; after = opened between T and 12h before
    the end of the data. Returns period ('before', 'after' or None) and month after adoption (0 before, 1 to 3)."""
    buf = pd.Timedelta(hours=s["buffer_hours"])
    end = pd.Timestamp(s["data_end"])
    before = (d["opened"] <= T - buf) & (d["resolved"] < T)
    after = (d["opened"] >= T) & (d["opened"] < end - buf)
    period = np.where(before, "before", np.where(after, "after", None))
    if s["month_def"] == "30d":
        k = np.floor((d["opened"] - T) / pd.Timedelta(days=30)).astype("float") + 1
    elif s["month_def"] == "calendar_offset":
        o, t = d["opened"], T
        mdiff = (o.dt.year - t.year) * 12 + (o.dt.month - t.month)
        mdiff = mdiff - ((o.dt.day < t.day) | ((o.dt.day == t.day) & (o.dt.time < t.time()))).astype(int)
        k = mdiff.astype(float) + 1
    else:
        raise SystemExit(f"STOP: unknown month_def {s['month_def']}")
    month = np.where(period == "after", np.minimum(k, 3), 0).astype(int)
    return period, month


# ---------------------------------------------------------------- treatment group filters
def adopters(orgs, s):
    ex = orgs["copilot_executions"].fillna(0)
    if s["adopter_rule"] != "executions_gt_0":
        raise SystemExit("STOP: unknown adopter_rule")
    a = orgs[ex > 0].copy()
    if a["copilot_first_use"].isna().any():
        raise SystemExit("STOP: an adopter has no first-use time")
    return a


def eligible_adopters(orgs, inc_clean, s, log):
    """p. 4: at least 200 Copilot executions, and at least 15 observations before and after treatment."""
    a = adopters(orgs, s)
    log.append(("organisations in file", len(orgs)))
    log.append(("adopters (consumed Copilot)", len(a)))
    a = a[a["copilot_executions"] >= s["usage_threshold"]]
    log.append((f"adopters with at least {s['usage_threshold']} executions", len(a)))
    keep = []
    by_org = dict(tuple(inc_clean.groupby("org_id")))
    for _, r in a.iterrows():
        d = by_org.get(r["org_id"])
        if d is None:
            continue
        per, _m = label_periods(d, r["copilot_first_use"], s)
        if (per == "before").sum() >= s["min_obs"] and (per == "after").sum() >= s["min_obs"]:
            keep.append(r["org_id"])
    log.append((f"adopters with at least {s['min_obs']} incidents before and after", len(keep)))
    return set(keep)


# ---------------------------------------------------------------- propensity score and matching
def ps_design(o, s):
    parts = [pd.get_dummies(o["industry"].astype(str), prefix="ind", drop_first=True),
             pd.get_dummies(o["country"].astype(str), prefix="cty", drop_first=True)]
    for v in ("org_segment", "strategic_category"):
        e = s["ps_named_vars_entry"]
        if e == "categorical":
            parts.append(pd.get_dummies(o[v].astype(str), prefix=v, drop_first=True))
        elif e == "numeric":
            parts.append(pd.to_numeric(o[v], errors="raise").rename(v).to_frame())
        elif e != "drop":
            raise SystemExit("STOP: unknown ps_named_vars_entry")
    seats = o[["seats_" + p for p in s["products"]]].astype(float)
    if s["ps_seats_blank_as_zero"]:
        seats = seats.fillna(0)
    elif seats.isna().any().any():
        raise SystemExit("STOP: blank seat counts and ps_seats_blank_as_zero is false")
    if s["ps_seats_form"] == "log1p":
        seats = np.log1p(seats)
    elif s["ps_seats_form"] != "level":
        raise SystemExit("STOP: unknown ps_seats_form")
    # scaled for the solver only; an unpenalised logit gives the same fitted probabilities
    sd = seats.std(ddof=0).replace(0, 1)
    seats = (seats - seats.mean()) / sd
    X = pd.concat(parts + [seats], axis=1).astype(float)
    X = X.loc[:, X.std(ddof=0) > 0]
    X.insert(0, "const", 1.0)
    return X


def drop_perfect(X, y):
    """Stata's logit rule: a 0/1 dummy whose ones are all 0 or all 1 in y leaves the model with those rows."""
    keep = np.ones(len(y), bool)
    cols = list(X.columns)
    while True:
        hit = None
        for c in cols:
            if c == "const" or c.startswith("seats_"):
                continue
            on = keep & (X[c].values == 1)
            if on.sum() and (y[on].min() == y[on].max()):
                hit = c
                break
        if hit is None:
            break
        keep &= X[hit].values != 1
        cols.remove(hit)
        cols = [c for c in cols if c == "const" or X.loc[keep, c].std(ddof=0) > 0]
    return keep, cols


def propensity(o, s):
    import statsmodels.api as sm
    X = ps_design(o, s)
    y = o["treated"].astype(float).values
    sep = s.get("ps_separation", "drop_perfect")
    ps = pd.Series(np.nan, index=o.index)
    if sep == "drop_perfect":
        keep, cols = drop_perfect(X, y)
        X, y = X.loc[keep, cols], y[keep]
    elif sep == "stop":
        keep, cols = drop_perfect(X, y)
        if not keep.all():
            raise SystemExit("STOP: a dummy of the logit predicts adoption perfectly (ps_separation = stop)")
    elif sep != "ridge":
        raise SystemExit("STOP: unknown ps_separation")
    if sep == "ridge" or (s["ps_ridge"] and s["ps_ridge"] > 0):
        res = sm.Logit(y, X).fit_regularized(alpha=s["ps_ridge"], L1_wt=0.0, disp=0)
    else:
        res = sm.Logit(y, X).fit(method="newton", maxiter=200, disp=0)
        if not res.mle_retvals.get("converged", True):
            raise SystemExit("STOP: the propensity logit did not converge (separation?); see the switches ps_separation and ps_ridge")
    ps.loc[X.index] = res.predict(X)
    return ps


def nearest_match(t_ids, t_ps, c_ids, c_ps, replacement=True, caliper=None):
    """One nearest neighbour on the score; ties to the lowest control id; adopters taken in order of their id."""
    t_ids, c_ids = np.asarray(t_ids, dtype=object), np.asarray(c_ids, dtype=object)
    t_ps, c_ps = np.asarray(t_ps, float), np.asarray(c_ps, float)
    oc = np.argsort(c_ids, kind="stable")
    c_ids, c_ps = c_ids[oc], c_ps[oc]
    ot = np.argsort(t_ids, kind="stable")
    used = np.zeros(len(c_ids), bool)
    out = []
    for i in ot:
        dist = np.abs(c_ps - t_ps[i])
        if not replacement:
            dist = np.where(used, np.inf, dist)
        j = int(np.argmin(dist))
        if not np.isfinite(dist[j]):
            continue
        if caliper is not None and dist[j] > caliper:
            continue
        used[j] = True
        out.append((t_ids[i], c_ids[j], t_ps[i], c_ps[j], dist[j]))
    return pd.DataFrame(out, columns=["adopter_id", "control_id", "ps_adopter", "ps_control", "distance"])


def match(orgs, eligible, s, log):
    """Section 2.1: logit of adoption on segment, industry, country, strategic category and seats per product;
    each adopter matched to the organisation with the closest estimated probability."""
    o = orgs.copy()
    o["treated"] = o["copilot_executions"].fillna(0) > 0
    if s["ps_sample"] == "filtered_adopters":
        o = o[(~o["treated"]) | o["org_id"].isin(eligible)]
    elif s["ps_sample"] != "all_adopters":
        raise SystemExit("STOP: unknown ps_sample")
    o = o.reset_index(drop=True)
    o["ps"] = propensity(o, s)
    log.append(("organisations left out of the logit (perfect prediction)", int(o["ps"].isna().sum())))
    log.append(("  of them adopters", int((o["ps"].isna() & o["treated"]).sum())))
    o = o[o["ps"].notna()].reset_index(drop=True)
    score = o["ps"] if s["match_scale"] == "probability" else np.log(o["ps"] / (1 - o["ps"]))
    t, c = o["treated"], ~o["treated"]
    pairs = nearest_match(o.loc[t, "org_id"], score[t], o.loc[c, "org_id"], score[c],
                          replacement=s["match_replacement"], caliper=s["match_caliper"])
    log.append(("adopters matched (all adopters in the logit)" if s["ps_sample"] == "all_adopters"
                else "adopters matched (filtered adopters in the logit)", len(pairs)))
    pairs = pairs[pairs["adopter_id"].isin(eligible)].reset_index(drop=True)
    T = orgs.set_index("org_id")["copilot_first_use"]
    pairs["T"] = pairs["adopter_id"].map(T)
    log.append(("pairs kept (eligible adopters)", len(pairs)))
    log.append(("distinct controls in kept pairs", pairs["control_id"].nunique()))
    return pairs, o[["org_id", "treated", "ps"]]


# ---------------------------------------------------------------- estimation sample
def build_sample(inc_clean, orgs, pairs, s, log):
    rows = []
    by_org = dict(tuple(inc_clean.groupby("org_id")))
    for _, p in pairs.iterrows():
        for oid, treat in ((p["adopter_id"], 1), (p["control_id"], 0)):
            d = by_org.get(oid)
            if d is None:
                continue
            d = d.copy()
            per, month = label_periods(d, p["T"], s)
            d["period"], d["month"] = per, month
            d = d[d["period"].notna()]
            d["treat"] = treat
            d["pair_id"] = p["adopter_id"]
            rows.append(d)
    df = pd.concat(rows, ignore_index=True)
    if s["control_duplicates"] == "once":
        df = df.drop_duplicates(subset=["incident_id"], keep="first")
    elif s["control_duplicates"] != "per_pair":
        raise SystemExit("STOP: unknown control_duplicates")
    if s["min_obs_controls"]:
        cnt = df[df["treat"] == 0].groupby(["pair_id", "period"]).size().unstack(fill_value=0)
        ok = cnt[(cnt.get("before", 0) >= s["min_obs"]) & (cnt.get("after", 0) >= s["min_obs"])].index
        df = df[df["pair_id"].isin(ok)]
    meta = orgs.set_index("org_id")[["industry", "country"]]
    df = df.join(meta, on="org_id")
    log.append(("incidents in the estimation sample", len(df)))
    log.append(("  of adopters", int((df["treat"] == 1).sum())))
    log.append(("  of controls", int((df["treat"] == 0).sum())))
    return df


# ---------------------------------------------------------------- regression (equation 1)
def design(df, s):
    X = pd.DataFrame(index=df.index)
    X["const"] = 1.0
    X["treat"] = df["treat"].astype(float)
    for m in (1, 2, 3):
        X[f"month{m}"] = (df["month"] == m).astype(float)
    for m in (1, 2, 3):
        X[f"treat_x_month{m}"] = X["treat"] * X[f"month{m}"]
    week = df["opened"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W-SUN").astype(str)
    X = X.join(pd.get_dummies(week, prefix="week", drop_first=True).astype(float))
    X = X.join(pd.get_dummies(df["industry"].astype(str), prefix="ind", drop_first=True).astype(float))
    X = X.join(pd.get_dummies(df["country"].astype(str), prefix="cty", drop_first=True).astype(float))
    X["high_severity"] = df["high_severity"].astype(float)
    if s["alerts_form"] == "level":
        X["n_alerts"] = df["n_alerts"].astype(float)
    elif s["alerts_form"] == "log":
        X["log_n_alerts"] = np.log(df["n_alerts"].astype(float))
    else:
        raise SystemExit("STOP: unknown alerts_form")
    for p in s["products"]:
        X["src_" + p] = df["src_" + p].astype(float)
    keep = [c for c in X.columns if c == "const" or X[c].std(ddof=0) > 0]
    X = X[keep]
    if s["outcome"] == "log":
        y = np.log(df["ttr_min"].values)
    elif s["outcome"] == "level":
        y = df["ttr_min"].values.astype(float)
    else:
        raise SystemExit("STOP: unknown outcome")
    return y, X


def cluster_codes(df, s):
    if s["cluster"] == "org":
        return pd.factorize(df["org_id"])[0]
    if s["cluster"] == "pair":
        return pd.factorize(df["pair_id"])[0]
    if s["cluster"] == "none":
        return np.arange(len(df))
    raise SystemExit("STOP: unknown cluster")


def ols_cluster(y, X, codes):
    """OLS with cluster-robust variance, factor G/(G-1) x (N-1)/(N-K)."""
    Xv = np.asarray(X, float)
    n, k = Xv.shape
    if np.linalg.matrix_rank(Xv) < k:
        raise SystemExit("STOP: the regression design is rank deficient")
    XtX_inv = np.linalg.inv(Xv.T @ Xv)
    b = XtX_inv @ (Xv.T @ y)
    e = y - Xv @ b
    G = int(codes.max()) + 1
    S = np.zeros((G, k))
    np.add.at(S, codes, Xv * e[:, None])
    c = G / (G - 1) * (n - 1) / (n - k)
    V = c * XtX_inv @ (S.T @ S) @ XtX_inv
    return b, np.sqrt(np.diag(V)), G, n, k


def estimate(df, s):
    y, X = design(df, s)
    codes = cluster_codes(df, s)
    b, se, G, n, k = ols_cluster(y, X.values, codes)
    names = list(X.columns)
    rows = []
    for m in (1, 2, 3):
        j = names.index(f"treat_x_month{m}")
        t = b[j] / se[j]
        p = p_value(t, G, s)
        rows.append({"month": m, "beta": b[j], "se": se[j], "t": t, "p": p, "reduction": reduction(b[j])})
    return pd.DataFrame(rows), {"N": n, "K": k, "G": G}, (b, se, names)


def p_value(t, G, s):
    """Two-sided p value; with t_G-1, a t distribution with (number of clusters - 1) degrees of freedom."""
    from scipy import stats
    if s["p_dist"] == "t_G-1":
        return 2 * stats.t.sf(abs(t), G - 1)
    if s["p_dist"] == "normal":
        return 2 * stats.norm.sf(abs(t))
    raise SystemExit("STOP: unknown p_dist")


def reduction(beta):
    """Section 2.1 and appendix A: 1 - e^beta, the approximate percent reduction in MTTR."""
    return 1 - np.exp(beta)
