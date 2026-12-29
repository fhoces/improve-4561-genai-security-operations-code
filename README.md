# Improvement of "Generative AI and Security Operations Center Productivity: Evidence from Live Operations" (Bono, Grana and Xu)

arXiv 2411.03116 (2024), https://arxiv.org/abs/2411.03116. The authors work at Microsoft.

**What was improved, and how it was checked: see the report, [IMPROVEMENT-REPORT.md](IMPROVEMENT-REPORT.md).**

This repository holds one improvement made by the census of quantitative analyses of AI and the US economy: Python code, written by the
census project from the paper, that goes from organisation and incident records of the kind the paper describes, through the propensity
model, the one-to-one matching with replacement and the sample rules, to equation 1 and the percent change in mean time to resolve an
incident three months after adoption. The records are internal to Microsoft, so the code has run only on made-up files and the paper's
30.13 percent is not computed. Choices the paper leaves open are named switches in `improved/code/settings.json`. Everything is in
`improved/`. It holds none of the authors' files.

## Where to get the original materials

- **The paper**: https://arxiv.org/abs/2411.03116.
- **The data**: internal product records of Microsoft, not published.

## Running

Python 3 with numpy, pandas and statsmodels. From `improved/`:

    python3 test/test_all.py
    python3 test/planted.py
    python3 code/run_all.py <folder with orgs.csv and incidents.csv> --out out

`test/test_all.py` first rebuilds the two made-up sets (about 45 and 64 MB) with `test/make_fake.py` if they are missing.
