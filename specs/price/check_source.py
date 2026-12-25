"""Static checks for the single approved SRC-003 revision. No Excel runtime."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
source = HERE.parents[1] / "sources/price/01.08 PRICE.xlsm"
manifest = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))
if not __debug__:
    raise RuntimeError("Run without -O")
assert source.stat().st_size == 38377382
assert hashlib.sha256(source.read_bytes()).hexdigest() == manifest["sha256"]


def sheet(index):
    root = ET.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
    cells = {}
    for cell in root.findall(".//{*}c"):
        value = cell.findtext("{*}v", "")
        if cell.get("t") == "s":
            value = strings[int(value)]
        cells[cell.get("r")] = (value, cell.findtext("{*}f"))
    return cells


with ZipFile(source) as book:
    assert book.testzip() is None
    strings = ["".join(t.text or "" for t in item.findall(".//{*}t"))
               for item in ET.fromstring(book.read("xl/sharedStrings.xml"))]
    price, keys, base, pvc = map(sheet, (1, 11, 12, 13))


def lookup(table, address, column):
    key = table[address][0]
    hits = [ref[1:] for ref, (value, _) in keys.items()
            if re.fullmatch(column + r"\d+", ref) and value == key]
    assert len(hits) == 1
    return D(keys[chr(ord(column) + 1) + hits[0]][0])


def initial(ref):
    cached, formula = base[ref]
    if formula is None:
        return D(cached)
    if formula.isdigit():
        return D(formula)
    match = re.fullmatch(r"([M-P]\d+)\+(\d+)", formula)
    assert match, ref
    return initial(match[1]) + D(match[2])


add = lookup(price, "J4", "L") + lookup(price, "E6", "E")
factor = lookup(price, "J2", "H") * lookup(price, "J6", "P")
rates = {}
for row, origin in [(27, 4), (29, 6), (32, 9)]:
    for col, start, multiplier in zip("OPQRS", "LMNOP", ["0.8", "1.05", "1.05", "1.05", "0.95"]):
        ref, src = f"{col}{row}", f"{start}{origin}"
        cached, formula = price[ref]
        assert formula == (
            f"('Начальные цены'!{src}+(VLOOKUP($J$4,Справочник!$L:$M,2,0)"
            "+VLOOKUP($E$6,Справочник!$E:$F,2,0)))*VLOOKUP($J$2,Справочник!$H:$I,2,0)"
            f"*VLOOKUP($J$6,Справочник!$P:$Q,2,0)*{multiplier}"
        ), ref
        rates[ref] = (initial(src) + add) * factor * D(multiplier)
        assert abs(rates[ref] - D(cached)) < D("1e-9"), ref

assert not any("oracal" in price[key][0].lower() for key in ("E5", "E6"))
assert all(not price.get(ref, ("",))[0] for ref in
           "G19 G20 I19 I20 J19 J20 K19 K20 N19 O19 Q20".split())
assert (price["F19"][0], price["F20"][0]) == ("10", "1")
assert rates["O27"] * 10 == D(price["Y27"][0])
assert price["Y27"][1].count("{8,14,21,51,91}") == 5
for address, column in [("J4", "L"), ("E6", "E"), ("J2", "H")]:
    assert lookup(pvc, address, column) == lookup(price, address, column)
assert not any(v == pvc["J6"][0] for k, (v, _) in keys.items() if re.fullmatch(r"P\d+", k))
assert keys["P3"][0] == price["J6"][0]
errors = {k for k, (v, _) in pvc.items() if v == "#N/A"}
linked = {k for k, (_, f) in pvc.items() if "VLOOKUP($J$6," in (f or "")}
assert len(linked) == 36 and errors == linked | {"Q13"}
print("CRC, SHA-256, 15 rate formulas and caches, saved Y27, 37 PVC errors OK")

# Resolve only the lookup keys in a temporary view. Do not edit any rates.
candidate = dict(pvc)
candidate["J6"] = keys["P3"]
for ref in linked:
    calls = re.findall(r"VLOOKUP\(\$(.)\$(.),Справочник!\$(.):\$(.),2,0\)", pvc[ref][1])
    assert len(calls) == (4 if int(ref[1:]) < 37 else 5)
    for col, row, left, right in calls:
        assert ord(right) == ord(left) + 1
        assert lookup(candidate, col + row, left).is_finite()
print("PVC candidate P3: unique numeric lookups in 36/36 formulas")
