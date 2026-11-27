# Token Scaling and Econometric Code Auditing: Blinded Planted-Bug Benchmark and Verification Architectures

Dataset provenance ledger, blinded scoring outputs, statistical estimation scripts, and figure-generation pipeline for the *Too Early To Say* article:
**[More Tokens Do Not Buy Better Econometric Audits: Slicing, Verifiers, and Cross-Model Checks](https://tooearlytosay.com/research/methodology/token-scaling-econometric-audit/)**

## Contents

- `data/dataset_rights_ledger_final_18.csv` & `data/key_vault/clean_baselines/dataset_provenance.json`: Provenance and SHA-256 digests for the 18 empirical benchmark datasets (`P01`–`P15`, `C01`–`C03`) loaded dynamically from `statsmodels`, `linearmodels`, and `scikit-learn` (no third-party dataset rows are redistributed in this repository).
- `data/stage2_scored_records.json`, `data/results.json`, `data/stage2_literal_sensitivity.json`, `data/stage2_credit_audit.json`, `data/stage2_list_prices.json`: Blinded evaluation records, paired permutation/bootstrap tests, scoring-rule sensitivity checks, and token-cost accounting across architectures `A`, `B`, `C`, `D_same`, and `D_cross`.
- `code/stage1_*.py`: Clean baseline builder (`stage1_build_baselines.py`) and planted-defect allocator/mutator (`stage1_allocate.py`, `stage1_apply_mutations.py`).
- `code/stage2_matcher.py`, `code/stage2_score_outputs.py`, `code/stage2_compute_results.py`, `code/stage2_credit_audit.py`, `code/test_stage2.py`: Deterministic matcher, blinded scorer, paired exact sign-flip & TOST inference engine, and unit test suite.
- `code/article_snippet_1.py`, `code/article_snippet_2.py`: Standalone scripts reproducing the inline article tables and tests.
- `code/generate_figures.py`: Reproduces `figures/figure0`–`figure6` (`.webp` and `.svg`) from the locked Stage 2 JSON outputs with programmatic overlap verification.

## Reproduction

```bash
pip install -r requirements.txt
python3 -B code/test_stage2.py
python3 -B code/article_snippet_1.py
python3 -B code/article_snippet_2.py
python3 -B code/stage2_compute_results.py
python3 -B code/generate_figures.py
```
