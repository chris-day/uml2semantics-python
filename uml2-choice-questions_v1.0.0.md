# UML2 choice questions

**Version 1.0.0** · 31 December 2026 · Decision brief · Proposed

**Recommendation.** Retain `owl:AllDisjointClasses` for mutually exclusive alternatives. Remove the choice class from its own disjoint set. For ISO 20022 property choices, distinguish which branch is present from how many times it occurs. Keep full-corpus OWL acceptance on hold until the converter passes both checks.

## Situation

ISO 20022 defines choices at two levels. Each answers a different question.

| Level | Question | Rule |
| --- | --- | --- |
| Repository model | How many alternatives must the modeller define? | At least one. The `ChoiceComponent` invariant is `messageElement->notEmpty()`. |
| XML message | Which elements may appear in one occurrence of the component? | A `ChoiceComponent` maps to `xs:choice`. A `MessageComponent` maps to `xs:sequence`. Each element retains its own occurrence bounds. |

The XML choice group defaults to one occurrence. A selected branch can repeat within its bounds. If a branch permits zero occurrences, the group can also match empty content. The containing element has its own multiplicity.

The exporter lists each choice's immediate property CURIEs in source order. This preserves the identity of two alternatives even when both have the same range. Separate Ecore `Xor` rules can cover subsets of ordinary components or message definitions. They retain their owner, members and definition as annotations without logical enforcement.

## Complication

UML2Semantics 0.9.31 implements the exclusive pattern documented in [Choice Patterns, section 3](docs/Choice-Patterns.md#L45-L77). For a choice class `Choice` and three alternative class expressions, the converter emits the equivalent of these OWL axioms.

```text
SubClassOf(Choice ObjectUnionOf(A B C))
DisjointClasses(Choice A B C)
```

The first axiom requires every instance of `Choice` to belong to an alternative. The second forbids every such membership. **The only possible interpretation of Choice is the empty set.** An ontology can remain consistent with an empty class, so successful Turtle generation can conceal the defect.

The draft 2.4.0 export contained 4,345 choice components and 11,969 alternatives. A real-corpus sample reproduced the contradiction on `ATMCommandParameters1Choice`. The full-corpus TSVs passed validation. Full-corpus OWL conversion was gated after the consumer fixture failed.

| Draft corpus finding | Choice components |
| --- | ---: |
| All alternatives have bounds of `1..1` | 3,626 |
| At least one alternative has other bounds | 719 |
| At least one alternative permits zero occurrences | 108 |
| At least one alternative can repeat | 647 |

The last two groups overlap. Counts use the supplied Ecore defaults for omitted bounds.

## Question

**Can UML2Semantics express exactly one selected alternative while preserving each property's occurrence bounds and keeping the choice class satisfiable?**

## Answer

Yes. Apply exclusion to the alternatives, then enforce the selected branch's bounds. The appropriate OWL pattern depends on what the alternatives represent.

### 1. For class alternatives, combine coverage and exclusion

```turtle
@prefix : <https://example.org/choice/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

:Choice a owl:Class ;
    rdfs:subClassOf [ a owl:Class ; owl:unionOf ( :A :B :C ) ] .

[] a owl:AllDisjointClasses ;
    owl:members ( :A :B :C ) .
```

The union requires at least one membership. Pairwise disjointness allows at most one. Together they give exactly one for every instance of `:Choice`.

Pairwise class disjointness applies **globally**. If alternatives may overlap elsewhere, scope the exclusion to the owning choice. Use `owl:disjointUnionOf` only when the choice is equivalent to the entire union, so every instance of any alternative must also belong to the choice.

### 2. For property alternatives, separate selection from counting

Disjointness between two exact-cardinality restrictions can miss invalid combinations. An individual with one value for property A and two distinct values for property B satisfies only the first “exactly one” restriction, even though both properties are present.

For `ATMCommandParameters1Choice`, the three source properties each have bounds of `1..1`. The following table gives the permitted counts for one occurrence.

| Selected branch | ATMRequiredGlobalStatus | ExpectedMessageFunction | RequiredConfigurationParameter |
| --- | ---: | ---: | ---: |
| Global status | 1 | 0 | 0 |
| Message function | 0 | 1 | 0 |
| Configuration parameter | 0 | 0 | 1 |

Model each row as a conjunction of restrictions and make the choice a subclass of their union. Each branch enforces its own bounds and sets every unselected property to zero. The rows already exclude one another, so this pattern needs no additional disjointness axiom.

For optional branches, allow empty content when the XML model permits it. If several branches permit zero values, their empty cases overlap. Making those branch expressions globally disjoint would incorrectly exclude the empty case.

### 3. Verify before releasing

1. Update the [choice specification](docs/Choice-Patterns.md) and [converter](src/uml2semantics/ontology_builder.py#L692-L733) together. Preserve inclusive behaviour. Use qualified cardinality predicates when counting fillers of a specified class or data range.
2. Extend the [consumer regression fixture](tools/iso20022-tsv/tests/test_consumer.py). Check satisfiability, all three valid ATM branches, mixed branches, missing values, optional and repeatable alternatives, nested choices, and distinct properties sharing a range.
3. Compare XML examples against XSD and check OWL entailments separately. Under OWL's open-world semantics, an absent assertion does not establish a count of zero. Use XSD for XML payload validation.
4. Resume full-corpus conversion with a verified converter revision. Confirm that every choice member resolves and inspect the resulting restrictions before accepting the ontology.

## Evidence

- [ISO 20022-1:2013, Metamodel](iso20022-Metamodel.doc), Annex B.2.8.2, B.2.8.9–10 and B.2.8.13 cover choice definitions, containment and cardinality.
- [ISO 20022-4:2013, XML Schema generation](iso20022-xml.doc), clauses 5.7.2.3–4 and 5.7.2.6 cover sequence, choice and element bounds.
- [W3C OWL 2 Direct Semantics, Table 5](https://www.w3.org/TR/owl2-direct-semantics/#Class_Expression_Axioms) defines subclass, disjointness and disjoint union. The [OWL 2 RDF mapping](https://www.w3.org/TR/owl2-mapping-to-rdf/) specifies their serialization.
- The [local acceptance record](tools/iso20022-tsv/README.md) identifies the tested revision, input baseline, deterministic exports and RDF sample.
