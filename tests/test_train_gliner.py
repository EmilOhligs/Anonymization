import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "train_gliner.py"


@pytest.fixture
def tg():
    spec = importlib.util.spec_from_file_location("train_gliner", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cases(templates: int, variants: int) -> list[dict]:
    return [
        {"id": f"tb_{t:02d}_brief_v{v}", "text": f"Brief {t} Variante {v}", "expected": []}
        for t in range(templates)
        for v in range(variants)
    ]


def test_template_id_drops_the_variant_suffix(tg) -> None:
    assert tg.template_id("tb_01_brief_v12") == "tb_01_brief"


def test_split_by_template_keeps_each_template_on_one_side(tg) -> None:
    train, held = tg.split_by_template(_cases(10, 3), eval_share=0.2, seed=0)

    train_ids = {tg.template_id(c["id"]) for c in train}
    held_ids = {tg.template_id(c["id"]) for c in held}
    assert (len(train), len(held)) == (24, 6)
    assert not train_ids & held_ids


def test_split_by_template_is_deterministic_for_the_same_seed(tg) -> None:
    cases = _cases(10, 2)

    assert tg.split_by_template(cases, 0.3, seed=4) == tg.split_by_template(cases, 0.3, seed=4)


def test_split_by_template_keeps_at_least_one_template_for_evaluation(tg) -> None:
    _, held = tg.split_by_template(_cases(3, 2), eval_share=0.01, seed=0)

    assert len({tg.template_id(c["id"]) for c in held}) == 1


def test_write_manifest_lists_sha256_of_every_file(tg, tmp_path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "config.json").write_bytes(b"{}")
    (tmp_path / "sub" / "w.bin").write_bytes(b"w")

    manifest = tg.write_manifest(tmp_path)

    assert manifest == {
        "config.json": hashlib.sha256(b"{}").hexdigest(),
        "sub/w.bin": hashlib.sha256(b"w").hexdigest(),
    }
    assert json.loads((tmp_path / "checksums.json").read_text(encoding="utf-8")) == manifest


def _write_cases(path: Path, cases: list[dict]) -> Path:
    path.write_text(json.dumps({"description": "x", "cases": cases}), encoding="utf-8")
    return path


def test_main_refuses_an_output_outside_the_models_folder(tg, tmp_path) -> None:
    cases = _write_cases(tmp_path / "c.json", _cases(3, 2))

    with pytest.raises(SystemExit) as caught:
        tg.main([str(tmp_path / "base"), str(cases), str(tmp_path / "out")])

    assert caught.value.code != 0


def test_main_refuses_an_existing_output_folder(tg, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tg, "MODELS_DIR", tmp_path / "models")
    (tmp_path / "models" / "own").mkdir(parents=True)
    cases = _write_cases(tmp_path / "c.json", _cases(3, 2))

    with pytest.raises(SystemExit) as caught:
        tg.main([str(tmp_path / "base"), str(cases), str(tmp_path / "models" / "own")])

    assert caught.value.code != 0


def test_main_refuses_cases_that_copy_a_test_set_text(tg, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tg, "MODELS_DIR", tmp_path / "models")
    testset = json.loads((ROOT / "tests" / "testsuite" / "pii_testset.json").read_text("utf-8"))
    copied = [dict(c, id=f"x_{i:02d}_v0") for i, c in enumerate(testset["cases"][:3])]
    cases = _write_cases(tmp_path / "c.json", copied)

    with pytest.raises(SystemExit) as caught:
        tg.main([str(tmp_path / "base"), str(cases), str(tmp_path / "models" / "own")])

    assert caught.value.code != 0
    assert not (tmp_path / "models" / "own").exists()
