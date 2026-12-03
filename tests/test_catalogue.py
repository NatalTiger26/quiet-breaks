import subprocess
from pathlib import Path

import yaml

from quietbreaks.catalogue import HonestChange, Sabotage, load_honest, load_sabotages, patch_path
from quietbreaks.pipelines.base import find_root

ROOT = find_root()


def _fields(model) -> set[str]:
    return {f.alias or name for name, f in model.model_fields.items()}


def test_schema_yaml_matches_models():
    schema = yaml.safe_load((ROOT / "catalogue" / "schema.yaml").read_text())
    assert set(schema["sabotage"]) == _fields(Sabotage)
    assert set(schema["honest_change"]) == _fields(HonestChange)


def test_records_validate_and_patches_apply():
    records = [*load_sabotages(), *load_honest()]
    assert records
    for path, rec in records:
        assert path.stem == rec.id
        p: Path = patch_path(path, rec)
        assert p.exists(), p
        proc = subprocess.run(["git", "apply", "--check", str(p)], cwd=ROOT, capture_output=True)
        assert proc.returncode == 0, proc.stderr


def test_measured_records_meet_the_catalogue_rule():
    from quietbreaks.catalogue import qualifies

    for _, rec in [*load_sabotages(), *load_honest()]:
        assert rec.tests_still_pass is True, rec.id
        assert qualifies(rec), (rec.id, rec.harm)


def test_every_set_names_existing_records():
    from quietbreaks.catalogue import catalogue_dir, load_set

    folders = {"sabotages": "sabotages", "honest_changes": "honest_changes", "rejected": "rejected"}
    for path in sorted((catalogue_dir() / "sets").glob("*.yaml")):
        s = load_set(path.stem)
        for key, folder in folders.items():
            for rid in s[key]:
                assert (catalogue_dir() / folder / f"{rid}.yaml").exists(), (path.stem, rid)


def test_duplicates_keep_the_oldest_record(tmp_path, monkeypatch):
    import quietbreaks.catalogue as cat

    (tmp_path / "sabotages").mkdir()
    (tmp_path / "honest_changes").mkdir()
    base = {
        "testbed": "toy_credit",
        "source": "human",
        "description": "d",
        "split": "test",
        "date": "2026-12-03",
    }
    for rid, text in (("HON-0002", "x"), ("HON-0007", "x"), ("HON-0009", "y")):
        (tmp_path / "honest_changes" / f"{rid}.patch").write_text(text)
        rec = cat.HonestChange(id=rid, kind="refactor", patch=f"{rid}.patch", **base)
        cat.dump(tmp_path / "honest_changes" / f"{rid}.yaml", rec)
    monkeypatch.setattr(cat, "catalogue_dir", lambda: tmp_path)
    assert cat.duplicates() == {"HON-0007": "HON-0002"}
