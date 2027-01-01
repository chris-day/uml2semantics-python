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


def parser():
    root = argparse.ArgumentParser(prog="iso20022-tsv", description="Stream ISO 20022 models to TSV. "
                                   "Use -v for progress and --summary-format json for automation.",
                                   epilog="Example: iso20022-tsv validate --bundle-dir bundle")
    root.add_argument("--version", action="version", version=VERSION)
    sub = root.add_subparsers(dest="action", required=True)
    source = "--ecore ISO20022.ecore --repository model.xmi"
    for action, description, example in [
        ("export", "Publish a new seven-table bundle after strict validation.", source + " -o bundle"),
        ("inspect", "Report source inventory and diagnostics without publishing files.", source),
        ("validate", "Check an existing bundle and print a ksh converter template.", "--bundle-dir bundle"),
        ("default-prefixes", "Write the built-in namespace bindings as JSON for export --namespace-prefixes.",
         "-o prefixes.json"),
    ]:
        p = sub.add_parser(action, help=description, description=description,
                           epilog=f"Example: iso20022-tsv {action} {example}")
        if action == "default-prefixes":
            p.add_argument("-o", "--output-file", type=Path, required=True,
                           help="new JSON file in an existing directory (never overwritten)")
        elif action == "validate":
            p.add_argument("--bundle-dir", required=True, type=Path, help="existing bundle")
        else:
            p.add_argument("--ecore", required=True, type=Path, help="ISO 20022 metamodel")
            p.add_argument("--repository", required=True, type=Path, help="primary XMI resource")
            p.add_argument("--companion-resource", type=Path, action="append", default=[], help="additional XMI (repeatable)")
            p.add_argument("--work-dir", type=Path, help="SQLite scratch directory (system temporary directory)")
        if action == "export":
            p.add_argument("-o", "--output-dir", type=Path, required=True, help="unused destination")
            p.add_argument("--mx-repository", type=Path, help="additional MX XMI resource")
            p.add_argument("--iso4217", type=Path, help="optional currency XML table")
            p.add_argument("--namespace-prefixes", type=Path, help="JSON overrides for ISO namespaces")
            p.add_argument("--diagnostic", action="store_true", help="publish recoverable failures as incomplete")
            p.add_argument("--dry-run", action="store_true", help="check without publishing")
        group = p.add_mutually_exclusive_group()
        group.add_argument("-v", "--verbose", action="count", help="INFO, repeat for DEBUG")
        group.add_argument("-q", "--quiet", action="store_true", help="errors only")
        group.add_argument("--log-level", choices="DEBUG INFO WARNING ERROR CRITICAL".split(), help="default WARNING")
        p.add_argument("--log-format", choices=["text", "json"], default="text", help="stderr format (text)")
        p.add_argument("--log-file", type=Path, help="also append logs to file")
        p.add_argument("--summary-format", choices=["text", "json"], default="text", help="stdout format (text)")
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
            m = export(**options) if args.action == "export" else validate(**options)
            result.update(rows=m["rows"], objects=m["coverage"]["objects"], diagnostics=m["diagnostics"])
            code = int(bool(m["diagnostics"]))
            if args.action == "validate":
                result.update(bundle_dir=str(args.bundle_dir), namespace_prefixes=m["namespace_prefixes"],
                              uml2semantics_command_template=command(args.bundle_dir, m["namespace_prefixes"]))
            elif not args.dry_run:
                result.update(output_dir=str(args.output_dir))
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
        result["status"] = "incomplete" if result.get("output_dir") else "failed"
    if args.summary_format == "json":
        print(json.dumps(result, ensure_ascii=False))
    else:
        for k, v in result.items():
            print(v if k == "uml2semantics_command_template" else f"{k} = {v}")
    return code
