import {readFileSync} from "node:fs";
import {test} from "node:test";
import assert from "node:assert/strict";
import {calculate,manual,orderTotal,decimal,roundRub,display,type Dataset,type Input,type Result} from "./engine.ts";
const data:Dataset=JSON.parse(readFileSync(new URL("./generated/price.json",import.meta.url),"utf8"));
const refs:{id:string;input:Input;state:string;raw?:string;adjustment?:string;total?:string;legacy?:string}[]=JSON.parse(readFileSync(new URL("../.local/reference.json",import.meta.url),"utf8"));
const results=new Map<string,Result>();
for(const ref of refs)test("XLSM independent: "+ref.id,()=>{
 const actual=calculate(data,ref.input);
 assert.equal(actual.state,ref.state);
 assert.equal(actual.raw,ref.raw);assert.equal(actual.adjustment,ref.adjustment);assert.equal(actual.total,ref.total);
 if(ref.state!=="calculated")assert.ok(actual.error);
 results.set(ref.id,actual);
});
const saved=refs.find(x=>x.id==="saved")!;
const synthetic:Dataset=structuredClone(data);
synthetic.minimum.value="100";
for(const bands of synthetic.bands)for(const band of bands){band.base.value="10";band.multiplier="1"}
for(const key of ["side","mount","font","led"] as const)for(const item of synthetic.options[key])if(item.rate)item.rate.value=key==="font"||key==="led"?"1":"0";
const groups=(width:string,count="1"):Input=>({selectors:data.defaults,groups:[{width,height:width,count}]});
test("Minimum below/equal/above, no PSU surcharge, round once (synthetic)",()=>{
 const below=calculate(synthetic,groups("9"));assert.deepEqual([below.raw,below.adjustment,below.total],["90","10","100"]);
 const equal=calculate(synthetic,groups("10"));assert.deepEqual([equal.raw,equal.adjustment,equal.total],["100","0","100"]);
 const above=calculate(synthetic,groups("10.05"));assert.deepEqual([above.raw,above.adjustment,above.total],["100.5","0","101"]);
 const multi=calculate(synthetic,{...groups("8"),groups:[...groups("8").groups,...groups("8").groups]});assert.equal(multi.total,"160");
 assert.equal(orderTotal([below,below]),"200");
 assert.equal(orderTotal([above,above]),"202");
 assert.equal(roundRub(decimal("100.499999999999999999")),"100");
 assert.equal(roundRub(decimal("100.500000000000000001")),"101");
 assert.equal(display(decimal("10,05")),"10.05");
});
test("Q20 cannot change cost, snapshots preserved",()=>{
 const input={...saved.input,Q20:"9"} as Input;
 const a=calculate(data,input),b=calculate(data,saved.input);
 assert.equal(a.total,b.total);assert.equal(a.raw,b.raw);
 input.selectors={...input.selectors,face:"unknown"};
 assert.notEqual(a.input,input);
});
test("Manual and incomplete order",()=>{
 const a=manual(data,{name:"Синтетическая работа",cost:"123.5",reason:"Учебная оценка"});
 assert.equal(a.total,"124");assert.equal(a.state,"manual");
 const b=manual(data,{name:"Работа",cost:"99",reason:""});assert.equal(b.state,"pending");assert.equal(b.total,undefined);
 assert.equal(orderTotal([a,b]),null);assert.equal(orderTotal([]),null);
 assert.equal(orderTotal([a,calculate(data,saved.input)]),(124n+BigInt(calculate(data,saved.input).total!)).toString());
});
test("PVC link preserved, same factor and version",()=>{
 const v=data.options.led.find(o=>o.id==="P3")!;
 assert.match(data.pvcMapping.label,/5500-7000/);
 assert.equal(data.pvcMapping.key,v.label);
 assert.equal(data.pvcMapping.rate.value,v.rate!.value);
 assert.equal(data.pvcMapping.rate.version,data.version);
});

test("PVC flat and shaped backing are distinct, with owner-confirmed provenance",()=>{
 const film=data.backings.find(x=>x.id==="PVC_FLAT_FILM")!;
 const plain=data.backings.find(x=>x.id==="PVC_FLAT_PLAIN")!;
 const shaped=data.backings.find(x=>x.id==="Q589")!;
 assert.equal(film.rate.cell,"Q584");assert.equal(plain.rate.cell,"Q589");
 assert.equal(film.rate.decision,"DEC-PRICE-011");assert.equal(plain.rate.decision,"DEC-PRICE-011");
 assert.equal(shaped.rate.cell,"Q589");assert.equal(shaped.rate.verification,"static_xml");
 assert.notEqual(plain.label,shaped.label);
 for(const id of ["pvc-flat-film-min","pvc-flat-plain-area","pvc-shaped"]){
   const a=calculate(data,refs.find(x=>x.id===id)!.input);
   assert.equal(a.state,"calculated");
   const b=a.components.find(c=>c.label.startsWith("Подложка:"));
   assert.ok(b);assert.equal(b.refs[0].cell,id==="pvc-flat-film-min"?"Q584":"Q589");
 }
});
