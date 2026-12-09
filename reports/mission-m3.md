# Lab 3 autonomous mission: a defect the data contract let through

**Pair:** akramnemri (pilot) · Khalil Kacem (partner, unavailable since 2026-11-17, did not take
part) · **Date:** 2026-12-09 · **Dataset:** `german-credit`

## 1. The problem (Le problème)

A supplier's export fills **unknown ages with 0** instead of leaving them empty. The Great
Expectations contract accepts the file: 0 is not null, it is numeric, and it lies inside the
generated bound `[0, 131]`. The tolerance `mostly=0.99` is not even involved, because the zeros
are not *out* of range: a file where every age is 0 would pass too. The model would then train
on loan applicants aged 0.

Root cause, in `build_expectations` (`src/validate_data.py`): a numeric column whose training
values are all positive gets `min_value=0.0`, not its observed minimum. The bounds are
deliberately wide (they catch sign and unit errors, and leave natural variation to drift
detection), so they say nothing about what a valid applicant is.

## 2. The approach (La démarche)

1. **Read the contract** to find where it is loose: every rule with its parameters, printed from
   `gx/expectations/scoring_contract.json`. Every positive numeric column has `min_value: 0.0`;
   `age` allows `[0, 131]`.
2. **Built a realistic faulty file**: 10 % of applicants (100 of 1,000) get age 0, the share a
   careless export could produce. First attempt failed: the shell heredoc was not closed with
   `EOF`, so the file was never written; fixed and rerun.
3. **Compared three fixes** before writing code:

   | Option | Question it answers | Verdict |
   |---|---|---|
   | 1. Tighten bounds to the training minimum | Has a value left the range seen in training? | Rejected as the main fix: a clean file can contain legitimate values the training split never saw, and it turns a historical minimum into an assumed rule; it also contradicts the lab's choice of wide bounds |
   | 2. **Business rule from configuration** | Can this value be valid in the real world? | **Chosen**: "an applicant is at least 18" is a domain fact, not something to infer from a split |
   | 3. "Suspicious default" rule | Has an unusual value suddenly become frequent? | Complement only (see limits): a generic version needs more work than the mission allows |

4. **Implemented option 2 in two layers**, so the engine stays generic and the domain knowledge
   lives in configuration:
   - `dataset.yaml`: a new `business_rules` section, `age: {min_value: 18, description: …}`;
   - `build_expectations`: a loop that turns each rule into an
     `ExpectColumnValuesToBeBetween` with only the bounds the rule defines, the rule's
     description (shown in the HTML report), and **`mostly=1.0`**. The 1 % tolerance belongs
     to statistical checks; a 17-year-old borrower breaks the rule whether there is one or fifty.
     A rule on a column absent from `dataset.yaml`, or with no bound, raises `ValueError` at
     generation time instead of being silently ignored. No column name is written in the code.
5. **What did not work at first:** the first version read the rules with
   `getattr(cfg, "business_rules", {})`. `DatasetConfig` has no such field (`load_config` keeps
   only the keys it knows and stores the whole YAML in `cfg.raw`), so the rules would have been
   silently ignored and the suite unchanged. Caught at code review; fixed with
   `cfg.raw.get("business_rules")`. The first version also called `suite.add_expectation()`,
   while `build_expectations` builds a list (`add = expectations.append`).
6. **Regenerated the suite from the training data** (never from the file being validated) and
   checked the diff: 67 rules before, 68 after, none removed; the only added rule is the age
   rule. The other changed lines in `gx/` are ids that GX regenerates on every `--build-suite`.

## 3. The proof (La preuve)

Faulty file: ages set to 0 on 10 % of rows.

```bash
python - <<'EOF'
import pandas as pd
from src.dataset_config import load_config
cfg = load_config()
df = pd.read_csv(cfg.raw_path)
df.loc[df.sample(frac=0.10, random_state=cfg.random_state).index, "age"] = 0
df.to_csv("/tmp/mission_bad.csv", index=False)
print((df["age"] == 0).sum(), "âges à 0 sur", len(df))
EOF
```
```text
100 âges à 0 sur 1000
```

**Before** (67 expectations): the faulty file is **accepted**.

```bash
python -m src.validate_data /tmp/mission_bad.csv; echo "Code retour : $?"
```
```text
{
  "success": true,
  "n_checks": 67,
  "n_failed": 0,
  "failed": [],
  "rows": 1000,
  "positive_rate": 0.3,
  "suite": "scoring_contract"
}
Code retour : 0
```

**Change:** `business_rules` in `dataset.yaml`, the loop in `build_expectations`, then the suite
regenerated from the training data.

```bash
python -m src.validate_data --build-suite && git diff --stat gx/
```
```text
Suite scoring_contract : 68 expectations -> gx/expectations/
 gx/expectations/scoring_contract.json           | 145 ++++++++++++++++++++++++++++++++++------------------------------
 gx/great_expectations.yml                       |   4 +-
 gx/validation_definitions/scoring_contract.json |   4 +-
 3 files changed, 82 insertions(+), 71 deletions(-)
```

**After** (68 expectations): the faulty file is **refused**, by the new rule only.

```bash
python -m src.validate_data /tmp/mission_bad.csv; echo "Code retour : $?"
```
```text
{
  "success": false,
  "n_checks": 68,
  "n_failed": 1,
  "failed": [
    "expect_column_values_to_be_between(age) : Applicants must be at least 18 years old to borrow."
  ],
  "rows": 1000,
  "positive_rate": 0.3,
  "suite": "scoring_contract"
}
Code retour : 1
```

The **clean file still passes**:

```bash
python -m src.validate_data; echo "Code retour : $?"
```
```text
{
  "success": true,
  "n_checks": 68,
  "n_failed": 0,
  "failed": [],
  "rows": 1000,
  "positive_rate": 0.3,
  "suite": "scoring_contract"
}
Code retour : 0
```

## 4. The limits (Les limites)

- **A plausible default still passes.** If the export filled unknown ages with 30, or with the
  median, every value would be legal. The contract checks each value alone; this defect shows up
  only as a shift in the distribution (drift detection, gate 2) or as one value becoming
  abnormally frequent, which a generic "sentinel value" rule could catch (not implemented).
- **Only one rule.** The same weakness exists elsewhere: `duration` and `credit_amount` also
  accept 0 (a credit of 0 DM over 0 months). The mechanism now makes these one-line additions to
  `dataset.yaml`, but each needs a domain decision, which we did not take for them.
- **Implausible but legal ages pass.** The rule sets no upper bound, so the generated bound
  (131) still applies: an age of 125 is accepted.
- **Strict means all or nothing.** With `mostly=1.0`, a single invalid row rejects the whole
  batch. That is the intended behaviour for a gate, but there is no quarantine of the bad rows
  and no partial processing.
- **The rules are only as good as the people who write them.** They are not checked against the
  data at generation time: a wrong bound in `dataset.yaml` (say `min_value: 21`) would reject
  valid applicants. They need a review like any other change to the contract.
- **The cluster still runs the old contract.** `gx/` is copied into the pipeline image: until a
  new image tag is built and the pipeline recompiled, the KFP `validate-data` step uses the
  67-rule suite of image `1.2.0`.
