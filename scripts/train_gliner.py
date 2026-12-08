"""Fine-tune the GLiNER2 base model once on invented training cases, then freeze it.

Usage: python scripts/train_gliner.py BASE_MODEL_DIR CASES_JSON OUT_MODEL_DIR
       [--epochs 3] [--batch-size 8] [--seed 0] [--eval-share 0.1]
       [--encoder-lr 1e-5] [--task-lr 5e-4]
Purpose (decision 0010, plan step 3): train once, then freeze. OUT_MODEL_DIR must be new and
below ``models/``; the weights stay out of the repository. The cases are split by template
(no template on both sides), the best checkpoint is saved with ``training_info.json`` and
``checksums.json``. Cases that copy test set texts are refused. Prints numbers only.
(needs the package importable and the extra "ner")
"""

import argparse
import importlib.metadata
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from placeholder_bridge.marking.gliner import file_sha256, load_gliner

HERE = Path(__file__).resolve().parent
MODELS_DIR = HERE.parent / "models"
VARIANT = re.compile(r"_v\d+$")


def _load(name: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def template_id(case_id: str) -> str:
    """Return the case id without its ``_v<number>`` suffix."""
    return VARIANT.sub("", case_id)


def split_by_template(
    cases: list[dict], eval_share: float, seed: int
) -> tuple[list[dict], list[dict]]:
    """Split into (train, eval) so that no template appears on both sides."""
    templates = sorted({template_id(c["id"]) for c in cases})
    random.Random(seed).shuffle(templates)
    held = set(templates[: max(1, round(eval_share * len(templates)))])
    train = [c for c in cases if template_id(c["id"]) not in held]
    return train, [c for c in cases if template_id(c["id"]) in held]


def write_manifest(folder: Path) -> dict[str, str]:
    """Write ``checksums.json`` with the SHA-256 of every file and return it."""
    manifest = {
        file.relative_to(folder).as_posix(): file_sha256(file)
        for file in sorted(folder.rglob("*"))
        if file.is_file() and file.name != "checksums.json"
    }
    (folder / "checksums.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return manifest


def _git_head() -> str | None:
    try:
        run = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return run.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--eval-share", type=float, default=0.1)
    parser.add_argument("--encoder-lr", type=float, default=1e-5)
    parser.add_argument("--task-lr", type=float, default=5e-4)
    args = parser.parse_args(argv)

    out = args.out.resolve()
    models = MODELS_DIR.resolve()
    if not any(p == models or str(p).lower() == str(models).lower() for p in out.parents):
        parser.error("OUT_MODEL_DIR must be below the models folder")
    if out.exists():
        parser.error("OUT_MODEL_DIR already exists")
    cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    _load("training_guard").refuse_test_texts(cases)

    train, held = split_by_template(cases, args.eval_share, args.seed)
    to_example = _load("to_training").case_to_example
    train_data = [to_example(c) for c in train]
    eval_data = [to_example(c) for c in held]

    base = args.base.resolve()
    model = load_gliner(
        base,
        {
            p.relative_to(base).as_posix(): file_sha256(p)
            for p in sorted(base.rglob("*"))
            if p.is_file()
        },
    )
    from gliner2.training.trainer import GLiNER2Trainer, TrainingConfig

    with tempfile.TemporaryDirectory() as work:
        config = TrainingConfig(
            output_dir=work,
            num_epochs=args.epochs,
            batch_size=args.batch_size,
            seed=args.seed,
            encoder_lr=args.encoder_lr,
            task_lr=args.task_lr,
            save_best=True,
            eval_strategy="epoch",
            report_to_wandb=False,
            num_workers=0,
        )
        result = GLiNER2Trainer(model=model, config=config).train(
            train_data=train_data, eval_data=eval_data
        )
        checkpoint = Path(work) / "best"
        shutil.copytree(checkpoint if checkpoint.exists() else Path(work) / "final", out)

    info: dict[str, Any] = {
        "base_model": base.name,
        "base_sha256": file_sha256(base / "model.safetensors"),
        "cases_train": len(train),
        "cases_eval": len(held),
        "arguments": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "versions": {
            n: importlib.metadata.version(n) for n in ("gliner2", "torch", "transformers")
        },
        "git_head": _git_head(),
        "metrics": {k: result.get(k) for k in ("total_steps", "total_epochs", "best_metric")},
    }
    (out / "training_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    write_manifest(out)
    print(f"train {len(train)} eval {len(held)} best_metric {result.get('best_metric')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
