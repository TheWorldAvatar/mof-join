"""Read source identifiers, observations, procedures and adsorption points."""

import collections
import json
import math
import re


def js(x):
    """Encode compact source JSON without changing Unicode text."""
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), default=str)


def num(x):
    """Return a finite number; reject booleans and nonnumeric values."""
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def convert(value, unit, kind):
    """Convert whitelisted source units and retain invalid-range status."""
    v = num(value)
    if v is None:
        return (None, None, "non_numeric_or_missing")
    u = str(unit or "").strip()
    factors = {
        "pressure": {
            "Pa": (1, 0, "Pa"),
            "bar": (100000.0, 0, "Pa"),
            "kPa": (1000.0, 0, "Pa"),
            "MPa": (1000000.0, 0, "Pa"),
            "atm": (101325, 0, "Pa"),
        },
        "temperature": {
            "K": (1, 0, "K"),
            "K1.0": (1, 0, "K"),
            "°C": (1, 273.15, "K"),
            "°C1.0": (1, 273.15, "K"),
        },
        "duration": {
            "h": (1, 0, "h"),
            "h1.0": (1, 0, "h"),
            "days1.0": (24, 0, "h"),
            "minutes1.0": (1 / 60, 0, "h"),
            "minute1.0": (1 / 60, 0, "h"),
            "weeks1.0": (168, 0, "h"),
            "s1.0": (1 / 3600, 0, "h"),
        },
        "uptake": {"mmol/g": (1, 0, "mmol/g"), "mol/kg": (1, 0, "mmol/g")},
        "yield": {"%": (1, 0, "%"), "%1.0": (1, 0, "%")},
    }
    if u not in factors.get(kind, {}):
        return (None, None, "unit_unresolved")
    a, b, target = factors[kind][u]
    v = v * a + b
    if (
        kind == "temperature"
        and v <= 0
        or (kind in ["pressure", "duration", "uptake", "yield"] and v < 0)
        or (kind == "yield" and v > 100)
    ):
        return (None, target, "invalid_range")
    return (v, target, "unit_normalized")


def decode(headers, payload):
    """Decode tabular rows while preserving duplicate and empty column labels."""
    data = json.loads(payload)
    if headers is None:
        return data
    counts = collections.Counter()
    out = {}
    for i, val in enumerate(data):
        name = headers[i] if i < len(headers) else "@extra_" + str(i)
        name = name or "@unnamed_" + str(i)
        counts[name] += 1
        if counts[name] > 1:
            name += " [occurrence " + str(counts[name]) + "]"
        out[name] = val
    return out


class Modules:
    def obs(
        self,
        rid,
        field,
        prop,
        raw,
        unit=None,
        method="source_reported",
        context=None,
        kind=None,
        rule="source_scalar",
        text=False,
    ):
        """Emit one observation with its raw value, units, method and status."""
        if kind:
            v, u, status = convert(raw, unit, kind)
        elif text:
            v = None
            u = unit
            status = "source_label" if raw not in (None, "") else "missing"
        else:
            v = num(raw)
            u = unit
            status = "source_reported" if v is not None else "non_numeric_or_missing"
            if v is not None and unit is None:
                v = None
                status = "unit_unresolved"
            if (
                v is not None
                and (
                    "probability" in prop
                    or prop
                    in ["solvent_stability_prediction", "solvent_stability_observation"]
                )
                and (not 0 <= v <= 1)
            ):
                v = None
                status = "invalid_range"
            if (
                v is not None
                and prop == "water_stability_ordinal"
                and (v not in [1, 2, 3, 4])
            ):
                v = None
                status = "invalid_range"
        self.oid += 1
        self.add(
            "observations",
            (
                self.oid,
                rid,
                field,
                prop,
                js(raw),
                unit,
                v,
                u,
                status,
                method,
                js(context or {}),
                rule,
            ),
        )
        if status in ["unit_unresolved", "invalid_range"]:
            self.issue(rid, field, status, js({"value": raw, "unit": unit}))

    def identify(self, rid, src, name, r):
        """Emit provider identifiers and explicitly qualified refcode candidates."""
        if not isinstance(r, dict):
            return
        keys = ["refcode", "CCDC_refcode", "csdrefcode", "CSD_refcode"]
        if src not in ["park", "nist"]:
            keys += ["filename", "file_name", "CoRE_name", "MOFname", "name"]
        seen = set()
        for k in keys:
            value = r.get(k)
            if not isinstance(value, str):
                continue
            value = value.strip()
            candidate = (
                re.sub("^DB\\d+-", "", value.upper()) if src == "arc" else value.upper()
            )
            m = re.match("^([A-Z]{6}(?:\\d{2})?)(?=$|[_ .])", candidate)
            if m and m[1] in self.refs and (("csd_refcode", m[1]) not in seen):
                self.add(
                    "identifiers",
                    (
                        rid,
                        "csd_refcode",
                        m[1],
                        k + "=" + value,
                        "accession_candidate_not_structure_identity",
                    ),
                )
                seen.add(("csd_refcode", m[1]))
        if src == "qmof" and r.get("qmof_id"):
            self.add(
                "identifiers",
                (rid, "qmof_id", r["qmof_id"], "qmof_id", "provider_identifier"),
            )
        if src == "nist":
            if r.get("hashkey"):
                self.add(
                    "identifiers",
                    (
                        rid,
                        "nist_adsorbent",
                        str(r["hashkey"]),
                        "hashkey",
                        "provider_identifier",
                    ),
                )
            ads = r.get("adsorbent", {})
            if isinstance(ads, dict) and ads.get("hashkey"):
                self.add(
                    "identifiers",
                    (
                        rid,
                        "nist_adsorbent",
                        ads["hashkey"],
                        "adsorbent.hashkey",
                        "provider_identifier",
                    ),
                )
        if src == "mofxdb" and r.get("id") is not None:
            self.add(
                "identifiers",
                (rid, "mofxdb_id", str(r["id"]), "id", "provider_identifier"),
            )
        for k in ["filename", "file_name", "CoRE_name", "MOFname"]:
            v = r.get(k)
            if isinstance(v, str) and v.strip():
                self.add(
                    "identifiers",
                    (
                        rid,
                        src + "_native_name",
                        v.strip(),
                        k,
                        "within_source_candidate_variant_preserved",
                    ),
                )
                break
        mid = (
            r.get("info", {}).get("mofid", {})
            if src == "qmof" and isinstance(r.get("info"), dict)
            else {}
        )
        mid = mid.get("mofid") if isinstance(mid, dict) else None
        if mid:
            self.add(
                "identifiers",
                (
                    rid,
                    "full_mofid_literal",
                    mid,
                    "info.mofid.mofid",
                    "failed_or_incomplete"
                    if re.search("ERROR|UNKNOWN|TIMEOUT|no_mof", mid, re.I)
                    else "literal_candidate",
                ),
            )

    def isotherm(self, rid, ordinal, iso, src):
        """Emit a source isotherm and its component-specific adsorption points."""
        self.iid += 1
        iid = self.iid
        cat = str(iso.get("category", ""))
        sim = "MonteCarlo" in str(iso.get("simin", ""))
        method = (
            "simulation_input_supported"
            if sim
            else {
                "exp": "source_reported_experiment",
                "sim": "source_reported_simulation",
                "mod": "source_reported_model",
                "qua": "unresolved_category_qua",
            }.get(cat, "unresolved")
        )
        if sim and cat == "exp":
            self.issue(
                rid,
                "isotherms[" + str(ordinal) + "].category",
                "category_conflict",
                "exp flag conflicts with MonteCarlo input; both retained",
            )
        temp = num(iso.get("temperature"))
        temp = temp if temp is not None and temp > 0 else None
        pu = iso.get("pressureUnits", "")
        au = iso.get("adsorptionUnits", "")
        basis = iso.get("isotherm_type") or "unknown"
        gases = iso.get("adsorbates", [])
        context = {k: v for k, v in iso.items() if k not in ["isotherm_data", "simin"]}
        context["simulation_input_present"] = bool(iso.get("simin"))
        context["raw_json_location"] = "parent source record and isotherm ordinal"
        status = (
            "basis_unresolved"
            if basis not in ["absolute", "excess"]
            else "context_retained"
        )
        if temp is None:
            status = "temperature_unresolved"
        self.add(
            "isotherms",
            (
                iid,
                rid,
                ordinal,
                str(iso.get("id", iso.get("filename", ""))),
                temp,
                pu,
                au,
                basis,
                cat,
                method,
                js(gases),
                js(context),
                status,
            ),
        )
        for pi, point in enumerate(iso.get("isotherm_data", [])):
            if not isinstance(point, dict):
                self.issue(rid, "isotherm_data", "invalid_point", str(pi))
                continue
            pressure = point.get("pressure")
            pv, _, ps = convert(pressure, pu, "pressure")
            components = point.get("species_data") or []
            total = point.get("total_adsorption")
            if total is not None:
                components = [{"adsorption": total, "@total": True}] + components
            if not components:
                components = [{"adsorption": None, "@total": True}]
            for si, species in enumerate(components):
                uptake = species.get("adsorption")
                uv, _, us = convert(uptake, au, "uptake")
                comp = num(species.get("composition"))
                validcomp = comp is None or 0 <= comp <= 1
                state = (
                    "unit_normalized"
                    if ps == us == "unit_normalized" and validcomp
                    else "unresolved_or_invalid"
                )
                raw = (
                    {"point": point, "component": species}
                    if len(components) == 1
                    else {"pressure": pressure, "component": species}
                )
                self.add(
                    "adsorption_points",
                    (
                        iid,
                        pi,
                        si,
                        "@total"
                        if species.get("@total")
                        else species.get("InChIKey", species.get("name", "unknown")),
                        num(pressure),
                        pv,
                        num(uptake),
                        uv,
                        comp,
                        state,
                        js(raw),
                    ),
                )

    def scalar_module(self, rid, src, table, r):
        """Interpret source-specific fields without discarding their context."""
        if src == "qmof":
            if (
                "structure" in table
                or "reference_thermo" in table
                or table.endswith(".csv")
            ):
                return
            for method, d in (r.get("outputs") or {}).items():
                if not isinstance(d, dict):
                    continue
                context = {
                    "calculation_method": method,
                    "inputs": (r.get("inputs") or {}).get(method),
                    "qmof_id": r.get("qmof_id"),
                    "structure_relation": (
                        "QMOF provider ID; relaxation/settings retained"
                    ),
                }
                for field, unit in [
                    ("bandgap", "eV"),
                    ("energy_total", "eV/cell"),
                    ("energy_vdw", "eV/cell"),
                    ("energy_elec", "eV/cell"),
                    ("cbm", "eV"),
                    ("vbm", "eV"),
                    ("net_magmom", "mu_B/cell"),
                ]:
                    if field in d:
                        self.obs(
                            rid,
                            "outputs." + method + "." + field,
                            field,
                            d[field],
                            unit,
                            "DFT:" + method,
                            context,
                            rule="qmof_v1",
                        )
            for f in ["energy_above_hull", "formation_energy", "energy_total"]:
                if f in r:
                    self.obs(
                        rid,
                        f,
                        f,
                        r[f],
                        "eV/cell" if f == "energy_total" else "eV/atom",
                        "thermochemistry_release",
                        {
                            "qmof_id": r.get("qmof_id"),
                            "method": "not inferred from filename",
                        },
                        rule="qmof_v1",
                    )
            info = r.get("info", {})
            for f, prop, u in [
                ("density", "crystal_density", "g/cm3"),
                ("volume", "cell_volume", "angstrom3"),
                ("pld", "pore_limiting_diameter", "angstrom"),
                ("lcd", "largest_cavity_diameter", "angstrom"),
            ]:
                if f in info:
                    self.obs(
                        rid,
                        "info." + f,
                        prop,
                        info[f],
                        u,
                        "source_calculated",
                        {
                            "structure": (
                                "QMOF relaxed representation; "
                                "probe context retained in "
                                "raw data"
                            )
                        },
                    )
        elif src == "park":
            results = []
            for field, kind in [("temperature", "temperature"), ("time", "duration")]:
                val = r.get(field) or {}
                val = val if isinstance(val, dict) else {"Value": val}
                self.obs(
                    rid,
                    field,
                    "synthesis_" + kind,
                    val.get("Value"),
                    val.get("Unit"),
                    "literature_extraction",
                    {
                        "doi": r.get("doi"),
                        "scope": (
                            "top-level synthesis; "
                            "operation conditions retained separately"
                        ),
                    },
                    kind,
                    "units_v1",
                )
                results.append(convert(val.get("Value"), val.get("Unit"), kind)[0])
            prop = r.get("property") or {}
            y = prop.get("yield", {}) if isinstance(prop, dict) else {}
            y = y if isinstance(y, dict) else {"Value": y}
            self.obs(
                rid,
                "property.yield",
                "synthesis_yield",
                y.get("Value"),
                y.get("Unit"),
                "literature_extraction",
                {},
                "yield",
                "units_v1",
            )
            yv = convert(y.get("Value"), y.get("Unit"), "yield")[0]
            self.add(
                "procedures",
                (
                    rid,
                    *results,
                    yv,
                    "partial_context"
                    if None in results
                    else "top_level_units_normalized",
                    js(r),
                ),
            )
        elif src == "synmof":
            t = r.get("temperature_Celsius")
            h = r.get("time_h")
            y = r.get("Yield_Percent")
            for field, value, unit, kind in [
                ("temperature_Celsius", t, "°C", "temperature"),
                ("time_h", h, "h", "duration"),
                ("Yield_Percent", y, "%", "yield"),
            ]:
                if field in r:
                    self.obs(
                        rid,
                        field,
                        "synthesis_" + kind,
                        value,
                        unit,
                        "literature_extraction",
                        {"procedure_record": rid},
                        kind,
                        "units_v1",
                    )
            self.add(
                "procedures",
                (
                    rid,
                    convert(t, "°C", "temperature")[0],
                    convert(h, "h", "duration")[0],
                    convert(y, "%", "yield")[0],
                    "procedure_context_retained",
                    js(r),
                ),
            )
        elif src == "mofsimplify":
            for field in [
                "assigned_T_decomp (°C)",
                "ANN_predicted_T_decomp (°C)",
                "assigned_solvent_removal_stability",
                "ANN_predicted_solvent_removal_stability",
                "ANN_prediction_probability",
            ]:
                if field not in r:
                    continue
                pred = field.startswith("ANN")
                context = {
                    "partition": r.get("partition"),
                    "doi": r.get("doi"),
                    "model": "ANN released prediction" if pred else None,
                    "source_table": table,
                    "temperature_definition": "decomposition assignment, not synthesis",
                }
                prop = (
                    (
                        "thermal_stability_prediction"
                        if pred
                        else "thermal_stability_observation"
                    )
                    if "decomp" in field
                    else "solvent_stability_probability"
                    if "probability" in field
                    else "solvent_stability_prediction"
                    if pred
                    else "solvent_stability_observation"
                )
                self.obs(
                    rid,
                    field,
                    prop,
                    r[field],
                    "°C" if "decomp" in field else "class_or_probability",
                    "prediction" if pred else "assigned_literature_label",
                    context,
                    "temperature" if "decomp" in field else None,
                    "stability_v1",
                )
        elif src == "ws24":
            for f, v in r.items():
                if f in ["acid", "base", "boiling"] or f.startswith("Burtch label"):
                    self.obs(
                        rid,
                        f,
                        "water_stability_ordinal"
                        if f.startswith("Burtch")
                        else f + "_stability",
                        v,
                        "ordinal_class" if f.startswith("Burtch") else None,
                        "literature_assigned_label",
                        r,
                        rule="stability_v1",
                        text=not f.startswith("Burtch"),
                    )
        elif src == "bio":
            if "Toxicity Value" in r:
                self.obs(
                    rid,
                    "Toxicity Value",
                    "component_toxicity",
                    r["Toxicity Value"],
                    None,
                    "component_dataset",
                    {
                        "route": "intraperitoneal" if "/ip_" in table else "oral",
                        "smiles": r.get("Canonical SMILES"),
                        "unit_status": "unresolved; no assumed mg/kg",
                    },
                    rule="bio_v1",
                )
                self.issue(
                    rid,
                    "Toxicity Value",
                    "unit_unresolved",
                    (
                        "Component endpoint/units require documentation; not "
                        "whole-MOF toxicity"
                    ),
                )
            elif "pore_properties" in table:
                self.obs(
                    rid,
                    "@source_class",
                    "mof_screening_class",
                    "less_toxic" if "less_toxic" in table else "safe",
                    None,
                    "component_based_screening",
                    {"not_whole_mof_measurement": True},
                    rule="bio_v1",
                    text=True,
                )
        elif src == "arc":
            if table == "geometric_properties.csv":
                mp = {
                    "Density": ("crystal_density", "g/cm3"),
                    "UC_volume": ("cell_volume", "angstrom3"),
                    "Di": ("largest_cavity_diameter", "angstrom"),
                    "Df": ("pore_limiting_diameter", "angstrom"),
                    "Dif": ("free_path_cavity_diameter", "angstrom"),
                    "gASA": ("surface_area_gravimetric", "m2/g"),
                    "AVAf": ("accessible_volume_fraction", "1"),
                    "POAVAf": ("probe_occupiable_accessible_volume_fraction", "1"),
                }
                for f, (prop, u) in mp.items():
                    if f in r:
                        self.obs(
                            rid,
                            f,
                            prop,
                            r[f],
                            u,
                            "source_geometry",
                            {"protocol": "not recomputed; AV and POAV distinct"},
                        )
            elif "T/K" in r and "p/bar" in r:
                ctx = {
                    "temperature_K": num(r.get("T/K")),
                    "pressure_Pa": convert(r.get("p/bar"), "bar", "pressure")[0],
                    "gas_and_process_source": table,
                    "fugacity_bar": r.get("f/bar"),
                    "basis": "not inferred",
                    "uncertainty_columns": "position-preserved in raw row",
                }
                if "mmol/g" in r:
                    self.obs(
                        rid,
                        "mmol/g",
                        "adsorption_uptake",
                        r["mmol/g"],
                        "mmol/g",
                        "simulation",
                        ctx,
                        "uptake",
                        "units_v1",
                    )
                if "hoa/kcal/mol" in r:
                    self.obs(
                        rid,
                        "hoa/kcal/mol",
                        "heat_of_adsorption",
                        r["hoa/kcal/mol"],
                        "kcal/mol",
                        "simulation",
                        ctx,
                    )
        elif src == "boyd":
            mapping = {
                "volume [A^3]": ("cell_volume", "angstrom3"),
                "surface_area [m^2/g]": ("surface_area_gravimetric", "m2/g"),
                "void_fraction": ("void_fraction", "1"),
                "void_volume [cm^3/g]": ("void_volume_gravimetric", "cm3/g"),
                "largest_free_sphere_diameter [A]": (
                    "pore_limiting_diameter",
                    "angstrom",
                ),
                "largest_included_sphere_diameter [A]": (
                    "largest_cavity_diameter",
                    "angstrom",
                ),
                "largest_included_sphere_along_free_sphere_path_diameter [A]": (
                    "free_path_cavity_diameter",
                    "angstrom",
                ),
            }
            for f, (prop, u) in mapping.items():
                if f in r:
                    self.obs(
                        rid,
                        f,
                        prop,
                        r[f],
                        u,
                        "source_geometry",
                        {
                            "protocol": (
                                "source field definition retained; not recomputed"
                            )
                        },
                    )
            for f, v in r.items():
                if any(
                    (x in f for x in ["_error_", "heat_adsorption", "working_capacity"])
                ):
                    continue
                if "uptake_" in f and "[mmol/g]" in f:
                    m = re.search("_P([\\d.]+)bar_T([\\d.]+)K", f)
                    ctx = {
                        "gas": f.split("_")[1]
                        if f.startswith("excess_")
                        else f.split("_")[0],
                        "mixture": "binary" in f,
                        "pressure_role": "field-encoded; partial/total not resolved",
                        "basis": "excess" if f.startswith("excess_") else "unspecified",
                        "source_field": f,
                    }
                    if m:
                        ctx.update(
                            pressure_Pa=float(m[1]) * 100000.0,
                            temperature_K=float(m[2]),
                        )
                    self.obs(
                        rid,
                        f,
                        "adsorption_uptake",
                        v,
                        "mmol/g",
                        "simulation",
                        ctx,
                        "uptake",
                        "units_v1",
                    )
        elif src == "csd":
            for f in ["temperature", "pressure"]:
                if r.get(f) is not None:
                    self.obs(
                        rid,
                        f,
                        "crystallographic_" + f,
                        r[f],
                        None,
                        "crystal_entry_metadata",
                        {"not_synthesis_condition": True},
                        text=True,
                    )
