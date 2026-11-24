"""Extract reported metal-oxo nodes and linkers without computing a full MOFid."""

from linking.network import identity

from structure_descriptors.process import execute


def parse(text):
    """Preserve role-labelled SMILES; never infer atom coverage or multiplicity."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if (
        not lines
        or lines[0] != "# Nodes:"
        or lines.count("# Nodes:") != 1
        or lines.count("# Linkers:") != 1
    ):
        raise ValueError("Unrecognized fragment output headers")
    split = lines.index("# Linkers:")
    values = {"node": lines[1:split], "linker": lines[split + 1 :]}
    assertions = []
    for role, rows in values.items():
        for smiles in rows:
            if smiles.startswith("# Found ") and "simplified net(s)" in smiles:
                continue
            if smiles.startswith("#"):
                raise ValueError("Unexpected fragment output section")
            assertions.append(
                dict(
                    role=role,
                    smiles=smiles,
                    placeholder="*" in smiles,
                    quality="reported_decomposition_unvalidated",
                )
            )
    usable = [row for row in assertions if not row["placeholder"]]
    both = {row["role"] for row in usable} == {"node", "linker"}
    signatures = {}
    if both and len(usable) == len(assertions):
        # A set of fragment types, not a stoichiometric formula or identity proof.
        signature = sorted({(row["role"], row["smiles"]) for row in usable})
        signatures["metal_oxo_fragment_types"] = identity(signature)
    return dict(
        fragments=assertions,
        both_roles_returned=both,
        atom_assignment_coverage=None,
        multiplicities_known=False,
        signatures=signatures,
    )


def compute(config, cif, directory):
    """Run only MOFid's SBU executable; topology and MOFid success are irrelevant."""
    result = execute(
        [config["executable"], str(cif), str(directory / "decomposition")],
        directory,
        config["timeout_seconds"],
    )
    if result["status"] == "completed":
        try:
            result.update(parse(result["stdout"]))
        except ValueError as error:
            result.update(status="invalid_output", error=str(error), signatures={})
    return result
