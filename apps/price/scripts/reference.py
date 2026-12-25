"""Independent Decimal reference for original fixture scenarios.
Uses direct XML cells, not engine or its generated rate table. Generates only private local output.
Excel executable is not involved. Source raw expressions remain in the original manifest.
"""
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
import hashlib,json
from extract_data import read_book,SOURCE,SHA, APP

p,k,b,pvc=read_book()
manifest=json.loads((APP.parents[1]/"specs/price/fixtures.json").read_text())
defaults={"E5":"D3","E6":"E3","J2":"H3","J4":"L3","J6":"P3"}
minimum=D(p["P2"][0].split(" - ")[1].split("р")[0].replace(".",""))
cases=list(manifest["cases"])
# Extra regression cases; no real orders or stored rates.
cases += [
 {"id":"fractional-edges","groups":[[13.99,1],[14,1],[20.99,1],[21,1],[50.99,1],[51,1],[90.99,1],[91,1]]},
 {"id":"wide","groups":[[35,2]],"widths":[45]},
 {"id":"logo-fraction","logo":[90.01,1],"expected_state":"pending"},
 {"id":"letter-max","groups":[[130,1]]},
 {"id":"letter-over","groups":[[130.01,1]],"expected_state":"pending"},
 {"id":"fractional-low","groups":[[7.99,1]],"expected_state":"pending"},
 {"id":"changed-selectors","groups":[[33.2,4]],"E6":"E6","J2":"H4","J4":"L8","J6":"P5"},
 {"id":"zero-width","groups":[[10,1]],"widths":[0],"expected_state":"invalid"},
 {"id":"fractional-quantity","groups":[[15,1.5]],"expected_state":"invalid"},
 {"id":"no-groups","groups":[],"expected_state":"invalid"},
 {"id":"special-work","groups":[[30,1]],"specialWork":True,"expected_state":"pending"},
 {"id":"backing-wrong-mount","groups":[[30,1]],"backing":["Q562",1,1],"expected_state":"invalid"},
 {"id":"backing-missing","groups":[[30,1]],"J4":"L4","expected_state":"invalid"},
 {"id":"mount-not-compatible","groups":[[30,1]],"J4":"L6","expected_state":"invalid"},
 {"id":"unpriced-finish","groups":[[30,1]],"E5":"D116","expected_state":"pending"},
 {"id":"pvc-flat-film-min","groups":[[45,6]],"J4":"L4","backing":["PVC_FLAT_FILM",0.5,0.8]},
 {"id":"pvc-flat-film-area","groups":[[45,6]],"J4":"L4","backing":["PVC_FLAT_FILM",1.25,1.2]},
 {"id":"pvc-flat-plain-min","groups":[[45,6]],"J4":"L4","backing":["PVC_FLAT_PLAIN",0.5,0.8]},
 {"id":"pvc-flat-plain-area","groups":[[45,6]],"J4":"L4","backing":["PVC_FLAT_PLAIN",1.25,1.2]},
 {"id":"pvc-shaped","groups":[[45,6]],"J4":"L4","backing":["Q589",1.25,1.2]},
 {"id":"pvc-flat-missing-size","groups":[[45,6]],"J4":"L4","backing":["PVC_FLAT_FILM",1,None],"expected_state":"invalid"},
 {"id":"backing-below-zero","groups":[[30,1]],"J4":"L4","backing":["Q579",1,-1],"expected_state":"invalid"},
]
def fmt(x): return format(x.normalize(),"f") if x else "0"
def val(table,cell): return D(table[cell][0])
def keyrate(key): return val(k,chr(ord(key[0])+1)+key[1:])
def actual_base(origin,col):
    # Independent, explicit arithmetic per documented base formulas, not extract_data recursion.
    if origin==4:return val(b,col+"4")
    if origin==6:
        return {"L":lambda:val(b,"L6"),"M":lambda:val(b,"M4")+13,"N":lambda:val(b,"N4")+10,"O":lambda:val(b,"O4")+13,"P":lambda:D(b["P6"][1])}[col]()
    return {"L":lambda:val(b,"L9"),"M":lambda:actual_base(6,"M")+13,"N":lambda:actual_base(6,"N")+8,"O":lambda:actual_base(6,"O")+10,"P":lambda:actual_base(6,"P")+12}[col]()
def get_rate(selectors,size):
    band = sum(size>=D(n) for n in (14,21,51,91))
    branch=sum("oracal" in k[selectors[x]][0].lower() for x in ("E5","E6"))
    value=actual_base((4,6,9)[branch],"LMNOP"[band])
    # Explicitly model the documented operation order using Decimal.
    return (value+keyrate(selectors["J4"])+keyrate(selectors["E6"]))*keyrate(selectors["J2"])*keyrate(selectors["J6"])*tuple(map(D,("0.8","1.05","1.05","1.05","0.95")))[band]
def input_for(case):
    selectors={x:case.get(x,y) for x,y in defaults.items()}
    groups=[{"height":str(g[0]),"width":str(case.get("widths",[g[0]]*len(case.get("groups",[])))[i]),"count":str(g[1])} for i,g in enumerate(case.get("groups",[]))]
    result={"selectors":dict(zip(("face","side","font","mount","led"),selectors.values())),"groups":groups}
    if "logo" in case: result["logo"]={"height":str(case["logo"][0]),"width":str(case["logo"][0]),"count":str(case["logo"][1]),"custom":case.get("custom",False)}
    if "backing" in case: result["backing"]={"id":case["backing"][0],"width":str(case["backing"][1] or ""),"height":str(case["backing"][2] or "")}
    if case.get("specialWork"):result["specialWork"]=True
    return selectors,result
def reference(case):
    selectors,inp=input_for(case)
    stated=case.get("expected_state",{"manual":"pending","invalid":"invalid","missing_rate":"missing_rate"}.get(case.get("expect")))
    out={"id":case["id"],"input":inp,"legacy":case.get("expect"),"source":"Independent Decimal recomputation from SRC-003 XML cells; not Excel runtime"}
    if stated:return out|{"state":stated}
    raw=D(0)
    for g in inp["groups"]:
        size=max(D(g["width"]),D(g["height"]))
        raw+=get_rate(selectors,size)*size*D(g["count"])
    if "logo" in inp:
        g=inp["logo"];n=D(g["height"]);raw+=get_rate(selectors,n)*n*D(g["count"])*D("1.3")
    if "backing" in inp:
        g=inp["backing"]
        # Owner-confirmed film mapping, independent of generated data and TS.
        cell={"PVC_FLAT_FILM":"Q584","PVC_FLAT_PLAIN":"Q589"}.get(g["id"],g["id"])
        raw+=max(D(1),D(g["width"])*D(g["height"]))*val(p,cell)
    applied=max(raw,minimum)
    return out|{"state":"calculated","raw":fmt(raw),"adjustment":fmt(applied-raw),"total":str(applied.quantize(D(1),rounding=ROUND_HALF_UP))}
values=[reference(c) for c in cases]
saved=next(v for v in values if v["id"]=="saved")
assert D(saved["raw"])==val(p,"Y27")
assert len(manifest["cases"])==18
# Independent 15 cached rates (changed settings covered by scenario execution).
for branch,row in enumerate((27,29,32)):
    s=defaults|({"E5":"D4"} if branch>=1 else {})|({"E6":"E13"} if branch==2 else {})
    for col,siz in zip("OPQRS",(8,14,21,51,91)):
        # E13 has zero side increment; all other default modifiers match cached cells.
        assert abs(get_rate(s,D(siz))-val(p,col+str(row)))<D("0.000000001")
# Mapping preserves already-existing numeric factor, and never edits original data.
assert pvc["J6"][0]!=k["P3"][0] and val(k,"Q3")==keyrate("P3")
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SHA
target=APP/".local/reference.json";target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(values,ensure_ascii=False,indent=2))
print(f"{len(values)} local reference scenarios; saved Y27 and 15 cache rates match; no Excel runtime.")
