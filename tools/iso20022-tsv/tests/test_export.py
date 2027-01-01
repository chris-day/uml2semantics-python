import csv
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from iso20022_tsv import export, inspect, validate
from iso20022_tsv.contract import DEFAULTS, HEADERS, digest, prefixes
from iso20022_tsv.schema import REGISTRY, Schema

FIX = Path(__file__).parent / "fixtures"
E = FIX / "model.ecore"
X = FIX / "sample.xmi"
ISO = FIX / "currency.xml"
LAUNCHER = FIX.parents[1] / "bin" / "iso20022-tsv"
INPUT = ["--ecore", E, "--repository", X]


def cli(*args, code=0):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    r = subprocess.run([LAUNCHER, *args], env=env,
                       text=True, capture_output=True)
    assert r.returncode == code, r.stderr
    return r


def test_module_entry(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(FIX.parents[1] / "src"))
    version = subprocess.check_output([sys.executable, "-m", "iso20022_tsv", "--version"],
                                      cwd=tmp_path, env=env, text=True)
    assert version == cli("--version").stdout


def test_checkout_command(tmp_path):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PATH"] = str(LAUNCHER.parent) + os.pathsep + env["PATH"]
    result = subprocess.run(["iso20022-tsv", "inspect", *INPUT, "--summary-format", "json"],
                            cwd=tmp_path, env=env, check=True, text=True, capture_output=True)
    assert json.loads(result.stdout)["objects"] == 20


def test_default_prefixes(tmp_path):
    path = tmp_path / "default prefixes.json"
    result = cli("default-prefixes", "--output-file", path, "--summary-format", "json")
    assert json.loads(result.stdout)["output_file"] == str(path)
    assert json.loads(path.read_text(encoding="utf-8")) == DEFAULTS
    bundle = tmp_path / "bundle"
    cli("export", *INPUT, "--namespace-prefixes", path, "-o", bundle)
    assert validate(bundle)["namespace_prefixes"] == DEFAULTS


def test_default_prefixes_protects_output(tmp_path):
    path = tmp_path / "prefixes.json"
    cli("default-prefixes", "-o", path, "--log-file", path, code=1)
    assert not path.exists()
    path.write_text("user settings")
    cli("default-prefixes", "-o", path, code=3)
    assert path.read_text() == "user settings"
    cli("default-prefixes", "-o", tmp_path / "missing" / "prefixes.json", code=3)


def test_bundle_dir_overwrite(tmp_path):
    dest = tmp_path / "my bundle"
    args = ["export", *INPUT, "--bundle-dir", dest, "--summary-format", "json"]
    result = json.loads(cli(*args, "--overwrite").stdout)
    assert result["bundle_dir"] == str(dest)
    stale = dest / "stale" / "old.txt"
    stale.parent.mkdir()
    stale.write_text("old")
    cli(*args, code=3)
    cli(*args, "--overwrite", "--dry-run")
    assert stale.read_text() == "old"
    cli(*args, "--overwrite", "--iso4217", ISO)
    assert not stale.parent.exists()
    assert validate(dest)["coverage"]["enrichment"]["iso4217_mappings"] > 0
    assert list(tmp_path.iterdir()) == [dest]
    cli("export", *INPUT, "--output-dir", dest, code=2)


def test_overwrite_failed_export(tmp_path):
    dest = tmp_path / "bundle"
    old = export(E, X, dest)
    bad = tmp_path / "bad.xmi"
    bad.write_text(X.read_text().replace('type="Account"', 'type="absent.xmi#id"'))
    for flags in ([], ["--diagnostic"]):
        cli("export", "--ecore", E, "--repository", bad, "-o", dest, "--overwrite", *flags, code=1)
        assert validate(dest) == old


def test_overwrite_unsafe_destinations(tmp_path, monkeypatch):
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
    dest = tmp_path / "bundle"
    dest.mkdir()
    marker = dest / "input.json"
    marker.write_text("{}")
    link = tmp_path / "link"
    link.symlink_to(dest, target_is_directory=True)
    for path in (marker, link, Path.cwd()):
        with pytest.raises(ValueError, match="cannot overwrite"):
            export(E, X, path, overwrite=True)
    with pytest.raises(ValueError, match="protected path"):
        export(E, X, dest, namespace_prefixes=marker, overwrite=True)
    assert marker.read_text() == "{}" and link.is_symlink()


def test_overwrite_restores_bundle_on_publish_error(tmp_path, monkeypatch):
    dest = tmp_path / "bundle"
    old = export(E, X, dest)
    rename = Path.rename

    def fail_publish(self, target):
        if target == dest and self.parent.name.startswith(".iso-stage-"):
            raise OSError("publication failed")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", fail_publish)
    with pytest.raises(OSError, match="publication failed"):
        export(E, X, dest, overwrite=True)
    assert validate(dest) == old
    assert list(tmp_path.iterdir()) == [dest]


def test_golden(tmp_path):
    folder = tmp_path / "result"
    manifest = export(E, X, folder, iso4217=ISO)
    assert validate(folder) == manifest
    assert manifest["namespace_prefixes"] == DEFAULTS
    assert manifest["coverage"]["objects"] == 20
    assert manifest["coverage"]["reference_forms"] == dict(uri=1, path=1, id=10)
    for table in HEADERS:
        file = table + ".tsv"
        assert (folder / file).read_bytes() == (FIX / "expected" / file).read_bytes()
    relocated = tmp_path / X.name
    shutil.copy(X, relocated)
    assert export(E, relocated, tmp_path / "second", iso4217=ISO) == manifest
    with pytest.raises(FileExistsError):
        export(E, X, folder, dry_run=True)


def test_help_reference_and_workflow(tmp_path):
    help_text = cli("--help").stdout
    shared = {"--help", "--verbose", "--quiet", "--log-level", "--log-format",
              "--log-file", "--summary-format"}
    source = {"--ecore", "--repository", "--companion-resource", "--work-dir"}
    commands = {
        "inspect": source,
        "export": source | {"--bundle-dir", "--overwrite", "--iso4217", "--mx-repository",
                            "--namespace-prefixes", "--dry-run", "--diagnostic"},
        "validate": {"--bundle-dir"},
        "default-prefixes": {"--output-file"},
    }
    for command, options in commands.items():
        detail = cli(command, "--help").stdout
        flags = re.findall(r"^  (?:-\w, )?(--[a-z0-9-]+)", detail, re.MULTILINE)
        assert set(flags) == shared | options
        assert all(flag in help_text for flag in options | shared)
        assert "Exit codes" in detail
    assert "currencyIdentifierSet" in cli("export", "--help").stdout
    assert "Amount facets" in cli("validate", "--help").stdout
    prefix_help = cli("default-prefixes", "-h").stdout
    assert all(iri in prefix_help for iri in DEFAULTS.values())

    # Run the displayed ksh example with fixture data under the example filenames.
    for file, name in [(E, "ISO20022.ecore"), (X, "ISO20022_corpus_draft_v2.4.0.iso20022"),
                       (ISO, "ISO-4217.xml")]:
        shutil.copy(file, tmp_path / name)
    example = help_text.split("Examples (ksh, from the model directory)\n", 1)[1].split("\n\n", 1)[0]
    env = dict(os.environ, PATH=str(LAUNCHER.parent) + os.pathsep + os.environ["PATH"])
    subprocess.run(["ksh", "-ec", example], cwd=tmp_path, env=env, check=True, capture_output=True)
    assert validate(tmp_path / "bundle")["namespace_prefixes"] == DEFAULTS


def test_commands(tmp_path):
    assert "usage:" in cli(code=2).stderr
    assert cli("--version").stdout.strip() == "0.6.0"
    for cmd in ("export", "inspect", "validate", "default-prefixes"):
        assert "Example" in cli(cmd, "-h").stdout
        cli(cmd, code=2)
    for args in (("-q", "-v"), ("-v", "--log-level", "DEBUG"), ("-q", "--log-level", "INFO")):
        cli("inspect", *INPUT, *args, code=2)
    logfile = tmp_path / "log"
    r = cli("inspect", *INPUT, "-vv", "--log-format", "json", "--summary-format", "json",
            "--log-file", logfile)
    assert logfile.read_text() == r.stderr
    assert {json.loads(line)["level"] for line in r.stderr.splitlines()} >= {"DEBUG", "INFO"}
    assert json.loads(r.stdout)["scalar_children"] == 2
    assert not cli("inspect", *INPUT, "-q").stderr
    cli("inspect", *INPUT, "--log-file", tmp_path, code=3)
    cli("inspect", *INPUT, "--log-file", E, code=1)
    cli("inspect", "--repository", tmp_path / "missing", "--ecore", E, code=3)
    cli("export", *INPUT, "-o", tmp_path / "unused", "--dry-run")
    assert list(tmp_path.iterdir()) == [logfile]


@pytest.mark.skipif(not shutil.which("iso20022-tsv"), reason="no installed console script")
def test_entry():
    assert subprocess.check_output(["iso20022-tsv", "--version"], text=True).strip() == "0.6.0"


@pytest.mark.parametrize("change", [
    ("type=\"Account\"", 'type="missing"'), ('xmi:id="Person"', 'xmi:id="Party"'),
    ('type="Account"', 'type="Number"'), ('minOccurs="1"', 'minOccurs="3"'),
    ('name="Party"', 'other="x"'), ('name="Party"', 'registrationStatus="bogus"'),
    ('number currency', 'number debit'), ('i:Text', 'i:Alien'),
    ('<i:Repository', '<!DOCTYPE Repository><i:Repository'),
])
def test_source_errors(change, tmp_path):
    bad = tmp_path / "bad.xmi"
    bad.write_text(X.read_text().replace(*change))
    with pytest.raises(ValueError):
        export(E, bad, tmp_path / "bundle", work_dir=tmp_path)
    assert list(tmp_path.iterdir()) == [bad]


def test_diagnostic(tmp_path):
    bad, dest = tmp_path / "bad", tmp_path / "bundle"
    bad.write_text(X.read_text().replace('type="Account"', 'type="absent.xmi#id"'))
    cli("export", "--ecore", E, "--repository", bad, "-o", dest, "--diagnostic", code=1)
    assert json.loads((dest / "prefixes.json").read_text()) == DEFAULTS
    assert "absent.xmi#id" in (dest / "diagnostics.jsonl").read_text()
    for fmt in ("json", "text"):
        response = cli("validate", "--bundle-dir", dest, "--summary-format", fmt, code=1)
        assert "uml2semantics" not in response.stdout
        assert "incomplete" in response.stderr


@pytest.mark.parametrize("config", ['{"a":"urn:a","a":"urn:b"}', '[]', '{"rdf":"urn:a"}',
                                    '{"a:b":"urn:a"}', '{"a":"relative"}', '{"a":3}', '{"a":"http://"}'])
def test_namespaces(tmp_path, config):
    p = tmp_path / "prefixes"
    p.write_text(config)
    with pytest.raises(ValueError):
        export(E, X, tmp_path / "out", namespace_prefixes=p)


def test_collision(tmp_path):
    x = tmp_path / "collision"
    x.write_text(X.read_text().replace('xmi:id="gbp"', 'xmi:id="debit2"'))
    p = tmp_path / "config"
    p.write_text('{"iso20022cd":"https://example.org/", "iso20022":"https://example.org/d"}')
    x.write_text(x.read_text().replace("debit2", "ddebit"))
    with pytest.raises(ValueError, match="expanded"):
        export(E, x, tmp_path / "out", namespace_prefixes=p)


@pytest.mark.parametrize("filename,old,new", [
    ("prefixes.json", "http://iso20022.org/", "https://example.org/"),
    ("class.tsv", "debit|iso20022:credit", "debit|iso20022:number"),
    ("attribute.tsv", "\t1\t1\t", "\t2\t1\t"),
    ("attribute.tsv", "iso20022dt:Number", "iso20022dt:missing"),
    ("annotations.tsv", "feature_name", "feature_unknown"),
    ("class.tsv", "Curie", "ID"),
])
def test_tamper(tmp_path, filename, old, new):
    folder = tmp_path / "out"
    m = export(E, X, folder)
    file = folder / filename
    file.write_text(file.read_text().replace(old, new))
    with pytest.raises(ValueError, match="digest"):
        validate(folder)
    m["sha256"][filename] = digest(file)
    (folder / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(ValueError):
        validate(folder)


def test_missing_prefix_file(tmp_path):
    folder = tmp_path / "out"
    export(E, X, folder)
    (folder / "prefixes.json").unlink()
    result = cli("validate", "--bundle-dir", folder, code=1)
    assert "prefixes.json" in result.stderr
    assert "uml2semantics" not in result.stdout


def test_prefix_input_fingerprint(tmp_path):
    source = tmp_path / "custom.json"
    source.write_text('{"iso20022":"urn:example:"}')
    folder = tmp_path / "out"
    manifest = export(E, X, folder, namespace_prefixes=source)
    bundled = folder / "prefixes.json"
    bundled.write_text(source.read_text() + "\n")
    manifest["sha256"]["prefixes.json"] = digest(bundled)
    (folder / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="differs from supplied file"):
        validate(folder)


def test_interrupt(tmp_path, monkeypatch):
    from iso20022_tsv.cli import main
    def abort(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr("iso20022_tsv.Projection.run", abort)
    assert main(["export", *map(str, INPUT), "-o", str(tmp_path / "out"), "--work-dir", str(tmp_path)]) == 130
    assert not list(tmp_path.iterdir())


def test_companion(tmp_path):
    x, mx = tmp_path / "main", tmp_path / "extra.xmi"
    x.write_text(X.read_text().replace('type="Account"', 'type="extra.xmi#Account"'))
    shutil.copy(X, mx)
    assert inspect(E, x, [mx])["errors"] == 0
    assert export(E, x, tmp_path / "out", mx_repository=mx)["coverage"]["objects"] == 40
    with pytest.raises(ValueError, match="ambiguous"):
        export(E, x, tmp_path / "conflict", [mx], mx_repository=mx)
    mx.write_text(ISO.read_text().replace("EUR", "GBP"))
    with pytest.raises(ValueError, match="conflicting"):
        export(E, X, tmp_path / "conflict", iso4217=mx)


def test_other_concrete_types(tmp_path):
    schema = Schema(E)
    assert len(REGISTRY) == 85 and len(schema.abstract) == 18
    absent = set("Address Boolean BroadcastList ConvergenceDocumentation Conversation Day Decimal Duration "
                 "Encoding EndPointCategory ISO15022MessageSet IndustryMessageSet MessageInstance "
                 "MessageTransportSystem MessagingEndpoint MonthDay String Syntax SyntaxMessageScheme TransportMessage".split())
    resources = []
    for kind in sorted(absent - {"MessagingEndpoint"}):
        path = tmp_path / (kind + ".xmi")
        resources.append(path)
        child = '<endpoint objectIdentifier="example"/>' if kind == "MessageTransportSystem" else ""
        path.write_text(f'<i:{kind} xmlns:i="{schema.ns}" objectIdentifier="example">{child}</i:{kind}>')
    m = export(E, resources[0], tmp_path / "out", resources[1:])
    assert set(m["coverage"]["classes"]) == absent


@pytest.mark.parametrize("override", [False, True])
def test_rendered_command(tmp_path, override):
    import shlex
    from rdflib import Graph, Namespace, OWL, RDF, RDFS, XSD

    config = tmp_path / "map"
    mapping = {"iso20022": "https://example.org/payments/", "extra": "urn:extra:"} if override else {}
    folder = tmp_path / "route's examples"
    if override:
        config.write_bytes(json.dumps(mapping).encode() + b"\r\n")
    else:
        cli("default-prefixes", "-o", config)
    options = ["--namespace-prefixes", config] if override else []
    cli("export", *INPUT, "--iso4217", ISO, *options, "-o", folder)
    assert (folder / "prefixes.json").read_bytes() == config.read_bytes()
    config.unlink()
    text = cli("validate", "--bundle-dir", folder).stdout
    data = json.loads(cli("validate", "--bundle-dir", folder, "--summary-format", "json").stdout)
    template = data["uml2semantics_command_template"]
    assert template in text and data["namespace_prefixes"] == prefixes(mapping)
    args = shlex.split(template)
    for name, flag in zip(HEADERS, ("classes", "attributes", "enumerations", "enum-values", "datatypes",
                                    "annotation-properties", "annotations"), strict=True):
        assert args[args.index("--" + flag) + 1] == str(folder / (name + ".tsv"))
    assert "<URL_HERE>" not in template
    assert args[args.index("--prefixes") + 1] == ";".join(f"{k}={v}" for k, v in prefixes(mapping).items())
    result = subprocess.run(["ksh", "-c", template.replace("<ONTOLOGY_IRI_HERE>", "https://example.org/test")],
                            check=True, capture_output=True, text=True)
    assert "WARNING" not in result.stderr
    g = Graph().parse(str(folder) + ".ttl", format="turtle")
    ns = Namespace(data["namespace_prefixes"]["iso20022"])
    mm = Namespace(DEFAULTS["iso20022mm"])
    dt = Namespace(DEFAULTS["iso20022dt"])
    cd = Namespace(DEFAULTS["iso20022cd"])
    assert (ns.Route, RDF.type, OWL.Class) in g
    union, = g.objects(ns.Route, RDFS.subClassOf)
    members = list(g.items(g.value(union, OWL.unionOf)))
    assert [g.value(r, OWL.onProperty) for r in members] == [ns.debit, ns.credit]
    assert all((r, OWL.onClass, ns.Account) in g for r in members)
    assert int(g.value(members[0], OWL.cardinality)) == 1
    assert int(g.value(members[1], OWL.maxCardinality)) == 2
    assert (ns.Account, mm.feature_trace, ns.Party) in g
    assert (ns.Person, RDFS.subClassOf, ns.Party) in g
    assert (ns.number, RDFS.range, dt.Number) in g
    assert (dt.Number, RDF.type, RDFS.Datatype) in g and (None, XSD.maxLength, None) in g
    assert (cd.gbp, RDF.type, ns.Ccy) in g
    assert json.loads(str(g.value(cd.gbp, mm.feature_iso4217))) == ["GBP", "826", "2"]
    assert json.loads(str(g.value(mm.record_rule, mm.feature_ordered_impactedElements)))[1] == [
        "iso20022:number", "iso20022:currency"]
    assert (mm.record_other, mm.feature_ownerRecord, ns.Account) in g
    assert (mm.record_catalogue, mm.feature_ownerRecord, mm.record_root) in g
    assert json.loads(str(next(g.objects(None, mm.feature_value)))) == "iso20022:Route"


def test_chunked_annotation(tmp_path):
    x = tmp_path / "large.xmi"
    text = "abc" * 50000
    x.write_text(X.read_text().replace("0001", text))
    out = tmp_path / "bundle"
    export(E, x, out)
    with (out / "annotations.tsv").open(newline="") as file:
        parts = [json.loads(r["Value"]) for r in csv.DictReader(file, delimiter="\t")
                 if r["AnnotationProperty"].endswith("chunk_example")]
    assert len(parts) == parts[0][1]
    assert json.loads("".join(part[-1] for part in sorted(parts))) == [' a\tb\n"', text]


def test_schema_default(tmp_path):
    x = tmp_path / "datatype"
    x.write_text(f'<i:SchemaType xmlns:i="{Schema(E).ns}" name="anySimpleType"/>')
    export(E, x, tmp_path / "bundle")
    assert "xsd:anySimpleType" in (tmp_path / "bundle/datatypes.tsv").read_text()


def test_nested_choices_and_cycle(tmp_path):
    x = tmp_path / "nested"
    x.write_text(X.read_text()
                 .replace('type="Account"', 'type="Nested"')
                 .replace('</dataDictionary>', """
    <topLevelDictionaryEntry xsi:type="i:ChoiceComponent" xmi:id="Nested" name="Nested">
      <messageElement xsi:type="i:MessageAssociationEnd" xmi:id="next" type="Route" maxOccurs="4"/>
      <messageElement xsi:type="i:MessageAssociationEnd" xmi:id="last" type="Account"/>
    </topLevelDictionaryEntry></dataDictionary>"""))
    out = tmp_path / "bundle"
    export(E, x, out)
    assert "iso20022:next|iso20022:last" in (out / "class.tsv").read_text()
    assert "iso20022:Nested\t0\t4" not in (out / "attribute.tsv").read_text()
    assert "iso20022:next\tMessageAssociationEnd\tiso20022:Route\t0\t4" in (out / "attribute.tsv").read_text()


def test_log_alias_and_existing_destination(tmp_path):
    out = tmp_path / "bundle"
    export(E, X, out)
    alias = tmp_path / "alias"
    alias.hardlink_to(out / "class.tsv")
    cli("validate", "--bundle-dir", out, "--log-file", alias, "-v", code=1)
    cli("export", *INPUT, "-o", out, code=3)
    validate(out)
