# ISO 20022 TSV exporter 0.6.0

See the [walkthrough](../../docs/ISO20022.md), [CLI](../../docs/ISO20022-CLI.md),
[namespace prefixes and CURIEs](../../docs/ISO20022-Namespaces.md),
[mapping](../../docs/ISO20022-Mapping.md) and [examples](../../docs/ISO20022-Examples.md).
The runtime uses the Python standard library. The tests also use pytest, RDFLib,
ksh and UML2Semantics from the surrounding project.

From the checkout root, activate the virtual environment with `. .venv/bin/activate`.
If `iso20022-tsv` is already installed, skip to the version check.
To install the executable in the active environment with pip, setuptools 68+
and wheel available, run

```ksh
python -m pip install --no-deps --no-build-isolation -e ./tools/iso20022-tsv
```

Without build tools, add the checkout launcher to your current ksh session.

```ksh
export PATH="$PWD/tools/iso20022-tsv/bin:$PATH"
```

Check which executable ksh will use and verify its version.

```ksh
whence iso20022-tsv
iso20022-tsv --version
iso20022-tsv --help
python -m pytest -q tools/iso20022-tsv/tests
ISO20022_MODELS=../ecore-fastmcp/models python -m pytest -q tools/iso20022-tsv/tests/test_corpus.py
```

The optional last command checks fingerprints before exporting the local draft twice.
The structural Ecore fixture retains classifiers and features from the baseline
metamodel with documentation and operations removed. The XMI and currency samples
are synthetic. The registry lists abstract status, direct bases and declared fields
for each EClass. The schema module assigns native roles and record fallback.

## Library API

Python imports use `iso20022_tsv` because Python identifiers cannot contain hyphens.
Install the package before running this example.

```python
from pathlib import Path
from iso20022_tsv import inspect, export, validate

fixtures = Path("tools/iso20022-tsv/tests/fixtures")
inputs = fixtures / "model.ecore", fixtures / "sample.xmi"
inventory = inspect(*inputs)
manifest = export(*inputs, "new-bundle", iso4217=fixtures / "currency.xml")
assert validate("new-bundle") == manifest
```

## Local acceptance record

The tested consumer was UML2Semantics 0.9.31 at
`1d7975d79e3b4011c88c27f3d230946fcdbb613e` on Ubuntu 26.04.1 with
Python 3.14.10. The [input fingerprints](tests/fixtures/baseline.json)
identify the draft 2.4.0 repository, Ecore model and ISO 4217 file.
The full bundle covers 496,896 objects across 47 classes, 2,429 scalar
children, 4,345 choices, 322 explicit XOR records and 534 ISO 4217 mappings.
There were no diagnostics. Repeat exports produced matching file hashes,
including manifest SHA-256
`75be389047c14ae791369d120e4bebe8460c8729eea9695691d9034ee5ab2888`.

| File | Data rows |
| --- | ---: |
| class.tsv | 292,512 |
| attribute.tsv | 150,640 |
| enumeration.tsv | 4,208 |
| enumerationIndividuals.tsv | 49,756 |
| datatypes.tsv | 356 |
| annotationProperties.tsv | 131 |
| annotations.tsv | 4,022,640 |

### Amounts in v0.6.0

The exporter projects 14 Amounts with explicit currencies as classes
with required value and currency properties. Each numeric value uses a
named restricted decimal datatype with the suffix `_SimpleType`. The
three implied Amounts are themselves named decimal datatypes.
See the [mapping guide](../../docs/ISO20022-Mapping.md#amounts-and-currency)
for the crosswalk and migration details.

An independent comparison with the source XML confirmed all 51 decimal
facets, 5,825 incoming references to classes, 746 incoming references to
datatypes and all 14 currency targets. The six `CurrencyAmount` constraints
retain their original owners. Compared with the v0.5.0 bundle, all
4,022,640 annotation rows match after substituting the three implied
Amount CURIEs.

## OWL API interoperability

Use a JDK and set `OWLAPI_CP` to the classpath for one OWL API distribution
with its dependencies, including Rio Turtle. Run once per version from the
checkout root. Supply a validated bundle and the Turtle generated from it
with the bundle's namespace bindings. The optional test needs enough heap
for the full ontology. The Python exporter itself has no Java dependency.

```ksh
bundle=/var/software/output/iso20022-tsv-v0.6.0
check=tools/iso20022-tsv/tests/interop
work=$(mktemp -d)
python "$check/expected.py" "$bundle" > "$work/expected.tsv"
javac -cp "$OWLAPI_CP" -d "$work" "$check/CheckAmounts.java"
java -Xmx36g -cp "$work:$OWLAPI_CP" CheckAmounts "$bundle.ttl" "$work/expected.tsv"
```

The check loads the whole ontology using `RioTurtleDocumentFormat`.
It rejects OWL API error datatypes and checks named decimal definitions,
facet values, property ranges and exact cardinalities against the TSVs.
Review the parser log for malformed lists as well.

The full strict conversion used the manifest prefixes and ontology IRI
`http://iso20022.example/ontology`. The 552,784,059-byte Turtle file from
this run had SHA-256
`2bad97906247abfc5b48ee2dce83af8782bcb166aaac7655bbd856b34f392a1b`.
Blank node identifiers may change between conversions.

OWL API 4.5.29 and 5.5.1 each loaded 5,769,637 axioms without malformed
list warnings or error datatypes. Both verified all 17 decimal definitions,
51 facets, 760 data property ranges, 5,839 object property ranges and 28
exact cardinalities. The ranges include the 14 value and 14 currency
properties as well as all 6,571 incoming references. These checks cover
parser interoperability and Amount structure. RDFLib still warns about
`xsd:anySimpleType` during conversion.

## Deferred exclusive choice check

For UML2Semantics 0.9.31, acceptance covers the structure of the generated
RDF. The intended membership of the exclusive choice disjoint list
is pending confirmation.
Use the graph for structural inspection only. The separate
[choice decision brief](../../uml2-choice-questions_v1.0.0.md) describes
the proposed correction.

Run `python -m pytest -rs tools/iso20022-tsv/tests/test_consumer.py`.
Both modes exercise conversion, warnings, annotations, ranges and union
restrictions. The inclusive control checks that no disjoint list is emitted.
Only the separate exclusive disjointness assertion is marked as skipped.

Conversion of the synthetic bundle with default and overridden namespaces
verified the emitted property restrictions, annotations and facets. An earlier
373-triple sample from the full draft reproduced the contradiction on
ATMCommandParameters1Choice with all three 1..1 restrictions present.
The sample also verified an Account trace, semantic markup, catalogue
ownership, a BIC pattern and GBP membership. The separate Ab Initio graph,
DML and XFR were unavailable for legacy comparison.
