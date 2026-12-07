# PMC Policy Text Analysis Skill

Turn a batch of policy documents into quantitative results that are comparable, publishable, and auditable. Built on Ruiz Estrada's PMC Index Model and packaged as a ready-to-use WorkBuddy Skill.

> The point is not to produce a score. The point is to make every score answerable: where did this document come from, why did this rule fire, does this dimension actually discriminate, and does the conclusion survive a different sample frame?

[中文版 →](README.md)

---

## What it solves

Applying PMC is methodologically simple. The failures cluster in four places:

| Common failure | How this skill handles it |
|---|---|
| Dimensions coded as mutually exclusive categories → every first-level variable pinned at 0.25 | Post-scoring self-check flags zero-variance and constant dimensions |
| High scores only reflect document length (five-year plans score max, short notices score zero) | Built-in length control: regress PMC on log(chars), inspect residuals |
| Sample contains documents outside the core domain, inviting the "not focused" critique | Three-tier sample frame plus three-scheme sensitivity test |
| Numbers in the manuscript drift from the data tables; numbering runs out of order | `verify_numbers.py` checks both directions and lists missing or unsourced figures |

## Features

- **End-to-end executable**: fetch → provenance → coding → index → analysis → figures → verification. Every step runs standalone and writes its output to disk.
- **Provenance enforced**: each policy is saved as a text snapshot with an MD5 digest; re-fetching warns on content change instead of silently overwriting.
- **Variable system externalized**: swap research topics by editing `config/variables.json`; no code changes.
- **Self-check first**: five classes of quality warnings must be cleared before any conclusion is written.
- **Explicit reading rules**: direction consistency across sample frames, length control, and stable stage ranking. A trend must pass all three.

## Quick start

Requires Python 3.9+ and `matplotlib`, `numpy`. PDF fetching needs `pypdf`; DOCX verification needs `python-docx`.

```bash
pip install matplotlib numpy pypdf python-docx
```

```bash
# 1. Scaffold a project
python scripts/init_project.py --dir ./proj --topic "Your policy domain"

# 2. Fetch full texts with provenance
#    batch.tsv columns: filename, URL, title, doc_no, issuer, date, level
python scripts/fetch_policy.py --batch batch.tsv --project ./proj

# 3. Code and score (with quality self-check)
python scripts/score_pmc.py --project ./proj

# 4. Stage statistics / attention shift / length control / sensitivity
python scripts/analyze_pmc.py --project ./proj

# 5. Figures
python scripts/make_figs.py --project ./proj

# 6. Verify numbers against the finished manuscript
python scripts/verify_numbers.py --project ./proj --docx report.docx
```

## Repository layout

```
pmc-policy-text-analysis/
├── SKILL.md                    When to use, five-step workflow, reading rules
├── scripts/
│   ├── init_project.py         Scaffold config, empty tables, batch template, README
│   ├── fetch_policy.py         Fetch text + snapshot + MD5 + provenance fields
│   ├── score_pmc.py            0/1 coding → dimension means → PMC → five checks
│   ├── analyze_pmc.py          Stage stats, attention shift, residuals, sensitivity
│   ├── make_figs.py            fig1–fig4: trend, heatmap, surface, yearly
│   └── verify_numbers.py       Bidirectional numeric verification
├── references/
│   ├── variable-design.md      Nine-dimension design principles and reusable list
│   ├── pitfalls.md             Seven real failure cases and their fixes
│   └── reporting.md            Report structure, tables, figures, appendix norms
└── assets/templates/
    └── variables.json          Generic nine-dimension template
```

## Model essentials

The PMC (Policy Modeling Consistency) Index uses nine first-level variables, each split into four second-level variables coded 0/1. A first-level variable is the mean of its four items; the index is the sum of the nine, with a maximum of 9. Report the normalized ratio (PMC/9) and grade alongside the raw score for cross-study comparison.

Base dimensions: textual completeness, policy time horizon, issuing authority and coordination, scope of application, policy instruments, policy goals, target population, policy measures, regulatory safeguards. When switching domains, mainly rewrite keywords for the last six; the first three concern textual form and the issuing system, which travel well across fields.

**Three design rules:**

1. Dimensions must be cumulative, never mutually exclusive — otherwise the first-level variable is a constant 0.25.
2. Every second-level variable needs independent variation — a hit rate between 20% and 80% looks like an indicator.
3. Keyword-only dimensions are especially exposed to genre effects — the score may be a function of document length.

## Case study

This skill was distilled from a real study: policy texts on commercial health insurance in China since 2016, n=27 (2015–2026), spanning the CPC Central Committee and State Council, the State Council General Office, multi-ministry joint issuances, and financial regulators.

Three findings were overturned by the data, and they form the backbone of `references/pitfalls.md`:

- Two dimensions sat at a constant 0.250 due to mutually exclusive coding; both recovered discrimination after redesign.
- "Scope of application keeps expanding" failed once the sample was enlarged; the claim was explicitly retracted.
- "Target population narrows" held on the full sample but reversed into a V-shape in the direct-regulation subsample; downgraded to a descriptive observation.

The three-scheme sensitivity test (n = 27 / 22 / 9) showed that only X1 held its direction across all schemes, while the overall judgment that Stage II averaged lowest held in every scheme (4.84 / 4.81 / 3.38).

## Citation

- Ruiz Estrada, M. A. (2011). Policy Modeling: Definition, Classification and Evaluation. *Journal of Policy Modeling*, 33(4), 523–536.
- Ruiz Estrada, M. A. (2017). Policy Modeling Consistency Index (PMC-Index) Method. *The Social Sciences*, 12(8), 1375–1386.

## License

MIT. Scripts may be freely modified for academic use. The lessons and cases under `references/` are guidance only — recalibrate variables and thresholds against your own data.
