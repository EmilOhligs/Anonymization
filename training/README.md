# Training

Templates and run records for fine-tuning `fastino/gliner2-multi-v1` on synthetic German texts. Results are in [docs/evaluation.md](../docs/evaluation.md). Fine-tuning was evaluated and **not adopted**: the fine-tuned models did not generalize to an independent data set.

## Contents

- `templates/*.txt`: templates in the format `### <id>` followed by text with slots (`⟦name#1⟧`, `⟦name#1.last⟧`, `⟦name#1.first⟧`, `⟦name#1.initial⟧`, `⟦street#1⟧`, `⟦postal_city#1⟧`, `⟦org#1⟧`). The same kind and number mean the same value within a document. Templates contain no values.
  - `alltag` (everyday), `behoerden` (authorities), `geschaeft` (business), `informell` (informal): 50 templates each, written by LLM agents (Claude) without access to the test sets, rules or models.
  - `ohne_angaben` (no personal data): 26 templates without slots as negative examples.
- `runs/<model>.json`: one record per training run with commands, environment and SHA-256 checksums of all inputs. The `git_head` values refer to the private development repository and cannot be resolved here; checksums of scripts no longer match because the package was renamed.

## Rebuilding a model

Model weights (about 1.2 GB) and generated training data are not part of the repository (`models/` and `datasets/` are gitignored). The base model must be downloaded separately (revision in the run records). For v2:

```bash
python scripts/generate_training.py training/templates scripts/training_values.json datasets/train_gen_v2.json --variants 10 --seed 0
python scripts/train_gliner.py models/fastino-gliner2-multi-v1 datasets/train_gen_v2.json models/own-gliner2-v2 --epochs 2 --batch-size 8 --seed 0 --eval-share 0.1
```

The first script fills the slots with invented values from `scripts/training_values.json`. The second splits training and evaluation by template, refuses the test sets and copies of them, and writes `training_info.json` and `checksums.json` into the model folder. On a CPU this takes about 40 minutes.

## Measuring

```bash
python scripts/eval_marking.py tests/testsuite/pii_devset.json --model models/own-gliner2-v2 --threshold 0.6
```

Choose thresholds on the development set only. The holdout set is for comparison only (`--errors` is blocked there). The final set `pii_final.json` has already been used once and is no longer sealed.
