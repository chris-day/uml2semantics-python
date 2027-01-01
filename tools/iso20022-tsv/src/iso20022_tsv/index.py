"""Disk-backed resource index. Only the open XML ancestry is retained."""
from collections import Counter
from hashlib import sha256
import json
import logging
import re
import sqlite3
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from .schema import TYPE, XMI, prefix

log = logging.getLogger("iso20022-tsv")


def identity(resource, primary, kind, xid, parent, feature, pos):
    if not xid:
        local = "anon_" + sha256(json.dumps([resource, parent, feature, pos]).encode()).hexdigest()
    elif re.fullmatch(r"[A-Za-z0-9_.-]+", xid):
        local = xid
    else:
        local = "escaped_" + xid.encode().hex()
    if resource != primary:
        local = "resource_" + resource.encode().hex() + "_" + local
    return prefix(kind) + local


class Reader:
    def __init__(self, index, resource):
        self.index, self.resource = index, resource
        self.stack, self.namespaces = [], {}

    def start_ns(self, prefix, uri):
        self.namespaces.setdefault(prefix, []).append(uri)

    def end_ns(self, prefix):
        self.namespaces[prefix].pop()

    def doctype(self, *args):
        raise ValueError("DTD is forbidden")

    def start(self, tag, attrs):
        ix, schema = self.index, self.index.schema
        feature = tag.split("}")[-1]
        parent, path, pos = "", "/", 0
        if tag.startswith("{") and tag.split("}")[0][1:] != schema.ns:
            raise ValueError(f"{self.resource}: schema drift: {tag}")
        declared = attrs.pop(TYPE, "")
        if ":" in declared and self.namespaces.get(declared.split(":")[0], [None])[-1] != schema.ns:
            raise ValueError(f"{self.resource}: unknown type namespace {declared}")
        kind = declared.split(":")[-1]
        if self.stack:
            p = self.stack[-1]
            if not p["kind"]:
                raise ValueError("nested XML in scalar")
            parent = p["id"]
            field = schema.fields[p["kind"]].get(feature)
            if not field:
                raise ValueError(f"{self.resource} {parent}: schema drift: {feature}")
            pos = p["counts"][feature]
            p["counts"][feature] += 1
            if pos and not field["many"]:
                ix.error(self.resource, parent, feature, "repeated single feature")
            if not field["child"]:
                if field["reference"] and set(attrs) == {"href"}:
                    self.stack.append(dict(kind="", key=feature, text=[attrs["href"]]))
                elif not attrs and not field["reference"] and not declared:
                    self.stack.append(dict(kind="", key=feature, text=[]))
                    ix.stats["scalar_children"] += 1
                else:
                    raise ValueError(f"{parent}: unsupported child {feature}")
                return
            ix.features[p["kind"] + "." + feature] += 1
            path = p["path"] + "/@" + feature + (f".{pos}" if field["many"] else "")
            kind = kind or field["target"]
            if field["target"] not in schema.types.get(kind, ()):
                raise ValueError(f"{parent}: wrong containment type {feature}={kind}")
        else:
            kind = kind or feature
        if kind not in schema.fields or kind in schema.abstract:
            raise ValueError(f"{self.resource} {path}: schema drift: invalid EClass {kind}")
        xid = attrs.pop(XMI + "id", None)
        attrs.pop(XMI + "version", None)
        cid = identity(self.resource, ix.primary, kind, xid, parent, feature, pos)
        ix.stats["objects"] += 1
        ix.stats["explicit_ids" if xid else "idless"] += 1
        if not xid:
            ix.idless_classes[kind] += 1
        ix.classes[kind] += 1
        if ix.stats["objects"] % 100000 == 0:
            log.info("parsed %d objects", ix.stats["objects"], extra={"phase": "parse"})
        self.stack.append(dict(kind=kind, id=cid, key=feature, path=path, parent=parent,
                               pos=pos, xid=xid, counts=Counter(), attrs=attrs, seq=ix.stats["objects"]))

    def data(self, value):
        if not self.stack[-1]["kind"]:
            self.stack[-1]["text"].append(value)
        elif value.strip():
            raise ValueError(f"unexpected mixed content at {self.stack[-1]['id']}")

    def end(self, tag):
        item = self.stack.pop()
        kind = item["kind"]
        if not kind:
            attrs = self.stack[-1]["attrs"]
            key = item["key"]
            if key in attrs and not isinstance(attrs[key], list):
                raise ValueError(f"mixed scalar representations for {key}")
            attrs.setdefault(key, []).append("".join(item["text"]))
            return
        ix = self.index
        if kind == "Amount":
            # A currency reference may be an href child, only known at end-tag.
            # Finalise the ID before resolving forward references in pass two.
            if "currencyIdentifierSet" not in item["attrs"]:
                old = item["id"]
                item["id"] = prefix(kind, implied=True) + old.split(":", 1)[1]
                ix.db.execute("update objects set parent=? where parent=?", (item["id"], old))
                ix.amounts[item["id"]] = "implied"
            else:
                ix.amounts[item["id"]] = "explicit"
        for key, value in item["attrs"].items():
            f = ix.schema.fields[kind].get(key)
            if not f or f["child"]:
                ix.error(self.resource, item["id"], key, "schema drift: unknown or unsupported feature")
                continue
            values = value if isinstance(value, list) else [value]
            if f["reference"]:
                values = " ".join(values).split()
            if not f["many"] and len(values) != 1:
                ix.error(self.resource, item["id"], key, "invalid feature multiplicity")
            ix.features[kind + "." + key] += len(values)
            if f["target"] in ix.schema.enums and any(v not in ix.schema.enums[f["target"]] for v in values):
                ix.error(self.resource, item["id"], key, "unknown enum literal")
        try:
            ix.db.execute("insert into objects values(?,?,?,?,?,?,?,?,?)",
                          (item["seq"], self.resource, item["xid"], item["path"], item["id"],
                           kind, item["parent"], item["key"], json.dumps(item["attrs"], ensure_ascii=False)))
        except sqlite3.IntegrityError:
            ix.stats["duplicates"] += 1
            ix.error(self.resource, item["id"], item["key"], "duplicate ID or identity collision")


class Index:
    def __init__(self, db, schema, inputs, diagnostics):
        self.db, self.schema, self.diagnostics = db, schema, diagnostics
        self.primary = inputs[0].name
        self.resources = {p.name for p in inputs}
        if len(self.resources) != len(inputs):
            raise ValueError("ambiguous logical resource names")
        self.stats = Counter(objects=0, explicit_ids=0, idless=0, duplicates=0, scalar_children=0, errors=0)
        self.amounts = {}
        self.idless_classes = Counter()
        self.classes, self.features, self.forms = Counter(), Counter(), Counter()
        db.executescript("""
            pragma journal_mode=off;
            pragma synchronous=off;
            pragma cache_size=-65536;
            create table objects(seq integer primary key, resource, xid, path, cid unique,
                                 kind, parent, feature, attrs, unique(resource,xid), unique(resource,path));
            create index children on objects(parent,feature);
        """)
        for file in inputs:
            log.info("parsing %s", file.name, extra={"phase": "parse"})
            ET.parse(file, parser=ET.XMLParser(target=Reader(self, file.name)))
        db.commit()

    def error(self, resource, cid, key, problem, target=None):
        self.stats["errors"] += 1
        record = dict(resource=resource, object_id=cid, feature=key, problem=problem, target=target)
        print(json.dumps(record), file=self.diagnostics)
        if self.stats["errors"] <= 8:
            log.error("%s %s %s: %s", resource, cid, key, problem, extra=record)

    def resolve(self, source, key, field, token, preview=False):
        resource, sep, frag = token.partition("#")
        name = unquote(resource).removeprefix("./") if sep and resource else source["resource"]
        frag = unquote(frag if sep else resource)
        by_path = frag.startswith("/")
        if not preview:
            self.forms["path" if by_path else "uri" if sep else "id"] += 1
        column = "path" if by_path else "xid"
        target = self.db.execute(f"select cid,kind,parent from objects where resource=? and {column}=?",
                                 (name, frag)).fetchone()
        problem = None
        if not target:
            problem = "unresolved external" if name not in self.resources else "unresolved internal"
        elif field["target"] not in self.schema.types[target["kind"]]:
            problem = "wrong reference type"
        elif key.startswith("impacted") and target["parent"] != source["parent"]:
            problem = "wrong XOR member owner"
        elif field.get("eOpposite") and source["parent"]:
            owner_feature = field["eOpposite"].split("/")[-1]
            if (self.schema.fields[target["kind"]].get(owner_feature, {}).get("child")
                    and target["cid"] != source["parent"]):
                problem = "wrong containment owner"
        if problem:
            if not preview:
                self.error(source["resource"], source["cid"], key, problem, token)
            return None
        return target["cid"]

    def rows(self):
        for row in self.db.execute("select * from objects order by seq"):
            attrs, links = json.loads(row["attrs"]), {}
            for key, val in attrs.items():
                f = self.schema.fields[row["kind"]].get(key)
                if f and f["reference"] and not f["child"]:
                    tokens = (" ".join(val) if isinstance(val, list) else val).split()
                    links[key] = [v for t in tokens if (v := self.resolve(row, key, f, t))]
            yield row, attrs, links
        log.debug("reference forms %s", self.forms, extra={"phase": "resolve"})
