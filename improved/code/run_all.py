"""Run the whole chain of study 4561 on an inputs folder.

    python3 code/run_all.py <inputs folder> [--settings code/settings.json] [--out out]

The inputs folder holds orgs.csv and incidents.csv as described in inputs/README.txt. The authors' records are
private to Microsoft; this code has never been run on them. On made-up files (test/make_fake.py) it gives no number
of the paper.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline as P  # noqa: E402


def run(inputs, settings, out=None, quiet=False):
    with open(settings) as f:
        s = json.load(f)
    log = []
    orgs, inc = P.load(inputs, s)
    inc_c = P.clean_incidents(inc, s, log)
    elig = P.eligible_adopters(orgs, inc_c, s, log)
    pairs, ps = P.match(orgs, elig, s, log)
    df = P.build_sample(inc_c, orgs, pairs, s, log)
    res, info, full = P.estimate(df, s)
    main = res[res["month"] == s["report_month"]].iloc[0]
    if out:
        os.makedirs(out, exist_ok=True)
        res.to_csv(os.path.join(out, "results.tsv"), sep="\t", index=False, float_format="%.6f")
        with open(os.path.join(out, "sample_steps.tsv"), "w") as f:
            f.write("step\tcount\n")
            for k, v in log:
                f.write(f"{k}\t{v}\n")
        pairs.to_csv(os.path.join(out, "pairs.tsv"), sep="\t", index=False)
        with open(os.path.join(out, "main.txt"), "w") as f:
            f.write(f"inputs: {os.path.basename(os.path.abspath(inputs))}\n")
            f.write(f"main number, 1 - exp(beta{s['report_month']}): {main['reduction']:.4f}\n")
            f.write(f"beta{s['report_month']} = {main['beta']:.4f}, S.E. {main['se']:.4f}, p = {main['p']:.4f} "
                    f"({s['p_dist']}, clusters: {s['cluster']}, G = {info['G']})\n")
            f.write(f"N = {info['N']}, K = {info['K']}\n")
            for _, r in res.iterrows():
                f.write(f"month {int(r['month'])}: 1 - exp(beta) = {r['reduction']:.4f}, beta {r['beta']:.4f}, "
                        f"S.E. {r['se']:.4f}, p {r['p']:.4f}\n")
            f.write("Our code, never run on the authors' data.\n")
    if not quiet:
        for k, v in log:
            print(f"{k}: {v}")
        print(res.to_string(index=False))
    return {"res": res, "info": info, "log": log, "pairs": pairs, "df": df, "ps": ps, "main": main,
            "eligible": elig, "settings": s}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs")
    ap.add_argument("--settings", default=os.path.join(HERE, "settings.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "out"))
    a = ap.parse_args()
    run(a.inputs, a.settings, a.out)


if __name__ == "__main__":
    main()
