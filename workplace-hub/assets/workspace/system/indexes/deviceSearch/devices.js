/* Shared by the local workbench and the standalone offline page. No external assets. */
(() => {
"use strict";
const families=["手册文档","设备说明文件","软件与固件","配置与选件","工程示例","EPLAN 部件","其他资料"];
const [PATH,CAT,BRAND,MODEL,KIND,TITLE,ALIAS,BYTES,MTIME,FAMILY,USAGE,PROTOCOL,LANG]=Array.from({length:13},(_,i)=>i);
const labels={cat:"设备类别",brand:"品牌",model:"系列与型号",usage:"资料用途",protocol:"通信协议",language:"文档语言",format:"文件格式"};
const names=["cat","brand","model","usage","language","format"];
const protocols=r=>(facet(r,"protocol")||"").split(" | ").filter(Boolean);
const fields={cat:CAT,brand:BRAND,model:MODEL,usage:USAGE,protocol:PROTOCOL,language:LANG};
const number=n=>n.toLocaleString("zh-CN");
const collate=new Intl.Collator("zh-CN",{numeric:true});
const family=r=>r[FAMILY]||(r[KIND]==="配套文件"?"配套文件":r[KIND]);
const filename=r=>r[PATH].slice(r[PATH].lastIndexOf("/")+1);
const extension=r=>filename(r).includes(".")?filename(r).split(".").pop().toUpperCase():"无扩展名";
const size=n=>n<1024?n+" B":n<1048576?(n/1024).toFixed(1)+" KB":n<1073741824?(n/1048576).toFixed(1)+" MB":(n/1073741824).toFixed(1)+" GB";
const norm=t=>String(t).normalize("NFKC").toLowerCase().replace(/通讯/g,"通信").replace(/[\s_.·/\\()，,-]+/g,"");
const words=t=>t.replace(/(设备说明文件|设备描述|倍福|西门子|发那科|库卡|康耐视|机器人|吉诺|欧姆龙|汇川|菲尼克斯|雷赛|扫码器|扫码枪|通信|通讯|手册|说明书|调试|接线|中文|选程|启动|软件|变频器|触摸屏|安装包|伺服|焊机|博图|博途)/g," $1 ").split(/[\s，,]+/).map(norm).filter(Boolean);
function el(tag,cls,...args){
 const n=document.createElement(tag);n.className=cls;n.append(...args.filter(x=>x!==null&&x!==undefined));return n
}
const div=(cls,...a)=>el("div",cls,...a), small=t=>el("small","",t), span=(cls,t)=>el("span",cls,t);
function glyph(key){
 const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
 svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
 const p=document.createElementNS(svg.namespaceURI,"path");
 p.setAttribute("d",({search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5",folder:"M2 19V5h7l2 2h9v3M3 20l2-10h17l-2 10z",copy:"M8 8h12v13H8zM4 16V3h12",reset:"M4 4v5h5M4 9a8.5 8.5 0 1 1 0 7",arrow:"M9 6l6 6-6 6",back:"M15 6l-6 6 6 6",file:"M5 3h9l5 5v13H5zM14 3v5h5M9 12h6m-6 4h5"})[key]);svg.append(p);return svg
}
function button(name,call,cls="btn",i="",hint=name){
 const b=el("button",cls,i?glyph(i):null,name);b.type="button";b.onclick=call;
 if(hint){b.title=hint;b.setAttribute("aria-label",hint)}return b
}
function select(title,items,value,choose){
 const sel=el("select","");sel.setAttribute("aria-label",title);sel.title=title;
 if(title!=="排序")sel.add(new Option(title,""));
 for(const item of items)sel.add(new Option(item,item));
 sel.value=value||"";sel.onchange=()=>choose(sel.value);
 if(value&&title!=="排序")sel.classList.add("picked");return sel
}
function facet(r,k){
 if(k==="format")return extension(r);
 if(k==="model"&&r[KIND]==="EPLAN 部件")return "";
 if(k==="protocol"&&!r[PROTOCOL]&&r[KIND]==="通信文件")return "待核对";
 if(k==="language"&&!r[LANG]&&r[FAMILY]==="手册文档")return "未标注";
 return r[fields[k]]||""
}
function details(r){
 const model=r[MODEL].split(" / ");
 return r[KIND]==="EPLAN 部件"&&model.length>1?model[0]+" 等 "+model.length+" 个标识":r[MODEL]
}
function mount(container,io,state={}){
 const frame=div("dv"),filters=div("dv-filters"),toolbar=div("dv-tools"),tabs=div("dv-tabs"),output=div("dv-output");
 const q=el("input","");q.type="search";q.id="query";q.value=state.q||"";q.maxLength=160;
 q.placeholder="输入设备型号、订货号或关键词";q.setAttribute("aria-label","搜索设备资料");
 const clear=button("重置",()=>{for(const k of Object.keys(state))delete state[k];q.value="";load();q.focus()},"link","reset");
 const form=el("form","searchbox",glyph("search"),q,el("button","primary","搜索"));
 form.lastChild.type="submit";
 const all=el("input","");all.type="checkbox";
 const extra=el("label","dv-extra",all,"包含配套文件");
 const header=div("dv-top",form,io.links);
 const expand=button("展开筛选",()=>{
  const open=filters.classList.toggle("expanded");
  expand.setAttribute("aria-expanded",String(open));expand.textContent=open?"收起筛选":"展开筛选"
 },"dv-expand");
 expand.setAttribute("aria-expanded","false");
 const networks=div("dv-networks");
 const block=div("dv-block",tabs,networks,expand,filters);
 const msg=div("dv-msg");msg.setAttribute("role","status");
 frame.append(header,block,toolbar,output,msg);
 container.replaceChildren(frame);
 const popup=el("dialog","dv-dialog");popup.setAttribute("aria-label","设备资料详情");frame.append(popup);
 let request=0,pool=[],allRows=null,timer,flash,stamp,total;
 const memo=new WeakMap();
 function notify(t){
  const parent=popup.open?popup:frame;parent.append(msg);msg.textContent=t;msg.hidden=false;
  clearTimeout(flash);flash=setTimeout(()=>msg.hidden=true,2600)
 }
 msg.hidden=true;
 async function act(op,r){
  try{
   if(op==="copy"){
    try{await navigator.clipboard.writeText(io.full(r[PATH]));notify("已复制完整路径")}
    catch{window.prompt("按 Ctrl+C 复制路径",io.full(r[PATH]))}
   }else await io.action(op,r[PATH])
  }catch(e){notify(e.message)}
 }
 function show(r){
  const actions=div("dv-ops",button("复制路径",()=>act("copy",r),"btn","copy"),button(io.locate,()=>act("locate",r),"btn","folder"));
  if(io.star)actions.prepend(io.star(r[PATH],notify));
  io.visit?.(r[PATH]);
  if(extension(r)==="PDF")actions.append(button("打开 PDF",()=>act("pdf",r),"primary","file"));
  const meta=el("dl","dv-meta");
  for(const [label,v] of [["设备类别",r[CAT]],["品牌",r[BRAND]],[r[KIND]==="EPLAN 部件"?"部件标识":"系列与型号",r[MODEL]],
    ["资料用途",[family(r),r[USAGE]].filter(Boolean).join(" / ")],["通信协议",facet(r,"protocol")],["文档语言",facet(r,"language")],
    ["文件信息",size(r[BYTES])+"　"+new Date(r[MTIME]*1000).toLocaleString("zh-CN")],["位置",io.full(r[PATH])]]){
   if(v)meta.append(el("dt","",label),el("dd","",v))
  }
  popup.replaceChildren(div("dialogHead",el("h2","",filename(r)),button("×",()=>popup.close(),"icon","","关闭")),
   div("dv-body",r[TITLE]?div("note",r[TITLE]):null,meta,actions));popup.showModal()
 }
 async function load(){
  const seq=++request;clearTimeout(timer);all.checked=!!state.include;
  output.replaceChildren(div("empty","正在读取设备索引…"));
  try{
   const d=allRows||await io.load(!!state.include);
   if(seq!==request||!frame.isConnected)return;
   if(Array.isArray(d?.rows)&&!d.rows.length){output.replaceChildren(div("empty","设备库为空。将手册放入 shared/devices，在 shared 中运行 refreshDeviceIndex.cmd 后刷新。"));return}
   if(!d?.rows?.length||d.rows[0].length<13)throw Error("请运行 shared 下的 refreshDeviceIndex.cmd，完成后刷新本页。");
   if(d.total===d.rows.length)allRows=d;
   total=d.total;stamp=d.updated;
   pool=state.include?d.rows:d.rows.filter(r=>r[KIND]!=="配套文件");draw()
  }catch(e){
   if(seq===request){tabs.replaceChildren();networks.replaceChildren();filters.replaceChildren();toolbar.replaceChildren();output.replaceChildren(div("empty",e.message,button("重新读取",load)))}
  }
 }
 all.onchange=()=>{state.include=all.checked;state.start=0;load()};
 function switchTab(t){
  state.family=t;state.start=0;
  for(const k of names)delete state[k];
  draw()
 }
 function draw(){
  const prev=document.activeElement;
  const protocolCounts=new Map();
  for(const row of pool)if(row[PROTOCOL]||row[KIND]==="通信文件"){
   for(const p of protocols(row))protocolCounts.set(p,(protocolCounts.get(p)||0)+1)
  }
  const list=[...protocolCounts.keys()].sort((a,b)=>protocolCounts.get(b)-protocolCounts.get(a));
  if(state.protocol&&!list.includes(state.protocol))list.push(state.protocol);
  function setProtocol(value){
   state.protocol=value;state.start=0;draw()
  }
  const network=select("通信协议",list,state.protocol,setProtocol);
  network.dataset.field="protocol";
  for(const option of network.options)if(option.value)option.textContent+="  ("+(protocolCounts.get(option.value)||0)+")";
  network.title="数字按当前资料库统计，切换资料类型时保留所选协议";
  networks.replaceChildren(network);
  for(const p of list.filter(v=>v!=="待核对").slice(0,5)){
   const b=button(p,()=>setProtocol(state.protocol===p?"":p),state.protocol===p?"dv-proto active":"dv-proto");
   b.setAttribute("aria-pressed",String(state.protocol===p));networks.append(b)
  }
  if(state.protocol)networks.append(button("清除协议",()=>setProtocol(""),"link"));
  const networkRows=state.protocol?pool.filter(r=>protocols(r).includes(state.protocol)):pool;
  const counts=new Map();
  for(const row of networkRows)counts.set(family(row),(counts.get(family(row))||0)+1);
  const familiesNow=["",...families,...(state.include?["配套文件"]:[])];
  if(!familiesNow.includes(state.family))state.family="";
  tabs.replaceChildren();
  for(const t of familiesNow){
   const b=button(t||"全部",()=>switchTab(t),t===state.family?"on":"");
   b.setAttribute("aria-pressed",String(t===state.family));
   b.append(span("dv-count",number(t?(counts.get(t)||0):networkRows.length)));tabs.append(b)
  }
  let filtered=state.family?networkRows.filter(r=>family(r)===state.family):networkRows;
  const selectors=[];
  for(const k of names){
   const values=[...new Set(filtered.map(r=>facet(r,k)).filter(Boolean))].sort(collate.compare);
   if(!values.includes(state[k]))delete state[k];
   if(values.length>1||state[k]||values.length===1&&filtered.some(r=>!facet(r,k))){
    const sel=select(labels[k],values,state[k],v=>{
     state[k]=v;state.start=0;
     if(k==="cat"){delete state.brand;delete state.model}
     if(k==="brand")delete state.model;
     draw()
    });
    sel.dataset.field=k;selectors.push(sel)
   }
   if(state[k])filtered=filtered.filter(r=>facet(r,k)===state[k]||
    (k==="cat"&&state[k]==="设备说明文件"&&family(r)==="设备说明文件"))
  }
  const picked=names.filter(k=>state[k]).length;
  expand.textContent=(filters.classList.contains("expanded")?"收起筛选":"展开筛选")+(picked?" · 已选 "+picked+" 项":"");
  filters.replaceChildren(...selectors,clear);
  const tokens=words(state.q||"");
  const score=new Map();
  if(tokens.length){
   filtered=filtered.filter(r=>{
    if(!memo.has(r))memo.set(r,norm(r.slice(0,7).concat(r.slice(9)).join(" ")));
    if(!tokens.every(t=>memo.get(r).includes(t)))return false;
    const f=norm(filename(r)),m=norm(r[MODEL]),title=norm(r[TITLE]);
    score.set(r,tokens.reduce((s,t)=>s+(m===t||f===t?18:f.includes(t)?10:m.includes(t)?7:title.includes(t)?5:0),0));return true
   })
  }
  const sort=state.sort||"推荐排序";
  const rank=r=>r[KIND]==="配套文件"?9:r[KIND]==="手册文档"&&extension(r)==="PDF"?0:r[KIND]==="通信文件"&&extension(r)!=="ZIP"?1:2;
  filtered=[...filtered].sort((a,b)=>sort==="最近修改"?b[MTIME]-a[MTIME]:sort==="文件名称"?collate.compare(filename(a),filename(b)):
    sort==="文件大小"?b[BYTES]-a[BYTES]:(score.get(b)||0)-(score.get(a)||0)||rank(a)-rank(b)||a[PATH].length-b[PATH].length||collate.compare(a[PATH],b[PATH]));
  const per=24, start=state.start>=filtered.length?0:state.start||0;
  const pager=div("dv-pager");
  function change(delta){state.start=start+delta;draw();frame.scrollIntoView({block:"start"})}
  if(filtered.length>per){
   const left=button("",()=>change(-per),"icon","back","上一页"),right=button("",()=>change(per),"icon","arrow","下一页");
   left.disabled=!start;right.disabled=start+per>=filtered.length;
   pager.append(left,span("",(start/per+1)+" / "+Math.ceil(filtered.length/per)),right)
  }
  const n=el("strong","",number(filtered.length)+" 项结果");n.setAttribute("aria-live","polite");
  toolbar.replaceChildren(n,extra,div("spacer"),select("排序",["推荐排序","最近修改","文件名称","文件大小"],sort,v=>{state.sort=v;state.start=0;draw()}),pager);
  if(!filtered.length){
   output.replaceChildren(div("empty","未找到匹配资料，请减少关键词、重置筛选或勾选包含配套文件。"));return
  }
  const table=div("dv-table",div("dv-line dv-heading",span("","文件名称"),span("","品牌与系列"),span("","资料用途"),span("","操作")));
  for(const r of filtered.slice(start,start+per)){
   const ext=extension(r),tag=ext.length>5?"FILE":ext;
   const tone=({PDF:"rose",EDZ:"purple",XML:"teal",EDS:"teal",GSD:"teal",XLSX:"teal",ZIP:"orange",RAR:"orange","7Z":"orange"})[ext]||"azure";
   const name=filename(r),folder=r[PATH].slice(0,-name.length);
   const item=button("",()=>show(r),"dv-main","","查看 "+name);
   const short=r[TITLE]||folder;
   const caption=div("dv-text",el("strong","",name),small(short));caption.title=folder+name;
   item.append(span("dv-file "+tone,tag),caption);
   const model=r[MODEL].split(" / ").find(v=>tokens.some(t=>t.length>3&&norm(v).includes(t)));
   const brand=div("dv-text",span("",r[BRAND]),small(model||details(r)));brand.title=r[MODEL];
   const usage=div("dv-text",span("",r[USAGE]||r[KIND]),small([facet(r,"protocol")||r[LANG],size(r[BYTES])].filter(Boolean).join(" · ")));
   const line=div("dv-line",item,brand,usage,div("dv-ops",
     io.star?.(r[PATH],notify),
     button("",()=>act("copy",r),"icon","copy","复制路径"),button(io.locate,()=>act("locate",r),"btn","folder")));
   table.append(line)
  }
  const footer=div("dv-foot",small("设备索引共 "+number(total)+" 个文件　更新于 "+stamp));
  if(filtered.length>per){
   const controls=div("dv-pager");
   if(start)controls.append(button("上一页",()=>change(-per)));
   if(start+per<filtered.length)controls.append(button("下一页",()=>change(per)));
   footer.append(controls)
  }else footer.append(small("点击文件名查看详情"));
  output.replaceChildren(table,footer)
  if(prev?.dataset?.field)block.querySelector('[data-field="'+prev.dataset.field+'"]')?.focus({preventScroll:true})
 }
 function submit(){clearTimeout(timer);state.q=q.value.trim();state.start=0;if(pool.length)draw()}
 q.oninput=()=>{clearTimeout(timer);timer=setTimeout(submit,180)};
 form.onsubmit=e=>{e.preventDefault();submit()};
 load()
}
window.WorkplaceDevices={mount};
})();
