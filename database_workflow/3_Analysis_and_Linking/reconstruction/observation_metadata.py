"""Recover observation units and context from source records and recipes."""

import json
import re
import sys
import zipfile

from replay_runtime import CODE, SOURCE_EXPORTS, cached, query
from restore_curves import h
from restore_parts import supplement

sys.path.insert(0, str(CODE / "2_Interpretation"))
from interpretation.common import lookup
from interpretation.reconstruction import density


class Recipes:
    def __init__(self):
        """Index calculation contexts and source addresses for observation replay."""
        self.legacy = {
            r["observation_id"]: r for r in supplement("legacy_observation_links")
        }
        self.calculated = {
            r["observation_id"]: r for r in supplement("calculation_contexts")
        }
        self.cells = {r["observation_id"]: r for r in supplement("csd_cell_addresses")}
        self.core_routes = {
            r["entity_id"]: r["route"].removeprefix("core2025_")
            for r in cached("entry_links")
            if r["entity_id"].startswith("core2025:")
        }
        self.releases = {
            r["table_id"]: r["release_id"] for r in cached("source_table_releases")
        }
        self.api_files = {}
        for p in (SOURCE_EXPORTS / "csd_api_batches").glob("*.zip"):
            with zipfile.ZipFile(p) as z:
                for name in z.namelist():
                    self.api_files[name[:-5]] = p
        self.previous = None
        self.generated = {}

    def context(self, b, source):
        """Recover raw units and observation context using the pinned rules."""
        oid = b["observation_id"]
        method = b["method"]
        field = b["effective_field"]
        dataset = b["entity_id"].split(":")[0]
        if oid in self.calculated:
            r = self.calculated[oid]
            ctx = dict(r["calculated_context"])
            if r["source_fields_to_recover"]:
                ref = ctx["refcode"]
                with zipfile.ZipFile(self.api_files[ref]) as z:
                    row = json.loads(z.read(ref + ".json"))
                for k in r["source_fields_to_recover"]:
                    ctx[k] = row[k]
            return (None, None, json.dumps({k: ctx[k] for k in r["output_keys"]}))
        if oid in self.cells:
            r = self.cells[oid]
            ctx = dict(
                refcode=r["refcode"],
                site_export=r["site_export"],
                sha256=r["input_sha256"],
                definition=(
                    "API crystallographic unit-cell volume; does not "
                    "require or imply resolved atomic disorder"
                ),
            )
            return (None, None, json.dumps(ctx))
        if source is None:
            raise ValueError("Missing source record")
        payload = json.loads(source["payload_json"])
        headers = json.loads(source["headers_json"])
        row = (
            h.decode(headers, source["payload_json"])
            if isinstance(payload, list)
            else payload
        )
        if b["rule_id"] == "stage04_v1":
            link = self.legacy[oid]
            ctx = dict(
                stage04_record_id=link["source_stage_record"],
                stage04_observation_id=link["source_stage_observation"],
                stage04_rule=link["analysis_rule"],
                evidence_database=link["evidence_database"],
            )
            unit = (density.CORE_MAP if dataset == "core2019" else density.MOF_MAP).get(
                field, (None, None)
            )[1]
            if field == "cm3_g":
                unit = "cm3/g (header implication)"
            if field == "rho (g/cm^3)":
                unit = "g/cm3"
            if method == "within_row_density_ratios_v1":
                routes = [
                    [
                        "ASA_ratio",
                        density.positive_ratio(
                            row.get("VSA (m^2/cm^3)"), row.get("GSA (m^2/g)")
                        ),
                    ],
                    [
                        "POAV_ratio",
                        density.positive_ratio(
                            row.get("POAV_vol_frac"), row.get("GPOAV (cm^3/g)")
                        ),
                    ],
                    [
                        "PONAV_ratio",
                        density.positive_ratio(
                            row.get("PONAV_vol_frac"), row.get("GPONAV (cm^3/g)")
                        ),
                    ],
                ]
                ctx.update(
                    density_route_diagnostics=routes,
                    previous_method_literal=json.dumps(routes),
                    method_repair="density_method_repair_v1",
                )
                ctx = {
                    k: ctx[k]
                    for k in sorted(ctx, key=lambda x: (len(x.encode()), x.encode()))
                }
                return ("null", None, json.dumps(ctx, ensure_ascii=False))
            return (h.js(row.get(field)), unit, h.js(ctx))
        if dataset == "core2025":
            csd = ":csd:" in b["entity_id"]
            ctx = dict(
                release_id=self.releases[source["table_id"]],
                subset="CR",
                processing=row.get("Extension")
                if csd
                else lookup(row, "structure_info.extension"),
                doi=row.get("DOI") if csd else lookup(row, "reference.DOI"),
                identity_route=self.core_routes[b["entity_id"]],
                provider_methods_not_reexecuted=True,
            )
            if b["property"] in ("largest_cavity_diameter", "pore_limiting_diameter"):
                ctx.update(
                    interpretation_rule="core_diameters_v1",
                    README_definitions_reversed=True,
                    values_swapped=False,
                )
            unit = b["unit"]
            if b["property"] == "thermal_stability_prediction":
                unit = "degC"
            if b["property"] == "heat_capacity_prediction":
                temperature = int(re.search("(300|350|400)", field).group())
                ctx.update(
                    temperature_K=temperature,
                    provider_standard_deviation=row.get(
                        "std @ " + str(temperature) + " K (J/g/K)"
                    )
                    if csd
                    else None,
                )

            def dump(x):
                return json.dumps(
                    x, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                )

            return (dump(lookup(row, field)), unit, dump(ctx))
        if b["field"] == "@added":
            ctx = dict(
                source_table=source["locator"],
                source_record=b["record_id"],
                definition=(
                    "provider-reported; no common probe/radius protocol asserted"
                ),
                field=field,
            )
            if dataset == "mofxdb":
                ctx["database"] = row.get("database")
            if dataset == "bio":
                ctx["unit_evidence"] = (
                    "explicit header or conventional source Zeo++ descriptor dimension"
                )
            return (None, None, json.dumps(ctx))
        if self.previous != b["record_id"]:
            self.previous = b["record_id"]
            self.generated = {}
            module = object.__new__(h.Modules)
            module.oid = 0
            module.issue = lambda *args: None

            def add(table, r):
                if table == "observations":
                    self.generated[r[2], r[3], r[9]] = (r[4], r[5], r[10])

            module.add = add
            module.scalar_module(b["record_id"], dataset, source["locator"], row)
        return self.generated[field, b["property"], method]


def get_sources(bindings):
    """Fetch provider records needed by the current bounded binding batch."""
    ids = sorted({b["record_id"] for b in bindings if b["record_id"] is not None})
    if not ids:
        return {}
    sql = (
        (
            "SELECT row_to_json(q) FROM(SELECT "
            "r.id,r.table_id,r.payload_json,t.headers_json,t.locator"
            " FROM mofs.records r JOIN mofs.source_tables t ON "
            "t.id=r.table_id WHERE r.id IN ("
        )
        + ",".join(map(str, ids))
        + "))q"
    )
    return {r["id"]: r for line in query(sql).splitlines() for r in [json.loads(line)]}
