"""Extract the Amount contract from a validated bundle for CheckAmounts.java."""
import csv
import json
from pathlib import Path
import sys

from iso20022_tsv.contract import FACETS


def rows(bundle, name):
    with (bundle / name).open(encoding="utf8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def expected(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf8"))
    prefixes = manifest["namespace_prefixes"]

    def iri(curie):
        key, local = curie.split(":", 1)
        return prefixes[key] + local

    amounts = {row["Curie"]: row["AmountDatatype"] for row in rows(bundle, "crosswalk.tsv")
               if row["EClass"] == "Amount"}
    types = set(amounts.values())
    if not types:
        raise ValueError("No Amounts found")
    for row in rows(bundle, "datatypes.tsv"):
        if row["Curie"] in types:
            facets = [key[0].lower() + key[1:] + "=" + row[key] for key in FACETS.split() if row[key]]
            yield ["datatype", iri(row["Curie"]), *facets]
    for row in rows(bundle, "attribute.tsv"):
        owner, target = row["Class"], row["ClassEnumOrPrimitiveType"]
        if owner in amounts or target in amounts:
            kind = "data" if target.startswith("iso20022dt:") else "object"
            yield [kind, iri(row["Curie"]), iri(target), iri(owner) if owner in amounts else ""]


if __name__ == "__main__":
    for fields in expected(Path(sys.argv[1])):
        print(*fields, sep="\t")
