"""Cache pymatgen reductions by exact coordinate bytes, not structure equality.

The installed StructureMatcher hashes its reduction-cache keys by composition.
Many distinct MOFs with the same composition consequently require costly structure
equality checks inside that cache. This adapter runs the same reduction function
and matcher, but identifies cached reductions by their immutable input bytes.
"""

from functools import lru_cache

from pymatgen.core import Structure
from pymatgen.core.structure_matcher import SiteOrderedIStructure, StructureMatcher

from geometry.periodic_graph import structure


@lru_cache(maxsize=64)
def reduced(payload, primitive, niggli):
    """Call pymatgen's unchanged reduction recipe without its composition-key cache."""
    implementation = StructureMatcher._get_reduced_istructure.__wrapped__
    return implementation(
        SiteOrderedIStructure.from_sites(structure(payload)), primitive, niggli
    )


class PreparedMatcher(StructureMatcher):
    """Use exact-byte reduction keys while preserving StructureMatcher's search."""

    def __init__(self, payloads, structures, **options):
        super().__init__(**options)
        self.payloads = {id(s): p for s, p in zip(structures, payloads)}

    def _process_species(self, structures):
        """Keep input identity until the reduction step, which returns fresh copies."""
        if self._ignored_species or any(id(s) not in self.payloads for s in structures):
            return super()._process_species(structures)
        return list(structures)

    def _get_reduced_structure(self, struct, primitive_cell=True, niggli=True):
        """Prevent scaling or subsequent matching from mutating cached reductions."""
        payload = self.payloads.get(id(struct))
        if payload is None:
            return super()._get_reduced_structure(struct, primitive_cell, niggli)
        return Structure.from_sites(reduced(payload, primitive_cell, niggli))

    def _strict_match(
        self,
        struct1,
        struct2,
        fu,
        s1_supercell=True,
        use_rms=False,
        break_on_match=False,
    ):
        """Test lattice feasibility before allocating the atom-assignment matrix.

        This is the same lattice generator used by pymatgen's supercell search,
        with the same orientation and tolerances. An empty generator cannot
        produce an alignment. Positive candidates still use the full matcher.
        """
        if fu >= 1:
            source, target = (struct1, struct2) if s1_supercell else (struct2, struct1)
            if next(self._get_lattices(target.lattice, source, fu), None) is None:
                return None
        return super()._strict_match(
            struct1, struct2, fu, s1_supercell, use_rms, break_on_match
        )
