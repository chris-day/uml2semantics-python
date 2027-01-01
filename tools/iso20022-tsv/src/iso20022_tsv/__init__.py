"""Public API. Paths may be strings or pathlib.Path objects."""
from contextlib import ExitStack, closing
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile

from .contract import CONSUMER, VERSION, HEADERS, REPORTS, digest, prefixes, read_json
from .index import Index
from .project import Projection
from .schema import AMOUNT_TABLES, Schema, role
from .validate import validate

log = logging.getLogger("iso20022-tsv")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def inventory(ix):
    return {**ix.stats, "classes": dict(ix.classes), "idless_classes": dict(ix.idless_classes), "features": dict(ix.features),
            "reference_forms": dict(ix.forms), "schema_classes": len(ix.schema.fields)}


def index(stack, work_dir, ecore, files, diagnostics):
    temp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=work_dir)))
    db = stack.enter_context(closing(sqlite3.connect(temp / "index.sqlite")))
    db.row_factory = sqlite3.Row
    schema = Schema(ecore)
    log.debug("schema %s, %d classes", schema.ns, len(schema.fields))
    return Index(db, schema, files, diagnostics)


def inspect(ecore, repository, companion_resource=(), work_dir=None):
    with ExitStack() as stack:
        errors = stack.enter_context(tempfile.TemporaryFile(mode="w+", encoding="utf8", dir=work_dir))
        ix = index(stack, work_dir, ecore, list(map(Path, [repository, *companion_resource])), errors)
        for _ in ix.rows():
            pass
        errors.seek(0)
        return inventory(ix) | {"diagnostic_samples": [json.loads(line) for _, line in zip(range(8), errors)]}


def _destination(dest, overwrite, inputs):
    try:
        original = dest.lstat()
    except FileNotFoundError:
        return None
    if not overwrite:
        raise FileExistsError(f"destination already exists: {dest} (use --overwrite to replace it)")
    if not stat.S_ISDIR(original.st_mode) or dest.is_mount():
        raise ValueError(f"cannot overwrite a file, symbolic link or mount point: {dest}")
    target = dest.resolve()
    for path in [Path.cwd(), Path.home(), *inputs]:
        if path.resolve().is_relative_to(target) or path.absolute().is_relative_to(target):
            raise ValueError(f"cannot overwrite {dest}: contains protected path {path}")
    return original


def _publish(directory, dest, original):
    if original is None:
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(str(dest))
        directory.rename(dest)
        return

    if not os.path.samestat(original, dest.lstat()):
        raise ValueError(f"destination changed during export: {dest}")
    # Keep the backup outside automatic staging cleanup so a failed restore is recoverable.
    backup = Path(tempfile.mkdtemp(dir=dest.parent, prefix=".iso-backup-"))
    previous = backup / "previous"
    try:
        dest.rename(previous)
        try:
            directory.rename(dest)
        except BaseException:
            previous.rename(dest)
            raise
    finally:
        if not previous.exists():
            backup.rmdir()
    shutil.rmtree(backup)


def export(ecore, repository, output_dir, companion_resource=(), work_dir=None, mx_repository=None,
           iso4217=None, namespace_prefixes=None, diagnostic=False, dry_run=False, overwrite=False):
    dest = Path(output_dir)
    files = list(map(Path, [repository, *companion_resource]))
    if mx_repository:
        files.append(Path(mx_repository))
    inputs = [Path(ecore), *files] + ([Path(iso4217)] if iso4217 else [])
    protected = inputs + [Path(p) for p in (namespace_prefixes, work_dir) if p]
    original = _destination(dest, overwrite, protected)
    roles = ["ecore", "repository", *(["companion"] * len(companion_resource))]
    roles += [name for name, value in (("mx", mx_repository), ("iso4217", iso4217)) if value]
    fingerprints = [{"role": k, "name": p.name, "sha256": digest(p)} for k, p in zip(roles, inputs, strict=True)]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".iso-stage-") as stage:
        directory = Path(stage) / "bundle"
        directory.mkdir()
        prefix_file = directory / "prefixes.json"
        overrides = {}
        if namespace_prefixes:
            source = Path(namespace_prefixes)
            shutil.copyfile(source, prefix_file)
            overrides = read_json(prefix_file)
            fingerprints.append(dict(role="prefixes", name=source.name, sha256=digest(prefix_file)))
        mapping = prefixes(overrides)
        if not namespace_prefixes:
            write_json(prefix_file, mapping)
        log.debug("namespace selection %s", mapping)
        with ExitStack() as stack:
            errors = stack.enter_context((directory / "diagnostics.jsonl").open("w", encoding="utf8"))
            ix = index(stack, work_dir, ecore, files, errors)
            mapper = Projection(stack, directory, ix, Path(iso4217) if iso4217 else None)
            mapper.run()
            coverage = inventory(ix)
            coverage.update(disposition={k: role(k) + ".tsv" for k in ix.classes},
                            feature_disposition="annotations.tsv by key or child ownerRecord and location",
                            xor_policy="preserved without logical enforcement",
                            enrichment=dict(mapper.extra))
        coverage["amounts"] = dict(mapper.amounts)
        if ix.amounts:
            coverage["disposition"]["Amount"] = {key: list(tables) for key, tables in AMOUNT_TABLES.items()}
        write_json(directory / "coverage.json", coverage)
        manifest = dict(version=VERSION, consumer=CONSUMER, inputs=fingerprints,
                        namespace_prefixes=mapping, namespace_prefix_version=VERSION,
                        namespace_prefix_overrides=list(overrides), coverage=coverage,
                        rows={k + ".tsv": v for k, v in mapper.counts.items()},
                        diagnostics=ix.stats["errors"],
                        status="incomplete" if ix.stats["errors"] else "complete")
        def save():
            manifest["sha256"] = {f: digest(directory / f) for f in [*manifest["rows"], *REPORTS]}
            write_json(directory / "manifest.json", manifest)
        save()
        if not ix.stats["errors"]:
            try:
                validate(directory)
            except ValueError as exc:
                if not diagnostic:
                    raise
                with (directory / "diagnostics.jsonl").open("a", encoding="utf8") as errors:
                    print(json.dumps({"problem": str(exc)}), file=errors)
                manifest.update(status="incomplete", diagnostics=1)
                save()
        if manifest["diagnostics"] and original is not None and diagnostic and not dry_run:
            raise ValueError("incomplete export: use a new bundle directory for diagnostics")
        if manifest["diagnostics"] and not diagnostic:
            raise ValueError(f"{manifest['diagnostics']} source errors")
        if not dry_run:
            _publish(directory, dest, original)
            log.info("published %s", dest, extra={"phase": "publish"})
        return manifest
