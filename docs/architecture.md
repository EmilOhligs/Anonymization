# Architecture

**Guiding principle:** documents and the placeholder mapping stay on the local machine. Only text that a person has reviewed and approved leaves it.

## Intended flow

1. The user states a task.
2. A local model retrieves matching passages from the user's documents (not implemented yet).
3. Detection marks personal data; certain findings are replaced by numbered placeholders such as `[NAME_1]`. The mapping from placeholder to real value stays local.
4. The user reviews and edits the text. Uncertain findings are shown, not replaced; the person decides. Each approval is logged locally without content.
5. The user pastes the approved text into an LLM session of their choice. This step is outside the software; by default nothing is sent over an API.
6. The user pastes the answer back. Placeholders are replaced by the real values locally; unknown placeholders are reported.

Whether the outgoing text should be pseudonymized excerpts, an abstracted briefing written from a template, or a mix of both is an open research question.

## Components

| Component | Purpose | Package | State |
|---|---|---|---|
| Marking | Detects personal data (rules + GLiNER2) | `marking/` | implemented, see below |
| Briefing | Replaces certain findings by placeholders, returns the mapping | `briefing/` | placeholder replacement implemented; briefing generation not |
| Approval | Sealed approval object, append-only log without content | `approval/` | implemented, no user interface |
| Merge | Restores real values in the pasted answer, tolerates variants like `[Email_1]` | `merge/` | implemented |
| Runtime | Protocol for the local model, check that its URL is on this machine | `runtime/` | protocol and fake only |
| Routing | Classifies a task as LOCAL or BRIEFING, LOCAL on anything unexpected | `routing/` | implemented against the fake model |
| Gateway | Optional API path: accepts only approvals, allowlist of targets, monthly spending cap, errors without content | `gateway/` | implemented, not used by default |
| Ingest | Read PDF, Word, e-mail, OCR | `ingest/` | not started |
| Knowledge | Retrieval with source references | `knowledge/` | not started |
| Updates | Signed updates of models and software | `updates/` | not started |

There is no user interface yet.

## Detection (marking)

- **Rules** (`patterns.py`, `names.py`, `addresses.py`): e-mail, IBAN (with checksum), phone numbers, dates, Austrian social security numbers (with check digit); names from salutations, greetings, letterheads and repetition; street addresses and postal code with city for Germany, Austria and Switzerland. A failed checksum makes a finding uncertain instead of dropping it.
- **GLiNER2** (`gliner.py`): a small span-extraction model (`fastino/gliner2-multi-v1`, Apache 2.0) for names, streets, postal code with city, and organizations. It runs in-process, loads offline only (`HF_HUB_OFFLINE=1`), verifies SHA-256 checksums before loading, splits long texts into overlapping windows of 200 words, strips salutations and titles from names, and suppresses library log output so that no document text ends up in logs. If the model is missing or fails, detection aborts instead of silently returning fewer findings.
- **Two tiers:** `find_with_gliner` takes a lower and a high threshold. Findings at or above the high threshold are certain and replaced; findings in between are uncertain and shown for review. The chosen values are 0.3 and 0.8; they are passed by the caller and not yet wired in as defaults. In `scripts/eval_marking.py` every finding from the given threshold on counts as certain.
- **Chaining:** rules take precedence; certain model findings for organizations and streets may replace overlapping rule findings. This chain currently lives in `scripts/eval_marking.py` (`combined_finder`) and has not been moved into `find_all` yet.
- A large local LLM is not used for detection. Hint functions for one exist (`model_names.py`, `model_addresses.py`) but are unmeasured and not part of the chain.

## Trust boundary

- Stay local: source documents, placeholder mapping, approval log, configuration, keys.
- Leave the machine: only text the user approved, by default via the clipboard.
- The connection to a local model runtime must point to `localhost`, `127.0.0.1` or `::1`.
- Detection supports the human review; it does not replace it. Pseudonymized text with a local mapping is still personal data in the legal sense.
