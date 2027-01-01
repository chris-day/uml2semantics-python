# ISO 20022 CLI and troubleshooting

Run `iso20022-tsv --help` for the complete option reference, a ksh workflow
and exit codes. Use `-h` or `--help` after a command for its inputs, outputs
and example. Place command options, including logging flags, after the command.

```ksh
iso20022-tsv --version
iso20022-tsv --help
iso20022-tsv inspect --help
iso20022-tsv default-prefixes --help
iso20022-tsv export --help
iso20022-tsv validate --help
```

The help examples assume the model files are in the current directory.
See the [how-to](ISO20022.md) to run the workflow with the bundled fixture.

| Command | Required arguments | Result |
| --- | --- | --- |
| `default-prefixes` | `-o FILE` or `--output-file FILE` | [Save all eight built-in bindings](ISO20022-Namespaces.md#generate-a-default-prefix-file) as JSON in a new file. |
| `inspect` | `--ecore PATH --repository PATH` | EClass, feature, ID and reference counts plus diagnostic samples. Writes no bundle. |
| `export` | `--ecore PATH --repository PATH --bundle-dir DIR` | Write the TSVs, `prefixes.json` and reports. Use `-o DIR` as shorthand for `--bundle-dir DIR`. |
| `validate` | `--bundle-dir DIR` | Checks inventory, hashes, rows, joins, multiplicities, choices and [Amount mappings](ISO20022-Mapping.md#amounts-and-currency). Prints the effective map and converter command with `--prefixes` filled in. |

Both source commands accept repeated `--companion-resource PATH` and
`--work-dir DIR` for the temporary SQLite index. The default is the system
temporary directory. Paths refer to local files. Network references are never fetched.

## Export options

| Option | Effect |
| --- | --- |
| `--iso4217 PATH` | Enrich eligible CodeSets from a currency table. |
| `--mx-repository PATH` | Index a named MX XMI resource and resolve explicit links to it. |
| `--namespace-prefixes PATH` | Copy a UTF-8 JSON override file as `prefixes.json`. Omit this option to generate the defaults. See [default CURIE bindings and a complete example](ISO20022-Namespaces.md). |
| `--overwrite` | Replace the entire existing directory after successful validation. This deletes all its previous contents, including unrelated files. |
| `--dry-run` | Stage and check without publishing. Add `--overwrite` to check an existing destination without changing it. |
| `--diagnostic` | For recoverable errors, publish all seven tables, manifest, crosswalk, coverage and diagnostics with incomplete status and exit 1. Dry run suppresses publication. |

## Replace an existing bundle

Use `--bundle-dir` for both export and validation. The old export flag
`--output-dir` has been removed. The CLI summary field is now `bundle_dir`.
The Python API retains the `output_dir` keyword and accepts `overwrite=True`.

By default, export refuses an existing destination. Use a dedicated bundle
directory and keep inputs, logs and scratch files outside it. After running
the [fixture walkthrough](ISO20022.md#inspect-and-export), you can rebuild
the same bundle with the following commands.

```ksh
iso20022-tsv export --ecore "$models/model.ecore" \
  --repository "$models/sample.xmi" --iso4217 "$models/currency.xml" \
  --bundle-dir "$bundle" --overwrite
iso20022-tsv validate --bundle-dir "$bundle"
```

Export stages the replacement beside the destination, so allow space for both
bundles. An incomplete diagnostic export cannot replace an existing directory.
Choose a fresh path to retain diagnostics. The exporter refuses to overwrite
files, symbolic links, mount points and directories containing the working
directory, home directory, inputs or configured scratch directory.

## Automation

Use `--summary-format json` for one JSON document on stdout. The default is
`text`. Check the exit status before reading `uml2semantics_command_template`.
Logs go to stderr. `--log-file PATH` appends a UTF-8 copy, and must be separate
from inputs and bundle files. `--log-format json` selects one JSON event per
line with timestamp, level, command, phase and message. The default is `text`.

Choose one verbosity control. The default is WARNING. `-v` or `--verbose`
shows INFO progress, `-vv` adds DEBUG schema and resolver details, and
`-q` or `--quiet` limits output to errors. Alternatively set
`--log-level` to DEBUG, INFO, WARNING, ERROR or CRITICAL.

| Exit | Action |
| --- | --- |
| 0 | Use the summary and check the output paths. |
| 1 | Check source data, namespace configuration or bundle integrity. |
| 2 | Check arguments, including conflicting verbosity flags. |
| 3 | Check file permissions, available space, unused destination and log path. Use `-vv` for unexpected exceptions. |
| 130 | Interrupted. Staged files and temporary index are cleaned up. |

## Command not found

Activate the virtual environment and run `whence iso20022-tsv`. If the command is missing,
[install the executable or add the checkout launcher to PATH](ISO20022.md#prepare-the-checkout).

## Diagnose data failures

- For schema drift, check the namespace, inherited feature spelling, enum
  literal and concrete type against the supplied Ecore. Malformed XML, DTDs
  and unsupported structures can stop parsing before a diagnostic bundle exists.
- For an unresolved reference, find its resource, object ID, feature and lexical
  target in `diagnostics.jsonl`. Supply the companion by its referenced file name.
  Resolve duplicates within a resource and avoid reusing logical file names.
- For ownership errors, compare the containing class with each member's
  `Class` column. Check that a finite maximum is at least the minimum.
- For digest mismatches or an incomplete manifest, fix the source and export to
  a fresh path. Incomplete bundles are intended for diagnosis only.
