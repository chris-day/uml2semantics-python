# Worked examples

## Two routes to one account

Run the [fixture walkthrough](ISO20022.md) first. Inspect the leading columns
of the generated tables in the same ksh session.

```ksh
grep '^iso20022:Route' "$bundle/class.tsv"
awk -F '\t' 'BEGIN {OFS=FS} $1=="iso20022:Route" {print $1,$2,$3,$4,$5,$6}' "$bundle/attribute.tsv"
```

The class has empty ParentNames and Definition columns.

```text
Curie	Name	ParentNames	Definition	ChoiceOf	ChoiceSemantics
iso20022:Route	Route			iso20022:debit|iso20022:credit	exclusive
```

Both properties have the same range. Only debit has a positive minimum.

```text
Class	Curie	Name	ClassEnumOrPrimitiveType	MinMultiplicity	MaxMultiplicity
iso20022:Route	iso20022:debit	Debit	iso20022:Account	1	1
iso20022:Route	iso20022:credit	Credit	iso20022:Account	0	2
```

## Check the restrictions

With the prefixes from the generated Turtle, look for this shape
(blank node identifiers vary).

```turtle
iso20022:Route rdfs:subClassOf [ owl:unionOf ( _:debit _:credit ) ] .
_:debit a owl:Restriction ; owl:onProperty iso20022:debit ;
    owl:onClass iso20022:Account ; owl:cardinality "1"^^xsd:nonNegativeInteger .
_:credit a owl:Restriction ; owl:onProperty iso20022:credit ;
    owl:onClass iso20022:Account ; owl:minCardinality "0"^^xsd:nonNegativeInteger ;
    owl:maxCardinality "2"^^xsd:nonNegativeInteger .
```

In 0.9.31 the disjoint list also contains Route itself. Membership in Route
requires membership in the union while disjointness forbids membership in
either alternative. That makes Route empty. The intended disjoint list contains
only distinct alternatives. Even with corrected disjointness, OWL's open world
does not enforce the presence of asserted values in a message.

The fixture also has two Xor rules on Account. The property currency participates
in both. Inspect `feature_ordered_impactedElements` to see each group's order.
Account has no ChoiceOf cell content.

## Override one namespace

This example changes only `iso20022`. See [namespace prefixes and CURIEs](ISO20022-Namespaces.md)
for all default bindings and how to pass them to UML2Semantics.

```ksh
print -r -- '{"iso20022":"https://example.org/payments/"}' > "$scratch/prefixes.json"
iso20022-tsv export --ecore "$models/model.ecore" \
  --repository "$models/sample.xmi" --namespace-prefixes "$scratch/prefixes.json" \
  --bundle-dir "$scratch/payments"
iso20022-tsv validate --bundle-dir "$scratch/payments" --summary-format json
```

The TSV identifier remains `iso20022:Route`. The generated command includes the override and all remaining defaults. The converter
expands it to `https://example.org/payments/Route`.

## Local draft 2.4.0 corpus

This optional example assumes a sibling ecore-fastmcp checkout containing
the three model files. Start from the activated checkout in the walkthrough.
Allow space for the temporary index and staged bundle.

```ksh
local_models=../ecore-fastmcp/models
iso20022-tsv export -v --ecore "$local_models/ISO20022.ecore" \
  --repository "$local_models/ISO20022_corpus_draft_v2.4.0.iso20022" \
  --iso4217 "$local_models/ISO-4217.xml" --bundle-dir "$scratch/draft"
iso20022-tsv validate --bundle-dir "$scratch/draft"
```

Compare fingerprints before applying the reference totals of 496,896 objects,
2,429 scalar children, 4,345 choices and 322 explicit XOR rules. See
[mapping and coverage](ISO20022-Mapping.md) for the audit procedure.
