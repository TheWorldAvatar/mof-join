"""Select dataset-specific layouts and table roles for the shared readers.

Adapters supply headers for headerless tables, choose JSON record layouts and
group archive members. The registry resolves built-in or custom adapters from
the dataset configuration. These rules do not determine physical MOF identity.
"""

import importlib.util
from dataclasses import dataclass


@dataclass
class Adapter:
    """Select a source's layout rules for the shared Reader functions.

    ``name`` chooses the built-in rules below; ``version`` identifies the adapter
    implementation, not the dataset release. Custom adapters can override these
    methods. Table roles describe source organization, not scientific acceptance.
    """

    name: str = "generic"
    version: str = "1"

    def role(self, name):
        """Return the table's source role from its file/member/sheet locator.

        Reader.table() calls this after choosing a parser. Primary, supporting and
        alternate tables are all retained; this label never filters their rows.
        """
        s = name.lower()
        if self.name == "generic":
            return "unclassified"
        if self.name == "arc":
            return (
                "supporting"
                if any(
                    x in s
                    for x in ["cluster", "diverse", "racs.csv", "rdfs.csv", "ml_test"]
                )
                else "primary"
            )
        if self.name == "bio":
            return (
                "primary"
                if "safe-mofs" in s
                or "data.zip!data/raw_data_clean" in s
                or ("metal_data" in s and ".csv" in s)
                else "supporting"
            )
        if self.name == "core2019":
            return (
                "primary"
                if any(
                    x in s
                    for x in ["asr_20241119", "asr_internal_20241119", "fsr_20241119"]
                )
                else "supporting"
            )
        if self.name == "mofsimplify":
            return (
                "primary"
                if "full_tsd_data" in s or "full_ssd_data" in s
                else "alternate_or_supporting"
            )
        if self.name == "qmof":
            return (
                "supporting"
                if "reference_thermo" in s
                else (
                    "alternate_representation"
                    if s.endswith(".csv") or "structure" in s
                    else "primary"
                )
            )
        if self.name == "synmof":
            return (
                "primary"
                if "/databases/" in s and s.endswith(".csv")
                else "alternate_or_supporting"
            )
        if self.name == "ws24":
            return (
                "primary"
                if (
                    "ws24s/labels.csv" in s
                    or "ws14s/labels.csv" in s
                    or "validation_set/sources_labels" in s
                )
                else "supporting"
            )
        if self.name == "mofxdb":
            return "supporting" if "textural_properties" in s else "primary"
        if self.name == "nist":
            return "primary" if "::isotherms" in s else "supporting"
        return "primary"

    def headers(self, name):
        """Supply column names for known headerless lists, otherwise return None.

        Reader.csv() keeps the first row as data when headers are supplied.
        Returning None tells it to read column names from the file's first row.
        Explicit YAML ``options.headers`` takes precedence over this method.
        """
        if self.name == "core2019" and name.endswith("-full_unmodified.csv"):
            return ["source_index", "filename"]
        return None

    def json_layout(self, name):
        """Choose how Reader.json() turns a document into individual records.

        ``columns`` rearranges Park's field-to-record mappings into rows;
        ``array`` reads one record per array item; ``keyed_records`` retains
        outer keys as record locators. ``auto`` reads arrays or preserves a whole
        object without guessing its meaning. YAML options can override this.
        """
        if self.name == "park":
            return "columns"
        if self.name == "qmof":
            return "array"
        if self.name == "core2025" and name.endswith(("_meta_data_SI.json",)):
            return "keyed_records"
        return "auto"

    def json_group(self, member):
        """Return a shared table name for JSON members inside a ZIP, or None.

        Reader.zip() combines these members into one table, retaining each
        member path as its record locator. None leaves files to the usual reader.
        Grouping records does not establish that they describe the same MOF.
        """
        if self.name == "nist":
            return next(
                (
                    s
                    for s in ["Adsorbents", "Adsorbates", "Bibliography"]
                    if "/" + s + "/" in member
                ),
                "isotherms",
            )
        return {"csd": "entries", "mofxdb": "structures"}.get(self.name)


# Each entry uses the shared Reader; comments identify its special Adapter methods.
# Methods not mentioned use their standard behavior (first-row CSV headers,
# automatic JSON layout, no JSON grouping, and primary tables unless specified).
BUILTINS = {
    "arc": Adapter("arc"),  # role(): separate primary and supporting tables.
    "bio": Adapter("bio"),  # role(): select safe-MOF, cleaned and metal data.
    "boyd": Adapter("boyd"),  # Standard methods; shared CSV/CIF readers.
    "core2019": Adapter("core2019"),  # headers(): lists; role(): ASR/FSR.
    "core2025": Adapter("core2025"),  # json_layout(): keyed SI metadata.
    "csd": Adapter("csd"),  # json_group(): combine exported entries.
    "mofsimplify": Adapter("mofsimplify"),  # role(): full stability tables.
    "mofxdb": Adapter("mofxdb"),  # json_group(): structures; role(): textures.
    "nist": Adapter("nist"),  # json_group(): record types; role(): curves.
    "park": Adapter("park"),  # json_layout(): columns to procedure rows.
    "qmof": Adapter("qmof"),  # json_layout(): arrays; role(): table types.
    "synmof": Adapter("synmof"),  # role(): primary database CSVs.
    "ws24": Adapter("ws24"),  # role(): primary stability labels.
    "generic": Adapter("generic"),  # role(): unclassified; standard readers.
}


def resolve(dataset):
    """Return the adapter selected by a loaded YAML dataset definition.

    ``auto`` uses the dataset ID when registered, otherwise generic. Explicit
    names must exist. ``path.py:ClassName`` loads a trusted local Adapter subclass
    relative to the configured root; this executes Python, including during plan.
    No source data are read here. Invalid adapter selections raise an error.
    """
    requested = dataset.get("adapter", "auto")
    if requested == "auto":
        requested = dataset["id"] if dataset["id"] in BUILTINS else "generic"
    if requested in BUILTINS:
        return BUILTINS[requested]
    if not isinstance(requested, str) or ":" not in requested:
        raise ValueError(
            f"Unknown adapter: {requested}; use generic or path.py:ClassName"
        )
    filename, classname = requested.rsplit(":", 1)
    from adapters.config import inside

    path = inside(dataset["root"], filename)
    if path.suffix != ".py" or not path.is_file():
        raise ValueError("Custom adapter must be a local Python file")
    spec = importlib.util.spec_from_file_location("mofs_custom_adapter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    adapter = getattr(module, classname)()
    if not isinstance(adapter, Adapter):
        raise ValueError("Custom adapter must subclass adapters.adapters.Adapter")
    return adapter
