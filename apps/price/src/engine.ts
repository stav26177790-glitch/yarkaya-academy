/** Pure decimal arithmetic: coefficient / 10^scale; no binary money operations. */
type Dec = { n: bigint; s: number };
const pow = (s: number) => 10n ** BigInt(s);
function norm(n: bigint, s: number): Dec {
  while (s > 0 && n % 10n === 0n) { n /= 10n; s--; }
  return { n, s };
}
export function decimal(value: string): Dec {
  if (!/^-?\d+(?:[.,]\d+)?$/.test(value) || value.length > 40) throw new Error("Некорректное число");
  const [a,b=""] = value.replace(",",".").split(".");
  return norm(BigInt(a + b),b.length);
}
const add=(a:Dec,b:Dec)=>{const s=Math.max(a.s,b.s);return norm(a.n*pow(s-a.s)+b.n*pow(s-b.s),s)};
const mul=(a:Dec,b:Dec)=>norm(a.n*b.n,a.s+b.s);
const sub=(a:Dec,b:Dec)=>add(a,{n:-b.n,s:b.s});
const cmp=(a:Dec,b:Dec)=>{const n=sub(a,b).n;return n<0n?-1:n>0n?1:0};
const d=(x:string)=>decimal(x);
const max=(a:Dec,b:Dec)=>cmp(a,b)>=0?a:b;
export function display(a:Dec):string {
  const negative=a.n<0n;const digits=(negative?-a.n:a.n).toString().padStart(a.s+1,"0");
  return (negative?"-":"")+(a.s?digits.slice(0,-a.s)+"."+digits.slice(-a.s):digits);
}
export function roundRub(a:Dec):string { if(a.n<0n)throw new Error("Отрицательный итог");const q=pow(a.s);return ((a.n*2n+q)/(q*2n)).toString(); }
export interface Ref { sheet:string;cell:string;unit:string;formula:string|null;version:string;verification:string;value:string;decision?:string }
export interface Option { id:string;label:string;source:Ref;rate:Ref|null }
export type Selectors = Record<"face"|"side"|"font"|"mount"|"led",string>;
export interface Dataset {version:string;formulaVersion:string;product:string;description:string[];warning:string[];defaults:Selectors;options:Record<keyof Selectors,Option[]>;bands:{base:Ref;multiplier:string;formula:Ref}[][];backings:{id:string;label:string;rate:Ref;warning:string}[];minimum:Ref;y27:Ref;pvcMapping:{label:string;key:string;rate:Ref}}
export interface Group {width:string;height:string;count:string}
export interface Input {selectors:Selectors;groups:Group[];logo?:Group & {custom:boolean};backing?:{id:string;width:string;height:string};specialWork?:boolean}
export type State = "calculated"|"invalid"|"missing_rate"|"pending"|"manual";
export interface Component {label:string;amount:string;expression:string;refs:Ref[]}
export interface Result {state:State;rateVersion:string;formulaVersion:string;branch?:number;source:string;input:Input|ManualInput;components:Component[];error?:string;raw?:string;adjustment?:string;total?:string}
export interface ManualInput {name:string;cost:string;reason:string}
class CalcError extends Error {state:State;constructor(state: State,message:string){super(message);this.state=state}}
function positive(x:string,label:string):Dec {try {const n=d(x);if(n.n<=0n)throw Error();return n;}catch{throw new CalcError("invalid",label+": введите положительное число");}}
function quantity(x:string):Dec {const n=positive(x,"Количество");if(n.s!==0)throw new CalcError("invalid","Количество должно быть целым");return n;}
function option(data:Dataset,field:keyof Selectors,id:string):Option {const v=data.options[field].find(x=>x.id===id);if(!v)throw new CalcError("missing_rate","Справочный ключ не найден: "+field);if(field!=="face"&&!v.rate)throw new CalcError("missing_rate","Нет числовой ставки: "+v.label);return v;}
function bandIndex(size:Dec,isLogo:boolean):number {
  if(cmp(size,d("8"))<0||cmp(size,d(isLogo?"90":"130"))>0)throw new CalcError("pending","Размер вне типового диапазона — индивидуальный расчёт");
  return ["14","21","51","91"].filter(x=>cmp(size,d(x))>=0).length;
}
export function calculate(data:Dataset,input:Input):Result {
  const result:Result={state:"calculated",rateVersion:data.version,formulaVersion:data.formulaVersion,source:"Прайс!Y27",input:structuredClone(input),components:[]};
  try {
    const face=option(data,"face",input.selectors.face),side=option(data,"side",input.selectors.side),font=option(data,"font",input.selectors.font),mount=option(data,"mount",input.selectors.mount),led=option(data,"led",input.selectors.led);
    if(mount.id==="L6")throw new CalcError("invalid","Шпильки этого типа предназначены только для нержавейки; Y27 — алюминиевый борт");
    if(/фотопечать|покраска RAL/i.test(face.label))throw new CalcError("pending","Доплата за выбранную отделку не подтверждена в модели Y27. Нужна ручная оценка.");
    const branch=Number(/oracal/i.test(face.label))+Number(/oracal/i.test(side.label));result.branch=branch;
    if(input.specialWork)throw new CalcError("pending","Нестандартное крепление или сложный каркас: требуется технолог и индивидуальный расчёт.");
    if(!input.groups.length&&!input.logo)throw new CalcError("invalid","Добавьте хотя бы одну группу или логотип");
    const rateVal=(x:Ref|null)=>{if(!x)throw new CalcError("missing_rate","Отсутствует ставка");try{return d(x.value)}catch{throw new CalcError("missing_rate","Нечисловая ставка "+x.cell)}};
    let raw=d("0");
    const append=(label:string,amount:Dec,expression:string,refs:Ref[])=>{raw=add(raw,amount);result.components.push({label,amount:display(amount),expression,refs});};
    const group=(g:Group,i:number,logo=false)=>{
      const width=positive(g.width,"Ширина, см"),height=positive(g.height,"Высота, см"),count=quantity(g.count),size=max(width,height);
      const band=bandIndex(size,logo),rule=data.bands[branch]?.[band];
      if(!rule)throw new CalcError("missing_rate","Не найдена формула диапазона");
      const base=rateVal(rule.base),a=rateVal(mount.rate),b=rateVal(side.rate),f=rateVal(font.rate),l=rateVal(led.rate),mult=d(rule.multiplier);
      const rate=mul(mul(mul(add(add(base,a),b),f),l),mult);
      if(rate.n<=0n)throw new CalcError("missing_rate","Неположительная ставка");
      const factor=logo?d("1.3"):d("1"),amount=mul(mul(mul(rate,size),count),factor);
      append(logo?"Типовой логотип":`Группа ${i+1}`,amount,`(${display(base)} + ${display(a)} + ${display(b)}) × ${display(f)} × ${display(l)} × ${display(mult)} × ${display(size)} см × ${display(count)} шт${logo?" × 1,3":""}`,[rule.formula,rule.base,face.source,side.rate!,mount.rate!,font.rate!,led.rate!]);
    };
    input.groups.forEach((g,i)=>group(g,i));
    if(input.logo){if(input.logo.custom)throw new CalcError("pending","Нестандартный логотип — индивидуальный расчёт");group(input.logo,0,true);}
    if(mount.id==="L4"&&!input.backing)throw new CalcError("invalid","Для крепления «Подложка» выберите её тип и размеры");
    if(input.backing){
      if(mount.id!=="L4")throw new CalcError("invalid","Для подложки выберите тип крепления «Подложка»");
      const x=data.backings.find(v=>v.id===input.backing!.id);if(!x)throw new CalcError("missing_rate","Нет ставки подложки");
      const area=max(d("1"),mul(positive(input.backing.width,"Ширина подложки, м"),positive(input.backing.height,"Высота подложки, м")));
      const rate=rateVal(x.rate);append("Подложка: "+x.label,mul(area,rate),`${display(area)} м² × ${display(rate)} ₽/м²`,[x.rate]);
    }
    const minimum=rateVal(data.minimum),total=max(raw,minimum),adjustment=sub(total,raw);
    result.raw=display(raw);result.adjustment=display(adjustment);result.total=roundRub(total);
    return result;
  } catch(e) {
    result.state=e instanceof CalcError?e.state:"invalid";result.error=e instanceof Error?e.message:"Ошибка расчёта";return result;
  }
}
export function manual(data:Dataset,input:ManualInput):Result {
  const r:Result={state:"pending",source:"Ручная оценка",rateVersion:data.version,formulaVersion:"manual",input:structuredClone(input),components:[]};
  if(!input.name.trim()||!input.reason.trim()||!input.cost.trim()){r.error="Для ручной позиции обязательны наименование, стоимость и основание";return r;}
  try{const cost=positive(input.cost,"Стоимость");return {...r,state:"manual",raw:display(cost),adjustment:"0",total:roundRub(cost),components:[{label:input.name,amount:display(cost),expression:input.reason,refs:[]}]};}
  catch(e){return {...r,state:"invalid",error:e instanceof Error?e.message:"Некорректная стоимость"};}
}
export function orderTotal(rows:Result[]):string|null {
 if(!rows.length||rows.some(r=>!["calculated","manual"].includes(r.state)||r.total===undefined))return null;
 return rows.reduce((acc,r)=>acc+BigInt(r.total!),0n).toString();
}
