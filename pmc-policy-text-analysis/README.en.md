# PMC Policy Text Analysis Skill

Turn a batch of policy documents into quantitative results that are comparable, publishable, and auditable. Built on Ruiz Estrada's PMC Index Model and packaged as a ready-to-use WorkBuddy Skill.

> The point is not to produce a score. The point is to make every score answerable: where did this document come from, why did this rule fire, does this dimension actually discriminate, and does the conclusion survive a different sample frame or aggregation scheme?

[中文版 →](README.md)

---

## Install

A skill is plain files — drop it into the skills directory and it works. There is no installer.

```bash
# Keep the layout: <skills>/pmc-policy-text-analysis/SKILL.md
unzip pmc-policy-text-analysis_v2.zip -d ~/.workbuddy/skills/
```

Restart WorkBuddy afterwards. Saying "analyze these policies with the PMC model" will route to this skill; you can also confirm `pmc-policy-text-analysis` appears in the skills list.

Dependencies (only the corresponding scripts fail without them):

```bash
pip install matplotlib numpy        # scoring, analysis, figures
pip install pypdf python-docx       # PDF source fetching, DOCX number verification
```

Post-install check (30 seconds, to rule out "files present but nothing runs"):

```bash
S=~/.workbuddy/skills/pmc-policy-text-analysis
python $S/scripts/init_project.py --dir /tmp/pmc_check --topic check
python $S/scripts/score_pmc.py --project /tmp/pmc_check   # should say "no usable samples" — the script runs, there is just no data yet
```

All three must pass: `SKILL.md` is recognised, scripts import, and `init_project.py` scaffolds 9 dimensions × 36 variables.

## What it solves

Applying PMC is methodologically simple. The failures cluster in six places:

| Common failure | How this skill handles it |
|---|---|
| Dimensions coded as mutually exclusive categories → every first-level variable pinned at 0.25 | Post-scoring self-check flags zero-variance and constant dimensions |
| High scores only reflect document length (five-year plans score max, short notices score zero) | Built-in length control: regress PMC on log(chars), inspect residuals |
| Sample contains documents outside the core domain, inviting the "not focused" critique | Three-tier sample frame plus three-scheme sensitivity test |
| Coding is a human judgement, yet no reliability is reported | `reliability.py` reports agreement, Cohen's kappa, Krippendorff's alpha, plus a per-item revision list |
| Equal weights across nine dimensions are convention, never tested | `aggregate_sensitivity.py` compares entropy weights, first principal component, and leave-one-dimension-out |
| Numbers in the manuscript drift from the data tables; numbering runs out of order | `verify_numbers.py` checks both directions and lists missing or unsourced figures |

## Features

- **End-to-end executable**: fetch → provenance → coding → reliability → index → robustness → figures → verification. Every step runs standalone and writes its output to disk.
- **Provenance enforced**: each policy is saved as a text snapshot with an MD5 digest; re-fetching warns on content change instead of silently overwriting.
- **Variable system externalized**: swap research topics by editing `config/variables.json`; no code changes.
- **Reliability first**: prove the ruler before measuring. Items with kappa below 0.67 may not enter any conclusion.
- **Models kept in their place**: an LLM re-scores and screens; adjudication stays with the researcher. Reports say "inter-method agreement", never "inter-coder reliability".
- **Works offline**: two standalone HTML calculators in `tools/` need no Python runtime.

## Quick start

Requires Python 3.9+ and `matplotlib`, `numpy`. PDF fetching needs `pypdf`; DOCX verification needs `python-docx`.

```bash
pip install matplotlib numpy pypdf python-docx
```

```bash
# 1. Scaffold a project
python scripts/init_project.py --dir ./proj --topic "Your policy domain"

# 2. Fetch texts and record provenance (batch.tsv: file, URL, title, doc no, issuer, date, tier)
python scripts/fetch_policy.py --batch batch.tsv --project ./proj

# 3. Score and compute PMC (with seven self-checks)
python scripts/score_pmc.py --project ./proj

# 3.5 Reliability: rules vs LLM / two coders / strict vs broad coding
python scripts/llm_assist.py --project ./proj --mode export
python scripts/llm_assist.py --project ./proj --mode import --input filled.csv
python scripts/reliability.py --a data/scores.csv --b data/llm_scores.csv

# 4. Stages, attention shift, length control, aggregation and jackknife
python scripts/analyze_pmc.py --project ./proj
python scripts/aggregate_sensitivity.py --project ./proj --construct

# 5. Figures
python scripts/make_figs.py --project ./proj

# 6. Post-draft numeric verification
python scripts/verify_numbers.py --project ./proj --docx report.docx
```

## Layout

```
pmc-policy-text-analysis/
├── SKILL.md                    Main workflow: when to use, six steps, reading rules
├── scripts/
│   ├── init_project.py         Scaffold: config, empty tables, batch template
│   ├── fetch_policy.py         Fetch text + snapshot + MD5 + provenance fields
│   ├── score_pmc.py            0/1 coding → dimension means → PMC → seven self-checks
│   ├── reliability.py          Agreement / kappa / alpha with revision list
│   ├── llm_assist.py           Prompt export → validated import → comparison → adjudication queue
│   ├── analyze_pmc.py          Stage stats, attention shift, length residuals, scope sensitivity
│   ├── aggregate_sensitivity.py Entropy weights / PCA1 / leave-one-out / construct validity
│   ├── make_figs.py            fig1—fig4: trend, heatmap, surface, yearly
│   └── verify_numbers.py       Bidirectional numeric verification of the manuscript
├── references/
│   ├── variable-design.md      Design principles, Rothwell–Zegveld instruments, codebook writing
│   ├── reliability.md          Agreement vs kappa vs alpha, thresholds, double-coding SOP
│   ├── pitfalls.md             Eleven documented failures and their fixes
│   └── reporting.md            Report structure, table patterns, robustness section, appendices
├── assets/templates/
│   ├── variables.json          Generic nine-dimension template
│   └── codebook.csv            Codebook template: definition / include / exclude / examples / borderline
├── tools/
│   ├── pmc_calculator.html     Offline scoring: tick 36 items, get PMC and grade
│   └── reliability_calculator.html  Offline reliability: paste two columns, get kappa and alpha
└── diagrams/pipeline.md        Flowcharts: main pipeline, three-stage coding, four robustness checks
```

## Model essentials

PMC (Policy Modeling Consistency) index: nine first-level variables, each split into four binary sub-variables; each first-level variable is the mean of its four items; the index is the sum of the nine, maximum 9. Always report the normalized ratio (PMC/9) and the grade alongside.

Base dimensions: textual completeness, policy horizon, issuing authority and coordination, scope, policy instruments, policy goals, target population, policy measures, regulatory safeguards. When switching domains, mainly rewrite keywords for the last six; the first three concern textual form and the issuing system and travel well across fields.

**Four design rules**:

1. Dimensions must be accumulative, never mutually exclusive — otherwise the first-level variable stays at 0.25.
2. Every sub-variable needs independent variation — a hit rate between 20% and 80% looks like an indicator.
3. Keyword-only dimensions are prone to genre effects — the score may be a function of document length.
4. Variables must not restate the conclusion — cover the variable name and you should still be able to imagine a document on the same topic scoring the opposite.

## Worked case

The skill grew out of a real study: Chinese commercial health insurance policies since October 2014, 28 documents (2014.10–2026.11), spanning the CPC Central Committee and State Council, the General Office of the State Council, joint ministerial issuances, and the financial regulator.

Claims overturned by the data became the backbone of `references/pitfalls.md`:

- Two dimensions pinned at 0.250 due to exclusive categorization; rebuilt to restore discrimination.
- "Scope keeps expanding" failed after adding samples; explicitly retracted.
- "Target population narrows" held in the full sample but reversed in the direct-regulation subsample; downgraded to a descriptive observation.

Robustness: stage II is the lowest in all three sample frames (4.84 / 4.81 / 3.38); entropy weights, first principal component, and leave-one-dimension-out all preserve the ranking at Spearman 0.92–0.99, with the lowest stage unchanged.

## References

- Ruiz Estrada, M. A. (2011). Policy Modeling: Definition, Classification and Evaluation. *Journal of Policy Modeling*, 33(4), 523–536.
- Ruiz Estrada, M. A. (2017). Policy Modeling Consistency Index (PMC-Index) Method. *The Social Sciences*, 12(8), 1375–1386.
- Krippendorff, K. (2004). *Content Analysis: An Introduction to Its Methodology* (2nd ed.). Sage.
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics*, 33(1), 159–174.

## License

MIT. Scripts may be freely modified for academic use; the experience and cases under `references/` are for reference — recalibrate variables and thresholds against your own data.
