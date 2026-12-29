"""Run the chain once for each option of each switch on a made-up file (diagnostic: every switch runs).

    python3 test/switches.py <made-up inputs folder> <out tsv>

Made-up data: the numbers say nothing about the paper.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "code"))
import run_all as R  # noqa: E402

OPTIONS = [
    ("default", None, None),
    ("ps_named_vars_entry", "ps_named_vars_entry", "drop"),
    ("ps_seats_form", "ps_seats_form", "log1p"),
    ("ps_sample", "ps_sample", "filtered_adopters"),
    ("match_replacement", "match_replacement", False),
    ("match_caliper", "match_caliper", 0.01),
    ("match_scale", "match_scale", "logit"),
    ("ttr_min_minutes", "ttr_min_minutes", 0),
    ("ttr_max_minutes", "ttr_max_minutes", 2880),
    ("min_obs_controls", "min_obs_controls", True),
    ("control_duplicates", "control_duplicates", "once"),
    ("month_def", "month_def", "calendar_offset"),
    ("alerts_form", "alerts_form", "log"),
    ("cluster", "cluster", "pair"),
    ("cluster", "cluster", "none"),
    ("p_dist", "p_dist", "normal"),
    ("ps_separation", "ps_separation", "ridge"),
]


def main():
    inputs, out = sys.argv[1], sys.argv[2]
    base = json.load(open(os.path.join(HERE, "..", "code", "settings.json")))
    rows = ["switch\toption\tadopters\tcontrols\tN\treduction_month3\tbeta3\tse3\tp3"]
    for label, key, val in OPTIONS:
        s = dict(base)
        if key:
            s[key] = val
            if key == "ps_separation":
                s["ps_ridge"] = 0.001
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(s, f)
        try:
            r = R.run(inputs, f.name, quiet=True)
            m = r["main"]
            rows.append(f"{label}\t{val if key else 'frozen settings'}\t{r['pairs']['adopter_id'].nunique()}\t"
                        f"{r['pairs']['control_id'].nunique()}\t{r['info']['N']}\t{m['reduction']:.4f}\t"
                        f"{m['beta']:.4f}\t{m['se']:.4f}\t{m['p']:.4g}")
        except SystemExit as e:
            rows.append(f"{label}\t{val}\tstopped: {e}")
        os.unlink(f.name)
        print(rows[-1], flush=True)
    open(out, "w").write("\n".join(rows) + "\n")


if __name__ == "__main__":
    main()
