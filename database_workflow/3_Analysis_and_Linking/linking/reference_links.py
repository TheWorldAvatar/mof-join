"""Qualify reported material references from records and supporting indexes."""

from collections import Counter, defaultdict

from interpretation.normalization import name, usable_name


def reference_indexes(csd_rows, name_rows):
    """Index full CSD references, paper families, names and reported metal sets."""
    names, papers, metal_sets = defaultdict(set), defaultdict(set), defaultdict(set)
    for row in csd_rows:
        family = row["refcode"][:6]
        if row["paper_doi"]:
            papers[row["paper_doi"]].add(family)
        metal_sets[family].add(tuple(row["metals"]))
        for label in row["synonyms"]:
            if usable_name(label):
                names[name(label)].add(family)
    for row in name_rows:
        if usable_name(row["label"]):
            names[name(row["label"])].add(row["family"])
    # Explicitly reviewed whole-name association. Never applied to UiO-66-NH2,
    # composites, or other suffix variants; no measured-sample identity implied.
    names["uio-66"].add("RUBTAK")
    return names, papers, metal_sets


def choose_links(
    label,
    paper,
    elements,
    names,
    papers,
    metal_sets,
    one_subject_in_paper=False,
    one_product_with_metals=False,
):
    """Return evidence-qualified family associations, including unresolved candidates.

    A paper with several products is not sufficient for an accepted assignment.
    Metal agreement is a discriminator only when it uniquely identifies both the
    reported product and the structure family. Unknown metals are not agreement.
    """
    by_name = names.get(name(label), set()) if usable_name(label) else set()
    by_paper = papers.get(paper, set())
    both = by_name & by_paper
    elements = tuple(sorted(elements or []))

    def clash(family):
        known = metal_sets.get(family, set())
        return bool(elements and known and elements not in known)

    if both:
        return [
            (
                f,
                "low" if clash(f) else "high",
                "same_paper" if clash(f) else "material_reference",
                "name_and_doi_metal_conflict" if clash(f) else "name_and_doi",
            )
            for f in sorted(both)
        ]
    result = [
        (
            f,
            "low" if clash(f) else "medium",
            "same_paper" if clash(f) else "material_reference",
            "name_metal_conflict" if clash(f) else "whole_name",
        )
        for f in sorted(by_name)
    ]
    matches = [f for f in by_paper if elements and metal_sets.get(f) == {elements}]
    for family in sorted(by_paper - by_name):
        unique = len(by_paper) == 1 and one_subject_in_paper and not clash(family)
        metal_match = one_product_with_metals and matches == [family]
        result.append(
            (
                family,
                "medium" if unique or metal_match else "low",
                "material_reference" if unique or metal_match else "same_paper",
                "unique_doi"
                if unique
                else "unique_doi_metal"
                if metal_match
                else "doi_candidates",
            )
        )
    return result


def park_links(products, indexes):
    """Link paper-local products; keep procedures with no admissible match."""

    # A product may occur in several procedures with conflicting precursor sets.
    # Treat that conflict as unresolved rather than selecting the first recipe.
    groups = defaultdict(list)
    for row in products:
        groups[row["product_id"]].append(row)
    counts = Counter(v[0]["paper_doi"] for v in groups.values())
    metal_counts = Counter(
        (v[0]["paper_doi"], tuple(v[0]["metals"]))
        for v in groups.values()
        if len(v) == 1
    )
    for product_id, variants in groups.items():
        row = variants[0]
        elements = row["metals"] if len(variants) == 1 else []
        evidence = dict(
            paper_doi=row["paper_doi"],
            label=row["product_label"],
            product_metals=elements,
            conflicting_recipes=len(variants) > 1,
        )
        links = choose_links(
            row["product_label"],
            row["paper_doi"],
            elements,
            *indexes,
            one_subject_in_paper=counts[row["paper_doi"]] == 1 and bool(elements),
            one_product_with_metals=bool(elements)
            and metal_counts[(row["paper_doi"], tuple(elements))] == 1,
        )
        for family, confidence, relation, method in links:
            if len(variants) > 1:
                confidence, relation, method = (
                    "low",
                    "same_paper",
                    "conflicting_product_precursors",
                )
            yield (
                "park",
                product_id,
                family,
                "refcode_family",
                relation,
                confidence,
                method,
                evidence,
            )


def nist_links(curves, indexes):
    """Link each curve's reported subject; preserve composite and modification roles."""
    curves = list(curves)
    per_paper = defaultdict(set)
    for curve in curves:
        per_paper[curve["paper_doi"]].add(curve["adsorbent_key"])
    names, _, _ = indexes
    for curve in curves:
        label, paper = curve["adsorbent_name"], curve["paper_doi"]
        evidence = dict(
            adsorbent=label, paper_doi=paper, measured_sample_structure_resolved=False
        )
        if name(label) == "uio-66":
            yield (
                "nist",
                curve["row_id"],
                "RUBTAK",
                "full_refcode",
                "material_reference",
                "high",
                "reviewed_whole_name",
                evidence,
            )
            continue
        composite = any(marker in name(label) for marker in ("/", "@", "-grafted"))
        for family, confidence, relation, method in choose_links(
            label,
            paper,
            [],
            *indexes,
            one_subject_in_paper=len(per_paper[paper]) == 1,
        ):
            if composite and relation == "material_reference":
                continue
            yield (
                "nist",
                curve["row_id"],
                family,
                "refcode_family",
                relation,
                confidence,
                method,
                evidence,
            )
        normalized = name(label)
        # Delimiters carry a declared relation, never equality. Only explicit
        # composite/grafting language is handled; arbitrary substring matches are not.
        for marker, relation in [
            ("/", "contains"),
            ("@", "contains"),
            ("-grafted", "modified_from"),
        ]:
            if marker in normalized:
                base = normalized.split(marker, 1)[0]
                for family in names.get(base, set()):
                    yield (
                        "nist",
                        curve["row_id"],
                        family,
                        "refcode_family",
                        relation,
                        "medium",
                        "explicit_name_relation",
                        evidence,
                    )
