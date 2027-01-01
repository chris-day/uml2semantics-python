"""Amount projection and converter round trips, including forward references."""
import csv
import json
from pathlib import Path
import shlex
import subprocess

import pytest
from rdflib import Graph, Namespace, OWL, RDF, RDFS

from iso20022_tsv import export, validate
from iso20022_tsv.contract import DEFAULTS, FACETS, command, digest

FIX = Path(__file__).parent / "fixtures"
MODEL = FIX / "model.ecore"
SOURCE = FIX / "amounts.xmi"


def read(bundle, table):
    with (bundle / (table + ".tsv")).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def test_amounts(tmp_path):
    from rdflib import XSD

    bundle = tmp_path / "bundle"
    manifest = export(MODEL, SOURCE, bundle)
    assert validate(bundle) == manifest
    assert manifest["coverage"]["amounts"] == {
        "explicit": 1, "implied": 1, "named_datatypes": 2, "value_properties": 1,
        "currency_properties": 1, "explicit_references": 1, "implied_references": 1,
    }
    cross = {r["XmiId"]: r for r in read(bundle, "crosswalk")}
    assert len(cross) == manifest["coverage"]["objects"] == 10
    money, local = cross["Money"], cross["Local"]
    assert money["Table"] == "class.tsv" and local["Table"] == "datatypes.tsv"
    assert local["Curie"] == local["AmountDatatype"] == "iso20022dt:Local"
    assert local["Row"] == local["DatatypeRow"] and not local["ValueRow"] and not local["CurrencyRow"]
    types = read(bundle, "datatypes")
    assert [row["Curie"] for row in types] == ["iso20022dt:Money_SimpleType", "iso20022dt:Local"]
    for row, digits, frac in [(money, "18", "5"), (local, "20", "19")]:
        dt = types[int(row["DatatypeRow"]) - 1]
        assert dt["Curie"] == row["AmountDatatype"] and dt["BaseDatatype"] == "xsd:decimal"
        assert (dt["MinInclusive"], dt["TotalDigits"], dt["FractionDigits"]) == ("0", digits, frac)
    assert types[1]["MaxExclusive"] == "10"
    attrs = read(bundle, "attribute")
    assert len(attrs) == 4
    for key, target in [("ValueRow", money["AmountDatatype"]), ("CurrencyRow", "iso20022:Ccy")]:
        attr = attrs[int(money[key]) - 1]
        assert attr["Class"] == money["Curie"] and attr["ClassEnumOrPrimitiveType"] == target
        assert attr["MinMultiplicity"] == attr["MaxMultiplicity"] == "1"
        assert not any(attr[f] for f in FACETS.split())

    args = shlex.split(command(bundle, DEFAULTS))
    args[args.index("--ontology-iri") + 1] = "https://example.org/amounts"
    subprocess.run([*args, "--strict"], check=True, capture_output=True)
    graph = Graph().parse(bundle.with_suffix(".ttl"))
    iso, dt, mm = (Namespace(DEFAULTS[k]) for k in ("iso20022", "iso20022dt", "iso20022mm"))
    assert (iso.Local, RDF.type, OWL.Class) not in graph
    for prop, target, kind in [(iso.gross, iso.Money, OWL.ObjectProperty),
                               (iso.net, dt.Local, OWL.DatatypeProperty),
                               (iso.Money_value, dt.Money_SimpleType, OWL.DatatypeProperty),
                               (iso.Money_currency, iso.Ccy, OWL.ObjectProperty)]:
        assert (prop, RDF.type, kind) in graph and (prop, RDFS.range, target) in graph
    for prop, datatype in [(iso.Money_value, dt.Money_SimpleType), (iso.net, dt.Local)]:
        restriction, = graph.subjects(OWL.onProperty, prop)
        assert (restriction, OWL.onDataRange, datatype) in graph
        definition, = graph.objects(datatype, OWL.equivalentClass)
        assert (definition, OWL.onDatatype, XSD.decimal) in graph
        facets = list(graph.items(graph.value(definition, OWL.withRestrictions)))
        assert len(facets) == (3 if datatype == dt.Money_SimpleType else 4)
        assert all(list(graph.predicate_objects(node)) for node in facets)
    assert (mm.record_minor, mm.feature_ownerRecord, iso.Money) in graph
    assert (mm.record_rule, mm.feature_ownerRecord, dt.Local) in graph
    assert (iso.net, mm.feature_simpleType, dt.Local) in graph


@pytest.mark.parametrize("table,key,field,replacement", [
    ("datatypes", "iso20022dt:Money_SimpleType", "FractionDigits", "3"),
    ("datatypes", "iso20022dt:Money_SimpleType", "Name", "Money"),
    ("datatypes", "iso20022dt:Local", "Definition", "different"),
    ("datatypes", "iso20022dt:Local", "BaseDatatype", "xsd:string"),
    ("attribute", "iso20022:Money_value", "TotalDigits", "18"),
    ("attribute", "iso20022:Money_value", "ClassEnumOrPrimitiveType", "iso20022dt:Local"),
    ("attribute", "iso20022:Money_currency", "MinMultiplicity", "0"),
    ("attribute", "iso20022:net", "ClassEnumOrPrimitiveType", "iso20022:Money"),
    ("crosswalk", "iso20022:Money", "DatatypeRow", "2"),
    ("crosswalk", "iso20022dt:Local", "CurrencyRow", "4"),
])
def test_amount_inconsistency(tmp_path, table, key, field, replacement):
    bundle = tmp_path / "bundle"
    m = export(MODEL, SOURCE, bundle)
    data = read(bundle, table)
    row, = (r for r in data if r["Curie"] == key)
    row[field] = replacement
    path = bundle / (table + ".tsv")
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row), delimiter="\t")
        writer.writeheader()
        writer.writerows(data)
    m["sha256"][path.name] = digest(path)
    (bundle / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="Amount|simpleType|crosswalk"):
        validate(bundle)


def test_unknown_currency_never_becomes_implied(tmp_path):
    src = tmp_path / "broken.xmi"
    src.write_text(SOURCE.read_text().replace('href="#Ccy"', 'href="#missing"'))
    dest = tmp_path / "bundle"
    with pytest.raises(ValueError, match="source errors"):
        export(MODEL, src, dest)
    assert not dest.exists()
    m = export(MODEL, src, dest, diagnostic=True)
    assert m["status"] == "incomplete"
    assert m["coverage"]["amounts"]["implied"] == 1
    assert any(row["Curie"] == "iso20022:Money" for row in read(dest, "class"))


def test_generated_datatype_collision(tmp_path):
    src = tmp_path / "collision.xmi"
    src.write_text(SOURCE.read_text().replace('xmi:id="Local"', 'xmi:id="Money_SimpleType"'))
    with pytest.raises(ValueError, match="duplicate expanded identity"):
        export(MODEL, src, tmp_path / "bundle")
    assert not (tmp_path / "bundle").exists()


def test_invalid_decimal_precision(tmp_path):
    src = tmp_path / "digits.xmi"
    src.write_text(SOURCE.read_text().replace('totalDigits="20"', 'totalDigits="18"'))
    with pytest.raises(ValueError, match="invalid Amount digits"):
        export(MODEL, src, tmp_path / "bundle")


@pytest.mark.parametrize("key", ["explicit_references", "implied", "value_properties"])
def test_amount_counts(tmp_path, key):
    bundle = tmp_path / "bundle"
    m = export(MODEL, SOURCE, bundle)
    m["coverage"]["amounts"][key] += 1
    path = bundle / "coverage.json"
    path.write_text(json.dumps(m["coverage"]))
    m["sha256"][path.name] = digest(path)
    (bundle / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError, match="Amount coverage"):
        validate(bundle)
