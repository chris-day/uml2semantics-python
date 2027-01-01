# Mapping and coverage

[`iso20022-tsv export`](ISO20022-CLI.md) writes the seven tables below.

Each source object has one primary row in the crosswalk. The XML metamodel describes the
features to read. Only explicit domain generalizations become parent classes.

| File | Source and interpretation |
| --- | --- |
| `class.tsv` | BusinessComponent, MessageDefinition, MessageComponent, ChoiceComponent and explicit-currency Amount. Other objects without a native row become metamodel record classes. `superType` and inverse `subType` supply business parents. |
| `attribute.tsv` | Business and message attributes, association ends and building blocks use the containing class and resolved type. An explicit-currency Amount adds required value and currency properties. |
| `enumeration.tsv` | CodeSet declarations, including traced and external sets. |
| `enumerationIndividuals.tsv` | Codes belong to the containing set. The token is `codeName` when supplied. The source label survives in annotations. |
| `datatypes.tsv` | Named XSD-based ranges and facets, including the decimal type for every Amount. Fixed length sets both length bounds. |
| `annotationProperties.tsv` | Declared vocabulary for source fields, locations, ordering and ownership. |
| `annotations.tsv` | Metaclass, location, owner, lexical values, resolved links, constraints, markup, catalogue relationships, versions, traces and enrichment. |

## Identity and references

See [namespace prefixes and CURIEs](ISO20022-Namespaces.md) for the default
bindings, JSON overrides and how each CURIE expands into an IRI.

Safe primary XMI IDs retain their spelling. Other IDs use UTF-8 hex escaping.
Companion identifiers include the resource file name. Anonymous identifiers
hash the logical file name, parent, containment field and position. Moving a
resource leaves identities stable when the name and structure stay unchanged.
Names can repeat. Duplicate identifiers and expanded IRI collisions fail validation.

References use resource-local IDs, URI fragments or EMF paths such as
`//@dataDictionary/@topLevelDictionaryEntry.2`. Additional resources remain
distinct even if IDs match. MX input supplies explicit links and declarations.
It does not cause a join on similar names.

## Amounts and currency

Starting with v0.6.0, the exporter uses the optional Ecore reference
`Amount.currencyIdentifierSet` to decide how to represent a monetary value.
The Amount name and the availability of ISO 4217 enrichment have no bearing
on this decision. An unresolved currency reference fails strict export.

| Source | Primary row for XMI ID `A` | Range of a property referring to `A` |
| --- | --- | --- |
| Currency supplied | Class `iso20022:A` | The class, via an OWL object property |
| Currency implied by context | Datatype `iso20022dt:A` | The named decimal, via an OWL data property |

An explicit Amount has two properties, each with multiplicity `1..1`.

- `iso20022:A_value` uses the named datatype `iso20022dt:A_SimpleType`.
- `iso20022:A_currency` uses the exact range resolved from `currencyIdentifierSet`.
  For example, draft 2.4.0 links `ActiveOrHistoricCurrencyAnd19DecimalAmount`
  to `ActiveCurrencyCode` despite the wording of the Amount name.

Both forms carry the inherited decimal bounds and precision in `datatypes.tsv`.
The value property has empty facet cells. UML2Semantics can then reuse the
named datatype in the property range and cardinality restriction. An implied
Amount has no wrapper class, value property or currency property.

The primary row retains the source annotations and owns the original
constraints. A rule such as `CurrencyAmount` can depend on the currency's
minor units. Preserving that rule as a record does not enforce it in OWL.

In `crosswalk.tsv`, follow `AmountDatatype` and `DatatypeRow` to the numeric
declaration. For explicit currencies, `ValueRow` and `CurrencyRow` point into
`attribute.tsv`. These columns are empty for implied currencies. The
`amounts` section in `coverage.json` and `manifest.json` under `coverage` reports source
counts, incoming property references and generated rows separately.
`disposition.Amount` lists the tables used by each form.

Regenerate older bundles before validating them with v0.6.0. Consumers
using implied Amount IRIs must switch from `iso20022:` to `iso20022dt:`
and read the decimal directly. See the [worked example](ISO20022-Examples.md#explicit-and-implied-currencies).

## Ranges and alternatives

The adapter resolves `simpleType`, `complexType`, `type` and inherited type
references. Missing instance bounds become `0` and `*`. Explicit values survive
in annotations. Text, String and IdentifierSet use string, Binary uses base64Binary,
Indicator and Boolean use boolean, and Decimal, Rate and Quantity use decimal.
Date, time, duration and partial dates use their corresponding XSD primitives.
SchemaType uses its Ecore kind, including the implicit first enum literal
when omitted. ExternalSchema and UserDefined follow an explicit opaque XML
policy. Their metamodel record handles serve as object ranges. Namespace and
processing instructions are preserved without asserting XML validation semantics.

Each ChoiceComponent lists immediate **property CURIEs** in order. The same
range may occur twice. Nested choices remain ranges of their own properties.
An explicit Xor stays a separate record with owner, definition and ordered
members, even for overlapping groups. No requiredness is inferred from text.
The seven tables preserve these rules without enforcing them.

The ISO 4217 table adds active tokens to ActiveCurrencyCode, CurrencyCode and
ActiveOrHistoricCurrencyCode. Existing tokens take precedence. The enrichment
annotation carries the alphabetic token, numeric string and minor units.
The active table alone cannot reconstruct withdrawn currencies.

## Audit a bundle

1. Check `manifest.json` for complete status, producer and consumer versions,
   input roles and SHA-256 fingerprints, row counts, digests, effective
   `namespace_prefixes`, override keys and diagnostics. The digest for [`prefixes.json`](ISO20022-Namespaces.md#check-the-effective-bindings)
   covers the supplied file or the generated defaults.
2. Compare `coverage.json` with inspection counts by class and feature.
   Containment is represented by the child's owner link and indexed path.
   Repository classes identify records and imply no subclass relationship to owners.
3. Find a source object in `crosswalk.tsv` by file, path or ID. Row numbers
   count data records from one, excluding headers. The annotation interval
   is inclusive. The Features column lists explicit non-containment keys.
4. Decode typed `xsd:string` preservation values as JSON. This retains empty
   strings, controls and literal text resembling CURIEs. Untyped references
   expand to IRIs. The `ordered_` fields carry original reference text and
   resolved targets so repeated values survive RDF set semantics.
   For large values, group `chunk_` annotations by subject and key. Each JSON
   triple contains a zero-based index, total count and text fragment. Join the
   fragments in order before decoding the original JSON.
5. Review `diagnostics.jsonl` for exceptions and their original targets.
   Follow the [CLI guide](ISO20022-CLI.md) before publishing.
