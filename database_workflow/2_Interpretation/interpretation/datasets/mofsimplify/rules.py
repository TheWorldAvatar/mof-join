"""Interpret CoRE ancestry, stability labels and MOFSimplify's density conflict."""

from interpretation.claims import close, label, reference, scalar
from interpretation.common import number

VERSION = "5"


def density_check(output, fields):
    """Test volume and density dimensions independently; withhold conflicting rho."""
    field = "rho (g/cm^3)" if "rho (g/cm^3)" in fields else "rho"
    if field not in fields:
        return

    def value(*keys):
        """Read one explicit spelling used by the supplied tables."""
        return next((number(fields[k]) for k in keys if k in fields), None)

    rho = number(fields[field])
    poav, fraction = value("POAV (Å^3)", "POAV"), value("POAV_vol_frac")
    vsa, gsa = value("VSA (m^2/cm^3)", "VSA"), value("GSA (m^2/g)", "GSA")
    volume = (
        poav / fraction
        if poav is not None and poav > 0 and fraction and fraction > 0
        else None
    )
    density = vsa / gsa if vsa is not None and vsa > 0 and gsa and gsa > 0 else None
    obs = scalar(
        output,
        fields,
        field,
        "crystal_density",
        "g/cm^3",
        {"method": "provider_field_dimensional_audit"},
    )
    obs["evidence"] = dict(volume_ratio=volume, density_ratio=density, tolerance=0.01)
    if close(rho, volume) and density is not None and not close(rho, density):
        obs.update(
            value=None,
            status="density_field_contains_volume_evidence",
            candidate_meaning="unit_cell_volume",
            candidate_unit="angstrom^3",
        )
    elif not close(rho, density) or close(rho, volume):
        obs.update(value=None, status="density_meaning_unresolved")


def interpret_fields(output, fields, table):
    """Keep reported and predicted stability separate and preserve the CoRE key."""
    density_check(output, fields)
    for field in (
        "assigned_solvent_removal_stability",
        "ANN_predicted_solvent_removal_stability",
        "label (solvent removal stability)",
        "predicted label (solvent removal stability)",
    ):
        label(
            output,
            fields,
            field,
            "solvent_removal_stability",
            "ANN_prediction" if "predicted" in field else "literature_label",
        )
    for field in ("assigned_T_decomp (°C)", "ANN_predicted_T_decomp (°C)"):
        scalar(
            output,
            fields,
            field,
            "decomposition_temperature",
            "K",
            {
                "method": "ANN_prediction"
                if field.startswith("ANN")
                else "literature_extraction"
            },
            (1, 273.15),
            "°C",
            nonnegative=True,
        )
    return


def enrich(output, fields, table):
    """Propose the CoRE source representation while retaining its preparation suffix."""
    reference(
        output,
        fields.get("CoRE_name"),
        "CoRE_name",
        "core2019",
        "reported_source_structure",
        preparation_suffix_retained=True,
    )
