"""Plant one error at a time in a copy of code/ and confirm that test/test_all.py then fails.

    python3 test/planted.py [--out out/planted.txt] [--only P1]

Each plant replaces one exact piece of text that must occur once; a plant that cannot be applied counts as a
failure of this harness, never as a pass.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, "..", "code")

PLANTS = [
    ("P1 wrong filter: maximum time to resolve 12 days, not 12 hours", "pipeline.py",
     '(d["ttr_min"] <= s["ttr_max_minutes"])', '(d["ttr_min"] <= 12 * 1440)'),
    ("P2 wrong filter: the before period keeps the 12 hours before adoption", "pipeline.py",
     'before = (d["opened"] <= T - buf) & (d["resolved"] < T)', 'before = (d["resolved"] < T)'),
    ("P3 wrong filter: usage threshold ignored", "pipeline.py",
     'a = a[a["copilot_executions"] >= s["usage_threshold"]]', 'a = a[a["copilot_executions"] >= 0]'),
    ("P4 wrong match key: control incidents taken by the adopter's id", "pipeline.py",
     '((p["adopter_id"], 1), (p["control_id"], 0))', '((p["adopter_id"], 1), (p["adopter_id"], 0))'),
    ("P4b wrong join: adoption time of each pair taken from the next pair", "pipeline.py",
     'pairs["T"] = pairs["adopter_id"].map(T)', 'pairs["T"] = pairs["adopter_id"].map(T).shift(-1).fillna(pairs["adopter_id"].map(T).iloc[0])'),
    ("P5 matching without replacement", "pipeline.py",
     'replacement=s["match_replacement"]', 'replacement=False'),
    ("P6 wrong transformation: -beta reported instead of 1 - exp(beta)", "pipeline.py",
     "    return 1 - np.exp(beta)", "    return -beta"),
    ("P6b wrong transformation: exp(-beta) - 1 reported", "pipeline.py",
     "    return 1 - np.exp(beta)", "    return np.exp(-beta) - 1"),
    ("P7 wrong month: beta1 reported as the main number", "run_all.py",
     'main = res[res["month"] == s["report_month"]].iloc[0]', 'main = res[res["month"] == 1].iloc[0]'),
    ("P8 outcome in levels, not logs", "pipeline.py",
     'y = np.log(df["ttr_min"].values)', 'y = df["ttr_min"].values.astype(float)'),
    ("P9 standard errors clustered by incident, not by organisation", "pipeline.py",
     'return pd.factorize(df["org_id"])[0]', 'return np.arange(len(df))'),
    ("P11 weekly fixed effects left out of equation 1 (added by the second check)", "pipeline.py",
     'X = X.join(pd.get_dummies(week, prefix="week", drop_first=True).astype(float))', 'pass'),
    ("P12 industry fixed effects left out of equation 1 (added by the second check)", "pipeline.py",
     'X = X.join(pd.get_dummies(df["industry"].astype(str), prefix="ind", drop_first=True).astype(float))', 'pass'),
    ("P10 wrong match index: the nearest neighbour read from the reversed list of non-adopters", "pipeline.py",
     "        j = int(np.argmin(dist))\n", "        j = int(np.argmin(dist[::-1]))\n"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    lines, bad = [], 0
    env = dict(os.environ)
    for name, fname, old, new in PLANTS:
        if a.only and not name.startswith(a.only + " "):
            continue
        tmp = tempfile.mkdtemp(prefix="plant-", dir=os.path.join(HERE))
        try:
            dst = os.path.join(tmp, "code")
            shutil.copytree(CODE, dst, ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(dst, fname)
            txt = open(path).read()
            if txt.count(old) != 1:
                lines.append(f"failed\t{name}\tplant could not be applied ({txt.count(old)} matches)")
                bad += 1
                continue
            open(path, "w").write(txt.replace(old, new))
            pr = subprocess.run([sys.executable, os.path.join(HERE, "test_all.py"), "--code", dst],
                                capture_output=True, text=True, env=env)
            failed = [ln.split("\t")[1] for ln in pr.stdout.splitlines() if ln.startswith("failed\t")]
            if pr.returncode != 0:
                why = "; ".join(failed) if failed else "the run stopped: " + (pr.stderr.strip().splitlines() or ["?"])[-1][:160]
                lines.append(f"passed\t{name}\tcaught by: {why}")
            else:
                lines.append(f"failed\t{name}\tNOT caught: every check passed")
                bad += 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        print(lines[-1], flush=True)
    lines.append(f"{len(lines) - bad} of {len(lines)} planted errors caught.")
    txt = "\n".join(lines) + "\n"
    if a.out:
        open(a.out, "w").write(txt)
    print(lines[-1])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
