#!/usr/bin/env python3
"""Reviewed query contracts and paired SQL/SPARQL. Regenerate, do not edit outputs."""

import csv
from pathlib import Path

B = Path(__file__).resolve().parent / "competency"
P = "PREFIX m: <https://www.theworldavatar.com/kg/ontomofs/>\n"
Q = []


def add(qid, title, sql, rq, note):
    Q.append(dict(id=qid, title=title, note=note))
    (B / "queries" / f"{qid}.sql").write_text(sql + "\n")
    (B / "queries" / f"{qid}.rq").write_text(P + rq + "\n")


def named(alias, col="framework_id"):
    return f"{col} IN (SELECT framework_id FROM mofs_qa.names WHERE alias='{alias}')"


add(
    "G01",
    "UiO-66 PLD by source and method",
    f"SELECT source,method,count(*) n,avg(pld) mean,avg(pld*pld)-avg(pld)*avg(pld) variance FROM mofs_qa.geometry WHERE {named('uio-66')} AND pld>=0 GROUP BY source,method",
    'SELECT ?source ?method (COUNT(?v) AS ?n) (AVG(?v) AS ?mean) ((AVG(?v*?v)-AVG(?v)*AVG(?v)) AS ?variance) WHERE {?g a m:GeometryProfile;m:aboutFramework ?m;m:source ?source;m:method ?method;m:pld ?v. ?m m:alias "uio-66". FILTER(?v>=0)} GROUP BY ?source ?method',
    "All current sources; profiles, not unique structures. Exact normalized alias; no pooling of methods. Population variance.",
)
add(
    "G02",
    "Frameworks with experimental ancestry and Cu",
    "SELECT count(*) frameworks FROM mofs_qa.frameworks m WHERE experimental_evidence AND EXISTS(SELECT 1 FROM mofs_qa.elements e WHERE e.framework_id=m.framework_id AND element='Cu')",
    'SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m a m:Framework;m:experimentalEvidence true;m:element "Cu"}',
    "Persistent framework IDs, not six-letter refcode families. Includes mixed-ancestry groups with experimental evidence. Cu may occur anywhere in a retained representation; this is not a Cu-node-only count.",
)
add(
    "G03",
    "DUT-67 identifiers, sources, space groups and topology",
    f"SELECT DISTINCT s.source,s.field,s.value spacegroup FROM mofs_qa.crystal_metadata s WHERE {named('dut-67', 's.framework_id')}",
    'SELECT DISTINCT ?source ?field ?spacegroup WHERE {?m m:alias "dut-67". ?r a m:CrystalMetadata;m:aboutFramework ?m;m:source ?source;m:field ?field;m:claimValue ?spacegroup}',
    "Source-record claims. ask.py also returns identifiers, source coverage and method-labelled topology. Missing output means no mapped evidence, not proof of absence.",
)
add(
    "G04",
    "ZIF-8 topology claims",
    f"SELECT DISTINCT source,method_key method,topology FROM mofs_qa.topologies WHERE {named('zif-8')}",
    'SELECT DISTINCT ?source ?method ?topology WHERE {?m m:alias "zif-8". ?t a m:TopologyAssignment;m:aboutFramework ?m;m:source ?source;m:method ?method;m:topology ?topology}',
    "One alias may reach several frameworks. Provider topology claims are kept separate by method.",
)
add(
    "G05",
    "Experimental-evidence pcu frameworks by method",
    "SELECT t.source,t.method_key method,count(DISTINCT t.framework_id) frameworks FROM mofs_qa.topologies t JOIN mofs_qa.frameworks m USING(framework_id) WHERE m.experimental_evidence AND t.topology='pcu' GROUP BY t.source,t.method_key",
    'SELECT ?source ?method (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m m:experimentalEvidence true. ?t a m:TopologyAssignment;m:aboutFramework ?m;m:topology "pcu";m:source ?source;m:method ?method} GROUP BY ?source ?method',
    "No universal-method total: incomplete method specifications and multi-net strings remain separate.",
)
add(
    "G06",
    "Accessible surface area at least 2500 m2/g",
    "SELECT o.source,o.method,count(DISTINCT o.framework_id) frameworks FROM mofs_qa.observations o JOIN mofs_qa.frameworks m USING(framework_id) WHERE m.experimental_evidence AND o.source IN ('core2019','core2025') AND o.property='accessible_surface_area_gravimetric' AND o.unit='m^2/g' AND o.value>=2500 GROUP BY o.source,o.method",
    'SELECT ?source ?method (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m m:experimentalEvidence true. ?o a m:Observation;m:aboutFramework ?m;m:source ?source;m:method ?method;m:property "accessible_surface_area_gravimetric";m:unitSymbol "m^2/g";m:value ?v. FILTER(?source IN ("core2019","core2025") && ?v>=2500)} GROUP BY ?source ?method',
    "CoRE only, accessible area only, methods separate. No substitution with total surface area.",
)
add(
    "G07",
    "Experimental-evidence Zr nodes and carboxylate linkers",
    "SELECT count(DISTINCT n.framework_id) frameworks FROM mofs_qa.chemistry n JOIN mofs_qa.frameworks m USING(framework_id) WHERE experimental_evidence AND namespace='smiles:nodes' AND position('[Zr' in value)>0 AND EXISTS(SELECT 1 FROM mofs_qa.chemistry l WHERE l.decomposition_id=n.decomposition_id AND l.namespace='smiles:linkers' AND (position('C(=O)O' in l.value)>0 OR position('C(=O)[O-]' in l.value)>0))",
    'SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m m:experimentalEvidence true. ?n a m:ChemicalAssertion;m:aboutFramework ?m;m:partOfDecomposition ?d;m:namespace "smiles:nodes";m:claimValue ?node. ?l a m:ChemicalAssertion;m:partOfDecomposition ?d;m:namespace "smiles:linkers";m:claimValue ?linker. FILTER(CONTAINS(?node,"[Zr") && (CONTAINS(?linker,"C(=O)O") || CONTAINS(?linker,"C(=O)[O-]")))}',
    "Discovery heuristic on provider or computed SMILES within the same decomposition/input and method. RDKit sanitization is not an admission gate. Not a validated substructure or reference-decomposition census.",
)
add(
    "G08",
    "Reported water-stability labels 3 or 4",
    "SELECT source,method,count(DISTINCT framework_id) frameworks,count(*) observations FROM mofs_qa.observations WHERE property='water_stability_ordinal' AND unit='ordinal_class' AND value IN (3,4) GROUP BY source,method",
    'SELECT ?source ?method (COUNT(DISTINCT ?m) AS ?frameworks) (COUNT(DISTINCT ?o) AS ?observations) WHERE {?o a m:Observation;m:aboutFramework ?m;m:source ?source;m:method ?method;m:property "water_stability_ordinal";m:unitSymbol "ordinal_class";m:value ?v. FILTER(?v IN (3,4))} GROUP BY ?source ?method',
    "Reported ordinal labels, not ML probabilities. Label extraction and provider labels remain distinguishable.",
)
add(
    "G09",
    "Reported decomposition temperature above 400 C",
    "SELECT source,method,count(DISTINCT framework_id) frameworks,count(*) observations FROM mofs_qa.observations WHERE property='thermal_stability_observation' AND unit='K' AND value>673.15 GROUP BY source,method",
    'SELECT ?source ?method (COUNT(DISTINCT ?m) AS ?frameworks) (COUNT(DISTINCT ?o) AS ?observations) WHERE {?o a m:Observation;m:aboutFramework ?m;m:source ?source;m:method ?method;m:property "thermal_stability_observation";m:unitSymbol "K";m:value ?v. FILTER(?v>673.15)} GROUP BY ?source ?method',
    "673.15 K = 400 C. Literature-assigned observations; predictions excluded.",
)
add(
    "G10",
    "CSD/CoRE2025 PLD on shared framework groups",
    "SELECT g.framework_id id,g.source,g.method,avg(g.pld) mean,count(*) profiles FROM mofs_qa.geometry g WHERE g.source IN ('csd','core2025') AND g.pld>=0 AND EXISTS(SELECT 1 FROM mofs_qa.geometry h WHERE h.framework_id=g.framework_id AND h.source IN ('csd','core2025') AND h.source<>g.source AND h.pld>=0) GROUP BY g.framework_id,g.source,g.method",
    'SELECT ?id ?source ?method (AVG(?v) AS ?mean) (COUNT(?g) AS ?profiles) WHERE {{SELECT DISTINCT ?g ?m ?source ?method ?v WHERE {?g a m:GeometryProfile;m:aboutFramework ?m;m:source ?source;m:method ?method;m:pld ?v. ?h a m:GeometryProfile;m:aboutFramework ?m;m:source ?other;m:pld ?w. FILTER(?source IN ("csd","core2025") && ?other IN ("csd","core2025") && ?other!=?source && ?v>=0 && ?w>=0)}} ?m m:ID ?id} GROUP BY ?id ?source ?method',
    "Means within framework/source/method; comparison inputs, not proof of coordinate equality. Unlike historical exact-refcode pairing. Report method pairs separately.",
)
add(
    "G11",
    "Highest ordinary Boyd CO2 uptake at 0.15 bar / 298 K",
    "SELECT max(value) maximum_mmol_g FROM mofs_qa.adsorption WHERE benchmark_scenario='boyd_CO2_015bar_298K_default' AND unit='mmol/g'",
    'SELECT (MAX(?v) AS ?maximum_mmol_g) WHERE {?o a m:Observation;m:scenario "boyd_CO2_015bar_298K_default";m:unitSymbol "mmol/g";m:value ?v}',
    "Default calculation only. Absolute basis inferred from provider convention; REPEAT-charge and excess values are separate.",
)
add(
    "G12",
    "Linked NIST CO2 curves for DUT-67",
    f"SELECT count(DISTINCT c.id) curves,count(DISTINCT c.doi) papers FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id=c.id WHERE c.source='nist' AND c.gas='CO2' AND {named('dut-67', 'l.framework_id')}",
    'SELECT (COUNT(DISTINCT ?c) AS ?curves) (COUNT(DISTINCT ?doi) AS ?papers) WHERE {?m m:alias "dut-67". ?c a m:Isotherm;m:associatedFramework ?m;m:source "nist";m:gas ?gas. FILTER(?gas="CO2") OPTIONAL {?c m:doi ?doi}}',
    "Only retained, linked NIST curves; zero is not a claim about every NIST record or the literature.",
)
add(
    "G13",
    "Framework population by provenance evidence",
    "SELECT origin_category category,count(*) frameworks,sum(representations) representations FROM mofs_qa.framework_summary GROUP BY origin_category",
    "SELECT ?category (COUNT(DISTINCT ?m) AS ?frameworks) (COUNT(DISTINCT ?r) AS ?representations) WHERE {?m a m:Framework;m:originCategory ?category. ?r a m:StructuralRepresentation;m:representationOf ?m} GROUP BY ?category",
    "Accepted framework groups after reviewed corrections. Mixed and unresolved evidence remain visible; these are not measured samples.",
)
add(
    "G14",
    "Linked synthesis procedures for ZIF-8",
    f"SELECT DISTINCT p.record_id id,p.source,p.temperature_k,p.solvents,p.synthesis_method method FROM mofs_qa.procedures p JOIN mofs_qa.procedure_links l ON l.procedure_id=p.record_id WHERE {named('zif-8', 'l.framework_id')}",
    'SELECT DISTINCT ?id ?source ?temperature_k ?solvents ?method WHERE {?m m:alias "zif-8". ?p a m:SynthesisProcedure;m:associatedFramework ?m;m:procedureId ?id;m:source ?source. OPTIONAL {?p m:temperatureK ?temperature_k} OPTIONAL {?p m:solvents ?solvents} OPTIONAL {?p m:method ?method}}',
    "Framework-reference/product links; does not assert that every procedure made every associated coordinate representation.",
)
water = "(^|[^a-z0-9])(water|h2o)([^a-z0-9]|$)"
amide = "(^|[^a-z])(dmf|def|dma|dmac|nmp)([^a-z]|$)|formamide|acetamide|pyrrolidone"
add(
    "G15",
    "Park aqueous low-temperature procedures",
    f"SELECT count(DISTINCT record_id) procedures,count(DISTINCT doi) papers FROM mofs_qa.procedures WHERE source='park' AND temperature_k BETWEEN 293.15 AND 373.15 AND lower(solvents) ~ '{water}' AND NOT lower(solvents) ~ '{amide}'",
    f'SELECT (COUNT(DISTINCT ?p) AS ?procedures) (COUNT(DISTINCT ?doi) AS ?papers) WHERE {{?p a m:SynthesisProcedure;m:source "park";m:temperatureK ?t;m:solvents ?s. OPTIONAL {{?p m:doi ?doi}} FILTER(?t>=293.15 && ?t<=373.15 && REGEX(LCASE(?s),"{water}") && !REGEX(LCASE(?s),"{amide}"))}}',
    "20–100 C inclusive. Structured solvent fields only, not reagent names. Counts within the retained synthesis population.",
)
add(
    "G16",
    "Provider mixture uptake rankings by source and scenario",
    "SELECT a.source,a.benchmark_scenario scenario,m.origin_category provenance,count(DISTINCT a.framework_id) frameworks,max(a.value) maximum_mmol_g,count(DISTINCT a.framework_id) FILTER(WHERE a.value>=2) above_2 FROM mofs_qa.adsorption a JOIN mofs_qa.frameworks m USING(framework_id) WHERE a.benchmark_scenario IN ('boyd_CO2_N2_provider_mixture','arc_CO2_N2_post_comb_vsa_adsorption') AND a.unit='mmol/g' GROUP BY a.source,a.benchmark_scenario,m.origin_category",
    'SELECT ?source ?scenario ?provenance (COUNT(DISTINCT ?m) AS ?frameworks) (MAX(?v) AS ?maximum_mmol_g) (COUNT(DISTINCT ?high) AS ?above_2) WHERE {?o a m:Observation;m:aboutFramework ?m;m:source ?source;m:scenario ?scenario;m:unitSymbol "mmol/g";m:value ?v. ?m m:originCategory ?provenance. FILTER(?scenario IN ("boyd_CO2_N2_provider_mixture","arc_CO2_N2_post_comb_vsa_adsorption")) BIND(IF(?v>=2,?m,1/0) AS ?high)} GROUP BY ?source ?scenario ?provenance',
    "Separate provider scenarios and provenance categories; never pooled. ARC provider-selected members only, 298 K, CO2 partial pressure 0.15 bar, total pressure 0.9 bar, CO2:N2=1:5. Absolute basis inferred from particle-loading reporting. ask.py also returns winning framework IDs, source names and conditions. Medians are not supplied.",
)
add(
    "G17",
    "Readiness for measured/simulated CO2 comparison",
    "SELECT count(DISTINCT c.id) eligible_curves,count(DISTINCT l.framework_id) frameworks FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id=c.id WHERE c.source='nist' AND c.gas='CO2' AND c.method='source_reported_experiment' AND c.temperature_k BETWEEN 293 AND 303 AND c.basis IN ('absolute','excess') AND EXISTS(SELECT 1 FROM mofs_qa.adsorption a WHERE a.framework_id=l.framework_id AND a.source='arc' AND a.gas='CO2' AND a.temperature_k BETWEEN 293 AND 303 AND a.pressure_pa=15000 AND a.mixture=false AND a.uptake_basis=c.basis)",
    'SELECT (COUNT(DISTINCT ?c) AS ?eligible_curves) (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?c a m:Isotherm;m:associatedFramework ?m;m:source "nist";m:gas ?gas;m:method "source_reported_experiment";m:temperatureK ?t;m:uptakeBasis ?basis. FILTER(?gas="CO2" && ?t>=293 && ?t<=303 && ?basis IN ("absolute","excess")) FILTER EXISTS {?o a m:Observation;m:aboutFramework ?m;m:source "arc";m:gas "CO2";m:temperatureK ?st;m:pressurePa ?sp;m:mixture false;m:uptakeBasis ?basis. FILTER(?st>=293 && ?st<=303 && ?sp=15000)}}',
    "Readiness gate, NOT the requested correlation. A zero does not mean no framework links. Retained ARC CO2 rows are mixture simulations, while this gate requires pure gas. NIST method/basis completeness and interpolation must also be checked. Cross-condition exploratory comparisons require a separate labelled question.",
)
add(
    "G18",
    "Boyd pore/uptake pairs for correlation",
    "SELECT g.profile_id id,g.pld,g.lcd,g.void_fraction,g.surface_area,g.pore_volume,a.value uptake FROM mofs_qa.geometry g JOIN mofs_qa.adsorption a ON a.entity_id=g.entity_id AND a.record_id=g.record_id WHERE g.source='boyd' AND a.benchmark_scenario='boyd_CO2_015bar_298K_default' AND g.method='source_geometry' AND (g.pld>=0 OR g.lcd>=0 OR g.void_fraction>=0 OR g.surface_area>=0 OR g.pore_volume>=0)",
    'SELECT ?id ?pld ?lcd ?void_fraction ?surface_area ?pore_volume ?uptake WHERE {?g a m:GeometryProfile;m:profileId ?id;m:source "boyd";m:reportedBy ?r;m:sourceRow ?row;m:method "source_geometry". OPTIONAL {?g m:pld ?pld} OPTIONAL {?g m:lcd ?lcd} OPTIONAL {?g m:voidFraction ?void_fraction} OPTIONAL {?g m:surfaceArea ?surface_area} OPTIONAL {?g m:poreVolume ?pore_volume} ?o a m:Observation;m:reportedBy ?r;m:sourceRow ?row;m:scenario "boyd_CO2_015bar_298K_default";m:value ?uptake. FILTER(COALESCE(?pld>=0,false) || COALESCE(?lcd>=0,false) || COALESCE(?void_fraction>=0,false) || COALESCE(?surface_area>=0,false) || COALESCE(?pore_volume>=0,false))}',
    "Retrieve identical eligible pairs through each route, then compute Spearman with average ranks in Python. Same source row and provider geometry required. Each metric uses its own nonnegative complete pairs; missing diameters do not suppress other correlations.",
)
add(
    "G19",
    "MOF-5 / IRMOF-1 source, property and curve profile",
    "SELECT source,count(DISTINCT entity_id) entries,count(DISTINCT framework_id) frameworks FROM mofs_qa.entries WHERE framework_id IN (SELECT framework_id FROM mofs_qa.names WHERE alias IN ('mof-5','irmof-1')) GROUP BY source",
    'SELECT ?source (COUNT(DISTINCT ?r) AS ?entries) (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?r a m:SourceRecord;m:recordOf ?m;m:source ?source. ?m m:alias ?name. FILTER(?name IN ("mof-5","irmof-1"))} GROUP BY ?source',
    "ask.py combines source counts with method-separated pore-property summaries and linked NIST CO2 curve summaries. A name may reach multiple framework IDs.",
)
keys = "'FIQCEN_clean_pacman','DB0-m2_o30_o30_f0_tbo','str_m2_o30_o30_tbo_sym.2'"
add(
    "G20",
    "HKUST-1 and hypothetical analogues: pore diameters",
    f"SELECT source,native_key,method,pld,lcd,lfpd FROM mofs_qa.geometry WHERE native_key IN ({keys})",
    'SELECT ?source ?native_key ?method ?pld ?lcd ?lfpd WHERE {?g a m:GeometryProfile;m:source ?source;m:nativeKey ?native_key;m:method ?method. FILTER(?native_key IN ("FIQCEN_clean_pacman","DB0-m2_o30_o30_f0_tbo","str_m2_o30_o30_tbo_sym.2")) OPTIONAL {?g m:pld ?pld} OPTIONAL {?g m:lcd ?lcd} OPTIONAL {?g m:lfpd ?lfpd}}',
    "All retained methods for exact source keys; no equality asserted between these frameworks. Missing diameters are explicit.",
)
add(
    "G21",
    "Pore diameter order consistency",
    "SELECT source,method,count(*) profiles,sum(CASE WHEN pld>lcd+0.001005 OR (lfpd IS NOT NULL AND (pld>lfpd+0.001005 OR lfpd>lcd+0.001005)) THEN 1 ELSE 0 END) out_of_order FROM mofs_qa.geometry WHERE pld>=0 AND lcd>=0 AND (lfpd IS NULL OR lfpd>=0) GROUP BY source,method",
    "SELECT ?source ?method (COUNT(DISTINCT ?g) AS ?profiles) (SUM(IF(?pld>?lcd+0.001005 || (BOUND(?lfpd) && (?pld>?lfpd+0.001005 || ?lfpd>?lcd+0.001005)),1,0)) AS ?out_of_order) WHERE {?g a m:GeometryProfile;m:source ?source;m:method ?method;m:pld ?pld;m:lcd ?lcd. OPTIONAL {?g m:lfpd ?lfpd} FILTER(?pld>=0 && ?lcd>=0 && (!BOUND(?lfpd) || ?lfpd>=0))} GROUP BY ?source ?method",
    "Checks same-row/method normalized geometry, tolerance 0.001005 A. Violations are reported. Boyd-Woo diameters are read under corrected headers (mofs_release.boyd_pore_properties).",
)
statuses = {
    "G07": "heuristic",
    "G16": "partial",
    "G17": "readiness_only",
}
limitations = {
    "G01": (
        "population_and_method_scope",
        "Name-linked profiles differ from historical direct-name/refcode selection; no pooled-method average.",
    ),
    "G02": (
        "identity_policy",
        "Framework IDs and evidence scope differ from historical refcode-family counts.",
    ),
    "G03": (
        "name_ambiguity",
        "Named profile spans linked frameworks and source claims; it does not select one definitive crystal.",
    ),
    "G04": (
        "name_ambiguity",
        "A name may identify multiple frameworks; provider methods remain separate.",
    ),
    "G05": (
        "method_coverage",
        "Provider-method counts are not the original uniform all-node CrystalNets census.",
    ),
    "G06": (
        "population_and_method_scope",
        "CoRE accessible surface area only; native CSD area is not gravimetric ASA.",
    ),
    "G07": (
        "unresolved_record_level_attribution",
        "Grouping, fragment coverage and chemistry heuristic effects require an original-refcode crosswalk.",
    ),
    "G08": (
        "population_and_method_scope",
        "Provider and literature labels can overlap; framework counts cannot be summed.",
    ),
    "G09": (
        "admission_and_grouping",
        "Retained observations and framework groups differ from historical records and families.",
    ),
    "G10": (
        "identity_and_method_scope",
        "Correlations use framework/source/method means, not historical exact-refcode pairs or proven coordinate-equivalent structures.",
    ),
    "G11": (
        "provider_context",
        "Maximum and winning identifiers returned; default-charge scenario only, with absolute basis inferred from provider convention.",
    ),
    "G12": (
        "linkage_policy",
        "Only retained linked NIST curves are searched; CO2 label defect repaired.",
    ),
    "G13": (
        "identity_policy",
        "Counts depend on retained structures and grouping rules; not a certified physical-uniqueness census.",
    ),
    "G14": (
        "linkage_policy",
        "Only procedures attached to one retained framework candidate are included.",
    ),
    "G15": (
        "linkage_policy",
        "All retained nonduplicate Park procedures, whether structurally linked or not. Source flags remain visible; a retained procedure is not automatically a MOF synthesis.",
    ),
    "G16": (
        "query_scope",
        "Rankings and winning structures are returned by scenario/provenance; medians are omitted. ARC and Boyd conditions differ.",
    ),
    "G17": (
        "incompatible_conditions_and_source_evidence",
        "ARC CO2 process rows are mixture simulations, while the query requires pure gas. Some NIST method/basis labels also lack evidence; zero is not absence of candidate links.",
    ),
    "G18": (
        "provider_diameter_semantics",
        "Boyd-Woo diameters are read under corrected headers (mofs_release.boyd_pore_properties), from the same source row.",
    ),
    "G19": (
        "name_and_method_scope",
        "Source counts, pore-property summaries and NIST CO2 curves span name-linked framework groups; no pooled-method value or exact-sample equivalence is asserted.",
    ),
    "G20": (
        "provider_diameter_semantics",
        "Boyd-Woo diameters are read under corrected headers (mofs_release.boyd_pore_properties).",
    ),
    "G21": (
        "acceptance_policy",
        "Checks eligible accepted profiles only; excluded raw defects do not appear, and the Boyd-Woo provider headers are already corrected.",
    ),
}
for row in Q:
    row["answer_status"] = statuses.get(row["id"], "supported_with_stated_scope")
    row["limitation_layer"], row["limitation_reason"] = limitations[row["id"]]

with (B / "contracts.tsv").open("w") as f:
    w = csv.DictWriter(
        f,
        fieldnames=[
            "id",
            "title",
            "note",
            "answer_status",
            "limitation_layer",
            "limitation_reason",
        ],
        delimiter="\t",
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(Q)
print("Wrote", len(Q), "paired questions.")
