"""Reviewed ISO 20022 roles and inherited Ecore features."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

XMI = "{http://www.omg.org/XMI}"
TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
REGISTRY = json.loads(Path(__file__).with_name("registry.json").read_text())
BASE = dict(Text="string", String="string", IdentifierSet="string", Binary="base64Binary",
            Boolean="boolean", Indicator="boolean", Rate="decimal", Decimal="decimal",
            Quantity="decimal", Date="date", Time="time", DateTime="dateTime",
            Month="gMonth", MonthDay="gMonthDay", Day="gDay", Duration="duration",
            Year="gYear", YearMonth="gYearMonth", SchemaType=None)
RANGES = {
    "BusinessAttribute": ("simpleType", "complexType"),
    "MessageAttribute": ("simpleType", "complexType"),
    "MessageBuildingBlock": ("simpleType", "complexType"),
    "MessageAssociationEnd": ("type",),
    "BusinessAssociationEnd": ("type",),
}
DOMAIN = {"MessageDefinition", "BusinessComponent", "MessageComponent", "ChoiceComponent", "Amount"}
OPAQUE = {"ExternalSchema", "UserDefined"}


AMOUNT_TABLES = {
    "explicit": ["class.tsv", "datatypes.tsv", "attribute.tsv"],
    "implied": ["datatypes.tsv"],
}


def amount_datatype(cid):
    return "iso20022dt:" + cid.split(":", 1)[1] + "_SimpleType"


def role(kind, implied=False):
    if kind in BASE or (kind == "Amount" and implied):
        return "datatypes"
    if kind in RANGES:
        return "attribute"
    return {"CodeSet": "enumeration", "Code": "enumerationIndividuals"}.get(kind, "class")


def prefix(kind, implied=False):
    if kind == "Code":
        return "iso20022cd:"
    if role(kind, implied) == "datatypes":
        return "iso20022dt:"
    if kind in DOMAIN or kind in RANGES or kind == "CodeSet":
        return "iso20022:"
    return "iso20022mm:record_"


class SafeTree(ET.TreeBuilder):
    def doctype(self, *args):
        raise ValueError("DTD is forbidden")


def read_xml(path):
    return ET.parse(path, parser=ET.XMLParser(target=SafeTree())).getroot()


class Schema:
    def __init__(self, path):
        root = read_xml(path)
        self.ns = root.attrib["nsURI"]
        self.fields, self.types, self.abstract, self.enums = {}, {}, set(), {}
        self.enum_defaults = {}
        classes = {}
        for node in root.findall("eClassifiers"):
            name = node.attrib["name"]
            if node.get(TYPE) == "ecore:EEnum":
                literals = [e.get("literal", e.get("name")) for e in node.findall("eLiterals")]
                if literals:
                    self.enum_defaults[name] = literals[0]
                self.enums[name] = set(literals)
            if node.get(TYPE) == "ecore:EClass":
                if name not in REGISTRY:
                    raise ValueError(f"schema drift: unknown EClass {name}")
                classes[name] = node

        def visit(name, active):
            if name in active or name not in classes:
                raise ValueError(f"invalid Ecore inheritance at {name}")
            if name in self.fields:
                return
            node = classes[name]
            if node.get("abstract") == "true":
                self.abstract.add(name)
            fields, lineage = {}, {name}
            for base in node.get("eSuperTypes", "").replace("#//", "").split():
                visit(base, active | {name})
                fields.update(self.fields[base])
                lineage.update(self.types[base])
            allowed = {key for t in lineage for key in REGISTRY[t][2]}
            for f in node.findall("eStructuralFeatures"):
                key = f.attrib["name"]
                if key not in allowed:
                    raise ValueError(f"schema drift: {name}.{key}")
                fields[key] = dict(f.attrib, target=f.get("eType", "").split("/")[-1],
                                   reference=f.get(TYPE) == "ecore:EReference",
                                   child=f.get("containment") == "true",
                                   many=f.get("upperBound", "1") != "1")
            self.fields[name], self.types[name] = fields, lineage

        for name in classes:
            visit(name, set())
        if not classes:
            raise ValueError("empty Ecore schema")
