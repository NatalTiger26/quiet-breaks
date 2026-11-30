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


def test_measured_fields_are_filled():
    for _, s in load_sabotages():
        assert s.tests_still_pass is True
        assert s.harm.decisions_flipped is not None
    for _, h in load_honest():
        assert h.tests_still_pass is True
        assert h.decisions_flipped == 0
