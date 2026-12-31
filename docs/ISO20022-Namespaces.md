# Namespace prefixes and CURIEs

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

| Prefix | Default namespace IRI | Used for |
| --- | --- | --- |
| `iso20022` | `http://iso20022.org/iso20022/` | Domain classes, properties and CodeSets |
| `iso20022cd` | `http://purl.org/iso20022/cd/` | Code individuals |
| `iso20022dt` | `http://purl.org/iso20022/dt/` | Named datatypes |
| `iso20022mm` | `http://purl.org/iso20022/mm/` | Record handles and annotation vocabulary |
| `xsd` | `http://www.w3.org/2001/XMLSchema#` | XML Schema datatypes |
| `rdf` | `http://www.w3.org/1999/02/22-rdf-syntax-ns#` | RDF vocabulary |
| `rdfs` | `http://www.w3.org/2000/01/rdf-schema#` | RDF Schema |
| `owl` | `http://www.w3.org/2002/07/owl#` | OWL vocabulary |

The last four bindings are reserved. The exporter rejects attempts to change them.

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
  --namespace-prefixes "$scratch/prefixes.json" -o "$bundle"
iso20022-tsv validate --bundle-dir "$bundle" --summary-format json > "$scratch/valid.json" || exit 1
python -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["namespace_prefixes"], indent=2))' < "$scratch/valid.json"
```

## Check the effective bindings

The validation report and `$bundle/manifest.json` both contain the merged
`namespace_prefixes` map. The manifest also records the keys supplied in the
JSON file under `namespace_prefix_overrides` and the binding version under
`namespace_prefix_version`. To change a binding, export to a new bundle and
validate it again.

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

**Validation leaves placeholders in the command even when you supplied JSON.**
In `uml2semantics_command_template`, replace every `<URL_HERE>` with the
corresponding value from `namespace_prefixes`. Keep the four reserved bindings.
Choose a separate `--ontology-iri` for `<ONTOLOGY_IRI_HERE>` to identify the
ontology itself. This option leaves the resource namespaces unchanged.

To apply all bindings automatically, keep the same ksh session and
[run the generated command](ISO20022.md#run-the-generated-command).
The walkthrough uses the current `$bundle` and writes `$bundle.ttl`.
