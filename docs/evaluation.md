# Evaluation

Every number in this file and in the README comes from [`results.json`](../results.json), which `scripts/make_results.py` writes; it is never edited by hand. The last run was on 2026-12-08. Numbers are given as **precision / recall** in percent. Detection is deterministic: a second run gives a byte-identical `results.json`.

- **Exact:** a finding counts only if kind, start and end match the annotation.
- **Overlap:** a finding counts if it overlaps an annotation of the same kind (paired one to one).
- **Missed:** annotations not covered by any finding (overlap matching). For this use case a missed item weighs more than a false alarm, because missed data ends up in the outgoing text while false alarms are seen during review.

```bash
.venv/bin/python scripts/make_results.py --model models/fastino-gliner2-multi-v1 --kiji datasets/kiji/kiji_de_test.json
```

## Test sets

| Set | File | Use |
|---|---|---|
| Rule set | `tests/testsuite/pii_testset.json` | developing rules |
| Development set | `tests/testsuite/pii_devset.json` | tuning labels and the threshold |
| Holdout set | `tests/testsuite/pii_holdout.json` | comparing models only |
| Final set | `tests/testsuite/pii_final.json` | final measurement |
| kiji (German part) | external, not included | independent check |

All documents in the four included sets are synthetic German texts (letters, e-mails, notices, invoices, informal messages; formats from Germany, Austria and Switzerland). They were written by LLM agents without access to the rules or models. The independent check uses the German part of the test split of [`DataikuNLP/kiji-pii-training-data`](https://huggingface.co/datasets/DataikuNLP/kiji-pii-training-data) (Apache 2.0), converted with `scripts/kiji_to_cases.py`; texts whose spans did not match the text or whose format differed were skipped.

**Threshold.** The GLiNER2 threshold 0.3 was tuned by hand on the development set in November 2026. The exact selection criterion was not recorded. It was not chosen on the final set or on kiji (`threshold_selection` in `results.json`).

**Second measurement of the final set.** On 2026-12-08 organization names and wording that pointed to specific industries were replaced by neutral ones in all synthetic sets and templates, with the annotated positions adjusted. The final set was therefore measured a second time, after this change. Before the change it had been measured once.

## Results

| Set | Configuration | Documents | Annotations | Exact | Overlap | Missed |
|---|---|---|---|---|---|---|
| Final set | rules + GLiNER2 `multi-v1` at 0.3 | 60 | 603 | 95.2 / 95.0 | 98.0 / 97.8 | 13 |
| Final set | rules only | 60 | 603 | 94.7 / 53.7 | 97.1 / 55.1 | 271 |
| Holdout set | rules + GLiNER2 `multi-v1` at 0.3 | 60 | 688 | 94.2 / 94.3 | 97.4 / 97.5 | 17 |
| kiji (German) | rules + GLiNER2 `multi-v1` at 0.3 | 477 | 1,325 | 64.1 / 90.0 | 68.8 / 96.6 | 45 |

Final set by kind, rules + GLiNER2, exact: names 95.4 / 96.2, organizations 88.8 / 84.1, streets 91.3 / 95.5; postal code with city, e-mail, IBAN, phone and date 100 / 100.

**Development set** (150 documents, 1,963 annotations; the threshold was tuned here, so these numbers are not an independent result): rules + GLiNER2 95.5 / 94.7 exact, 98.3 / 97.5 overlap, 49 missed. Rules only: 95.6 / 51.1 exact. By kind, rules only: e-mail, IBAN, phone and date 100 / 100; names 92.2 / 33.8; organizations are not detected by rules (recall 0).

The rules alone are precise but find only about half of the annotations; GLiNER2 closes most of that gap.

The drop on kiji is partly a measurement artifact: dates of birth from kiji are not converted, so date findings count as wrong, and kiji annotations were produced by a language model and only count company names as organizations. Organizations are the main weakness on every set; on kiji they make up most of the missed items.

## Fine-tuning (not adopted)

Two fine-tuned versions of `multi-v1` were trained on cases generated from the templates in `training/` (see [training/README.md](../training/README.md)). The better one was better on the own synthetic sets but missed almost twice as many items on kiji as `multi-v1`, mostly postal codes with city. The likely reason is that templates and own test sets share the same style. Fine-tuning was therefore dropped; the model stays `multi-v1` without fine-tuning. These runs were measured in November 2026, before the change of the synthetic sets, and are not part of `results.json`.

## Not measured

- End-to-end quality: whether answers based on pseudonymized text are useful, and how much review effort remains.
- Re-identification risk of the outgoing text (see Limitations in the README).
- Speed and memory use on a typical laptop.
- Real documents. All measurements use synthetic or third-party synthetic data.

## Notes on the code

Comments in the code sometimes refer to numbered design notes (for example "0010"). These notes are internal and not published; the relevant content is summarized in this file and in [architecture.md](architecture.md).
