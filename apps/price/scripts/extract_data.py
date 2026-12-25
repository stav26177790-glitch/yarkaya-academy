"""Read only the approved XLSM XML. Never execute macros or visit links."""
import hashlib, json, re
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

APP = Path(__file__).resolve().parents[1]
SOURCE = APP.parents[1] / "sources/price/01.08 PRICE.xlsm"
SHA = "17011cadeca3e18318d9a0373f416b359d3e290af52b08d59203142b4d5e6b2e"

def read_book():
    if SOURCE.stat().st_size != 38377382 or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected source revision")
    with ZipFile(SOURCE) as book:
        strings = ["".join(t.text or "" for t in i.findall(".//{*}t")) for i in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        def sheet(n):
            records = {}
            for c in ET.fromstring(book.read(f"xl/worksheets/sheet{n}.xml")).findall(".//{*}c"):
                v = c.findtext("{*}v", "")
                if c.get("t") == "s": v = strings[int(v)]
                if c.get("t") == "inlineStr": v = "".join(t.text or "" for t in c.findall(".//{*}t"))
                records[c.get("r")] = (v, c.findtext("{*}f"))
            return records
        return tuple(sheet(n) for n in (1,11,12,13))

def numeric(value):
    d = Decimal(value)
    if not d.is_finite(): raise ValueError("Nonfinite numeric source")
    return format(d, "f")

def export():
    p, k, b, pvc = read_book()
    def item(sheet, table, cell, unit, value=None):
        raw, formula = table[cell]
        return {"sheet":sheet,"cell":cell,"unit":unit,"formula":formula,"version":SHA,"verification":"static_xml","value":raw if value is None else value}
    def lookup(col, end, valued, unit):
        values = []
        labels = set()
        for r in range(3,end+1):
            ref = f"{col}{r}"
            label = k.get(ref,("",None))[0]
            if not label: continue
            if label in labels: raise ValueError(f"Duplicate lookup in {col}")
            labels.add(label)
            rate_ref = f"{chr(ord(col)+1)}{r}"
            value = None
            if valued:
                v = k.get(rate_ref, ("",None))[0]
                try: value = item("Справочник",k,rate_ref,unit,numeric(v))
                except (ValueError, ArithmeticError): pass
            values.append({"id":ref,"label":label,"source":item("Справочник",k,ref,"key"),"rate":value})
        return values
    def base(ref, seen=frozenset()):
        if ref in seen: raise ValueError("Cycle")
        raw, f = b[ref]
        if not f: return numeric(raw)
        if re.fullmatch(r"\d+",f): return numeric(f)
        m=re.fullmatch(r"([L-P]\d+)\+(\d+)",f)
        if not m: raise ValueError(f"Unsupported base formula {ref}")
        return numeric(Decimal(base(m[1],seen|{ref}))+Decimal(m[2]))
    formulas = []
    for branch,row,origin in [(0,27,4),(1,29,6),(2,32,9)]:
        bands=[]
        for col,start,coef in zip("OPQRS","LMNOP",["0.8","1.05","1.05","1.05","0.95"]):
            a=f"{col}{row}"; q=f"{start}{origin}"
            expected=(f"('Начальные цены'!{q}+(VLOOKUP($J$4,Справочник!$L:$M,2,0)"
                      "+VLOOKUP($E$6,Справочник!$E:$F,2,0)))*VLOOKUP($J$2,Справочник!$H:$I,2,0)"
                      f"*VLOOKUP($J$6,Справочник!$P:$Q,2,0)*{coef}")
            if p[a][1] != expected: raise ValueError(f"Unsupported formula {a}")
            bands.append({"base":item("Начальные цены",b,q,"RUB/cm",base(q)),
                          "multiplier":coef,"formula":item("Прайс",p,a,"RUB/cm",numeric(p[a][0]))})
        formulas.append(bands)
    options={"face":lookup("D",118,False,""),"side":lookup("E",124,True,"RUB/cm"),
             "font":lookup("H",4,True,"factor"),"mount":lookup("L",8,True,"RUB/cm"),"led":lookup("P",6,True,"factor")}
    defaults={}
    for key,ref in zip(options,("E5","E6","J2","J4","J6")):
        hits=[v["id"] for v in options[key] if v["label"]==p[ref][0]]
        if len(hits)!=1: raise ValueError(f"Missing default {ref}")
        defaults[key]=hits[0]
    m=re.search(r"Световые буквы и лого\s*-\s*([\d.]+)р",p["P2"][0])
    if not m: raise ValueError("Missing minimum")
    backs=[]
    for key in ("Q562","Q566","Q579"):
        row=key[1:]
        labels=re.findall(r'\$M\$20="([^"]+)",\$Q\$'+row,p["Y27"][1])
        label=labels[0] if len(labels)==1 else ""
        if not label: raise ValueError(f"Missing backing description {row}")
        backs.append({"id":key,"label":label,"rate":item("Прайс",p,key,"RUB/m²",numeric(p[key][0])),"warning":p.get("U"+row,("",None))[0]})
    # DEC-PRICE-011: owner-confirmed flat PVC variants reference existing source
    # rates. Their original source row descriptions do not identify film coverage.
    # The separate shaped PVC variant retains its original source identity/rate.
    pvc_variants = [
        ("PVC_FLAT_FILM", "Плоская подложка из ПВХ с плёнкой", "Q584"),
        ("PVC_FLAT_PLAIN", "Плоская подложка из ПВХ без плёнки", "Q589"),
        ("Q589", "Фигурная подложка из ПВХ под световые буквы", "Q589"),
    ]
    pvc_warning = ("Для интерьера. Прайс указывает ограничение 90×150 см только для плоской "
                   "ПВХ-подложки под несветовые буквы; допустимые размеры под световые "
                   "буквы подтвердить с технологом. Учитывайте хрупкость материала при перевозке.")
    for key,label,cell in pvc_variants:
        rate=item("Прайс",p,cell,"RUB/m²",numeric(p[cell][0]))
        if key.startswith("PVC_FLAT"):
            rate.update(verification="owner_confirmed_mapping",decision="DEC-PRICE-011")
        backs.append({"id":key,"label":label,"rate":rate,"warning":pvc_warning})
    data={"version":SHA,"formulaVersion":"Y27/DEC-PRICE-009+011","product":p["E27"][0],
          "description":[p[r][0] for r in ("E28","E29","E30","E31","J29","E33","H33")],
          "warning":[p[r][0] for r in ("J23","U26","U27")],
          "defaults":defaults,"options":options,"bands":formulas,
          "backings":backs,"minimum":item("Прайс",p,"P2","RUB",m[1].replace(".","")),
          "y27":item("Прайс",p,"Y27","RUB"),
          "pvcMapping":{"label":pvc["J6"][0],"key":k["P3"][0],"rate":item("Справочник",k,"Q3","factor",numeric(k["Q3"][0]))}}
    target=APP/"src/generated/price.json"
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Generated local Y27 dataset with source provenance; no source modified.")

if __name__=="__main__": export()
