# Mapping and coverage

[`iso20022-tsv export`](ISO20022-CLI.md) writes the seven tables below.

Each source object has a single declaration. The XML metamodel describes the
features to read. Only explicit domain generalizations become parent classes.

| File | Source and interpretation |
| --- | --- |
| `class.tsv` | BusinessComponent, MessageDefinition, MessageComponent, ChoiceComponent and Amount. Other objects without a native row become metamodel record classes. `superType` and inverse `subType` supply business parents. |
| `attribute.tsv` | Business and message attributes, association ends and building blocks use the containing class and resolved type. Amount adds a required decimal value with facets and a required currency property when the source names a currency range. |
| `enumeration.tsv` | CodeSet declarations, including traced and external sets. |
| `enumerationIndividuals.tsv` | Codes belong to the containing set. The token is `codeName` when supplied. The source label survives in annotations. |
| `datatypes.tsv` | Named XSD-based ranges and facets. Fixed length sets both length bounds. |
| `annotationProperties.tsv` | Declared vocabulary for source fields, locations, ordering and ownership. |
| `annotations.tsv` | Metaclass, location, owner, lexical values, resolved links, constraints, markup, catalogue relationships, versions, traces and enrichment. |

## Identity and references

The default bindings are versioned in the manifest.

| Prefix | Namespace | Role |
| --- | --- | --- |
| iso20022 | `http://iso20022.org/iso20022/` | Domain classes, properties and CodeSets |
| iso20022cd | `http://purl.org/iso20022/cd/` | Code individuals |
| iso20022dt | `http://purl.org/iso20022/dt/` | Named datatypes |
| iso20022mm | `http://purl.org/iso20022/mm/` | Record handles and annotation vocabulary |

The four standard bindings for XSD, RDF, RDFS and OWL are fixed. Additional
prefixes and overrides use absolute IRIs. Do not use commas or semicolons
inside the IRI because the converter splits on both. Changing a namespace
changes all expanded identities using it. See the [override example](ISO20022-Examples.md).

Safe primary XMI IDs retain their spelling. Other IDs use UTF-8 hex escaping.
Companion identifiers include the resource file name. Anonymous identifiers
hash the logical file name, parent, containment field and position. Moving a
resource leaves identities stable when the name and structure stay unchanged.
Names can repeat. Duplicate identifiers and expanded IRI collisions fail validation.

References use resource-local IDs, URI fragments or EMF paths such as
`//@dataDictionary/@topLevelDictionaryEntry.2`. Additional resources remain
distinct even if IDs match. MX input supplies explicit links and declarations.
It does not cause a join on similar names.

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
   `namespace_prefixes`, override keys and diagnostics.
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
