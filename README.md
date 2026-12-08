# Anonymization

A research project by [ThinkBeyondAI](https://thinkbeyondai.com/projects/). Status: **ongoing**.

Anonymization explores how sensitive documents can be used with large language models (LLMs) without personal data leaving the local machine. Personal data is detected locally and replaced by placeholders. A person reviews the text before it goes to an LLM, and the answer is restored with the real values locally.

This repo is a clone of the working repo at 08.12.2026. This is why all files have been pushed at once.

## Research question

Can personal data in German-language documents be detected and replaced locally, reliably enough that a person only has to review the text instead of rewriting it, while the LLM still gets enough context to give a useful answer?

Motivation: LLMs are useful for working with letters, notices, contracts and e-mails, but these documents are full of names, addresses and account numbers. Sending them as they are is often not acceptable. Removing personal data by hand is slow and error-prone. Anonymization keeps the mapping between placeholders and real values local and puts a human approval step in front of anything that leaves the machine.

## Approach

```
documents ──► detection ──► placeholders ──► human review ──► LLM of choice
 (local)    rules + GLiNER2   [NAME_1] …      edit, approve     (pasted by user)
                                  │                                   │
                          local mapping ◄────── restore ◄──────── answer
```

- **Detection** combines rules (e-mail, IBAN with checksum, phone numbers, dates, Austrian social security numbers, names from salutations and letterheads, street addresses and postal codes) with GLiNER2 (Python package `gliner2`), a small span-extraction model (`fastino/gliner2-multi-v1`) for names, streets, postal codes with city, and organizations. The model runs in-process and offline.
- **Two tiers:** certain findings are replaced; uncertain findings stay in the text and are highlighted for the reviewer.
- **Placeholders** are numbered per kind (`[NAME_1]`, `[EMAIL_2]`). The same value always gets the same placeholder.
- **Restore** replaces placeholders in the pasted answer, tolerates variants like `[Email_1]`, and reports unknown placeholders.
- **No API by default:** the user copies the approved text into their own LLM session. An optional gateway (allowlist, spending cap, approvals only) exists but is not used by default.
- A large local LLM is **not** used for detection: GLiNER2 gives positions and confidence scores and could be measured; LLM hints only give lists and were not measured.

Details: [docs/architecture.md](docs/architecture.md).

## Current status

Working (with tests):

- detection with rules and GLiNER2, including offline loading with checksum verification and long-text windowing
- placeholder replacement and restore
- approval object and local audit log without content
- optional API gateway with allowlist and spending cap
- evaluation script, `results.json` and synthetic test sets
- a browser demo of the rules (without GLiNER2) in [docs/demo/](docs/demo/)

Not working yet:

- the chain of rules + GLiNER2 lives in the evaluation script and is not yet the default in `find_all`
- document ingestion (PDF, Word, e-mail, OCR) and retrieval
- generating an abstracted briefing with a local LLM
- any user interface
- languages other than German

## Results so far

All numbers come from [`results.json`](results.json), written by `scripts/make_results.py`. Precision / recall in percent, exact span match; the threshold 0.3 was tuned on the development set, not on a test set:

| Test set | Configuration | Documents | Annotations | Precision / recall |
|---|---|---|---|---|
| Final set (synthetic) | rules + GLiNER2 `multi-v1` | 60 | 603 | 95.2 / 95.0 |
| Final set (synthetic) | rules only | 60 | 603 | 94.7 / 53.7 |
| Holdout set (synthetic) | rules + GLiNER2 `multi-v1` | 60 | 688 | 94.2 / 94.3 |
| kiji, German part (external, independent) | rules + GLiNER2 `multi-v1` | 477 | 1,325 | 64.1 / 90.0 |

With overlap matching, 13 of 603 annotations in the final set and 45 of 1,325 on kiji were missed entirely. Organizations are the weakest kind. Part of the low precision on kiji is a measurement artifact. Fine-tuning GLiNER2 on synthetic templates improved results on our own sets but not on kiji, so it was not adopted. The final set was measured a second time after industry-specific wording was removed from the synthetic data (see the evaluation notes).

Test setup, all numbers and what has not been measured: [docs/evaluation.md](docs/evaluation.md).

## Limitations

- **Missed entities:** 13 of 603 personal data items in the final set and 45 of 1,325 on kiji are missed entirely (overlap matching); exact recall is 95.0 % on the final set and drops to 90.0 % on the independent kiji set. Organizations are detected less reliably than names and addresses. The human review is necessary, not optional.
- **Re-identification:** replacing names does not anonymize. Context such as job titles, rare events, dates, places or the combination of facts can identify a person. This is not measured and not handled.
- **Context leaks:** quasi-identifiers that are not in the detected kinds (for example single place names, case numbers, license plates, health details) stay in the text.
- **Legal status:** with a local mapping the text is pseudonymized, not anonymized, and remains personal data in the legal sense.
- **Language:** rules and test sets cover German texts with formats from Germany, Austria and Switzerland only.
- **Test data:** all test sets are synthetic and partly written by LLMs, which can make results look better than on real documents.

## Next steps

- Move the measured rules + GLiNER2 chain into `find_all` and set the thresholds as defaults.
- Improve organization detection.
- Measure on more independent data and build a new sealed final set.
- Compare the three output forms: pseudonymized excerpts, abstracted briefing, mixed.
- Document ingestion and local retrieval.
- A review interface.

## Setup

Requires Python 3.12.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

The core and the test suite need no model; tests use a fake. For detection with GLiNER2, install the `ner` extra and download the model once (about 1.2 GB):

```bash
.venv/bin/pip install -e ".[ner]"
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('fastino/gliner2-multi-v1', revision='ce747d79a8e362d3dee0b0b26d1201f7f1a8615a', local_dir='models/fastino-gliner2-multi-v1')"
```

`models/`, `datasets/`, `data/` and `config/local.yaml` are gitignored.

## Usage with synthetic data

All files in `tests/fixtures/` and `tests/testsuite/` are synthetic. Rules only:

```python
from pathlib import Path
from placeholder_bridge.marking import find_all
from placeholder_bridge.briefing import pseudonymize
from placeholder_bridge.merge import restore

text = Path("tests/fixtures/email_1.txt").read_text()
outgoing, mapping = pseudonymize(text, find_all(text))
print(outgoing)  # names, e-mails, dates and phone numbers replaced by [NAME_1], [EMAIL_1], ...

answer = "Draft reply to [NAME_1] at [EMAIL_1]."
print(restore(answer, mapping))  # real values back, plus a list of unknown placeholders
```

Browser demo of the rules (no GLiNER2, runs locally, sends nothing): open [docs/demo/index.html](docs/demo/index.html) through a local web server, for example `python -m http.server --directory docs/demo`. `scripts/demo_parity.py` checks the browser rules against the Python rules and writes `docs/demo/parity.json`.

Write `results.json` (needs the model and the converted kiji set):

```bash
.venv/bin/python scripts/make_results.py --model models/fastino-gliner2-multi-v1 --kiji datasets/kiji/kiji_de_test.json
```

Measure detection on the development set:

```bash
.venv/bin/python scripts/eval_marking.py tests/testsuite/pii_devset.json
.venv/bin/python scripts/eval_marking.py tests/testsuite/pii_devset.json --model models/fastino-gliner2-multi-v1 --threshold 0.3
```

## Credits

- Emil Ohligs
- Elias Rethfeld ([@rethfeldelias](https://github.com/rethfeldelias)), collaborator
- [ThinkBeyondAI](https://thinkbeyondai.com/projects/)

## License

Apache License 2.0, see [LICENSE](LICENSE). Model weights and external data sets are not included and have their own licenses.
