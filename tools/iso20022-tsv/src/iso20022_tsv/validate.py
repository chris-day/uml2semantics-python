"""Independent, streaming bundle verification."""
from collections import Counter
import csv
import json
import logging
from pathlib import Path
import re

from .contract import CONSUMER, FACETS, HEADERS, REPORTS, VERSION, digest, prefixes, read_json
from .project import CROSS, valid_bounds
from .schema import AMOUNT_TABLES, REGISTRY, amount_datatype, prefix, role

log = logging.getLogger("iso20022-tsv")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(file, header, expected):
    with file.open(encoding="utf8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t", strict=True)
        require(next(reader, None) == header, f"{file.name}: wrong header")
        count = 0
        for count, values in enumerate(reader, 1):
            if len(values) != len(header):
                raise ValueError(f"{file.name} row {count}: wrong field count")
            yield values
        require(count == expected, f"{file.name}: row count mismatch")


def check_amount(cid, implied, extra, ids, datatypes, properties, metadata):
    dt, dt_row, value_row, currency_row = extra
    expected = cid if implied else amount_datatype(cid)
    require(dt == expected and ids.get(dt) == ("datatypes", int(dt_row)),
            f"{cid}: invalid Amount datatype crosswalk")
    row = datatypes[dt]
    require(row["BaseDatatype"] == "xsd:decimal", f"{cid}: invalid Amount base")
    name = metadata.get("name") or "Amount"
    require(row["Name"] == (name if implied else name + "_SimpleType"), f"{cid}: invalid Amount name")
    if "definition" in metadata:
        require(row["Definition"] == metadata["definition"], f"{cid}: invalid Amount definition")
    for key in FACETS.split():
        feature = key[0].lower() + key[1:]
        require(row[key] == metadata.get(feature, ""), f"{cid}: incorrect Amount {key}")
    if row["TotalDigits"]:
        total = int(row["TotalDigits"])
        require(total > 0 and int(row["FractionDigits"] or 0) <= total, f"{cid}: invalid Amount digits")
    currency = metadata.get("currencyIdentifierSet")
    if implied:
        require(not currency and not value_row and not currency_row, f"{cid}: invalid implied Amount")
        return
    require(currency, f"{cid}: missing currencyIdentifierSet")
    for name, target, number in (("value", dt, value_row), ("currency", currency, currency_row)):
        prop = cid + "_" + name
        require(ids.get(prop) == ("attribute", int(number)), f"{cid}: invalid {name} crosswalk")
        attr = properties[prop]
        require(attr["Class"] == cid and attr["Name"] == name and attr["ClassEnumOrPrimitiveType"] == target
                and attr["MinMultiplicity"] == attr["MaxMultiplicity"] == "1"
                and not any(attr[f] for f in FACETS.split()), f"{cid}: invalid Amount {name} property")


def check(directory):
    m = read_json(directory / "manifest.json")
    require(m["status"] == "complete" and m["diagnostics"] == 0, "incomplete bundle")
    require(m["version"] == m["namespace_prefix_version"] == VERSION and m["consumer"] == CONSUMER,
            "unsupported manifest version or consumer")
    mapping = m["namespace_prefixes"]
    keys = m["namespace_prefix_overrides"]
    require(isinstance(mapping, dict) and isinstance(keys, list) and len(set(keys)) == len(keys)
            and prefixes({k: mapping[k] for k in keys}) == mapping, "invalid namespace map")
    require(len(m["inputs"]) >= 2 and all(f["name"] and re.fullmatch("[a-f0-9]{64}", f["sha256"])
                                        for f in m["inputs"]), "invalid fingerprints")
    files = {k + ".tsv" for k in HEADERS}
    require(set(m["rows"]) == files and set(m["sha256"]) == files.union(REPORTS), "invalid file inventory")
    for name, sha in m["sha256"].items():
        file = directory / name
        require(file.is_file() and digest(file) == sha, f"{name}: missing or digest mismatch")
    bundled = read_json(directory / "prefixes.json")
    supplied = [item for item in m["inputs"] if item["role"] == "prefixes"]
    if supplied:
        require(len(supplied) == 1 and supplied[0]["sha256"] == m["sha256"]["prefixes.json"],
                "prefixes.json differs from supplied file")
        require(set(bundled) == set(keys) and prefixes(bundled) == mapping,
                "prefixes.json overrides disagree with manifest")
    else:
        require(not keys and bundled == mapping, "prefixes.json must contain all default bindings")
    coverage = read_json(directory / "coverage.json")
    require(coverage == m["coverage"] and not coverage["errors"] and not coverage["duplicates"]
            and coverage["explicit_ids"] + coverage["idless"] == coverage["objects"]
            and not (directory / "diagnostics.jsonl").stat().st_size, "invalid coverage")
    ids, expanded, owners, choices, parents = {}, set(), {}, {}, set()
    roles = {"enumerationIndividuals": "iso20022cd:", "datatypes": "iso20022dt:",
             "annotationProperties": "iso20022mm:feature_", "class": ("iso20022:", "iso20022mm:record_")}
    xor_owners = {}
    amounts, datatypes, properties, targets = {}, {}, {}, {}
    amount_fields = {"iso20022mm:feature_" + f[0].lower() + f[1:] for f in FACETS.split()}
    amount_fields.update(("iso20022mm:feature_name", "iso20022mm:feature_definition"))
    metaclasses = Counter()
    for table in ("class", "enumeration", "datatypes", "enumerationIndividuals", "attribute",
                  "annotationProperties", "annotations"):
        name = table + ".tsv"
        header = HEADERS[table].split()
        for number, values in enumerate(rows(directory / name, header, m["rows"][name]), 1):
            if table == "annotations":
                subject, prop, value, lang, dtype = values
                if (subject not in ids or not prop.startswith("iso20022mm:feature_")
                        or prop not in ids or not value or lang or dtype not in ("", "xsd:string")
                        or (not dtype and value not in ids)):
                    raise ValueError(f"annotations row {number}: invalid subject, property or value")
                if prop == "iso20022mm:feature_metaclass":
                    kind = json.loads(value)
                    implied = kind == "Amount" and ids[subject][0] == "datatypes"
                    require(kind in REGISTRY and not REGISTRY[kind][0] and ids[subject][0] == role(kind, implied)
                            and subject.startswith(prefix(kind, implied)), f"{subject}: invalid metaclass")
                    metaclasses[kind] += 1
                    if kind == "Amount":
                        amounts[subject] = {}
                    if kind == "Xor":
                        xor_owners[subject] = None
                elif prop == "iso20022mm:feature_simpleType" and subject in targets:
                    require(targets[subject] == value, f"{subject}: inconsistent simpleType")
                elif subject in amounts and prop == "iso20022mm:feature_currencyIdentifierSet":
                    amounts[subject]["currencyIdentifierSet"] = value
                elif subject in amounts and prop in amount_fields:
                    scalar = json.loads(value)
                    amounts[subject][prop.split("feature_", 1)[1]] = scalar[0] if isinstance(scalar, list) else scalar
                elif prop == "iso20022mm:feature_ownerRecord":
                    if subject in owners:
                        require(owners[subject] == value, f"{subject}: inconsistent property owner")
                    if subject in xor_owners:
                        xor_owners[subject] = value
                elif prop in ("iso20022mm:feature_impactedElements",
                              "iso20022mm:feature_impactedMessageBuildingBlocks"):
                    require(value in owners and owners[value] == xor_owners.get(subject),
                            f"{subject}: invalid XOR member")
                continue
            row = dict(zip(header, values))
            cid = row["Curie"]
            require(cid.startswith(roles.get(table, "iso20022:")) and re.fullmatch(r"\w+:[\w.-]+", cid)
                    and row["Name"].strip(), f"{name} row {number}: invalid identity or name")
            key, local = cid.split(":")
            iri = mapping[key] + local
            require(iri not in expanded, f"duplicate expanded identity {cid}")
            expanded.add(iri)
            ids[cid] = (table, number)
            if table == "class":
                if row["ParentNames"]:
                    parents.update(row["ParentNames"].split("|"))
                if row["ChoiceOf"] or row["ChoiceSemantics"]:
                    require(row["ChoiceOf"] and row["ChoiceSemantics"] == "exclusive", f"invalid choice {cid}")
                    choices[cid] = row["ChoiceOf"].split("|")
            if table == "enumerationIndividuals":
                require(ids.get(row["Enumeration"], ("",))[0] == "enumeration", f"{cid}: invalid enum")
            if table == "datatypes":
                datatypes[cid] = row
                require(re.fullmatch(r"xsd:\w+", row["BaseDatatype"]), f"{cid}: invalid base")
            if table in ("attribute", "datatypes"):
                for key in ("MinLength", "MaxLength", "TotalDigits", "FractionDigits"):
                    require(not row[key] or re.fullmatch("[0-9]+", row[key]), f"{cid}: invalid {key}")
                if row["MinLength"] and row["MaxLength"]:
                    require(int(row["MinLength"]) <= int(row["MaxLength"]), f"{cid}: invalid length")
            if table == "attribute":
                owner, target = row["Class"], row["ClassEnumOrPrimitiveType"]
                require(ids.get(owner, ("",))[0] == "class", f"{cid}: invalid owner")
                require(ids.get(target, ("",))[0] in ("class", "enumeration", "datatypes"),
                        f"{cid}: invalid range {target}")
                require(valid_bounds(row["MinMultiplicity"], row["MaxMultiplicity"]), f"{cid}: invalid bounds")
                owners[cid] = owner
                targets[cid] = target
                if cid in (owner + "_value", owner + "_currency"):
                    properties[cid] = row
    require(all(ids.get(p, ("",))[0] == "class" for p in parents), "invalid parent")
    for cid, members in choices.items():
        require(all(owners.get(member) == cid for member in members), f"{cid}: invalid choice ownership")
    del expanded
    expected = {cid: [] for cid in choices}
    for member, owner in owners.items():
        if owner in expected:
            expected[owner].append(member)
    require(expected == choices, "choice order or coverage mismatch")
    counts, seen = Counter(), set()
    last = 0
    explicit, implied_ids = set(), set()
    for fields in rows(directory / "crosswalk.tsv", CROSS, coverage["objects"]):
        _, _, _, kind, cid, filename, number, start, end, features, *extra = fields
        implied = kind == "Amount" and "currencyIdentifierSet" not in features.split("|")
        table = role(kind, implied)
        if kind == "Amount":
            check_amount(cid, implied, extra, ids, datatypes, properties, amounts[cid])
            (implied_ids if implied else explicit).add(cid)
        else:
            require(not any(extra), f"{cid}: unexpected Amount crosswalk")
        require(cid not in seen and cid.startswith(prefix(kind, implied)) and filename == table + ".tsv"
                and ids.get(cid) == (table, int(number)) and last + 1 == int(start) <= int(end) <= m["rows"]["annotations.tsv"]
                and (kind == "ChoiceComponent") == (cid in choices), f"{cid}: invalid crosswalk")
        last = int(end)
        seen.add(cid)
        counts[kind] += 1
    require(counts == coverage["classes"] == metaclasses and last == m["rows"]["annotations.tsv"],
            "class or annotation coverage mismatch")
    if amounts:
        require(coverage["disposition"]["Amount"] == AMOUNT_TABLES, "invalid Amount disposition")
    require(set(datatypes) - seen == {amount_datatype(cid) for cid in explicit},
            "unexpected generated Amount datatypes")
    require(set(targets) - seen == {cid + suffix for cid in explicit for suffix in ("_value", "_currency")},
            "unexpected generated Amount properties")
    require(coverage["amounts"] == dict(
        explicit=len(explicit), implied=len(implied_ids), named_datatypes=len(amounts),
        value_properties=len(explicit), currency_properties=len(explicit),
        explicit_references=sum(t in explicit for c, t in targets.items() if c in seen),
        implied_references=sum(t in implied_ids for c, t in targets.items() if c in seen)),
        "Amount coverage mismatch")
    log.info("validated %d objects, %d choices", len(seen), len(choices), extra={"phase": "validate"})
    return m


def validate(bundle_dir):
    directory = Path(bundle_dir)
    if not directory.is_dir():
        raise FileNotFoundError(str(directory))
    try:
        return check(directory)
    except (KeyError, TypeError, IndexError, csv.Error, FileNotFoundError) as exc:
        raise ValueError(f"invalid bundle: {exc}") from exc
