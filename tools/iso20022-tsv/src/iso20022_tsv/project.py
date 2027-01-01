"""Projection and lossless source crosswalk."""
from collections import Counter
import csv
import json
import logging
import re

from .contract import FACETS, HEADERS
from .schema import BASE, OPAQUE, RANGES, amount_datatype, read_xml, role

log = logging.getLogger("iso20022-tsv")
CROSS = ("Resource Path XmiId EClass Curie Table Row FirstAnnotation LastAnnotation Features "
         "AmountDatatype DatatypeRow ValueRow CurrencyRow").split()


def currencies(file):
    result = {}
    if file:
        root = read_xml(file)
        for item in root.findall(".//CcyNtry"):
            token = item.findtext("Ccy")
            if not token:
                continue
            pair = (item.findtext("CcyNbr"), item.findtext("CcyMnrUnts"))
            if not re.fullmatch("[A-Z]{3}", token) or not re.fullmatch("[0-9]{3}", pair[0] or ""):
                raise ValueError(f"invalid ISO 4217 entry {token}")
            if result.setdefault(token, pair) != pair:
                raise ValueError(f"conflicting ISO 4217 entries for {token}")
        if not result:
            raise ValueError("empty ISO 4217 table")
    return result


def facets(attrs):
    values = []
    for name in FACETS.split():
        key = name[0].lower() + name[1:]
        value = attrs.get(key, "")
        if name in ("MinLength", "MaxLength") and "length" in attrs:
            value = attrs["length"]
        values.append(value)
    return values


def writer(stack, file, header):
    out = csv.writer(stack.enter_context(file.open("w", encoding="utf8", newline="")),
                     delimiter="\t", lineterminator="\r\n")
    out.writerow(header)
    return out.writerow


class Projection:
    def __init__(self, stack, directory, ix, iso):
        self.ix, self.iso = ix, currencies(iso)
        self.vocab = set()
        self.counts = Counter(dict.fromkeys(HEADERS, 0))
        self.writers = {k: writer(stack, directory / (k + ".tsv"), h.split()) for k, h in HEADERS.items()}
        self.cross = writer(stack, directory / "crosswalk.tsv", CROSS)
        self.extra = Counter()
        self.amounts = Counter(explicit=0, implied=0, named_datatypes=0, value_properties=0,
                               currency_properties=0, explicit_references=0, implied_references=0)
        self.parents = {}

    def emit(self, table, *values):
        self.writers[table](values)
        self.counts[table] += 1

    def annotate(self, cid, key, value, link=False):
        if not link:
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            # The consumer uses Python's default 131072-character CSV field limit.
            if len(value) > 120000:
                total = (len(value) + 49999) // 50000
                for i in range(total):
                    self.annotate(cid, "chunk_" + key, [i, total, value[i*50000:(i+1)*50000]])
                return
        prop = "iso20022mm:feature_" + key
        if key not in self.vocab:
            self.emit("annotationProperties", prop, key, "")
            self.vocab.add(key)
        self.emit("annotations", cid, prop, value, "", "" if link else "xsd:string")

    def enrich(self, cid, name):
        if not self.iso or name not in ("ActiveCurrencyCode", "ActiveOrHistoricCurrencyCode", "CurrencyCode"):
            return
        codes = {}
        for row in self.ix.db.execute("select cid,attrs from objects where parent=? and kind='Code'", (cid,)):
            token = json.loads(row["attrs"]).get("codeName")
            if token in codes and token in self.iso:
                raise ValueError(f"ambiguous currency {cid} {token}")
            codes[token] = row["cid"]
        for token, (number, minor) in sorted(self.iso.items()):
            code = codes.get(token)
            if not code:
                code = "iso20022cd:currency_" + cid.split(":")[1] + "_" + token
                self.emit("enumerationIndividuals", cid, code, token, "")
            self.annotate(code, "iso4217", [token, number, minor])
            self.extra["iso4217_mappings"] += 1

    def amount_rows(self, mode, cid, name, description, attrs, links):
        """Return the numeric datatype and row numbers for the source crosswalk."""
        self.amounts[mode] += 1
        self.amounts["named_datatypes"] += 1
        if mode == "implied":
            # The primary declaration already holds the decimal facets.
            return cid, self.counts["datatypes"], "", ""

        dt = amount_datatype(cid)
        self.emit("datatypes", dt, name + "_SimpleType", "xsd:decimal", description, *facets(attrs))
        self.emit("attribute", cid, cid + "_value", "value", dt, "1", "1", "", *facets({}))
        self.amounts["value_properties"] += 1
        value_row = self.counts["attribute"]
        currency_row = ""
        # Failed resolution in diagnostic mode leaves the currency row blank.
        for target in links["currencyIdentifierSet"]:
            self.emit("attribute", cid, cid + "_currency", "currency", target, "1", "1", "", *facets({}))
            self.amounts["currency_properties"] += 1
            currency_row = self.counts["attribute"]
        return dt, self.counts["datatypes"], value_row, currency_row

    def project(self, row, a, links):
        kind, cid, owner = row["kind"], row["cid"], row["parent"]
        mode = self.ix.amounts.get(cid)
        table = role(kind, implied=mode == "implied")
        amount_rows = ("", "", "", "")
        # Native columns consume single-valued scalar children like XML attributes.
        original = a
        a = {k: v[0] if isinstance(v, list) and len(v) == 1 and
             not self.ix.schema.fields[kind].get(k, {}).get("many") else v for k, v in a.items()}
        name = a.get("name") or kind
        description = a.get("definition", "")
        first = self.counts["annotations"] + 1

        def error(feature, problem):
            self.ix.error(row["resource"], cid, feature, problem)

        if kind in RANGES and any(isinstance(a.get(key), list) for key in ("minOccurs", "maxOccurs")):
            raise ValueError(f"{cid}: multiple multiplicity values")
        if table == "attribute":
            keys = RANGES[kind] + ("memberType", "xmlMemberType", "businessElementType")
            targets = list(dict.fromkeys(v for k in keys for v in links.get(k, [])))
            if len(targets) != 1 or not owner:
                error("range", "expected one range and a containing class")
            if len(targets) == 1 and targets[0] in self.ix.amounts:
                self.amounts[self.ix.amounts[targets[0]] + "_references"] += 1
            low, high = a.get("minOccurs", "0"), a.get("maxOccurs", "*")
            if not valid_bounds(low, high):
                error("minOccurs/maxOccurs", "invalid bounds")
            self.emit(table, owner, cid, name, targets[0] if targets else "", low, high, description, *facets(a))
        elif table == "datatypes":
            base = "decimal" if mode == "implied" else BASE[kind]
            if kind == "SchemaType":
                field = self.ix.schema.fields[kind]["kind"]
                default = field.get("defaultValueLiteral", self.ix.schema.enum_defaults.get(field["target"]))
                base = a.get("kind", default)
            if not base:
                error("kind", "missing SchemaType kind")
            self.emit(table, cid, name, "xsd:" + (base or ""), description, *facets(a))
        elif kind == "CodeSet":
            self.emit(table, cid, name, description)
            self.enrich(cid, name)
        elif kind == "Code":
            self.emit(table, owner, cid, a.get("codeName") or name, description)
        else:
            parents = list(dict.fromkeys(links.get("superType", []) + self.parents.get(cid, [])))
            choices = semantics = ""
            if kind == "ChoiceComponent":
                choices = "|".join(r[0] for r in self.ix.db.execute(
                    "select cid from objects where parent=? and feature='messageElement' order by seq", (cid,)))
                semantics = "exclusive"
                if not choices:
                    error("messageElement", "empty choice")
            if kind == "Xor" and not (owner and (links.get("impactedElements") or
                                                links.get("impactedMessageBuildingBlocks"))):
                error("impactedElements", "missing XOR owner or members")
            self.emit(table, cid, name, "|".join(parents), description, choices, semantics)
            if kind in OPAQUE:
                self.extra["opaque_ranges"] += 1
                self.annotate(cid, "rangePolicy", "opaque XML record")
        if mode:
            amount_rows = self.amount_rows(mode, cid, name, description, a, links)
        self.annotate(cid, "metaclass", kind)
        self.annotate(cid, "location", [row["resource"], row["path"], row["xid"]])
        if owner:
            self.annotate(cid, "ownerRecord", owner, True)
        for key, val in original.items():
            if key in links:
                for target in links[key]:
                    self.annotate(cid, key, target, True)
                self.annotate(cid, "ordered_" + key, [val, links[key]])
            else:
                self.annotate(cid, key, val)
        self.cross([row["resource"], row["path"], row["xid"], kind, cid, table + ".tsv",
                    self.counts[table], first, self.counts["annotations"], "|".join(a), *amount_rows])

    def run(self):
        log.info("projecting seven tables", extra={"phase": "project"})
        for row in self.ix.db.execute("select * from objects where kind='BusinessComponent' order by seq"):
            field = self.ix.schema.fields["BusinessComponent"].get("subType")
            raw = json.loads(row["attrs"]).get("subType", "")
            for token in (" ".join(raw) if isinstance(raw, list) else raw).split():
                child = self.ix.resolve(row, "subType", field, token, preview=True)
                if child:
                    self.parents.setdefault(child, []).append(row["cid"])
        for row, attrs, links in self.ix.rows():
            self.project(row, attrs, links)
            if row["seq"] % 100000 == 0:
                log.info("projected %d objects", row["seq"], extra={"phase": "project"})


def valid_bounds(low, high):
    return bool(re.fullmatch("[0-9]+", low) and
                (high == "*" or re.fullmatch("[0-9]+", high) and int(high) >= int(low)))
