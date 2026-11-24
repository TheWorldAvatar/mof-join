"""Small, paired follow-up queries that complete the benchmark answers."""

from itertools import product
from statistics import median

from questions.client import ranks

P = "PREFIX m: <https://www.theworldavatar.com/kg/ontomofs/>\n"
DETAILS = {}


def add(qid, name, sql, rq):
    DETAILS.setdefault(qid, []).append((name, sql, P + rq))


def named(names):
    return (
        "framework_id IN (SELECT framework_id FROM mofs_qa.names WHERE alias IN ("
        + ",".join("'" + n + "'" for n in names)
        + "))"
    )


def names_rq(names):
    return (
        "?m m:alias ?alias. FILTER(?alias IN ("
        + ",".join('"' + n + '"' for n in names)
        + "))"
    )


for qid, names in [("G03", ["dut-67"])]:
    w = named(names)
    r = names_rq(names)
    add(
        qid,
        "identifiers",
        f"SELECT DISTINCT framework_id,key identifier FROM mofs.identifiers WHERE {w}",
        f"SELECT DISTINCT ?framework_id ?identifier WHERE {{{r} ?m m:ID ?framework_id;m:identifier ?identifier}}",
    )
    add(
        qid,
        "sources",
        f"SELECT source,count(DISTINCT entity_id) entries,count(DISTINCT framework_id) frameworks FROM mofs_qa.entries WHERE {w} GROUP BY source",
        f"SELECT ?source (COUNT(DISTINCT ?r) AS ?entries) (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {{{r} ?r a m:SourceRecord;m:recordOf ?m;m:source ?source}} GROUP BY ?source",
    )
    add(
        qid,
        "topologies",
        f"SELECT DISTINCT source,method_key method,topology FROM mofs_qa.topologies WHERE {w}",
        f"SELECT DISTINCT ?source ?method ?topology WHERE {{{r} ?t a m:TopologyAssignment;m:aboutFramework ?m;m:source ?source;m:method ?method;m:topology ?topology}}",
    )
add(
    "G07",
    "element_coverage",
    "SELECT count(DISTINCT m.framework_id) frameworks FROM mofs_qa.frameworks m JOIN mofs_qa.elements e USING(framework_id) WHERE experimental_evidence AND e.element='Zr'",
    'SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m a m:Framework;m:experimentalEvidence true;m:element "Zr"}',
)
add(
    "G07",
    "zr_node_coverage",
    "SELECT count(DISTINCT n.framework_id) frameworks FROM mofs_qa.chemistry n JOIN mofs_qa.frameworks m USING(framework_id) WHERE m.experimental_evidence AND n.namespace='smiles:nodes' AND position('[Zr' in n.value)>0",
    'SELECT (COUNT(DISTINCT ?m) AS ?frameworks) WHERE {?m m:experimentalEvidence true. ?n a m:ChemicalAssertion;m:aboutFramework ?m;m:namespace "smiles:nodes";m:claimValue ?v. FILTER(CONTAINS(?v,"[Zr"))}',
)
add(
    "G11",
    "winners",
    "SELECT a.framework_id,e.native_key,a.value uptake_mmol_g,a.charge_model FROM mofs_qa.adsorption a JOIN mofs_qa.entries e USING(entity_id) WHERE a.benchmark_scenario='boyd_CO2_015bar_298K_default' AND a.unit='mmol/g' AND a.value=(SELECT max(value) FROM mofs_qa.adsorption WHERE benchmark_scenario='boyd_CO2_015bar_298K_default' AND unit='mmol/g')",
    """SELECT ?framework_id ?native_key ?uptake_mmol_g ?charge_model WHERE {{SELECT (MAX(?v) AS ?maximum) WHERE {?o m:scenario "boyd_CO2_015bar_298K_default";m:unitSymbol "mmol/g";m:value ?v}} ?o a m:Observation;m:scenario "boyd_CO2_015bar_298K_default";m:unitSymbol "mmol/g";m:value ?uptake_mmol_g;m:chargeModel ?charge_model;m:aboutFramework ?m;m:reportedBy ?r. ?m m:ID ?framework_id. ?r m:nativeKey ?native_key. FILTER(?uptake_mmol_g=?maximum)}""",
)
scenarios = "'boyd_CO2_N2_provider_mixture','arc_CO2_N2_post_comb_vsa_adsorption'"
add(
    "G16",
    "winners",
    f"""WITH maxima AS(SELECT a.source,a.benchmark_scenario scenario,m.origin_category provenance,max(a.value) value FROM mofs_qa.adsorption a JOIN mofs_qa.frameworks m USING(framework_id) WHERE a.benchmark_scenario IN ({scenarios}) AND a.unit='mmol/g' GROUP BY a.source,a.benchmark_scenario,m.origin_category)
SELECT a.source,a.benchmark_scenario scenario,m.origin_category provenance,a.framework_id,e.native_key,a.value uptake_mmol_g,a.temperature_k,a.pressure_pa,a.pressure_role,a.total_pressure_pa,a.component_mole_fraction,a.basis_evidence FROM mofs_qa.adsorption a JOIN mofs_qa.frameworks m USING(framework_id) JOIN mofs_qa.entries e USING(entity_id) JOIN maxima x ON x.source=a.source AND x.scenario=a.benchmark_scenario AND x.provenance=m.origin_category AND x.value=a.value WHERE a.unit='mmol/g' """,
    """SELECT ?source ?scenario ?provenance ?framework_id ?native_key ?uptake_mmol_g ?temperature_k ?pressure_pa ?pressure_role ?total_pressure_pa ?component_mole_fraction ?basis_evidence WHERE {
{SELECT ?source ?scenario ?provenance (MAX(?v) AS ?maximum) WHERE {?o a m:Observation;m:source ?source;m:scenario ?scenario;m:aboutFramework ?m;m:unitSymbol "mmol/g";m:value ?v. ?m m:originCategory ?provenance. FILTER(?scenario IN ("boyd_CO2_N2_provider_mixture","arc_CO2_N2_post_comb_vsa_adsorption"))} GROUP BY ?source ?scenario ?provenance}
?o a m:Observation;m:source ?source;m:scenario ?scenario;m:aboutFramework ?m;m:unitSymbol "mmol/g";m:value ?uptake_mmol_g;m:reportedBy ?r;m:temperatureK ?temperature_k;m:pressurePa ?pressure_pa;m:pressureRole ?pressure_role;m:basisEvidence ?basis_evidence. ?m m:ID ?framework_id;m:originCategory ?provenance. ?r m:nativeKey ?native_key. OPTIONAL {?o m:totalPressurePa ?total_pressure_pa} OPTIONAL {?o m:componentMoleFraction ?component_mole_fraction} FILTER(?uptake_mmol_g=?maximum)}""",
)
names = ["mof-5", "irmof-1"]
w = named(names)
r = names_rq(names)
props = [
    "pore_limiting_diameter",
    "surface_area_gravimetric",
    "accessible_surface_area_gravimetric",
    "ccdc_total_surface_area",
]
add(
    "G19",
    "properties",
    f"SELECT source,property,unit,method,count(*) observations,min(value) minimum,max(value) maximum,avg(value) mean FROM mofs_qa.observations WHERE {w} AND property IN ("
    + ",".join("'" + x + "'" for x in props)
    + ") AND value>=0 GROUP BY source,property,unit,method",
    f"""SELECT ?source ?property ?unit ?method (COUNT(DISTINCT ?o) AS ?observations) (MIN(?v) AS ?minimum) (MAX(?v) AS ?maximum) (AVG(?v) AS ?mean) WHERE {{{{SELECT DISTINCT ?m WHERE {{{r}}}}} ?o a m:Observation;m:aboutFramework ?m;m:source ?source;m:property ?property;m:unitSymbol ?unit;m:method ?method;m:value ?v. FILTER(?property IN ("""
    + ",".join('"' + x + '"' for x in props)
    + """) && ?v>=0)} GROUP BY ?source ?property ?unit ?method""",
)
add(
    "G19",
    "co2_curves",
    f"SELECT c.method,c.basis,count(DISTINCT c.id) curves,count(DISTINCT c.doi) papers,min(c.temperature_k) minimum_temperature_k,max(c.temperature_k) maximum_temperature_k FROM mofs_qa.curves c JOIN mofs_qa.curve_links l ON l.isotherm_id=c.id WHERE c.source='nist' AND c.gas='CO2' AND l.{w} GROUP BY c.method,c.basis",
    f"""SELECT ?method ?basis (COUNT(DISTINCT ?c) AS ?curves) (COUNT(DISTINCT ?doi) AS ?papers) (MIN(?t) AS ?minimum_temperature_k) (MAX(?t) AS ?maximum_temperature_k) WHERE {{{{SELECT DISTINCT ?m WHERE {{{r}}}}} ?c a m:Isotherm;m:associatedFramework ?m;m:source "nist";m:gas "CO2";m:method ?method;m:uptakeBasis ?basis. OPTIONAL {{?c m:doi ?doi}} OPTIONAL {{?c m:temperatureK ?t}}}} GROUP BY ?method ?basis""",
)


def comparison_analysis(rows):
    """G10: compare source/method means on identical retained framework IDs."""
    by = {}
    for row in rows:
        by.setdefault(row["id"], {}).setdefault(row["source"], []).append(row)
    groups = {}
    for mid, sources in by.items():
        for a, b in product(sources.get("csd", []), sources.get("core2025", [])):
            groups.setdefault((a["method"], b["method"]), []).append(
                (a["mean"], b["mean"])
            )
    out = []
    for methods, pairs in sorted(groups.items()):
        x = ranks([a for a, b in pairs])
        y = ranks([b for a, b in pairs])
        xm = sum(x) / len(x)
        ym = sum(y) / len(y)
        den = (sum((v - xm) ** 2 for v in x) * sum((v - ym) ** 2 for v in y)) ** 0.5
        out.append(
            dict(
                csd_method=methods[0],
                core_method=methods[1],
                framework_pairs=len(pairs),
                spearman=sum((a - xm) * (b - ym) for a, b in zip(x, y)) / den
                if den
                else None,
                median_core_minus_csd_angstrom=median(b - a for a, b in pairs),
                fraction_core_larger=sum(b > a for a, b in pairs) / len(pairs),
            )
        )
    return {
        "pairing": "means by retained framework ID and source/method; not exact refcodes or coordinate-equivalent pairs",
        "comparisons": out,
    }
