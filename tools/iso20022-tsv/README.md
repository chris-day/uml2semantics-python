# ISO 20022 TSV exporter 0.5.0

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

The tested consumer was the editable UML2Semantics 0.9.31 checkout at
`dab0c06659c89144ce9705ea2045085510f8bf65` on Ubuntu 26.04.1 with Python
3.14.10. The existing venv lacked setuptools and wheel, so acceptance used
the module invocation. No dependency changes were made.

The independently counted inventory and SHA-256 input fingerprints are in
[baseline.json](tests/fixtures/baseline.json). The full draft yielded 496,896
objects across 47 classes, 2,429 scalar children, 336 class/feature combinations,
636,744 resolved references, 4,345 choices and 322 explicit XOR records.
No duplicate IDs or unresolved references were reported. Ten XML types use
the opaque range policy. The 178 active currencies produced 534 mappings.
Spot checks included GBP 826, EUR 978 and JPY 392.

| File | Data rows |
| --- | ---: |
| class.tsv | 292,515 |
| attribute.tsv | 150,643 |
| enumeration.tsv | 4,208 |
| enumerationIndividuals.tsv | 49,756 |
| datatypes.tsv | 339 |
| annotationProperties.tsv | 131 |
| annotations.tsv | 4,022,640 |

Concurrent runs took 149.68 and 149.33 seconds with peak RSS of 307,544 and
305,652 KiB. Each temporary SQLite file measured 442,114,048 bytes during
projection. Staging used about 741 MiB per bundle. All output files compared
byte-for-byte equal, including manifest SHA-256
`149518b3a15c586c3e4de916ea58d3f0821078d967109a47a9e3cb25c1c431da`.

## Full-corpus RDF results

The validated seven-table bundle was converted with the unmodified 0.9.31
CLI using the manifest namespaces and the provisional ontology IRI
`https://example.org/iso20022/draft/2.4.0`. The run took 12 minutes 58 seconds
with peak RSS of 10,343,052 KiB. The 552,774,065-byte Turtle file had SHA-256
`b22e0663f4c5d6d0205c9dbd4fbedec9a293be993eeb670673cfb09f9c4a45be`.
This identifies one run. Blank node identifiers may vary across conversions.

Apache Jena 6.2.0 RIOT independently parsed 6,444,156 triples without
warnings. A local comparison of its N-Triples output against the source
tables verified the following.

- All class, enumeration, individual, datatype and annotation property
  declarations matched, including 509 parent links and 49,756 code memberships.
- All 150,643 properties had matching domains, ranges and restriction bounds.
  The comparison covered 515 facet values across 263 named types and 17 inline
  decimal ranges. It checked emitted predicates and values only. The converter
  uses unqualified cardinality predicates alongside `owl:onClass` or
  `owl:onDataRange`.
- All 11,969 alternative restrictions matched their owning choices in source
  order. No members were skipped. All 4,345 exclusive groups also contained
  the owning class in the disjoint list.
- All 4,022,640 annotation assertions matched after expanding CURIEs and
  comparing typed string values. These included 22,441 trace links and
  ordered membership records for all 322 explicit XOR groups.

The original conversion reported 35 apparent undeclared prefixes from
colons in 75 human-readable labels. After the converter's prefix validation
fix, the full bundle passed strict model validation. A separate strict CLI
conversion of the 75 affected classes preserved every label. Removing the
`iso20022mm` binding flagged only that missing prefix.

RDFLib also warned about `anySimpleType` in its XSD
vocabulary. The emitted base IRI was verified as
`http://www.w3.org/2001/XMLSchema#anySimpleType`.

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
verified the emitted property restrictions, annotations and facets. A
373-triple sample from the full draft reproduced the contradiction on
ATMCommandParameters1Choice with all three 1..1 restrictions present.
The sample also verified an Account trace, semantic markup, catalogue
ownership, a BIC pattern and GBP membership. The separate Ab Initio graph,
DML and XFR were unavailable for legacy comparison.
