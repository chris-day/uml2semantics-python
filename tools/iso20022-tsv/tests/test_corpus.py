"""Opt-in rerun with local model files outside the checkout."""
import json
import os
from pathlib import Path

import pytest

from iso20022_tsv import export
from iso20022_tsv.contract import digest


@pytest.mark.skipif("ISO20022_MODELS" not in os.environ, reason="requires local draft 2.4.0 models")
def test_corpus(tmp_path):
    models = Path(os.environ["ISO20022_MODELS"])
    baseline = json.loads((Path(__file__).parent / "fixtures" / "baseline.json").read_text())
    schema, source, iso = [models / name for name in baseline["sha256"]]
    for path in (schema, source, iso):
        assert digest(path) == baseline["sha256"][path.name], "different model revision"
    a, b = [export(schema, source, tmp_path / name, iso4217=iso) for name in ("a", "b")]
    assert a == b
    assert digest(tmp_path / "a" / "manifest.json") == digest(tmp_path / "b" / "manifest.json")
    for key, value in baseline["coverage"].items():
        assert a["coverage"][key] == value
    assert a["coverage"]["enrichment"]["iso4217_mappings"] == 534
