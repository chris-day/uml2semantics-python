import argparse
import json
import logging
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

from . import export, inspect, validate, log
from .contract import DEFAULTS, VERSION, command


class Formatter(logging.Formatter):
    def __init__(self, action, style):
        super().__init__()
        self.action, self.style_name = action, style

    def format(self, record):
        data = dict(timestamp=self.formatTime(record), level=record.levelname, command=self.action,
                    phase=getattr(record, "phase", self.action), message=record.getMessage())
        for key in ("resource", "object_id", "feature"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["traceback"] = self.formatException(record.exc_info)
        return json.dumps(data) if self.style_name == "json" else " ".join(data.values())


EXIT_CODES = """Exit codes
    0  Success
    1  Invalid data, configuration or bundle, including incomplete exports
    2  Invalid command or arguments
    3  File or runtime error, including an existing destination
  130  Interrupted"""


def option_section(title):
    """Reuse option definitions in command parsers and the top-level reference."""
    section = argparse.ArgumentParser(add_help=False, usage=argparse.SUPPRESS)
    return section, section.add_argument_group(title)


def parser():
    source, group = option_section("Source files (inspect and export)")
    group.add_argument("--ecore", type=Path, required=True, metavar="FILE",
                       help="Required. Local ISO 20022 Ecore metamodel.")
    group.add_argument("--repository", type=Path, required=True, metavar="FILE",
                       help="Required. Primary ISO 20022 repository (XMI).")
    group.add_argument("--companion-resource", type=Path, action="append", default=[], metavar="FILE",
                       help="Resolve references to another local XMI file. Repeat for each companion.")
    group.add_argument("--work-dir", type=Path, metavar="DIR",
                       help="Directory for the SQLite index (default: system temporary directory).")

    output, group = option_section("Export options (export only)")
    group.add_argument("--bundle-dir", "-o", type=Path, required=True, metavar="DIR",
                       help="Required. Destination directory. Use --overwrite if it already exists.")
    group.add_argument("--overwrite", action="store_true",
                       help="Replace the entire directory after a successful export, deleting all old contents. "
                            "Dry runs and incomplete exports leave it intact.")
    group.add_argument("--mx-repository", type=Path, metavar="FILE",
                       help="Index an MX repository to resolve explicit references.")
    group.add_argument("--iso4217", type=Path, metavar="FILE",
                       help="Enrich eligible currency CodeSets from ISO 4217 XML.")
    group.add_argument("--namespace-prefixes", type=Path, metavar="FILE",
                       help="Copy this UTF-8 JSON file into the bundle as prefixes.json. Omitted keys keep their defaults.")
    group.add_argument("--diagnostic", action="store_true",
                       help="On recoverable errors, publish an incomplete bundle to a new directory only and exit 1.")
    group.add_argument("--dry-run", action="store_true",
                       help="Stage and check the export without publishing, even with --diagnostic.")

    check, group = option_section("Validation (validate only)")
    group.add_argument("--bundle-dir", required=True, type=Path, metavar="DIR",
                       help="Required. Existing bundle with manifest.json, tables and reports.")

    bindings, group = option_section("Prefix file (default-prefixes only)")
    group.add_argument("-o", "--output-file", type=Path, required=True, metavar="FILE",
                       help="Required. New UTF-8 JSON file in an existing directory. Never overwritten.")

    common, group = option_section("Logging and summaries (all commands)")
    level = group.add_mutually_exclusive_group()
    level.add_argument("-v", "--verbose", action="count", help="Show INFO progress. Use -vv for DEBUG.")
    level.add_argument("-q", "--quiet", action="store_true", help="Log only errors and critical messages.")
    level.add_argument("--log-level", choices="DEBUG INFO WARNING ERROR CRITICAL".split(), metavar="LEVEL",
                       help="Choose DEBUG, INFO, WARNING (default), ERROR or CRITICAL instead of -v or -q.")
    group.add_argument("--log-format", choices=["text", "json"], default="text",
                       help="Logs on stderr (default: text). JSON writes one event per line.")
    group.add_argument("--log-file", type=Path, metavar="FILE",
                       help="Also append logs to a UTF-8 file separate from inputs and outputs.")
    group.add_argument("--summary-format", choices=["text", "json"], default="text",
                       help="Summary on stdout (default: text). JSON writes one document.")

    model = "--ecore ISO20022.ecore \\\n    --repository ISO20022_corpus_draft_v2.4.0.iso20022"
    examples = {
        "inspect": f"iso20022-tsv inspect {model}",
        "default-prefixes": "iso20022-tsv default-prefixes -o prefixes.json",
        "export": f"iso20022-tsv export {model} \\\n    --iso4217 ISO-4217.xml --namespace-prefixes prefixes.json --bundle-dir bundle -v",
        "validate": "iso20022-tsv validate --bundle-dir bundle --summary-format json",
    }
    notes = {
        "inspect": "Reports object, class, feature, ID and reference counts and up to eight\n"
                   "diagnostic samples. Supply referenced files locally. No bundle is written.",
        "default-prefixes": "No model files are needed. Pass the resulting file to export with\n"
                            "--namespace-prefixes. The xsd, rdf, rdfs and owl bindings are fixed.\n\n"
                            + "\n".join(f"  {key:<12} {iri}" for key, iri in DEFAULTS.items()),
        "export": "Strict mode publishes only after successful validation. The bundle contains\n"
                  "class.tsv, attribute.tsv, enumeration.tsv, enumerationIndividuals.tsv,\n"
                  "datatypes.tsv, annotationProperties.tsv, annotations.tsv, manifest.json,\n"
                  "coverage.json, crosswalk.tsv, diagnostics.jsonl and prefixes.json.\n"
                  "Without --namespace-prefixes, prefixes.json contains all built-in bindings.\n"
                  "Amounts use named decimal datatypes. Only Amounts with a currencyIdentifierSet\n"
                  "also generate a class with required value and currency properties.",
        "validate": "Checks hashes, rows, references, multiplicities, choices, Amount facets,\n"
                    "property ranges and crosswalk coverage. Success prints\n"
                    "a ksh command template with --prefixes filled from the verified bundle.\n"
                    "Set <ONTOLOGY_IRI_HERE> to the ontology IRI before running it.\n"
                    "Validation does not run UML2Semantics.",
    }
    root = argparse.ArgumentParser(
        prog="iso20022-tsv", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Inspect ISO 20022 repositories and prepare TSV bundles for UML2Semantics.\n"
                    "Use iso20022-tsv COMMAND --help for details. Put command options after COMMAND.")
    root.add_argument("--version", action="version", version=VERSION)
    sub = root.add_subparsers(title="Commands", dest="action", required=True, metavar="COMMAND")
    for action, description, sections in [
        ("inspect", "Check repository contents and references without exporting.", [source]),
        ("default-prefixes", "Write the eight default namespace bindings as JSON.", [bindings]),
        ("export", "Create a validated seven-table TSV bundle and audit reports.", [source, output]),
        ("validate", "Check a bundle and print a ksh conversion template.", [check]),
    ]:
        sub.add_parser(action, help=description, description=description, parents=[*sections, common],
                       formatter_class=argparse.RawDescriptionHelpFormatter,
                       epilog=f"{notes[action]}\n\nExample\n  {examples[action]}\n\n{EXIT_CODES}")
    workflow = "Examples (ksh, from the model directory)\n  " + "\n  ".join(examples.values())
    sections = (source, bindings, output, check, common)
    reference = [section.format_help().strip() for section in sections]
    root.epilog = "\n\n".join([workflow, *reference, EXIT_CODES])
    return root


def configure(args, options):
    level = args.log_level or ("ERROR" if args.quiet else "DEBUG" if (args.verbose or 0) > 1
                               else "INFO" if args.verbose else "WARNING")
    log.setLevel(level)
    log.propagate = False
    fmt = Formatter(args.action, args.log_format)
    handler = logging.StreamHandler()
    handler.setFormatter(fmt)
    log.addHandler(handler)
    if args.log_file:
        path = args.log_file.resolve()
        protected = [p for p in options.values() if isinstance(p, Path)] + options.get("companion_resource", [])
        if "bundle_dir" in options:
            protected.extend(options["bundle_dir"].glob("*"))
        if any(path.is_relative_to(p.resolve()) or (path.exists() and p.exists() and path.samefile(p))
               for p in protected if p != options.get("work_dir")):
            raise ValueError("log file aliases input or output")
        handler = logging.FileHandler(path, encoding="utf8")
        handler.setFormatter(fmt)
        log.addHandler(handler)


def main(argv=None):
    args = parser().parse_args(argv)
    start = time.monotonic()
    options = {k: v for k, v in vars(args).items() if k not in
               ("action", "quiet", "verbose", "summary_format") and not k.startswith("log_")}
    result = dict(command=args.action, status="ok")
    code = 0
    try:
        configure(args, options)
        if args.action == "default-prefixes":
            with args.output_file.open("x", encoding="utf-8") as output:
                json.dump(DEFAULTS, output, indent=2)
                output.write("\n")
            result.update(output_file=str(args.output_file))
        elif args.action == "inspect":
            result.update(inspect(**options))
            code = int(bool(result["errors"]))
        else:
            if args.action == "export":
                options["output_dir"] = options.pop("bundle_dir")
                m = export(**options)
            else:
                m = validate(**options)
            result.update(rows=m["rows"], objects=m["coverage"]["objects"], diagnostics=m["diagnostics"])
            code = int(bool(m["diagnostics"]))
            if args.action == "validate":
                result.update(bundle_dir=str(args.bundle_dir), namespace_prefixes=m["namespace_prefixes"],
                              uml2semantics_command_template=command(args.bundle_dir, m["namespace_prefixes"]))
            elif not args.dry_run:
                result.update(bundle_dir=str(args.bundle_dir))
        log.info("finished in %.2fs", time.monotonic() - start)
    except KeyboardInterrupt:
        code = 130
        log.critical("interrupted")
    except (ValueError, ET.ParseError, KeyError) as exc:
        code = 1
        log.critical("%s", exc)
    except Exception as exc:
        code = 3
        log.critical("%s", exc, exc_info=log.isEnabledFor(logging.DEBUG))
    finally:
        for handler in log.handlers[:]:
            handler.close()
            log.removeHandler(handler)
    if code:
        result["status"] = "incomplete" if result.get("bundle_dir") else "failed"
    if args.summary_format == "json":
        print(json.dumps(result, ensure_ascii=False))
    else:
        for k, v in result.items():
            print(v if k == "uml2semantics_command_template" else f"{k} = {v}")
    return code
