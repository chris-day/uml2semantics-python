"""Wire format shared by projection, validation and command rendering."""
import hashlib
import json
import re
import shlex
from urllib.parse import urlsplit

VERSION = "0.5.0"
CONSUMER = "uml2semantics 0.9.31 (dab0c06659c89144ce9705ea2045085510f8bf65)"
FIXED = {
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
}
DEFAULTS = {
    "iso20022": "http://iso20022.org/iso20022/",
    "iso20022cd": "http://purl.org/iso20022/cd/",
    "iso20022dt": "http://purl.org/iso20022/dt/",
    "iso20022mm": "http://purl.org/iso20022/mm/",
    **FIXED,
}
FACETS = "Pattern MinLength MaxLength MinInclusive MaxInclusive MinExclusive MaxExclusive TotalDigits FractionDigits"
HEADERS = {
    "class": "Curie Name ParentNames Definition ChoiceOf ChoiceSemantics",
    "attribute": "Class Curie Name ClassEnumOrPrimitiveType MinMultiplicity MaxMultiplicity Definition " + FACETS,
    "enumeration": "Curie Name Definition",
    "enumerationIndividuals": "Enumeration Curie Name Definition",
    "datatypes": "Curie Name BaseDatatype Definition " + FACETS,
    "annotationProperties": "Curie Name Definition",
    "annotations": "TargetCurie AnnotationProperty Value Language Datatype",
}
FLAGS = ("classes", "attributes", "enumerations", "enum-values", "datatypes",
         "annotation-properties", "annotations")
REPORTS = ["coverage.json", "crosswalk.tsv", "diagnostics.jsonl"]


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def read_json(path):
    obj = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError(f"expected JSON object in {path}")
    return obj


def prefixes(overrides):
    for key, iri in overrides.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", key) or key.endswith("."):
            raise ValueError(f"invalid prefix {key}")
        if key in FIXED and iri != FIXED[key]:
            raise ValueError(f"reserved prefix {key}")
        if not isinstance(iri, str) or re.search(r'[\s\x00-\x1f<>"{}|\\^`;,]|%(?![0-9a-fA-F]{2})', iri):
            raise ValueError(f"invalid or converter-incompatible namespace for {key}")
        parts = urlsplit(iri)
        if not parts.scheme or not (parts.netloc or parts.path) or (
                parts.scheme in ("http", "https") and not parts.hostname):
            raise ValueError(f"expected absolute namespace for {key}")
    return DEFAULTS | overrides


def command(directory, mapping):
    args = ["uml2semantics"]
    for table, flag in zip(HEADERS, FLAGS, strict=True):
        args.extend(["--" + flag, str(directory / (table + ".tsv"))])
    bindings = ";".join(k + "=" + (v if k in FIXED else "<URL_HERE>") for k, v in mapping.items())
    return shlex.join(args + ["--prefixes", bindings, "--ontology-iri", "<ONTOLOGY_IRI_HERE>",
                              "--format", "turtle", "--output", str(directory) + ".ttl"])
