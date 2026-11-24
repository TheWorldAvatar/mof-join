"""Fast full-cell coordinate inventory; conservative quantized representation keys.

No framework/physical identity is inferred from a key. Alternative cells not
canonicalized here remain available for later strict matching. All coordinates
and species are retained in a compressed payload for reproducible comparisons.
"""

import collections
import hashlib
import json
import math
import re
import zlib

import gemmi
import numpy as np


def sha(data):
    return hashlib.sha256(data).hexdigest()


VERSION = "gemmi-full-cell-origin-v2"
DIGITS = 7
MAX_ANCHORS = 8


def csd_block(row):
    if row.get("status") != "exported":
        return None, "api_export_error"
    sites = row["asymmetric_unit_sites"]
    if not sites:
        return None, "no_sites"
    if any(
        s.get("fractional_coordinates") is None or s.get("occupancy") is None
        for s in sites
    ):
        return None, "missing_sites_or_occupancy"
    if (
        row.get("has_disorder")
        or row.get("disorder", {}).get("assemblies")
        or any(s["occupancy"] != 1 for s in sites)
    ):
        return None, "disorder_or_partial_occupancy"
    block = gemmi.cif.Block(row["refcode"])
    for key, val in zip(
        [
            "_cell_length_a",
            "_cell_length_b",
            "_cell_length_c",
            "_cell_angle_alpha",
            "_cell_angle_beta",
            "_cell_angle_gamma",
        ],
        row["cell_lengths"] + row["cell_angles"],
    ):
        block.set_pair(key, str(val))
    block.set_pair("_symmetry_space_group_name_H-M", gemmi.cif.quote(row["spacegroup"]))
    loop = block.init_loop("_space_group_symop_", ["id", "operation_xyz"])
    for i, op in enumerate(row["symmetry_operations"]):
        loop.add_row([str(i + 1), gemmi.cif.quote(op)])
    loop = block.init_loop(
        "_atom_site_",
        ["label", "type_symbol", "fract_x", "fract_y", "fract_z", "occupancy"],
    )
    for i, s in enumerate(sites):
        loop.add_row(
            [
                "a" + str(i),
                s["element"],
                *[str(v) for v in s["fractional_coordinates"]],
                str(s["occupancy"]),
            ]
        )
    return block, None


def read_cif(data):
    """Repair only unquoted, multiword audit metadata after a strict parse fails."""
    text = data.decode("utf-8-sig")
    try:
        return gemmi.cif.read_string(text), []
    except ValueError:
        pattern = re.compile(r"^(_audit_creation_method[ \t]+)([^\r\n]+)$", re.M)
        repaired = []

        def quote(match):
            value = match[2].strip()
            if value.startswith(("'", '"', ";")) or len(value.split()) < 2:
                return match[0]
            repaired.append("quoted_multiword_audit_creation_method")
            return match[1] + gemmi.cif.quote(value)

        changed = pattern.sub(quote, text)
        if not repaired:
            raise
        return gemmi.cif.read_string(changed), sorted(set(repaired))


def periodic_sites(st):
    """Collapse redundant symmetry/translation images, preserving species conflicts.

    Source sites at identical *unwrapped* positions are still rejected. Distinct
    images may coincide after expansion/wrapping; only equal, fully occupied
    species/charge states can describe the same periodic site. Occupancy/disorder
    must be checked by the caller before this normalization.
    """
    source = np.array([[s.fract.x, s.fract.y, s.fract.z] for s in st.sites])
    if not np.isfinite(source).all():
        return None, 0, "nonfinite_coordinates"
    raw = np.rint(source * 10**DIGITS).astype(np.int64)
    if len(np.unique(raw, axis=0)) != len(raw):
        return None, 0, "duplicate_unwrapped_source_sites"
    expanded = list(st.get_all_unit_cell_sites())
    if not expanded or len(expanded) > 100000:
        return None, 0, "site_count_limit_or_empty"
    xyz = np.array([[s.fract.x, s.fract.y, s.fract.z] for s in expanded]) % 1
    quant = np.rint(xyz * 10**DIGITS).astype(np.int64) % 10**DIGITS
    seen = {}
    retained = []
    for site, position in zip(expanded, quant):
        key = tuple(position)
        kind = (site.element.name, site.charge)
        if key in seen:
            previous_kind, previous_site = seen[key]
            if previous_kind != kind:
                return None, 0, "conflicting_periodic_site_species"
            delta = np.array(
                [
                    site.fract.x - previous_site.fract.x,
                    site.fract.y - previous_site.fract.y,
                    site.fract.z - previous_site.fract.z,
                ]
            )
            delta -= np.rint(delta)
            cart = st.cell.orthogonalize(gemmi.Fractional(*delta))
            distance = math.sqrt(cart.x**2 + cart.y**2 + cart.z**2)
            if distance > 1e-5:
                return None, 0, "periodic_site_rounding_conflict"
        else:
            seen[key] = (kind, site)
            retained.append(site)
    return retained, len(expanded) - len(retained), None


def fingerprint(data, api=False):
    row = None
    try:
        omitted_hydrogen = 0
        repairs = []
        if api:
            row = json.loads(data)
            block, error = csd_block(row)
            if error:
                return dict(status=error)
        else:
            doc, repairs = read_cif(data)
            blocks = [b for b in doc if len(b.find_values("_atom_site_fract_x"))]
            if len(blocks) != 1:
                return dict(status="missing_or_multiple_coordinate_blocks")
            block = blocks[0]
        tags = [
            "_atom_site_type_symbol",
            "_atom_site_fract_x",
            "_atom_site_fract_y",
            "_atom_site_fract_z",
        ]
        table = block.find(tags)
        if table:
            incomplete = [
                i
                for i, site in enumerate(table)
                if any(site[k] in (".", "?", "") for k in (1, 2, 3))
            ]
            if incomplete:
                if any(table[i][0] not in ("H", "D") for i in incomplete):
                    return dict(status="missing_fractional_coordinates")
                # Remove only explicitly listed H/D sites with absent positions.
                # Never invent hydrogen coordinates or discard a heavy atom.
                omitted_hydrogen = len(incomplete)
                for i in reversed(incomplete):
                    table.remove_row(i)
        for tag in ("_atom_site_fract_x", "_atom_site_fract_y", "_atom_site_fract_z"):
            values = list(block.find_values(tag))
            if not values or any(v in (".", "?", "") for v in values):
                return dict(status="missing_fractional_coordinates")
        st = gemmi.make_small_structure_from_block(block)
        if (
            not st.sites
            or not st.cell.is_crystal()
            or not math.isfinite(st.cell.volume)
            or st.cell.volume <= 0
        ):
            return dict(status="invalid_cell_or_sites")
        if any(
            not math.isfinite(s.occ) or s.occ != 1 or s.disorder_group for s in st.sites
        ):
            return dict(status="disorder_or_partial_occupancy")
        if any(s.element.atomic_number == 0 for s in st.sites):
            return dict(status="unknown_element")
        has_symmetry = bool(
            st.symops or st.spacegroup_hm or st.spacegroup_number or st.spacegroup_hall
        )
        allsites, redundant_images, error = periodic_sites(st)
        if error:
            return dict(status=error, parser_repairs=repairs)
        species = [s.element.name + ":" + str(s.charge) for s in allsites]
        labels = sorted(set(species))
        codes = {s: i for i, s in enumerate(labels)}
        xyz = (
            np.array([[s.fract.x, s.fract.y, s.fract.z] for s in allsites], dtype=float)
            % 1
        )
        if not np.isfinite(xyz).all():
            return dict(status="nonfinite_coordinates")
        kind = np.array([codes[s] for s in species], dtype=np.int64)
        counts = collections.Counter(species)
        rare = min(counts, key=lambda s: (counts[s], s))
        anchors = np.flatnonzero(kind == codes[rare])
        # Bound origin canonicalization cost without claiming invariance when capped.
        origin_mode = (
            "all_rarest_species_origins"
            if len(anchors) <= MAX_ANCHORS
            else "fixed_origin_only"
        )
        origins = (
            [xyz[i] for i in anchors] if len(anchors) <= MAX_ANCHORS else [np.zeros(3)]
        )
        best = None
        bestxyz = None
        bestkind = None
        for origin in origins:
            transformed = (xyz - origin) % 1
            quant = (np.rint(transformed * 10**DIGITS).astype(np.int64)) % (10**DIGITS)
            order = np.lexsort((quant[:, 2], quant[:, 1], quant[:, 0], kind))
            packed = (
                np.column_stack((kind[order], quant[order])).astype("<i8").tobytes()
            )
            if best is None or packed < best:
                best = packed
                bestxyz = transformed[order]
                bestkind = kind[order]
        # Withhold quantized duplicate positions; do not drop them to force a match.
        quant_positions = np.rint(bestxyz * 10**DIGITS).astype(np.int64) % (10**DIGITS)
        if len(np.unique(quant_positions, axis=0)) != len(xyz):
            return dict(status="overlapping_quantized_sites")
        cell = list(st.cell.parameters)
        mode = "declared_symmetry" if has_symmetry else "assumed_P1"
        key = sha(
            json.dumps(
                [VERSION, labels, [round(v, 6) for v in cell], mode],
                separators=(",", ":"),
            ).encode()
            + best
        )
        # Cell conventions remain explicit. Fractional occupancy is not rounded away.
        payload = dict(
            cell=cell,
            labels=labels,
            kinds=bestkind.tolist(),
            fractional=bestxyz.tolist(),
            partial_hydrogen=bool(omitted_hydrogen),
            symmetry_mode=mode,
        )
        elemental = collections.Counter(s.element.name for s in allsites)
        divisor = math.gcd(*elemental.values())
        reduced = json.dumps(
            sorted((k, v // divisor) for k, v in elemental.items()),
            separators=(",", ":"),
        )
        density = (
            sum(s.element.weight for s in allsites) * 1.66053906660 / st.cell.volume
        )
        return dict(
            status="ordered_expanded",
            quality=(
                "ordered_observed_sites_H_incomplete"
                if omitted_hydrogen
                else "ordered_as_provided"
            ),
            omitted_unlocated_hydrogen_sites=omitted_hydrogen,
            hydrogen_policy=(
                "missing_H_not_generated" if omitted_hydrogen else "as_provided"
            ),
            sites=len(allsites),
            parser_repairs=repairs,
            collapsed_periodic_images=redundant_images,
            composition=json.dumps(dict(sorted(elemental.items()))),
            composition_key=reduced,
            volume=st.cell.volume,
            density=density,
            coordinate_key=key,
            origin_mode=origin_mode,
            symmetry_mode=mode,
            payload=zlib.compress(
                json.dumps(payload, separators=(",", ":")).encode(), 3
            ),
        )
    except Exception as e:
        return dict(status="parse_error", error=str(e)[:600])


def verify_bucket(payloads):
    """Common quantized bins plus tight diameter bounds; never tolerance chaining."""
    decoded = [json.loads(zlib.decompress(p)) for p in payloads]
    if not decoded:
        return False
    a = decoded[0]
    cells = np.array([p["cell"] for p in decoded])
    if np.max(np.ptp(cells, axis=0)) > 1.01e-6:
        return False
    for p in decoded:
        if (
            p["labels"] != a["labels"]
            or p["kinds"] != a["kinds"]
            or p["symmetry_mode"] != a["symmetry_mode"]
        ):
            return False
    xyz = np.array([p["fractional"] for p in decoded])
    d = xyz - xyz[0]
    d -= np.rint(d)
    # Conservative Cartesian bound via sum of basis-vector lengths.
    bound = np.max(np.ptp(d, axis=0)) * sum(np.max(cells[:, :3], axis=0))
    return bool(bound <= 1e-3)
