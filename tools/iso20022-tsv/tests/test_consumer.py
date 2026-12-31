"""Minimal executable contract for uml2semantics 0.9.31."""
import subprocess

import pytest
from rdflib import Graph, Namespace, OWL, RDFS, Literal

N = Namespace("https://example.org/")


def check_structure(tmp_path, mode):
    from rdflib import XSD
    tables = {
        "classes": f"""Curie Name ParentNames Definition ChoiceOf ChoiceSemantics
n:C C - - n:p|n:q|n:p|n:missing {mode}
n:D D - - n:r|n:s inclusive
n:R R""",
        "attributes": """Class Curie Name ClassEnumOrPrimitiveType MinMultiplicity MaxMultiplicity
n:C n:p p n:D 1 1
n:C n:q q n:D 0 *
n:D n:r r n:R 1 2
n:D n:s s n:T 1 1""",
        "enumerations": "Curie Name\nn:E E",
        "enum-values": "Enumeration Curie Name\nn:E n:V V",
        "datatypes": "Curie Name BaseDatatype MaxLength\nn:T T xsd:string 4",
        "annotation-properties": "Curie Name\nn:a a",
        "annotations": "TargetCurie AnnotationProperty Value Datatype\n" +
        "\n".join(f"n:{k} n:a n:C xsd:string" for k in "CpTEV") + "\nn:D n:a n:C",
    }
    ttl = tmp_path / "result.ttl"
    args = ["uml2semantics", "--prefixes", f"n={N};xsd={XSD}", "--format", "turtle",
            "--ontology-iri", "https://example.org/test", "--output", str(ttl)]
    for flag, rows in tables.items():
        file = tmp_path / (flag + ".tsv")
        file.write_text(rows.replace(" -", " ").replace(" ", "\t") + "\n")
        args.extend(["--" + flag, str(file)])
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0 and "missing" in result.stderr, result.stderr
    g = Graph().parse(ttl)
    for k in "CpTEV":
        assert (N[k], N.a, Literal("n:C", datatype=XSD.string)) in g
    assert (N.D, N.a, N.C) in g
    assert (N.s, RDFS.range, N.T) in g and (None, XSD.maxLength, None) in g
    for cls, keys in [(N.D, "rs"), (N.C, "pqp")]:
        union, = g.objects(cls, RDFS.subClassOf)
        members = list(g.items(g.value(union, OWL.unionOf)))
        assert [g.value(r, OWL.onProperty) for r in members] == [N[k] for k in keys]
        assert (members[0], OWL.cardinality if cls == N.C else OWL.minCardinality, None) in g
    groups = [list(g.items(head)) for head in g.objects(None, OWL.members)]
    return groups, members


@pytest.mark.parametrize("mode", ["inclusive", "exclusive"])
def test_consumer_structure(tmp_path, mode):
    groups, _ = check_structure(tmp_path, mode)
    if mode == "inclusive":
        assert not groups


@pytest.mark.skip(reason="Deferred pending confirmation of exclusive choice disjointness semantics")
def test_exclusive_disjoint_membership(tmp_path):
    groups, members = check_structure(tmp_path, "exclusive")
    assert groups == [list(dict.fromkeys(members))]
