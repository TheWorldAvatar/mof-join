#!/usr/bin/env python3
"""Generate the reviewed mappings and ontology from a small explicit vocabulary."""

from pathlib import Path

B = Path(__file__).resolve().parents[1] / "base"
NS = "https://www.theworldavatar.com/kg/ontomofs/"
classes = {
    "Decomposition": "One provider or computed assignment of node/linker roles, scoped to its input and method. Not a synthesis recipe or an identity proof.",
    "RepresentationProvenance": "A source assertion about the framework origin and coordinate origin of a representation. Experimental ancestry and optimized coordinates are different facts.",
    "SourceRelease": "A specific dataset snapshot with its recorded redistribution status.",
    "Method": "A source-scoped method label. Settings may be incomplete; a shared label alone is not protocol equivalence.",
    "PropertyKind": "A normalized property definition with its unit and semantic review status.",
    "CrystalMetadata": "One crystal metadata assertion preserved from a source record.",
    "Framework": "An accepted framework grouping identified by one persistent numerical ID. Distinct source records, coordinate models and observations retain their own identities and context.",
    "SourceRecord": "An accepted entry in a particular source. Several records may describe one framework; some records have no coordinates of their own.",
    "StructuralRepresentation": "A retained coordinate representation. May have experimental, calculated or mixed provenance. Distinct from a source record or a sample.",
    "Observation": "One numerical assertion with source, property, method, units and assignment scope. A framework reference is not an exact sample or coordinate assignment.",
    "Unit": "A unit symbol preserved from the normalized database. The graph does not perform conversions implicitly.",
    "TopologyAssignment": "A usable topology claim with its source and method label, reported by the source or computed by MOFid on a retained structure; not necessarily a validated or uniform calculation. A MOFid run gives its single-node net (method ending :single-node) and, only where MOFid reports a different one, its all-node net (method ending :all-node); MOFid reports no all-node net when it equals the single-node net or failed.",
    "ChemicalAssertion": "A provider-reported or computed chemical identifier, SMILES fragment or annotation. Does not imply a complete validated decomposition.",
    "GeometryProfile": "Pore descriptors from the same source row or explicitly identified reference input and method, with representation when known. Conflicting values are omitted, not averaged.",
    "Isotherm": "An adsorption curve, which may be measured, simulated or unresolved. Method records the evidence; source alone does not determine this.",
    "AdsorptionPoint": "One component/total point of an isotherm, with normalized values where conversion was supported.",
    "SynthesisProcedure": "One reported procedure; links may name several candidate products. Procedure count differs from framework count.",
    "StructureRelationship": "A typed relationship between representations with its original evidence. Similarity does not mean identity.",
}
classes["ReferenceClaim"] = (
    "A source identifier association with an explicit relation, confidence and method. Low-confidence and contains links do not imply framework identity."
)
# id, class, subject IRI suffix, SQL source, literal properties, object properties
specs = []


def add(i, cls, subject, sql, literals, objects=()):
    specs.append((i, cls, subject, sql, literals, objects))


def lit(*pairs):
    return [(p, c, t) for p, c, t in pairs]


add(
    "frameworks",
    "Framework",
    "framework/{framework_id}",
    "SELECT * FROM mofs_qa.frameworks",
    lit(
        ("ID", "framework_id", "long"),
        ("originCategory", "origin_category", "string"),
        ("experimentalEvidence", "experimental_evidence", "boolean"),
        ("hypotheticalEvidence", "hypothetical_evidence", "boolean"),
    ),
)
add(
    "names",
    None,
    "framework/{framework_id}",
    "SELECT * FROM mofs_qa.names",
    lit(("alias", "alias", "string")),
)
add(
    "original_names",
    None,
    "framework/{framework_id}",
    "SELECT framework_id,label FROM mofs.names",
    lit(("name", "label", "string")),
)
add(
    "identifiers",
    None,
    "framework/{framework_id}",
    "SELECT framework_id,key FROM mofs.identifiers",
    lit(("identifier", "key", "string")),
)
add(
    "elements",
    None,
    "framework/{framework_id}",
    "SELECT * FROM mofs_qa.elements",
    lit(("element", "element", "string")),
)
add(
    "entries",
    "SourceRecord",
    "record/{entity_id}",
    "SELECT * FROM mofs_qa.entries",
    lit(
        ("source", "source", "string"),
        ("nativeKey", "native_key", "string"),
        ("providerCollectionMember", "arc_provider_collection_member", "boolean"),
        ("assignmentScope", "assignment_scope", "string"),
    ),
    [("recordOf", "framework/{framework_id}")],
)
add(
    "representations",
    "StructuralRepresentation",
    "representation/{representation_id}",
    "SELECT * FROM mofs_qa.representations",
    lit(
        ("quality", "quality", "string"),
        ("hydrogenPolicy", "hydrogen_policy", "string"),
        ("dimensionStatus", "dimension_status", "string"),
        ("siteCount", "sites", "long"),
    ),
    [("representationOf", "framework/{framework_id}")],
)
add(
    "observations",
    "Observation",
    "observation/{observation_id}",
    "SELECT * FROM mofs_qa.base_observations",
    lit(
        ("observationId", "base_observation_id", "long"),
        ("observationKey", "observation_id", "string"),
        ("sourceRow", "record_id", "long"),
        ("property", "property", "string"),
        ("value", "value", "double"),
        ("unitSymbol", "unit", "string"),
        ("method", "method", "string"),
        ("source", "source", "string"),
        ("field", "field", "string"),
        ("status", "status", "string"),
        ("assignmentScope", "assignment_scope", "string"),
        ("evidenceKind", "evidence_kind", "string"),
        ("context", "context_json", "string"),
    ),
    [
        ("aboutFramework", "framework/{framework_id}"),
        ("reportedBy", "record/{entity_id}"),
        ("associatedRepresentation", "representation/{representation_id}"),
        ("unit", "unit/{unit_id}"),
    ],
)
base_observation = next(spec for spec in specs if spec[0] == "observations")
add(
    "recovered_observations",
    "Observation",
    "recoveredObservation/{observation_id}",
    "SELECT r.*,'recovered:'||observation_id AS observation_key,md5(source||':'||method) method_id,'csd-recovery-20261029' AS release_id FROM lenses.qa_recovered_observations r",
    [
        (p, "observation_key" if p == "observationKey" else c, t)
        for p, c, t in base_observation[4]
    ],
    [
        ("aboutFramework", "framework/{framework_id}"),
        ("unit", "unit/{unit_id}"),
        ("usedMethod", "method/{method_id}"),
        ("fromRelease", "release/{release_id}"),
        ("ofProperty", "property/{property}"),
    ],
)
add(
    "units",
    "Unit",
    "unit/{unit_id}",
    "SELECT * FROM mofs_qa.units",
    lit(("unitSymbol", "symbol", "string")),
)
add(
    "adsorption",
    None,
    "observation/{observation_id}",
    "SELECT * FROM mofs_qa.adsorption",
    lit(
        ("gas", "gas", "string"),
        ("temperatureK", "temperature_k", "double"),
        ("pressurePa", "pressure_pa", "double"),
        ("uptakeBasis", "uptake_basis", "string"),
        ("mixture", "mixture", "boolean"),
        ("chargeModel", "charge_model", "string"),
        ("scenario", "benchmark_scenario", "string"),
        ("calculationKey", "calculation_key", "string"),
        ("pressureRole", "pressure_role", "string"),
        ("basisEvidence", "basis_evidence", "string"),
        ("totalPressurePa", "total_pressure_pa", "double"),
        ("componentMoleFraction", "component_mole_fraction", "double"),
        ("interpretedContext", "interpreted_context", "string"),
    ),
)
add(
    "topologies",
    "TopologyAssignment",
    "topology/{claim_id}",
    "SELECT * FROM mofs_qa.topologies",
    lit(
        ("source", "source", "string"),
        ("topology", "topology", "string"),
        ("method", "method_key", "string"),
        ("methodComplete", "method_complete", "boolean"),
        ("assignmentScope", "assignment_scope", "string"),
    ),
    [("aboutFramework", "framework/{framework_id}"), ("reportedBy", "record/{entity_id}")],
)
add(
    "chemistry",
    "ChemicalAssertion",
    "claim/{claim_id}",
    "SELECT * FROM mofs_qa.chemistry",
    lit(
        ("namespace", "namespace", "string"),
        ("claimValue", "value", "string"),
        ("source", "source", "string"),
        ("status", "status", "string"),
        ("method", "method", "string"),
        ("assertionOrigin", "origin", "string"),
        ("smilesParses", "parses", "boolean"),
        ("rdkitSanitizes", "sanitizes", "boolean"),
    ),
    [
        ("aboutFramework", "framework/{framework_id}"),
        ("reportedBy", "record/{entity_id}"),
        ("partOfDecomposition", "decomposition/{decomposition_id}"),
        ("fragmentOfRepresentation", "representation/{representation_id}"),
    ],
)
add(
    "decompositions",
    "Decomposition",
    "decomposition/{decomposition_id}",
    "SELECT * FROM mofs_qa.decompositions",
    lit(("method", "method", "string"), ("source", "source", "string")),
    [
        ("aboutFramework", "framework/{framework_id}"),
        ("usesRepresentation", "representation/{representation_id}"),
    ],
)
add(
    "spacegroups",
    None,
    "record/{entity_id}",
    "SELECT DISTINCT c.entity_id,c.value FROM mofs_source_data.spacegroup_numbers c JOIN mofs.accepted_entries a USING(entity_id)",
    lit(("spaceGroupNumber", "value", "string")),
)
add(
    "geometry",
    "GeometryProfile",
    "geometry/{profile_id}",
    "SELECT * FROM mofs_qa.geometry",
    lit(
        ("profileId", "profile_id", "string"),
        ("sourceRow", "record_id", "long"),
        ("source", "source", "string"),
        ("nativeKey", "native_key", "string"),
        ("method", "method", "string"),
        ("pld", "pld", "double"),
        ("lcd", "lcd", "double"),
        ("lfpd", "lfpd", "double"),
        ("voidFraction", "void_fraction", "double"),
        ("surfaceArea", "surface_area", "double"),
        ("poreVolume", "pore_volume", "double"),
        ("ccdcMaximumPoreDiameter", "ccdc_max_pore_diameter", "double"),
    ),
    [("aboutFramework", "framework/{framework_id}"), ("reportedBy", "record/{entity_id}")],
)
add(
    "curves",
    "Isotherm",
    "isotherm/{id}",
    "SELECT * FROM mofs_qa.curves",
    lit(
        ("curveId", "id", "long"),
        ("pressureUnit", "pressure_unit", "string"),
        ("uptakeUnit", "uptake_unit", "string"),
        ("externalId", "external_id", "string"),
        ("source", "source", "string"),
        ("gas", "gas", "string"),
        ("temperatureK", "temperature_k", "double"),
        ("method", "method", "string"),
        ("uptakeBasis", "basis", "string"),
        ("doi", "doi", "string"),
        ("status", "status", "string"),
    ),
)
add(
    "curve_links",
    None,
    "isotherm/{isotherm_id}",
    "SELECT DISTINCT isotherm_id,framework_id FROM mofs_qa.curve_links",
    [],
    [("associatedFramework", "framework/{framework_id}")],
)
# Link nodes retain route/scope, even when the convenient associatedFramework shortcut is used.
add(
    "curve_evidence",
    None,
    "curveLink/{isotherm_id}/{framework_id}/{route}",
    "SELECT * FROM mofs_qa.curve_links",
    lit(("linkKind", "route", "string")),
    [("linkedCurve", "isotherm/{isotherm_id}"), ("aboutFramework", "framework/{framework_id}")],
)
add(
    "points",
    "AdsorptionPoint",
    "point/{point_id}",
    "SELECT * FROM mofs_qa.points",
    lit(
        ("pointId", "point_id", "string"),
        ("rawPressure", "pressure_raw", "double"),
        ("rawUptake", "uptake_raw", "double"),
        ("pressurePa", "pressure_pa", "double"),
        ("uptakeMmolG", "uptake_mmol_g", "double"),
        ("species", "species_key", "string"),
        ("composition", "composition", "double"),
        ("status", "status", "string"),
    ),
    [("pointOf", "isotherm/{isotherm_id}")],
)
add(
    "procedures",
    "SynthesisProcedure",
    "procedure/{record_id}",
    "SELECT * FROM mofs_qa.procedures",
    lit(
        ("procedureId", "record_id", "long"),
        ("source", "source", "string"),
        ("doi", "doi", "string"),
        ("productName", "product_name", "string"),
        ("method", "synthesis_method", "string"),
        ("solvents", "solvents", "string"),
        ("temperatureK", "temperature_k", "double"),
        ("durationH", "duration_h", "double"),
        ("yieldPercent", "yield_percent", "double"),
        ("context", "context_json", "string"),
    ),
)
add(
    "procedure_links",
    None,
    "procedure/{procedure_id}",
    "SELECT DISTINCT procedure_id,framework_id FROM mofs_qa.procedure_links",
    [],
    [("associatedFramework", "framework/{framework_id}")],
)
add(
    "procedure_evidence",
    None,
    "procedureLink/{procedure_id}/{framework_id}/{scope}",
    "SELECT * FROM mofs_qa.procedure_links",
    lit(("assignmentScope", "scope", "string")),
    [
        ("linkedProcedure", "procedure/{procedure_id}"),
        ("aboutFramework", "framework/{framework_id}"),
    ],
)
add(
    "relationships",
    "StructureRelationship",
    "relationship/{link_id}",
    "SELECT * FROM mofs_qa.relationships",
    lit(("linkKind", "relation", "string"), ("context", "evidence_json", "string")),
    [
        ("linksFrom", "representation/{left_representation}"),
        ("linksTo", "representation/{right_representation}"),
    ],
)
add(
    "crystal_metadata",
    "CrystalMetadata",
    "crystalClaim/{claim_id}",
    "SELECT * FROM mofs_qa.crystal_metadata",
    lit(
        ("source", "source", "string"),
        ("field", "field", "string"),
        ("claimValue", "value", "string"),
    ),
    [("aboutFramework", "framework/{framework_id}"), ("reportedBy", "record/{entity_id}")],
)
add(
    "methods",
    "Method",
    "method/{method_id}",
    "SELECT * FROM mofs_qa.methods",
    lit(("source", "source", "string"), ("method", "method", "string")),
)
add(
    "observation_methods",
    None,
    "observation/{observation_id}",
    "SELECT * FROM mofs_qa.observation_methods",
    [],
    [("usedMethod", "method/{method_id}")],
)
add(
    "property_kinds",
    "PropertyKind",
    "property/{property}",
    "SELECT * FROM mofs_qa.property_definitions",
    lit(
        ("property", "property", "string"),
        ("unitSymbol", "canonical_unit", "string"),
        ("semanticStatus", "semantic_status", "string"),
        ("contextRequirements", "context_requirements", "string"),
    ),
)
add(
    "observation_kind",
    None,
    "observation/{observation_id}",
    "SELECT observation_id,property FROM mofs_qa.base_observations",
    [],
    [("ofProperty", "property/{property}")],
)
add(
    "releases",
    "SourceRelease",
    "release/{release_id}",
    "SELECT * FROM mofs_qa.source_releases",
    lit(
        ("source", "source", "string"),
        ("snapshot", "snapshot", "string"),
        ("redistributionStatus", "redistribution_status", "string"),
    ),
)
add(
    "observation_releases",
    None,
    "observation/{observation_id}",
    "SELECT * FROM mofs_qa.observation_releases",
    [],
    [("fromRelease", "release/{release_id}")],
)
add(
    "representation_provenance",
    "RepresentationProvenance",
    "provenance/{provenance_id}",
    "SELECT * FROM mofs_qa.representation_provenance",
    lit(
        ("source", "source", "string"),
        ("nativeKey", "source_key", "string"),
        ("frameworkOrigin", "material_origin", "string"),
        ("representationOrigin", "representation_origin", "string"),
        ("context", "evidence", "string"),
    ),
    [("describesRepresentation", "representation/{representation_id}")],
)

add(
    "reference_claims",
    "ReferenceClaim",
    "referenceClaim/{claim_id}",
    "SELECT * FROM mofs_qa.reference_claims",
    lit(
        ("source", "source", "string"),
        ("subjectKey", "subject_id", "string"),
        ("targetRefcode", "target_refcode", "string"),
        ("targetScope", "target_scope", "string"),
        ("linkKind", "relation", "string"),
        ("confidence", "confidence", "string"),
        ("method", "method", "string"),
    ),
)
add(
    "curve_labels",
    None,
    "isotherm/{id}",
    "SELECT id,adsorbent_name,adsorbent_key,raw_category FROM mofs_qa.curves WHERE source='nist'",
    lit(
        ("adsorbentName", "adsorbent_name", "string"),
        ("adsorbentKey", "adsorbent_key", "string"),
        ("reportedCategory", "raw_category", "string"),
    ),
)
add(
    "procedure_flags",
    None,
    "procedure/{record_id}",
    "SELECT record_id,row_id,flags::text flags FROM mofs_qa.procedures",
    lit(("sourceRecordKey", "row_id", "string"), ("qualityFlags", "flags", "string")),
)
add(
    "point_normalization",
    None,
    "point/{point_id}",
    "SELECT point_id,normalization_rule FROM mofs_qa.points",
    lit(("normalizationRule", "normalization_rule", "string")),
)

add(
    "curve_reference_claims",
    None,
    "isotherm/{id}",
    "SELECT c.id,r.claim_id FROM mofs_qa.curves c JOIN mofs_qa.reference_claims r ON r.source='nist' AND r.subject_id=c.row_id WHERE c.source='nist'",
    [],
    [("hasReferenceClaim", "referenceClaim/{claim_id}")],
)
add(
    "procedure_reference_claims",
    None,
    "procedure/{record_id}",
    "SELECT p.record_id,r.claim_id FROM mofs_qa.procedures p JOIN mofs_qa.reference_claims r ON r.source=p.source AND r.subject_id=p.subject_id",
    [],
    [("hasReferenceClaim", "referenceClaim/{claim_id}")],
)
add(
    "procedure_variants",
    None,
    "procedure/{record_id}",
    "SELECT * FROM mofs_qa.procedure_variants",
    lit(("sourceVariant", "variant", "string")),
)
lines = [
    "[PrefixDeclaration]",
    f"m: {NS}",
    "rdf: http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "xsd: http://www.w3.org/2001/XMLSchema#",
    "",
    "[MappingDeclaration] @collection [[",
]
props = {}
objects = set()
for i, cls, subject, sql, ls, objs in specs:
    triples = []
    if cls:
        triples.append("a m:" + cls)
    for prop, col, typ in ls:
        triples.append(f'm:{prop} "{{{col}}}"^^xsd:{typ}')
        props[prop] = typ
    for prop, obj in objs:
        triples.append(f"m:{prop} <{NS}{obj}>")
        objects.add(prop)
    lines += [
        "mappingId " + i,
        "target <" + NS + subject + "> " + " ; ".join(triples) + " .",
        "source " + sql,
        "",
    ]
lines += ["]]"]
(B / "mapping.obda").write_text("\n".join(lines) + "\n")
import json

q = lambda s: json.dumps(s, ensure_ascii=False)
ttl = [
    f"@prefix : <{NS}> .",
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
    f'<{NS}curated> a owl:Ontology ; owl:versionInfo "framework-1" ; rdfs:comment "PostgreSQL release interface. No owl:sameAs, name keys, refcode-family identity, or mutually exclusive provenance classes are inferred." .',
]
for cls, desc in classes.items():
    ttl.append(f":{cls} a owl:Class ; rdfs:label {q(cls)} ; rdfs:comment {q(desc)} .")
comments = {
    "aboutFramework": "The framework associated with this assertion; inspect assignmentScope before treating it as a value for a specific structure or sample.",
    "associatedRepresentation": "Representation linked in the database. Does not independently prove that the calculation used exactly those coordinates.",
    "associatedFramework": "Reported or reference-associated framework. Inspect the separate link node for route or scope; not an exact sample identity.",
    "ID": "Persistent numerical ID in the released registry.",
    "experimentalEvidence": "At least one retained experimental-ancestry assertion. A computed structure of this framework is still computed.",
    "hypotheticalEvidence": "At least one hypothetical-ancestry assertion; may coexist with experimental evidence.",
    "alias": "Normalized name for discovery; many frameworks can share one alias.",
    "pld": "Pore-limiting diameter, angstrom. Geometry profile, not a preferred value for the framework.",
    "lcd": "Largest cavity diameter, angstrom.",
    "lfpd": "Largest free-path cavity diameter, angstrom.",
    "pressurePa": "Pressure in pascals; pressureRole distinguishes partial/total/unspecified where known.",
    "uptakeMmolG": "Normalized uptake in mmol/g, numerically mol/kg; basis must be checked separately.",
    "methodComplete": "False means the method label is not a fully specified reproducible protocol.",
    "unitSymbol": "Preserved normalized unit text. Probability, ordinal scale and physical units are not interchangeable.",
    "basisEvidence": "Whether uptake basis is explicitly reported or inferred from provider reporting.",
    "interpretedContext": "Verified condition interpretation with evidence; original source context is preserved separately.",
    "componentMoleFraction": "Reported gas partial pressure divided by total mixture pressure.",
    "totalPressurePa": "Total pressure of all reported gas components in pascals.",
    "sourceVariant": "The source table variant, such as SynMOF A, M or Me; variants are not assumed to be independent experiments.",
    "ID": "Numerical accepted framework grouping ID after reviewed release corrections.",
    "originCategory": "Combined provenance evidence for an accepted framework group; not a mutually exclusive experimental classification.",
    "inFramework": "Places a legacy material ID in its corrected framework group without changing its historical identifier.",
    "representationOf": "Associates a retained coordinate representation with its corrected framework group.",
    "subjectKey": "Original source key to which this reference claim applies.",
    "sourceRecordKey": "Stable extracted row key preserved from the source dataset.",
    "qualityFlags": "Source and interpretation flags retained for inspection; these do not automatically remove a procedure.",
    "hasReferenceClaim": "Points to an identifier claim with its confidence and relation; not an assertion of structural identity.",
    "confidence": "Recorded confidence of a reference association; low confidence is not an accepted framework link.",
    "normalizationRule": "Explicit rule used for normalized point values; raw values and units remain available.",
    "context": "Preserved JSON evidence. Structured graph properties expose selected fields; JSON is not a substitute for modeling additional questions.",
}
for prop, typ in sorted(props.items()):
    ttl.append(
        f":{prop} a owl:DatatypeProperty ; rdfs:range xsd:{typ} ; rdfs:label {q(prop)} ; rdfs:comment {q(comments.get(prop, 'Explicit database field; see the query contract and mapping for scope.'))} ."
    )
for prop in sorted(objects):
    ttl.append(
        f":{prop} a owl:ObjectProperty ; rdfs:label {q(prop)} ; rdfs:comment {q(comments.get(prop, 'Explicit database relationship; no equivalence is inferred.'))} ."
    )
(B / "ontology.ttl").write_text("\n".join(ttl) + "\n")
print("Generated", len(specs), "mappings and", len(classes), "classes.")
# These keys follow from source primary/unique keys and the interface joins.
# install.py verifies view uniqueness before these declarations are used.
keys = {
    "frameworks": ["framework_id"],
    "entries": ["entity_id"],
    "representations": ["representation_id"],
    "decompositions": ["decomposition_id"],
    "base_observations": ["observation_id"],
    "recovered_observations": ["observation_id"],
    "adsorption": ["observation_id"],
    "topologies": ["claim_id"],
    "framework_summary": ["framework_id"],
    "source_releases": ["release_id"],
    "observation_releases": ["observation_id", "release_id"],
    "points": ["point_id"],
    "chemistry": ["claim_id"],
    "names": ["framework_id", "alias"],
    "elements": ["framework_id", "element"],
}
# Every release an observation names is a listed release (install.py verifies it), so Ontop
# does not read all observations to list the releases.
references = {"observation_releases": ("release_id", "source_releases")}
lenses = {"relations": []}
mapping = (B / "mapping.obda").read_text()
for table, cols in keys.items():
    name = "qa_" + table
    lenses["relations"].append(
        dict(
            name=["lenses", name],
            type="BasicLens",
            baseRelation=["mofs_qa", table],
            uniqueConstraints={
                "added": [{"name": name + "_key", "determinants": cols}]
            },
            nonNullConstraints={"added": cols},
        )
    )
    if table in references:
        column, target = references[table]
        lenses["relations"][-1]["foreignKeys"] = {
            "added": [
                {
                    "name": name + "_" + target,
                    "from": [column],
                    "to": {"relation": ["lenses", "qa_" + target], "columns": [column]},
                }
            ]
        }
    mapping = mapping.replace(
        "FROM mofs_qa." + table + "\n", "FROM lenses." + name + "\n"
    )
(B / "mapping.obda").write_text(mapping)
(B / "lenses.json").write_text(json.dumps(lenses, indent=2) + "\n")
# OWL relations describe the roles without imposing false exclusivity or identity keys.
with (B / "ontology.ttl").open("a") as out:
    out.write(
        '\n:FrameworkAssertion a owl:Class ; rdfs:comment "An assertion associated with a framework; not automatically an exact sample-level fact." .\n'
    )
    out.write(
        ":SourceAssertion a owl:Class ; rdfs:subClassOf :FrameworkAssertion .\n:AssociationEvidence a owl:Class .\n"
    )
    for c in [
        "Observation",
        "TopologyAssignment",
        "ChemicalAssertion",
        "GeometryProfile",
        "CrystalMetadata",
    ]:
        out.write(f":{c} rdfs:subClassOf :SourceAssertion .\n")
    roles = {
        "partOfDecomposition": ("ChemicalAssertion", "Decomposition"),
        "fragmentOfRepresentation": ("ChemicalAssertion", "StructuralRepresentation"),
        "usesRepresentation": ("Decomposition", "StructuralRepresentation"),
        "describesRepresentation": (
            "RepresentationProvenance",
            "StructuralRepresentation",
        ),
        "recordOf": ("SourceRecord", "Framework"),
        "representationOf": ("StructuralRepresentation", "Framework"),
        "aboutFramework": ("FrameworkAssertion", "Framework"),
        "reportedBy": ("SourceAssertion", "SourceRecord"),
        "associatedRepresentation": ("Observation", "StructuralRepresentation"),
        "usedMethod": ("Observation", "Method"),
        "ofProperty": ("Observation", "PropertyKind"),
        "fromRelease": ("Observation", "SourceRelease"),
        "unit": ("Observation", "Unit"),
        "pointOf": ("AdsorptionPoint", "Isotherm"),
        "linksFrom": ("StructureRelationship", "StructuralRepresentation"),
        "linksTo": ("StructureRelationship", "StructuralRepresentation"),
        "linkedCurve": ("AssociationEvidence", "Isotherm"),
        "linkedProcedure": ("AssociationEvidence", "SynthesisProcedure"),
    }
    for p, (domain, range_) in roles.items():
        out.write(f":{p} rdfs:domain :{domain} ; rdfs:range :{range_} .\n")
    out.write(
        ":associatedFramework rdfs:range :Framework .\n:ID rdfs:domain :Framework .\n:alias rdfs:domain :Framework .\n"
    )
