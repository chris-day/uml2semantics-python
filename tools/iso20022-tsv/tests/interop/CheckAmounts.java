import java.io.File;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Set;
import java.util.TreeSet;

import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.formats.RioTurtleDocumentFormat;
import org.semanticweb.owlapi.io.FileDocumentSource;
import org.semanticweb.owlapi.model.*;
import org.semanticweb.owlapi.util.VersionInfo;

/** Optional integration check using the same Rio Turtle loader as Protege. */
public class CheckAmounts {
    private static String facet(String key, String value) {
        // Turtle decimal literals can acquire trailing zeros during parsing.
        return key + "=" + new BigDecimal(value).stripTrailingZeros().toPlainString();
    }

    private static int checkType(OWLOntology ontology, OWLDatatype type, String[] fields) {
        Set<OWLDatatypeDefinitionAxiom> definitions = ontology.getDatatypeDefinitions(type);
        if (definitions.size() != 1) {
            throw new AssertionError("Expected one definition of " + type + ", found " + definitions);
        }
        OWLDataRange range = definitions.iterator().next().getDataRange();
        if (!(range instanceof OWLDatatypeRestriction)) {
            throw new AssertionError("Expected restricted decimal for " + type + ", found " + range);
        }
        OWLDatatypeRestriction restriction = (OWLDatatypeRestriction) range;
        if (!restriction.getDatatype().getIRI().toString().equals("http://www.w3.org/2001/XMLSchema#decimal")) {
            throw new AssertionError(restriction);
        }
        Set<String> actual = new TreeSet<>(), expected = new TreeSet<>();
        for (OWLFacetRestriction f : restriction.getFacetRestrictions()) {
            actual.add(facet(f.getFacet().getIRI().getFragment(), f.getFacetValue().getLiteral()));
        }
        for (int i = 2; i < fields.length; i++) {
            String[] pair = fields[i].split("=", 2);
            expected.add(facet(pair[0], pair[1]));
        }
        if (!actual.equals(expected)) {
            throw new AssertionError(type + " expected " + expected + ", found " + actual);
        }
        return actual.size();
    }

    private static void checkAxiom(OWLOntology ontology, OWLAxiom axiom) {
        if (!ontology.containsAxiom(axiom)) {
            throw new AssertionError("Missing " + axiom);
        }
    }

    public static void main(String[] args) throws Exception {
        System.out.println(VersionInfo.getVersionInfo());
        OWLOntologyManager manager = OWLManager.createOWLOntologyManager();
        OWLDataFactory df = manager.getOWLDataFactory();
        OWLOntology ontology = manager.loadOntologyFromOntologyDocument(
            new FileDocumentSource(new File(args[0]), new RioTurtleDocumentFormat(), null));
        System.out.println("Loaded " + ontology.getAxiomCount() + " axioms");
        for (OWLDatatype type : ontology.getDatatypesInSignature()) {
            if (type.getIRI().toString().startsWith("http://org.semanticweb.owlapi/error#")) {
                throw new AssertionError(type);
            }
        }
        int types = 0, facets = 0, data = 0, objects = 0, required = 0;
        for (String line : Files.readAllLines(Paths.get(args[1]))) {
            String[] fields = line.split("\t", -1);
            IRI id = IRI.create(fields[1]);
            if (fields[0].equals("datatype")) {
                facets += checkType(ontology, df.getOWLDatatype(id), fields);
                types++;
                continue;
            }
            IRI target = IRI.create(fields[2]);
            OWLClassExpression exactlyOne;
            if (fields[0].equals("data")) {
                OWLDataProperty p = df.getOWLDataProperty(id);
                checkAxiom(ontology, df.getOWLDataPropertyRangeAxiom(p, df.getOWLDatatype(target)));
                exactlyOne = df.getOWLDataExactCardinality(1, p, df.getOWLDatatype(target));
                data++;
            } else {
                OWLObjectProperty p = df.getOWLObjectProperty(id);
                checkAxiom(ontology, df.getOWLObjectPropertyRangeAxiom(p, df.getOWLClass(target)));
                exactlyOne = df.getOWLObjectExactCardinality(1, p, df.getOWLClass(target));
                objects++;
            }
            // Only the generated value and currency properties have a fixed 1..1 contract.
            if (!fields[3].isEmpty()) {
                OWLClass owner = df.getOWLClass(IRI.create(fields[3]));
                checkAxiom(ontology, df.getOWLSubClassOfAxiom(owner, exactlyOne));
                required++;
            }
        }
        if (types == 0) {
            throw new AssertionError("No Amount datatypes checked");
        }
        System.out.printf("Verified %d datatypes, %d facets, %d data ranges, %d object ranges, "
                          + "%d exact cardinalities%n", types, facets, data, objects, required);
    }
}
