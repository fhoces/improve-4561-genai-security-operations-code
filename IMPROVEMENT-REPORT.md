# Improvement report: Generative AI and security operations center productivity

| | |
|---|---|
| Study | Generative AI and Security Operations Center Productivity: Evidence from Live Operations |
| Authors | James Bono, Justin Grana and Alec Xu (Microsoft Corporation), 2024 |
| Version used | arXiv 2411.03116, version 2 of 13 November 2024, https://arxiv.org/abs/2411.03116 |
| Census score before | 2 of 6: method described in detail (the sample, the matching, the regression and the exclusions are stated); no code or data published |
| Census score after | 3 of 6 (proposed): code of the whole chain, written from the paper and tested on made-up files; mark "our code, never run on the authors' data" |
| Date | 29 December 2026 |
| Done by | Claude Opus 5.5, under the census project's improvement protocol |
| Cost | 5.94 dollars at API list prices: 3.10 for the searches, the code and its checks and 2.84 for the second check and this repository |

## 1. Summary
The study is by three authors at Microsoft. It finds that, three months after adopting Microsoft Security Copilot (a generative AI assistant), organisations resolve security incidents with a 30.13 percent lower mean time to resolution than matched non-adopters, an association the authors do not claim as causal. The authors published no code, and the records are internal Microsoft data. This improvement adds code for the whole chain the paper describes, from a file of organisations and a file of incidents through the propensity score matching, the exclusions and the regression to the main number, with every choice the paper leaves open as a named switch. The code has never been run on the authors' data, so it cannot confirm the number; it shows that the method as written can be carried out and makes each open choice visible.

## 2. What the authors published
The paper only. No code, no data and no data statement. Places searched on 29 December 2026: GitHub repository search (two queries, no result), DataCite (no candidate), the arXiv record (version 2 is the latest, no journal reference), Zenodo (no record), OpenAlex (the preprint only). The census project's earlier search of 24 and 25 December 2026 found nothing either (arXiv source files, the authors' pages, Microsoft Research pages, RePEc, Hugging Face). The search pages of OSF and Harvard Dataverse refused automated requests and were not checked.

## 3. What was improved
Code of the chain (folder `code`). It reads two files: one row per organisation (segment, strategic category, industry, country, seats per security product, first use of the assistant, number of Copilot executions) and one row per incident (opened, resolved, severity, number of alerts, products that raised alerts). It computes the time to resolve, keeps incidents resolved within 12 hours, defines adopters and their adoption time, keeps adopters with at least 200 Copilot executions and at least 15 incidents before and after adoption, fits the logit of adoption, matches each adopter to the non-adopter with the closest probability (with replacement), assigns before and after periods with the 12-hour exclusions (controls take the dates of their adopter), and estimates equation 1 of the paper: the log of time to resolve on treatment, months one, two and three or more after adoption, their interactions, weekly fixed effects, industry, country and the incident metadata. It reports 1 - exp(beta) for each month, beside beta with its clustered standard error and p value (the printed p values of Table 2 show that its standard errors are on the scale of beta). Each step writes how many rows it kept or dropped.

Settings (file `code/settings.json`, table `out/choices.tsv`). Every choice the paper leaves open is one named switch with its place in the paper.

Made-up files and tests (folder `test`). A generator writes files with the fields the paper describes, blanks where real records would have them, and group sizes close to the paper's, with planted effects. The small made-up file gives 96 adopters, 82 matched controls and 74,049 incidents in the estimation sample; the paper has 89 adopters, 88 controls and 95,522 incidents. The made-up files are not in the repository: the generator rebuilds them. The tests and the planted errors are described in section 4.

## 4. How it was checked
All checks were run on made-up files, first by the builder, then by a second agent that had not built the code. No number of the paper can come from made-up data.
- 22 of 22 checks passed. Our regression and clustered standard errors agree with statsmodels (largest gap below 1e-11). The incidents kept, their periods and months agree row by row with the generator's own coding of the rules, for adopters and for controls. Each matched control is the nearest non-adopter by a separate search; a small hand case checks ties and matching without replacement. The propensity scores agree with a separate binomial fit. On a large made-up file the planted effects of months 1, 2 and 3 are recovered within 4 standard errors (month 3: -0.554, standard error 0.023, planted -0.60). A refit of equation 1 from a design built apart, with every control the paper names, gives the same three coefficients (check added by the second check).
- 14 of 14 planted errors were caught: a 12-day instead of 12-hour limit, the 12 hours before adoption kept, the use threshold ignored, control incidents taken under the adopter's id, adoption dates joined to the wrong pair, matching without replacement, a wrong index in the matching, -beta or exp(-beta) - 1 reported instead of 1 - exp(beta), month 1 reported instead of month 3, the outcome in levels, standard errors not clustered, and the weekly or the industry fixed effects left out. The last two were added by the second check: the first tests let them pass.
- The step that turns an estimate into a p value was tested on the paper's printed Table 2: with 177 organisation clusters it gives .0487 for month 3 and .8191 for month 1, as printed.
- A run from a clean copy gave the same outputs, file by file.
- Every option of every switch was run once on a made-up file (diagnostic only).
- On the large made-up file the month 3 estimate is about two standard errors short of the planted value. The made-up data (trends by segment, the 12-hour and 1-minute limits) are not built to give back the planted value exactly; the checks of each step above are the test of the code.
- Second check, 29 December 2026, by a separate agent. It wrote its own short version of the sample rules, the matching, equation 1 and 1 - exp(beta3) from the paper alone and ran it on the small made-up file: the same 96 adopters, 82 controls and 74,049 incidents, and the same three coefficients, standard errors and p values to six decimals (month 3: beta -0.526510, 1 - exp(beta3) = 0.4093). A run of the code from a clean copy gave the same files. It planted eight errors of its own (a wrong end of the after period, the 15-incident rule with "or", weekly or industry and country effects left out, the month dummy read instead of the interaction, propensity scores joined to the wrong organisations, the outcome in base-10 logs, the minimum time as a strict limit). Two passed the first tests (the left-out fixed effects). A new check now catches them, and all eight are caught.

## 5. What it does not do
It does not reproduce 30.13 percent: the records are private and the code has never been run on them. The made-up files only test the code. It does not build Table 3 (robustness) or the two-way fixed effects model of section 3.1, although most of Table 3 corresponds to switches (use threshold, maximum time, minimum time). It does not define "organization segment" or "strategic category": they must come with the data.

## 6. Choices the paper does not state
The full list is in `out/choices.tsv`. The ones that may move the number:
- The minimum time to resolve. Table 3 shows the main model has one (removing it moves the estimate to 22.60 percent), but its value is not stated. Default 1 minute.
- How the two named matching variables enter the logit. Default one dummy per level.
- Seats in levels (default) or logs, and whether the logit uses all adopters (default) or only those that pass the filters.
- Months after adoption as 30-day blocks from the adoption time (default) or calendar months.
- A control matched to two adopters enters once per pair (default).
- Logit categories that predict adoption perfectly leave the logit (Stata's rule; default), as the paper names no software.
- Standard errors clustered by organisation with a t distribution of G - 1 degrees of freedom. The paper says "clustered" only; the printed standard errors and p values of Table 2 fit this and not the alternatives tried. This setting was read from the printed p values (a t distribution with 168 to 178 degrees of freedom gives .0487; 89 + 88 = 177 organisations gives 176). It changes the standard error and p value only, never the estimate.
- The time of adoption. The paper says "the date the organization first consumed Copilot resources". The code uses a time stamp, which the 12-hour rules need; if the records hold only a date, the 12-hour rules would run from midnight of that date.
Table 2's month 2 value (.1293) does not fit its printed standard error and p value under any of the readings tried; Figure 2's value (11.45 percent) does.

## 7. How to get the data
The organisation and incident records are internal Microsoft product data (Microsoft Defender XDR metadata and Security Copilot usage) and are not published. Access would have to come from Microsoft. Nothing was obtained. The expected layout of the two files is in `inputs/README.txt`. The repository holds no data.

## 8. How to run it
Python 3.11 with pandas 2.2, numpy 1.26, scipy 1.13 and statsmodels 0.14.
- On the real records: `python3 code/run_all.py <folder with orgs.csv and incidents.csv> --out out`
- Made-up files: `python3 test/make_fake.py test/fake --seed 1`
- Checks (writes the made-up files if missing): `python3 test/test_all.py --out out/checks.txt`
- Planted errors: `python3 test/planted.py --out out/planted.txt`
- Every switch once: `python3 test/switches.py test/fake out/switches-made-up.tsv`

## 9. Files
- original/: nothing; the authors published no code or data.
- improved/: `code/` (the chain and its settings), `test/` (generator of made-up files, checks, planted errors, switch runs; the made-up files themselves are not included, the generator rebuilds them), `inputs/` (layout of the expected files and their sources), `out/` (checks, planted errors, choices, and the outputs of one run on made-up files), `log/` (the note of choices frozen before any run, and the clean-copy comparison).
