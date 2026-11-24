"""Read CoRE workbook cells with the source boolean and blank conventions."""

import io
import re
import xml.etree.ElementTree as ET
import zipfile


def xlsx_rows(data):
    """Read workbook rows with the pinned boolean and missing-cell conventions."""
    z = zipfile.ZipFile(io.BytesIO(data))
    ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    strings = [
        "".join(e.itertext()) for e in ET.fromstring(z.read("xl/sharedStrings.xml"))
    ]
    sheets = ET.fromstring(z.read("xl/workbook.xml")).find("s:sheets", ns)
    merged = {}
    for i, sheet in enumerate(sheets, 1):
        rows = []
        for row in ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).findall(
            ".//s:row", ns
        ):
            d = {}
            for c in row:
                k = re.sub("[0-9]", "", c.attrib["r"])
                v = c.findtext("s:v", default="", namespaces=ns)
                d[k] = strings[int(v)] if c.attrib.get("t") == "s" else v
            rows.append(d)
        for row in rows[1:]:
            r = {rows[0][k]: v for k, v in row.items() if k in rows[0]}
            key = r.get("refcode")
            if key:
                merged.setdefault(key, {"refcode": key, "checks": {}})["checks"][
                    sheet.attrib["name"]
                ] = r
    return list(merged.values())
