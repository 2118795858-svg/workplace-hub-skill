"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("ticket");
if(token){sessionStorage.setItem("ticket",token);history.replaceState(null,"","/")}
const paths={
 inbox:"M3 14 6 4h12l3 10v6H3zM3 14h5l2 3h4l2-3h5M12 7v5m-2-2 2 2 2-2",
 shelf:"m12 2 3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z",
 edit:"m15 5 4 4M4 20l4.7-1 12-12a2.8 2.8 0 0 0-4-4l-12 12Z",
 home:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
 list:"M3 5h5l2 2h11v13H3zM3 10h18", folder:"M2.5 18V5a1 1 0 0 1 1-1H9l2 2h8a1 1 0 0 1 1 1v3M3 20l2-10h17l-2 10z",
 search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5",
 tia:"M3 3h18v13H3zM8 21h8m-4 0v-5M7 11l3-3 3 3 4-4",
 book:"M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
 code:"M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
 skill:"M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5",
 care:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8.5 11.5l2.5 2.5 5-5",
 review:"M8 8h12v13H8zM4 16V3h12M11 13h6m-6 4h6",
 refresh:"M20 10A8 8 0 0 0 6 6L3 9m0-5v5h5M4 14a8 8 0 0 0 14 4l3-3m-5 0h5v5",
 device:"M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
 manager:"M3 18V5h6l2 2h10v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1ZM9 13h6m-3-3v6",
 doc:"M5 3h9l5 5v13H5zM14 3v5h5M9 12h6m-6 4h5",
 arrow:"M9 6l6 6-6 6", launch:"M7 17 17 7M7 7h10v10",
 copy:"M8 8h12v13H8zM4 16V3h12", clock:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2",
 drive:"M2 12l3-8h14l3 8v7H2zM2 12h20M6 16h1m3 0h1",
 more:"M5 12h14m-6-6 6 6-6 6", help:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9 9a3 3 0 1 1 5 2l-2 2v1m0 3v.1"
};
function icon(key){
 const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
 svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
 const path=document.createElementNS(svg.namespaceURI,"path");path.setAttribute("d",paths[key]);svg.append(path);return svg
}
function el(tag,cls="",...items){
 const e=document.createElement(tag);e.className=cls;e.append(...items.filter(x=>x!==undefined&&x!==null));return e
}
const div=(cls,...a)=>el("div",cls,...a),span=(cls,t)=>el("span",cls,t),sub=t=>el("small","",t);
const head=t=>el("h2","",t), gap=()=>div("spacer"), empty=t=>div("empty",t);
function btn(text,action,i="",cls="btn",tip=""){
 const b=el("button",cls,i?icon(i):null,text||null);b.type="button";b.onclick=action;
 if(tip){b.title=tip;b.setAttribute("aria-label",tip)}return b
}
function field(hint,value=""){
 const f=el("input");f.placeholder=hint;f.value=value;f.setAttribute("aria-label",hint);f.autocomplete="off";f.type="search";return f
}
const count=n=>n==null?"—":n.toLocaleString("zh-CN");
const stamp=t=>t?String(t).slice(0,16).replace("T"," "):"未读取";
function date(n){if(!n)return "—";return new Date(n*1000).toLocaleDateString("sv-SE")}
let toastId;
function toast(msg){
 const host=$("detail").open?$("detail"):document.body;
 host.append($("notice"));$("notice").textContent=msg;$("notice").hidden=false;clearTimeout(toastId);toastId=setTimeout(()=>$("notice").hidden=true,3200)
}
async function api(op,params={}){
 let r;try{
 r=await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json","X-Workplace":token},body:JSON.stringify({op,...params}),keepalive:op==="leave"})
 }catch{throw Error("工作台已断开，请重新双击 workplaceHub.cmd")}
 if(r.status===403)throw Error("会话已失效，请重新双击 workplaceHub.cmd");
 const data=await r.json();if(!r.ok)throw Error(data.error||"操作未完成");return data
}
const run=(op,args)=>api(op,args).then(()=>{
 if(op==="project")visit("project",args.key);
 if(op==="locate")visit("file",args.path);
 if(op==="devicePdf"||op==="deviceLocate")visit("file","shared/"+args.path);
 toast(op==="tool"?"已请求打开工具":op==="devicePdf"?"已请求打开 PDF":"已请求打开资源管理器")
}).catch(e=>toast(e.message));
const tool=key=>run("tool",{key}),folder=key=>run("folder",{key});
function copy(t){navigator.clipboard.writeText(t).then(()=>toast("路径已复制")).catch(()=>toast("请手动选择路径复制"))}
const copyButton=t=>btn("",()=>copy(t),"copy","icon","复制路径");
const dialog=$("detail");
function modal(title,...content){
 $("detailTitle").textContent=title;$("inside").replaceChildren(...content);
 if(!dialog.open)dialog.showModal();$("inside").scrollTop=0
}
$("close").onclick=()=>dialog.close();
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
function proseLine(parent,line,source,back){
 const re=/\[([^\]\n]+)\]\(([^)\n]+)\)/g;
 let pos=0;
 for(const m of line.matchAll(re)){
  parent.append(line.slice(pos,m.index));pos=m.index+m[0].length;
  let path="";
  try{
   const u=new URL(m[2],new URL("/"+source,location.origin));
   if(u.origin===location.origin&&!m[2].startsWith("#"))path=decodeURIComponent(u.pathname.slice(1));
  }catch{}
  if(path&&!path.endsWith("/")){
   const md=/\.md$/i.test(path);
   parent.append(btn(m[1],()=>md?read(path,"preview",back):run("locate",{path}),"","inline",md?"只读预览 "+path:"在文件夹中定位 "+path))
  }else parent.append(m[1])
 }
 parent.append(line.slice(pos))
}
async function read(key,op="document",previous=null){
 try{
 const d=await api(op,op==="preview"?{path:key}:{key});
 const wrap=div("prose");
 // Construct a small safe subset, leaving all HTML and external URLs inert.
 let table=null;
 const back=()=>read(key,op,previous);
 for(const line of d.text.split(/\r?\n/)){
 if(line.startsWith("|")&&line.trimEnd().endsWith("|")){
  if(/^[|:\s-]+$/.test(line))continue;
  const tr=el("tr"),tag=table?"td":"th";
  if(!table){table=el("table");wrap.append(div("tableWrap",table))}
  for(const v of line.trim().slice(1,-1).split("|")){
   const cell=el(tag);proseLine(cell,v.trim(),d.path,back);tr.append(cell)
  }
  table.append(tr);continue
 }
 table=null;
 const tag=line.startsWith("#")?"h3":"p";
 const p=el(tag);proseLine(p,line.replace(/^#+ /,"").replace(/\*\*/g,"")||" ",d.path,back);wrap.append(p)
 }
 modal(d.path.split("/").slice(-2).join(" / "),div("path",previous?btn("返回",previous,"","link"):null,d.path,gap(),starButton("file",d.path),copyButton(absolute(d.path))),wrap);
 visit("file",d.path)
 }catch(e){toast(e.message)}
}
const pages={home:"工作台",inbox:"资料收件箱",shelf:"收藏与最近",list:"项目仪表盘",search:"资料搜索",device:"设备资料",tia:"博图对照",book:"知识库",code:"程序库",skill:"Skill 管理",review:"重复检测",care:"检查与维护"};
const remembered={};
let data,current="home",opts={},serial=0;
const absolute=path=>data.root+"\\"+path.replaceAll("/","\\");
const page=$("page");
function menu(open){$("sidebar").classList.toggle("open",open);$("shade").hidden=!open}
$("menu").onclick=()=>menu(true);$("shade").onclick=()=>menu(false);
function nav(){
 const dock=$("nav");dock.replaceChildren();
 for(const [k,name] of Object.entries(pages)){
 if(k==="book"||k==="review")dock.append(el("hr"));
 const b=btn(name,()=>go(k,remembered[k]||{}),k,k===current?"active":"");
 if(k===current)b.setAttribute("aria-current","page");
 if(k==="list")b.append(gap(),span("num",data.projects.length));
 dock.append(b)
 }
 $("foot").replaceChildren(btn("使用说明",()=>read("help"),"help",""),btn(data.root,()=>folder("root"),"drive","root"))
}
function go(k,args={}){
 if(dialog.open)dialog.close();menu(false);remembered[current]=opts;current=k;opts=args;serial++;
 $("title").textContent=pages[k];document.title=pages[k]+" · Workplace";
 nav();page.replaceChildren();window.scrollTo(0,0);
 ({home,inbox,shelf,list:dashboard,search,device,tia,care,review,book:resources,code:resources,skill:resources})[k]()
}
function device(){
 if(!window.WorkplaceDevices){
  page.append(empty("设备界面暂不可用"),btn("打开独立检索",()=>tool("devices"),"launch"));return
 }
 WorkplaceDevices.mount(page,{
   links:bar(btn("资料目录",()=>folder("devices"),"folder"),btn("独立检索",()=>tool("devices"),"launch")),
   load:include=>api("deviceRows",{include}),
   action:async(op,path)=>{await api(op==="pdf"?"devicePdf":"deviceLocate",{path});visit("file","shared/"+path)},
   star:(path,notify)=>starButton("file","shared/"+path,notify),
   visit:path=>visit("file","shared/"+path),
   full:p=>absolute("shared/"+p),locate:"定位"
 },opts)
}
async function refresh(first=false){
 const b=$("reload");b.disabled=true;
 try{
 await personalQueue;
 data=await api("state");
 $("warnings").replaceChildren(...data.warnings.map(w=>div("warn",w)));
 $("today").textContent=new Date().toLocaleDateString("zh-CN",{month:"long",day:"numeric",weekday:"long"});
 go(current,opts);if(!first)toast("已重新读取清单与检查报告")
 }catch(e){if(!data)page.replaceChildren(empty(e.message));else toast(e.message)}
 finally{b.disabled=false}
}
function searchBox(value,submit){
 const f=el("form","searchbox",icon("search")),input=field("搜索项目、设备型号、图纸或文件名",value);
 input.id="query";input.maxLength=160;
 const b=el("button","primary","搜索");b.type="submit";
 f.append(input,b);f.onsubmit=e=>{e.preventDefault();submit(input.value.trim())};return f
}
const bar=(...a)=>div("bar",...a);
function link(text,action){const b=btn(text,action,"","link");b.append(icon("arrow"));return b}
function home(){
 const direct=q=>go("search",{q});
 const hero=div("hero",head("搜索工作区"),searchBox("",direct),
 div("common",span("","快捷搜索"),...["PLC","BOM","I/O 表","EDZ"].map(t=>btn(t,()=>t==="EDZ"?go("search",{ext:"edz"}):direct(t),"","chip"))));
 const actions=div("actions");
 for(const [key,i,t,s] of [["list","manager","项目仪表盘","进度、待办与版本归档"],["device","device","设备资料","手册、设备说明与软件"],["tia","tia","博图对照","本机归档与虚拟机工程"],["care","care","检查与维护","检查结果与待办"]]){
 const b=btn("",()=>go(key,remembered[key]||{}),"","quick");b.append(div("tile "+i,icon(i)),div("caption",el("strong","",t),sub(s)),gap(),icon("arrow"));
 actions.append(b)
 }
 const recent=homeShelf();
 const report=data.report;
 const health=div("panel health",bar(head("工作区检查"),gap(),link("查看详情",()=>go("care"))));
 if(report){
  const stats=div("stats");
  for(const [label,cls] of [["风险","red"],["待核对","amber"],["提示","blue"]]){
   let n=report.counts[label]||0;
   const b=btn("",()=>go("care",{level:label}),"","stat "+(!n?"green":cls));
   b.append(el("strong","",n),span("",label));stats.append(b)
  }
  health.append(stats);
  for(const f of report.findings.slice(0,3)){
   const b=btn("",()=>issue(f),"","row issue");b.append(span("dot "+tone(f.level),""),span("cut",summary(f)),gap(),icon("arrow"));health.append(b)
  }
  if(!report.findings.length)health.append(empty("本次检查未发现问题"));
  health.append(div("last",icon("clock"),(report.deep?"深度检查  ":"日常检查  ")+stamp(report.time)))
 }else health.append(empty("尚无检查报告，请先运行检查与维护"));
 page.append(hero,actions,div("overview",recent,health),
 div("bottom",span("","统一索引收录 "+count(data.index.total)+" 个文件"),span("","索引更新于 "+stamp(data.index.updated)),gap(),btn("打开统一搜索中心",()=>tool("search"),"launch","link")))
}
function projectRow(p,short=false){
 const b=btn("",()=>project(p),"","row project");
 b.append(div("folder",icon("list")),div("caption",el("strong","cut",p.name),sub(p.key)),gap());
 if(!short)b.append(span("meta",p.archives.length+" 份归档"),span("meta",p.snapshot||"无快照"),span("meta",p.count+" 份资料"));
 b.append(span("date",date(p.latest)),icon("arrow"));return b
}
function projectVersions(p){
 const rows=[bar(btn("返回项目",()=>project(p),"list"),gap(),btn("新建与归档",()=>tool("manager"),"launch","primary")),
  head("项目快照"),sub("按版本号排列，仅显示登记内容。备份包校验和恢复请使用项目管理器。")];
 if(!p.versions.length)rows.push(sub("尚未创建项目快照"));
 for(const v of p.versions)rows.push(div("note",el("strong","",v.version+"　"+stamp(v.created)),v.note));
 rows.push(head("博图与 EPLAN 归档"),sub("文件按索引修改时间排列，现场运行版本另行核实。"));
 if(!p.archives.length)rows.push(sub("索引中暂未发现 ZAP 或 ZW1 文件"));
 for(const a of [...p.archives].sort((a,b)=>b.mtime-a.mtime)){
  const pth=a.path.split("/").slice(3).join("/");
  rows.push(div("row",div("caption",el("strong","",pth.split("/").pop()),sub(date(a.mtime)+"　"+pth)),gap(),
   starButton("file",a.path),copyButton(absolute(a.path)),btn("定位",()=>run("locate",{path:a.path}),"folder")))
 }
 modal(p.name+" · 版本记录",...rows)
}
function project(p){
 visit("project",p.key);
 const items=data.tia.filter(r=>r.key===p.key);
 const paths=div("paths");
 for(const [name,subpath] of [["项目目录",""],["PLC","automation/plc"],["HMI","automation/hmi"],["机器人","automation/robot"],["I/O 与网络","automation/ioAndNetwork"],["EPLAN","electrical/eplan"],["BOM","electrical/bom"],["设计","design"],["调试","commissioning"],["交付","deliverables"]])
 paths.append(btn(name,()=>run("project",{key:p.key,sub:subpath}),"folder"));
 const content=[div("path",p.key,gap(),starButton("project",p.key),copyButton(absolute("projects/industrial-automation/"+p.key))),
 planSummary(p),
 bar(btn("项目说明",()=>read(p.key,"readme"),"doc"),btn("搜索项目资料",()=>go("search",{key:p.key}),"search"),btn("版本记录",()=>projectVersions(p),"manager")),paths,
 sub(p.archives.length+" 份原生归档　"+(p.snapshot?"已登记快照最高版本  "+p.snapshot:"尚未创建项目快照"))];
 if(items.length){
 content.push(bar(head("博图记录"),gap(),link("全部 "+items.length+" 条",()=>go("tia",{key:p.key}))));
 for(const vm of [false,true]){
 const rows=items.filter(r=>r.vm===vm);
 if(!rows.length)continue;
 const known=rows.find(r=>/用户确认(的最新本机归档|当前使用的虚拟机工作工程)/.test(r.note));
 content.push(div("note",el("strong","",vm?"虚拟机工程":"本机记录"),known?known.note:rows.length+" 条记录，当前版本请查对照页"))
 }
 }
 modal(p.name,...content)
}
function list(){
 const f=field("按项目名称或目录筛选",opts.q||""),rows=div("panel");
 const render=()=>{opts.q=f.value;const visible=data.projects.filter(p=>(p.key+p.name).toLowerCase().includes(f.value.trim().toLowerCase()));
 rows.replaceChildren(...visible.map(p=>projectRow(p)));if(!visible.length)rows.append(empty("没有匹配的项目"))};
 f.oninput=render;render();
 page.append(bar(f,gap(),btn("返回仪表盘",()=>go("list",{q:opts.q}),"list"),btn("项目目录",()=>folder("ia"),"folder"),btn("新建与归档",()=>tool("manager"),"launch","primary")),
 bar(sub("按常用资料修改时间排序，快照版本与现场运行版本分别核对。"),gap(),link("归档说明",()=>read("version"))),rows)
}

function select(title,values,value,onchange){
 const s=el("select");s.setAttribute("aria-label",title);
 s.add(new Option(title,""));for(const [key,label] of values)s.add(new Option(label,key));
 s.value=value||"";s.onchange=()=>onchange(s.value);return s
}
function projectSelect(action){return select("全部项目",data.projects.map(p=>[p.key,p.name]),opts.key,action)}
function search(){
 const output=div("results");
 const form=searchBox(opts.q||"",q=>{opts.q=q;render()});
 function set(k,v){opts[k]=v;opts.q=$("query").value;render()}
 const groups=["项目资料","设备资料","工程知识","程序库","Skill 与工具","软件与模板","其他资料"];
 const types=["pdf","xlsx","docx","md","xml","eds","gsd","kop","isp20","edz","elk","dwg","zap20","ap20","scl","zip"];
 const choices=Object.entries(data.protocols).sort((a,b)=>b[1]-a[1]).map(([p,n])=>[p,p+"  ("+n+")"]);
 const protocol=select("通信协议",choices,opts.protocol,v=>set("protocol",v));
 protocol.title="协议数量按统一索引的全部常用文件统计";
 const filters=bar(select("全部分类",groups.map(x=>[x,x]),opts.group,v=>set("group",v)),projectSelect(v=>set("key",v)),
 protocol,select("全部格式",types.map(t=>[t,t.toUpperCase()]),opts.ext,v=>set("ext",v)),btn("重置",()=>go("search"),"refresh","link"),gap(),
 btn("设备检索",()=>go("device",{q:$("query").value,protocol:opts.protocol}),"device"),btn("独立搜索",()=>tool("search"),"launch"));
 filters.classList.add("search-filters");
 async function render(start=0){
 const id=++serial;
 try{
 const r=await api("query",{...opts,start});
 if(serial!==id)return;
 const rows=div("panel");
 const pager=bar(head(count(r.total)+" 条结果"),sub(opts.protocol?"协议来自资料标识，设备支持情况请核对原件":"常用文件，配套文件请到搜索中心查找"),gap());
 if(r.total>40){
  if(start>0)pager.append(btn("上一页",()=>render(start-40)));
  pager.append(span("date",(start/40+1)+" / "+Math.ceil(r.total/40)));
  if(start+40<r.total)pager.append(btn("下一页",()=>render(start+40)))
 }
 for(const x of r.items){
  const row=div("row result",icon("doc"),div("caption",el("strong","",x.name),sub([x.project||x.section,x.kind,x.detail,x.match].filter(Boolean).join("  /  ")),sub(x.path)),gap());
  if(x.protocols.length)row.append(span("tag blue protocol-tag",x.protocols.join(" · ")));
  if(/\.md$/i.test(x.name))row.append(btn("预览",()=>read(x.path,"preview"),"","link"));
  row.append(starButton("file",x.path),copyButton(absolute(x.path)),btn("定位",()=>run("locate",{path:x.path}),"folder"));rows.append(row)
 }
 output.replaceChildren(pager,r.total?rows:empty("没有匹配结果，试试缩短型号或清除筛选条件"));
 window.scrollTo(0,0)
 }catch(e){if(id===serial)output.replaceChildren(empty(e.message))}
 }
 page.append(form,filters,output);render();$("query").focus()
}
function mappingDetail(r){
 const kind=r.vm?"vm":"file";
 visit(kind,r.path);
 const location=r.vm?r.path:absolute(r.path);
 const info=[div("path",location,gap(),starButton(kind,r.path),copyButton(location)),div("note",
   el("strong","",r.vm?"虚拟机盘点　"+r.status:"本机记录"+(r.version?"　TIA V"+r.version:"")),
   "工程内部名称　"+(r.name||"未记录"))];
 if(r.note)info.push(el("p","",r.note));
 if(r.reason)info.push(sub("对照依据　"+r.reason));
 if(r.vm&&r.candidates?.length&&r.status!=="已报废"){
   info.push(head("本机候选文件"),sub("候选仅供核对，不能据此认定工程相同或已下载。"));
   for(const p of r.candidates)info.push(div("path",p,copyButton(absolute(p))))
 }
 const actions=bar(btn("完整对照页",()=>tool("tia"),"launch"));
 if(data.projects.some(p=>p.key===r.key))actions.append(btn("查看对应项目",()=>project(data.projects.find(p=>p.key===r.key)),"list"));
 if(!r.vm)actions.append(btn("定位文件",()=>run("locate",{path:r.path}),"folder"));
 modal(r.project,...info,actions)
}
function tia(){
 const rows=div("panel"),f=field("工程名、项目或路径",opts.q||"");
 function render(){
 opts.q=f.value;
 const seen=data.tia.filter(r=>(!opts.key||r.key===opts.key)&&(!opts.side||(r.vm?"vm":"local")===opts.side)&&(!opts.status||r.status===opts.status)&&
 [r.name,r.path,r.project,r.status,r.note].join(" ").toLowerCase().includes(f.value.trim().toLowerCase()));
 const vmCount=seen.filter(r=>r.vm).length;
 rows.replaceChildren(bar(head(seen.length+" 条记录"),sub("本机 "+(seen.length-vmCount)+"　虚拟机 "+vmCount)));
 for(const r of seen){
  const b=btn("",()=>mappingDetail(r),"","row mapping");
  b.append(span("tag "+(r.vm?"purple":"blue"),r.vm?"虚拟机":"本机"),div("caption",el("strong","",r.path.split(/[\\/]/).pop()),sub(r.project+"　"+r.path)),gap());
  if(r.status)b.append(span("status",r.status));
  b.append(icon("arrow"));rows.append(b)
 }
 if(!seen.length)rows.append(empty("未找到记录，请查看对照页或调整筛选条件"))
 }
 f.oninput=render;
 const status=[...new Set(data.tia.map(r=>r.status).filter(Boolean))].map(x=>[x,x]);
 page.append(bar(f,gap(),btn("盘点说明",()=>read("vm"),"doc"),btn("独立对照页",()=>tool("tia"),"launch")),
 bar(projectSelect(v=>{opts.key=v;render()}),select("全部来源",[["local","本机"],["vm","虚拟机"]],opts.side,v=>{opts.side=v;render()}),
 select("全部登记状态",status,opts.status,v=>{opts.status=v;render()}),btn("重置",()=>go("tia"),"refresh","link"),gap(),sub("上次盘点清单 "+stamp(data.tiaTime)+"，现场版本另核")),rows);render()
}
function resources(){
 const groups={
 book:[["doc","kb","工程知识索引"],["doc","lessons","历史错误与检查项"],["doc","selection","电气选型说明"],["group","工程知识","搜索知识条目"],["folder","kb","打开知识库目录"]],
 code:[["doc","library","程序库与验证范围"],["doc","template","模块登记模板"],["group","程序库","搜索可复用模块与候选"],["folder","library","打开程序库目录"]],
 skill:[["doc","skill","Skill 登记与按需使用规则"],["doc","help","工作台使用说明"],["folder","skill","打开登记目录"]]
 };
 const box=div("panel");
 for(const [op,key,name] of groups[current]){
 const b=btn(name,()=>op==="folder"?folder(key):op==="group"?go("search",{group:key}):read(key),op==="folder"?"folder":op==="group"?"search":"doc","row");
 b.append(gap(),icon("arrow"));box.append(b)
 }
 page.append(box);
 if(current==="book")page.append(bar(btn("设备检索",()=>go("device"),"device"),btn("EDZ 部件库",()=>go("device",{family:"EPLAN 部件"}),"folder"),btn("通用模板",()=>folder("templates"),"folder"),btn("会议记录",()=>folder("meetings"),"folder")));
 if(current==="skill")page.append(div("note","此处可查阅登记和使用说明。打开工作台不会调用或安装 Skill。"))
}
function tone(l){return ({"风险":"red","待核对":"amber","提示":"blue"})[l]||"blue"}
function summary(f){
 const p=data.projects.find(p=>f.path?.includes("/"+p.key+"/")&&f.path.startsWith("projects/industrial-automation/"+p.key+"/"));
 if(p)return p.name.split(" · ")[0]+" · "+f.title;
 if(f.path?.startsWith("knowledgeBase/"))return "知识库 · "+f.title;
 return f.title
}
function issue(f){modal(f.title,span("tag "+tone(f.level),f.level),div("path",f.path,copyButton(f.path)),el("pre","",f.detail||""),div("note",f.action),btn("完整报告",()=>tool("report"),"launch"))}
function care(){
 const r=data.report;
 page.append(bar(btn("启动检查与维护",()=>tool("care"),"care","primary"),btn("完整报告",()=>tool("report"),"launch"),btn("使用说明",()=>read("checks"),"doc"),gap(),sub("上次检查  "+stamp(r?.time))));
 if(!r){page.append(empty("请先启动检查与维护，完成后刷新工作台"));return}
 const box=div("panel");
 const tabs=bar();box.append(tabs);
 for(const level of ["","风险","待核对","提示"]){
 const n=level?r.counts[level]||0:r.findings.length;
 tabs.append(btn((level||"全部")+"  "+n,()=>go("care",{level}),"",(opts.level||"")===level?"primary":"btn"))
 }
 for(const f of r.findings.filter(f=>!opts.level||f.level===opts.level)){
  const b=btn("",()=>issue(f),"","row");b.append(span("tag "+tone(f.level),f.level),div("caption",el("strong","",summary(f)),sub(f.path)),gap(),icon("arrow"));box.append(b)
 }
 if(box.children.length===1)box.append(empty("该分类没有待处理事项"));
 const steps=div("panel",head(r.deep?"深度检查结果":"日常检查结果"));
 for(const item of r.steps)steps.append(div("row",el("strong","",item.area),sub(item.summary)));
 page.append(box,steps)
}
const reload=btn("刷新",()=>refresh(),"refresh","btn","重新读取清单和报告");reload.id="reload";
$("toolbar").append(reload,btn("打开工作区",()=>folder("root"),"folder","btn"));
window.addEventListener("keydown",e=>{
 if(e.key==="Escape")menu(false);
 if((e.ctrlKey&&e.key.toLowerCase()==="k")||e.key==="/"&&!/INPUT|TEXTAREA/.test(e.target.tagName)){
  if(dialog.open||!data)return;
  e.preventDefault();if(!$("query"))go("search");$("query").focus();$("query").select()
 }
});
setInterval(()=>api("ping").catch(()=>{}),45000);
window.addEventListener("pagehide",()=>api("leave").catch(()=>{}));
window.addEventListener("pageshow",e=>{if(e.persisted)refresh()});
refresh(true);
