# Namespace prefixes and CURIEs

Run [`iso20022-tsv default-prefixes -o prefixes.json`](#generate-a-default-prefix-file) to save all eight built-in bindings.
Use `iso20022-tsv export --namespace-prefixes prefixes.json` to choose the
namespace IRIs for your model. Omit the option to use the defaults.

A CURIE is a compact identifier such as `iso20022:Route`. The exporter writes
that identifier to the TSV files. UML2Semantics expands it by joining the
namespace IRI for `iso20022` to the local name `Route`. With the default binding,
the result is `http://iso20022.org/iso20022/Route`.

**The exporter chooses the prefix for each kind of resource.** Overriding
`iso20022` changes the expanded identity of every resource that uses it.
Adding a key such as `payments` registers another binding and leaves generated
CURIEs such as `iso20022:Route` unchanged.

## Default bindings

The first four prefixes group ISO 20022 resources by role. Their IRIs are
exporter defaults and do not imply official ISO endorsement. The four W3C
bindings are reserved. The exporter rejects attempts to change them.

| Prefix | Default namespace IRI | Meaning and application |
| --- | --- | --- |
| `iso20022` | `http://iso20022.org/iso20022/` | Domain model. Business and message components, choices, message definitions, properties and CodeSets. |
| `iso20022cd` | `http://purl.org/iso20022/cd/` | Code values. Individual members of a CodeSet, including ISO 4217 currency codes. |
| `iso20022dt` | `http://purl.org/iso20022/dt/` | Named datatypes. Types with constraints such as length, pattern or numeric bounds. |
| `iso20022mm` | `http://purl.org/iso20022/mm/` | Metamodel. Repository records and annotation properties for source features, including ordered references and explicit XOR groups. |
| `xsd` | `http://www.w3.org/2001/XMLSchema#` | XML Schema. Primitive datatypes such as `xsd:string` and facets such as `xsd:minLength`. |
| `rdf` | `http://www.w3.org/1999/02/22-rdf-syntax-ns#` | Resource Description Framework. Type assertions and RDF lists. |
| `rdfs` | `http://www.w3.org/2000/01/rdf-schema#` | RDF Schema. Labels, subclass relationships, property domains and ranges. |
| `owl` | `http://www.w3.org/2002/07/owl#` | Web Ontology Language. Class and property declarations, restrictions, equivalence and disjointness. |

## Where prefixes appear in the seven TSV files

These examples come from the [bundled fixture](ISO20022.md#inspect-and-export).
Look up the CURIE in the indicated column. A display name can differ from the
source identifier used to construct the CURIE. For example, the CodeSet
labelled `ActiveCurrencyCode` has the identifier `iso20022:Ccy`.

| File | Example from the exported rows |
| --- | --- |
| `class.tsv` | `Curie` identifies a domain class such as `iso20022:Route` or a repository record such as `iso20022mm:record_root`. |
| `attribute.tsv` | The property `iso20022:number` on `iso20022:Account` has type `iso20022dt:Number`. The type column also accepts classes, CodeSets and primitives such as `xsd:decimal`. |
| `enumeration.tsv` | `Curie` declares the CodeSet `iso20022:Ccy`. |
| `enumerationIndividuals.tsv` | `Enumeration` points to `iso20022:Ccy` and `Curie` identifies a member such as `iso20022cd:currency_Ccy_EUR`. |
| `datatypes.tsv` | `Curie` declares `iso20022dt:Number` and `BaseDatatype` gives its underlying type, `xsd:string`. |
| `annotationProperties.tsv` | `Curie` declares annotation properties such as `iso20022mm:feature_ordered_impactedElements`. |
| `annotations.tsv` | `TargetCurie` identifies the annotated resource. For `iso20022mm:record_root`, the property `iso20022mm:feature_metaclass` has a value typed as `xsd:string`. |

## How the bindings appear in Turtle

UML2Semantics uses RDF, RDFS and OWL vocabulary to express the relationships
in the TSVs. This excerpt shows selected triples from the fixture with the
default bindings. Turtle uses `a` as shorthand for `rdf:type`.

```turtle
@prefix iso20022: <http://iso20022.org/iso20022/> .
@prefix iso20022cd: <http://purl.org/iso20022/cd/> .
@prefix iso20022dt: <http://purl.org/iso20022/dt/> .
@prefix iso20022mm: <http://purl.org/iso20022/mm/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .

iso20022:Route a owl:Class ;
    rdfs:label "Route" .

iso20022:Ccy a owl:Class ;
    rdfs:label "ActiveCurrencyCode" .

iso20022cd:currency_Ccy_EUR a iso20022:Ccy ;
    rdfs:label "EUR" .

iso20022:number a owl:DatatypeProperty ;
    rdfs:domain iso20022:Account ;
    rdfs:range iso20022dt:Number .

iso20022dt:Number a rdfs:Datatype ;
    owl:equivalentClass [
        a rdfs:Datatype ;
        owl:onDatatype xsd:string ;
        owl:withRestrictions ( [ xsd:minLength 4 ] [ xsd:maxLength 4 ] )
    ] .

iso20022mm:feature_ordered_impactedElements a owl:AnnotationProperty .
```

The currency example distinguishes a CodeSet from one of its members.
The account example shows why the prefix matters when two resources share a
label. `iso20022:number` is a property and `iso20022dt:Number` is its range.
Here the range accepts strings of exactly four characters, preserving leading
zeros in values such as `0001`.

## Generate a default prefix file

After [activating the environment](ISO20022.md#prepare-the-checkout), choose a
new file in an existing directory. No model files are needed.

```ksh
iso20022-tsv default-prefixes --output-file "$HOME/prefixes.json"
```

Use `-o` as the short form of `--output-file`. If the file already exists,
the command exits with code 3 and leaves it unchanged. Edit the four ISO 20022
bindings as needed and pass `--namespace-prefixes "$HOME/prefixes.json"` to
`iso20022-tsv export`. Leave the reserved bindings unchanged or omit them.

The generated UTF-8 file contains the following JSON.

```json
{
  "iso20022": "http://iso20022.org/iso20022/",
  "iso20022cd": "http://purl.org/iso20022/cd/",
  "iso20022dt": "http://purl.org/iso20022/dt/",
  "iso20022mm": "http://purl.org/iso20022/mm/",
  "xsd": "http://www.w3.org/2001/XMLSchema#",
  "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
  "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
  "owl": "http://www.w3.org/2002/07/owl#"
}
```

## Configure the exporter

Supply a UTF-8 JSON object with prefix names as keys, without a trailing colon.
Use absolute IRIs and include the final `/` or `#` where needed. The converter
adds no separator. Avoid commas and semicolons in IRIs because the converter
uses them to separate bindings. Omitted keys keep their defaults.
See [Override one namespace](ISO20022-Examples.md#override-one-namespace)
for a partial configuration.

Run this example from the checkout root after [activating the environment](ISO20022.md#prepare-the-checkout).
It uses the bundled fixture and a fresh temporary directory.

```ksh
models=tools/iso20022-tsv/tests/fixtures
scratch=$(mktemp -d)
bundle="$scratch/payments"
cat > "$scratch/prefixes.json" <<'JSON'
{
  "iso20022": "https://example.org/payments/",
  "iso20022cd": "https://example.org/payments/codes/",
  "iso20022dt": "https://example.org/payments/datatypes/",
  "iso20022mm": "https://example.org/payments/metamodel/"
}
JSON
iso20022-tsv export --ecore "$models/model.ecore" \
  --repository "$models/sample.xmi" --iso4217 "$models/currency.xml" \
  --namespace-prefixes "$scratch/prefixes.json" --bundle-dir "$bundle"
iso20022-tsv validate --bundle-dir "$bundle" --summary-format json > "$scratch/valid.json" || exit 1
python -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["namespace_prefixes"], indent=2))' < "$scratch/valid.json"
```

## Check the effective bindings

Every published bundle contains `prefixes.json`.

- With `--namespace-prefixes`, export copies your file byte for byte under
  that name. A partial file contains only the overrides you supplied.
- Without the option, export writes all eight built-in bindings, just like
  `iso20022-tsv default-prefixes`.

The validation report and `$bundle/manifest.json` contain the complete merged
`namespace_prefixes` map. The manifest records the supplied keys under
`namespace_prefix_overrides` and the binding version under `namespace_prefix_version`.
Validation checks the bundled file's SHA-256 digest and its agreement with
the manifest. You can move the bundle without keeping the original input file.
To change bindings or upgrade a bundle that predates `prefixes.json`, export
to a new directory and validate again.

To inspect an existing bundle without running the exporter again, set
`bundle` to its directory and read the manifest directly.

```ksh
python - "$bundle/manifest.json" <<'PYTHON'
import json
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(json.dumps(manifest["namespace_prefixes"], indent=2))
PYTHON
```

With the custom bindings above, the same fixture CURIEs expand as follows.

| Fixture CURIE | Expanded IRI with the example bindings |
| --- | --- |
| `iso20022:Route` | `https://example.org/payments/Route` |
| `iso20022cd:gbp` | `https://example.org/payments/codes/gbp` |
| `iso20022dt:Number` | `https://example.org/payments/datatypes/Number` |
| `iso20022mm:record_root` | `https://example.org/payments/metamodel/record_root` |
| `xsd:string` | `http://www.w3.org/2001/XMLSchema#string` |

## Pass the bindings to UML2Semantics

The exporter reads a JSON file through `--namespace-prefixes`. The converter
takes a single quoted `--prefixes` argument containing semicolon-separated
`prefix=IRI` pairs. For example, two bindings would look like this in ksh.

```text
--prefixes 'iso20022=https://example.org/payments/;iso20022cd=https://example.org/payments/codes/'
```

**Validation fills in every namespace IRI automatically.** Both the text
command and the JSON field `uml2semantics_command_template` include all
effective bindings, including defaults omitted from a partial file.
Replace only `<ONTOLOGY_IRI_HERE>` with the IRI identifying the ontology itself.

Keep the same ksh session and [run the generated command](ISO20022.md#run-the-generated-command).
The walkthrough uses the current `$bundle` and writes `$bundle.ttl`.
