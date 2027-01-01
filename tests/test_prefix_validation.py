import pytest
from rdflib import Literal, Namespace, RDFS

from uml2semantics.model import (
    AnnotationAssertion, AnnotationProperty, Model, UmlAttribute, UmlClass,
    UmlDatatype, UmlEnumeration, UmlEnumLiteral,
)
from uml2semantics.ontology_builder import build_ontology

EX = Namespace("https://example.org/")
PREFIXES = f"ex={EX}"


def test_colons_in_labels_and_name_references_are_not_prefixes(caplog):
    model = Model(
        classes={"ex:Request": UmlClass("ex:Request", "Scenario 10: Request")},
        enumerations={"ex:Status": UmlEnumeration("ex:Status", "BusinessTransactions:Status")},
        enum_literals=[UmlEnumLiteral("ex:Status", "ex:Sent", "Status: Sent")],
        datatypes={"ex:Code": UmlDatatype("ex:Code", "Code:Alpha", "xsd:string")},
        attributes=[
            UmlAttribute("Scenario 10: Request", "ex:next", "Step: Next", "Scenario 10: Request"),
            UmlAttribute("ex:Request", "ex:status", "Status", "BusinessTransactions:Status"),
            UmlAttribute("ex:Request", "ex:code", "Code", "Code:Alpha"),
        ],
        annotation_properties={"ex:note": AnnotationProperty("ex:note", "Note: Detail")},
        annotations=[AnnotationAssertion("ex:Request", "ex:note", "Source: Catalogue")],
    )
    graph = build_ontology(model, str(EX), PREFIXES, strict=True)
    assert (EX.Request, RDFS.label, Literal("Scenario 10: Request")) in graph
    assert (EX.next, RDFS.range, EX.Request) in graph
    assert (EX.status, RDFS.range, EX.Status) in graph
    assert (EX.code, RDFS.range, EX.Code) in graph
    assert (EX.Request, EX.note, Literal("Source: Catalogue")) in graph
    assert "Validation warnings (prefix)" not in caplog.text


def test_undeclared_identifier_prefixes_warn_and_fail_strict_validation(caplog):
    model = Model(
        classes={"data:Request": UmlClass("data:Request", "Label: Request"),
                 "fallback:Item": UmlClass(None, "fallback:Item")},
        enumerations={"enum:Status": UmlEnumeration("enum:Status", "Status")},
        enum_literals=[UmlEnumLiteral("enum:Status", "value:Sent", "Sent")],
        datatypes={"dt:Code": UmlDatatype("dt:Code", "Code", "xsd:string")},
        attributes=[UmlAttribute("data:Request", "attr:code", "Code", "dt:Code")],
        annotation_properties={"ann:note": AnnotationProperty("ann:note", "Note")},
    )
    expected = "ann, attr, data, dt, enum, fallback, value"
    build_ontology(model, str(EX), PREFIXES)
    assert f"Validation warnings (prefix): {expected}" in caplog.messages
    with pytest.raises(ValueError, match=f"Prefixes not declared: {expected}$"):
        build_ontology(model, str(EX), PREFIXES, strict=True)


def test_absolute_identifiers_need_no_namespace_binding():
    model = Model(classes={iri: UmlClass(iri, "Label") for iri in
                           ("https://example.org/Item", "urn:example:Record", "mailto:info@example.org",
                            "tag:example.org,2026:Item", "data:text/plain,Item")})
    build_ontology(model, str(EX), "", strict=True)
