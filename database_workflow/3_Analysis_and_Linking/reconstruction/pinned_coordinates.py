"""Fast full-cell coordinate inventory; conservative quantized representation keys.

No framework/physical identity is inferred from a key. Alternative cells not
canonicalized here remain available for later strict matching. All coordinates
and species are retained in a compressed payload for reproducible comparisons.
"""

import collections
import hashlib
import json
import math
import zlib

import gemmi
import numpy as np


def sha(data):
    return hashlib.sha256(data).hexdigest()


VERSION = "gemmi-full-cell-origin-v1"
DIGITS = 7
MAX_ANCHORS = 8


def csd_block(row):
    """Build a CIF block from an ordered CSD asymmetric-unit export."""
    if row.get("status") != "exported":
        return (None, "api_export_error")
    sites = row["asymmetric_unit_sites"]
    if not sites:
        return (None, "no_sites")
    if any(
        (
            s.get("fractional_coordinates") is None or s.get("occupancy") is None
            for s in sites
        )
    ):
        return (None, "missing_sites_or_occupancy")
    if (
        row.get("has_disorder")
        or row.get("disorder", {}).get("assemblies")
        or any((s["occupancy"] != 1 for s in sites))
    ):
        return (None, "disorder_or_partial_occupancy")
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
    return (block, None)


def fingerprint(data, api=False):
    """Expand coordinates and encode the pinned cell and site representation."""
    row = None
    try:
        if api:
            row = json.loads(data)
            block, error = csd_block(row)
            if error:
                return dict(status=error)
        else:
            doc = gemmi.cif.read_string(data.decode("utf-8-sig"))
            blocks = [b for b in doc if len(b.find_values("_atom_site_fract_x"))]
            if len(blocks) != 1:
                return dict(status="missing_or_multiple_coordinate_blocks")
            block = blocks[0]
        for tag in ("_atom_site_fract_x", "_atom_site_fract_y", "_atom_site_fract_z"):
            values = list(block.find_values(tag))
            if not values or any((v in (".", "?", "") for v in values)):
                return dict(status="missing_fractional_coordinates")
        st = gemmi.make_small_structure_from_block(block)
        if (
            not st.sites
            or not st.cell.is_crystal()
            or (not math.isfinite(st.cell.volume))
            or (st.cell.volume <= 0)
        ):
            return dict(status="invalid_cell_or_sites")
        if any(
            (
                not math.isfinite(s.occ) or s.occ != 1 or s.disorder_group
                for s in st.sites
            )
        ):
            return dict(status="disorder_or_partial_occupancy")
        if any((s.element.atomic_number == 0 for s in st.sites)):
            return dict(status="unknown_element")
        has_symmetry = bool(
            st.symops or st.spacegroup_hm or st.spacegroup_number or st.spacegroup_hall
        )
        allsites = st.get_all_unit_cell_sites()
        if not allsites or len(allsites) > 100000:
            return dict(status="site_count_limit_or_empty")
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
            quant = np.rint(transformed * 10**DIGITS).astype(np.int64) % 10**DIGITS
            order = np.lexsort((quant[:, 2], quant[:, 1], quant[:, 0], kind))
            packed = (
                np.column_stack((kind[order], quant[order])).astype("<i8").tobytes()
            )
            if best is None or packed < best:
                best = packed
                bestxyz = transformed[order]
                bestkind = kind[order]
        quant_positions = np.rint(bestxyz * 10**DIGITS).astype(np.int64) % 10**DIGITS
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
        payload = dict(
            cell=cell,
            labels=labels,
            kinds=bestkind.tolist(),
            fractional=bestxyz.tolist(),
            symmetry_mode=mode,
        )
        elemental = collections.Counter((s.element.name for s in allsites))
        divisor = math.gcd(*elemental.values())
        reduced = json.dumps(
            sorted(((k, v // divisor) for k, v in elemental.items())),
            separators=(",", ":"),
        )
        density = (
            sum((s.element.weight for s in allsites)) * 1.6605390666 / st.cell.volume
        )
        return dict(
            status="ordered_expanded",
            sites=len(allsites),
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
    if np.max(np.ptp(cells, axis=0)) > 1.01e-06:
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
    bound = np.max(np.ptp(d, axis=0)) * sum(np.max(cells[:, :3], axis=0))
    return bool(bound <= 0.001)
