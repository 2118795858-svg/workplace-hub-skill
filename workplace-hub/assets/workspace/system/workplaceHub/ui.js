"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("ticket");
if(token){sessionStorage.setItem("ticket",token);history.replaceState(null,"","/")}
const paths={
 chat:"M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2ZM8 9h8M8 13h5",
 inbox:"M3 14 6 4h12l3 10v6H3zM3 14h5l2 3h4l2-3h5M12 7v5m-2-2 2 2 2-2",
 shelf:"m12 2 3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z",
 edit:"m15 5 4 4M4 20l4.7-1 12-12a2.8 2.8 0 0 0-4-4l-12 12Z",
 home:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
 list:"M3 5h5l2 2h11v13H3zM3 10h18", folder:"M2.5 18V5a1 1 0 0 1 1-1H9l2 2h8a1 1 0 0 1 1 1v3M3 20l2-10h17l-2 10z",
 search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5",
 tia:"M3 3h18v13H3zM8 21h8m-4 0v-5M7 11l3-3 3 3 4-4",
 notes:"M12 2 21 7v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 9.5l9-5",
 aiRules:"M12 2l8 4v6c0 5-5 9-8 10-3-1-8-5-8-10V6zM8 12l3 3 5-6",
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
const pages={home:"工作台",chat:"AI 对话",inbox:"资料收件箱",shelf:"收藏与最近",list:"项目仪表盘",search:"资料搜索",device:"设备资料",tia:"博图对照",book:"知识库",aiRules:"AI 工作规范",code:"程序库",skill:"Skill 管理",review:"重复检测",care:"检查与维护"};
const remembered={};
let data,current="home",opts={},serial=0;
const absolute=path=>data.root+"\\"+path.replaceAll("/","\\");
const page=$("page");
function menu(open){$("sidebar").classList.toggle("open",open);$("shade").hidden=!open}
$("menu").onclick=()=>menu(true);$("shade").onclick=()=>menu(false);
let workplaceAi=null;
function syncAi(){
 const active=workplaceAi;
 const entry=document.querySelector(".ai-entry");
 if(entry){
  entry.lastChild.textContent=active?active.provider:"离线";
  entry.classList.toggle("is-on",!!active)
 }
 const talk=document.querySelector(".talk-mode");
 if(talk)talk.textContent=active?"AI · "+active.provider:"离线模式";
 const inbox=document.querySelector(".ai-mode"),kg=document.querySelector(".kg-mode");
 if(inbox){
  inbox.textContent=active?"在线辅助 · "+active.provider:"离线模式";
  inbox.classList.toggle("connected",!!active)
 }
 if(kg)kg.textContent=active?"在线 · "+active.provider:"离线"
}
function aiEntry(){
 const b=btn("AI 管理",()=>configureAi(),"care","ai-entry","AI 管理中心");
 b.append(span("",workplaceAi?workplaceAi.provider:"离线"));b.classList.toggle("is-on",!!workplaceAi);return b
}
const aiScopes={inbox:"收件箱分类",history:"历史归档复核",search:"检索词扩展"};
async function configureAi(modeLabel=()=>{},test=null,after=()=>dialog.close(),scope="inbox"){
 try{
  const state=await api("inboxAiConfig"),options=state.services;
  if(workplaceAi&&!state.online){workplaceAi=null;syncAi();modeLabel()}
  const active=workplaceAi;
  const usage=div("ac-status",div("",head(active?"在线辅助 · "+active.provider:"离线模式"),
   sub(active?active.host:"分类与检索在本机完成")),div("ac-meter",el("strong","",state.used+" / "+state.limit),sub("本次调用 · 复用 "+state.hits+" 次")));
  const note=sub("上限按本次启动累计，失败计次。相同请求 5 分钟内可复用，计数不代表账号余额。");
  const title="AI 管理中心";
  if(!active&&state.online){
   modal(title,sub("另一页面保留了在线授权。请先撤销旧授权，再为当前页面设置。"),
    bar(gap(),btn("取消",()=>dialog.close()),btn("撤销并切回离线",async()=>{
     try{await api("inboxAiMode",{enabled:false});dialog.close()}catch(e){toast(e.message)}
    },"","primary")));return
  }
  if(active){
   const off=btn("切回离线",async()=>{
    off.disabled=true;
    try{await api("inboxAiMode",{enabled:false});workplaceAi=null;syncAi();modeLabel();dialog.close()}
    catch(e){toast(e.message);off.disabled=false}
   },"","primary ac-off");
   modal(title,usage,div("ac-row",...Object.entries(aiScopes).map(([id,label])=>div(active.scopes.includes(id)?"ac-enabled":"",label,sub(active.scopes.includes(id)?"已授权":"未授权")))),
    note,sub("调整权限或服务前请先切回离线。切换会清除临时密钥、预览和缓存，已发送的请求无法撤回。"),
    bar(test&&active.scopes.includes("inbox")?btn("虚构示例测试",test):null,gap(),off));return
  }
  const names=Object.keys(options).sort((a,b)=>Number(!!options[b].agent)-Number(!!options[a].agent));
  const first=names.find(k=>options[k].agent&&options[k].ready)||names.find(k=>options[k].ready)||names.find(k=>!options[k].agent);
  const service=select("选择服务",names.map(k=>[k,options[k].agent?k+" · "+(options[k].ready?"已检测":"未检测"):k+" API"]),first,changed);
  service.remove(0);
  const limit=select("调用上限",Array.from({length:20},(_,i)=>[String(i+1),(i+1)+" 次"]),String(state.limit),()=>{});
  limit.remove(0);
  const model=field("模型名称"),key=el("input"),hint=sub(""),message=sub("");
  message.setAttribute("role","status");
  key.type="password";key.autocomplete="new-password";key.maxLength=512;
  const fields=div("ac-grid",el("label","","模型",model),el("label","","API 密钥",key));
  const grants=Object.entries(aiScopes).map(([id,label])=>{
   const box=el("input");box.type="checkbox";box.checked=id===scope;box.value=id;
   return el("label","",box,label)
  });
  const enable=btn("启用在线辅助",async()=>{
   const provider=service.value,agent=options[provider].agent;
   const scopes=grants.filter(g=>g.firstChild.checked).map(g=>g.firstChild.value);
   if(!scopes.length){message.textContent="请至少选择一项授权";return}
   const args={enabled:true,provider,scopes,limit:Number(limit.value)};
   if(!agent)Object.assign(args,{model:model.value,key:key.value});
   enable.disabled=service.disabled=limit.disabled=true;
   grants.forEach(g=>g.firstChild.disabled=true);
   try{
    if(agent){
     message.textContent="正在本机核对登录方式…";
     await api("inboxAiProbe",{provider});
     if(!dialog.open||!enable.isConnected)return
    }
    const result=await api("inboxAiMode",args);
    if(!dialog.open||!enable.isConnected){await api("inboxAiMode",{enabled:false});return}
    workplaceAi=result;syncAi();modeLabel();after()
   }catch(e){message.textContent=e.message}
   finally{key.value="";enable.disabled=service.disabled=limit.disabled=false;grants.forEach(g=>g.firstChild.disabled=false)}
  },"","primary ac-go");
  function changed(){
   const opt=options[service.value];
   fields.hidden=!!opt.agent;model.value=opt.model;key.value="";message.textContent="";
   enable.disabled=state.busy||!!opt.agent&&!opt.ready;
   key.placeholder=opt.ready?"留空使用 "+opt.env:"仅本次使用";
   hint.textContent=opt.agent?(opt.ready?"通过本机 "+service.value+" 使用现有账号额度。启用时仅核对登录方式。":"未找到支持的可执行文件，请检查安装或 PATH。"):"仅连接 "+opt.host+"，按 API 计费。密钥仅在本次会话使用。"
  }
  changed();
  modal(title,usage,
   div("ac-grid",el("label","","服务",service),el("label","","本次调用上限",limit)),fields,
   div("ac-hint",hint,state.detected.length?sub("仅识别，尚未接通 · "+state.detected.join("、")):null),
   div("ac-block",el("strong","","允许使用 AI 的功能"),div("ac-row",...grants),sub("每次发送前核对内容。AI 仅提供建议，文件调整另行确认。")),
   note,bar(message,gap(),btn("保持离线",()=>dialog.close()),enable));
  if(state.busy)message.textContent="上一请求尚未结束，请稍后重新打开";
  dialog.addEventListener("close",()=>{key.value=""},{once:true})
 }catch(e){toast(e.message)}
}

function nav(){
 const dock=$("nav");dock.replaceChildren();
 for(const [k,name] of Object.entries(pages)){
 if(k==="book"||k==="review")dock.append(el("hr"));
 const b=btn(name,()=>go(k,k==="chat"&&current==="project"?{key:opts.key}:remembered[k]||{}),k,k===current?"active":"");
 if(k===current)b.setAttribute("aria-current","page");
 if(k==="list")b.append(gap(),span("num",data.projects.length));
 dock.append(b)
 }
 $("foot").replaceChildren(aiEntry(),div("hub-help",btn("使用说明",()=>read("help"),"help",""),btn("v"+data.version,()=>read("changes"),"","hub-version","查看更新日志")),btn(span("",data.root),()=>folder("root"),"drive","root",data.root))
}
const loaded=new Map();
function asset(src){
 if(!loaded.has(src))loaded.set(src,new Promise((resolve,reject)=>{
  const css=src.endsWith(".css"),node=document.createElement(css?"link":"script");
  if(css){node.rel="stylesheet";node.href=src}else node.src=src;
  node.onload=resolve;
  node.onerror=()=>{node.remove();loaded.delete(src);reject(Error("页面资源加载失败"))};
  document.head.append(node)
 }));
 return loaded.get(src)
}
async function go(k,args={}){
 if(dialog.open)dialog.close();menu(false);remembered[current]=opts;current=k;opts=args;serial++;
 $("title").textContent=pages[k];document.title=pages[k]+" · Workplace";
 nav();page.replaceChildren();window.scrollTo(0,0);
 if(k==="book"||k==="aiRules"){
  const id=serial;
  try{
   await Promise.all([asset("knowledgeCenter.js"),asset("knowledgeCenter.css")]);
   if(id===serial)knowledgeCenter()
  }catch(e){if(id===serial)page.replaceChildren(empty("知识中心暂不可用，请刷新重试"))}
  return
 }
 ;({home,chat,inbox,shelf,list:dashboard,search,device,tia,care,review,code:resources,skill:resources})[k]()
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
async function openBrief(key,focus="",task=""){
 if(!key){modal("选择项目",sub("按项目读取本机摘要"),div("paths",...data.projects.map(p=>btn(p.name,()=>openBrief(p.key,focus,task),"folder"))));return}
 const hold=sub("正在读取项目索引…");
 modal("项目助手",hold);
 try{
  await Promise.all([asset("projectBrief.js"),asset("projectBrief.css")]);
  if(dialog.open&&hold.isConnected)await window.showBrief(key,focus,task,hold)
 }catch(e){if(hold.isConnected)hold.textContent=e.message}
}
function chat(){
 const names=new Map(data.projects.map(p=>[p.key,p.name]));
 let key=names.has(opts.key)?opts.key:"",turn=0;
 const scope=select("全部项目",Array.from(names),key,k=>{key=k;opts.key=k});
 const mode=btn("",()=>configureAi(syncAi,null,()=>dialog.close(),"search"),"","btn talk-mode");
 const feed=div("talk-feed"),input=field("问项目资料、最新程序或归档位置");
 input.id="query";input.maxLength=160;
 const send=el("button","primary","提问");send.type="submit";
 const form=el("form","talk-form",input,send);
 const samples=[["项目资料","帮我找出项目的 BOM 清单","search"],["最新程序","哪个是最新的 PLC 程序？","code"],["归档检查","检查归档有没有错误","care"]];
 const welcome=div("talk-welcome",div("talk-mark",icon("chat")),head("想查什么项目资料？"),
  sub("先在本机查找。你可以直接输入项目名，也可以从上方选择。"),
  div("talk-examples",...samples.map(([label,q,i])=>btn(div("caption",el("strong","",label),sub(q)),()=>ask(q),i,"talk-example"))));
 const reset=()=>{
  turn++;key=opts.key=scope.value=input.value="";feed.replaceChildren(welcome);send.disabled=scope.disabled=false;input.focus()
 };
 const top=bar(scope,btn("项目助手",()=>openBrief(key),"folder","btn project-helper"),gap(),mode,btn("清空",reset,"refresh","link"));
 top.classList.add("talk-top");
 const caption=sub("对话仅在当前页面保留。在线扩展需另行确认，不会自动移动文件。");
 const pane=div("talk panel",top,feed,div("talk-compose",form,caption));
 page.append(pane);syncAi();feed.append(welcome);input.focus();
 function expand(q,k){
  if(!workplaceAi?.scopes.includes("search")){
   configureAi(syncAi,null,()=>{dialog.close();if(workplaceAi?.scopes.includes("search"))expand(q,k)},"search");return
  }
  const active=workplaceAi,draft=el("textarea","talk-draft"),status=sub("仅提交下方问题及固定检索指令。请删去客户名和敏感信息，不发送命中资料或过往对话。");
  draft.value=q;draft.maxLength=160;draft.setAttribute("aria-label","待发送的问题");
  const confirm=btn("确认发送问题",async()=>{
   const question=draft.value.trim();if(!question)return;
   confirm.disabled=draft.disabled=true;status.textContent="正在获取扩展词…";
   try{
    const words=await api("knowledgeExpand",{session:active.session,question,confirm:true});
    if(dialog.open&&confirm.isConnected&&pane.isConnected&&active===workplaceAi){dialog.close();ask(q,k,"",words)}
   }catch(e){status.textContent=e.message;confirm.disabled=draft.disabled=false}
  },"","primary");
  modal("AI 扩展检索词",head(active.provider+" · "+active.host),status,draft,
   sub("扩展词只用于本机补充检索，不决定项目归属或最新版本。"),bar(btn("取消",()=>dialog.close()),gap(),confirm))
 }
 async function ask(q,k=key,choice="",words=[],start=0){
  if(!q||send.disabled)return;
  const id=++turn;
  const card=div("talk-turn",div("talk-question",q),sub("正在查找本机索引…"));
  welcome.remove();feed.append(card);
  if(feed.children.length>8)feed.firstChild.remove();
  send.disabled=scope.disabled=true;
  try{
   const a=await api("inboxAiChat",{question:q,key:k,choice,words,start});
   if(id!==turn||!pane.isConnected)return;
   key=opts.key=scope.value=a.key;
   const label=names.get(key)||(a.choices.length?"待选择":"全部项目");
   card.lastChild.remove();
   card.append(div("talk-source",label+"  /  "+(words.length?"AI 扩展 · 本机匹配":"本机查询")),head(a.title),sub(a.note));
   if(words.length)card.append(sub("扩展词　"+words.join(" · ")));
   if(a.choices.length)card.append(bar(...a.choices.map(code=>btn(names.get(code),()=>ask(q,code,code,words),"","chip"))));
   const rows=div("talk-rows");
   for(const r of a.items){
    if(!r.path){rows.append(sub(r.label));continue}
    const parts=r.path.split(/[\\/]/),name=parts.pop(),p=names.get(parts[2]);
    const detail=div("caption",el("strong","",name),sub([!key&&p,r.label,r.mtime&&date(r.mtime)].filter(Boolean).join(" · ")),
     sub(r.vm?r.path:parts.slice(3).join("/")));
    rows.append(div("talk-result",icon(r.vm?"tia":"doc"),detail,copyButton(r.vm?r.path:absolute(r.path)),
      r.vm||r.unavailable?null:btn("定位",()=>run("locate",{path:r.path}),"","link")))
   }
   if(rows.childElementCount)card.append(rows);
   const actions=bar();
   if(a.intent==="files"&&!words.length)actions.append(btn("AI 扩展检索",()=>expand(q,a.key),"chat","link talk-expand"));
   if(a.intent==="audit")actions.append(btn("查看归档历史",()=>go("inbox",{history:true}),"clock","link"));
   if(a.intent==="latest"&&a.title.includes("PLC"))actions.append(btn("博图对照",()=>go("tia",{key:a.key}),"tia","link"));
   if(a.intent==="brief")card.querySelector(".talk-source").parentElement.lastChild.classList.add("brief-summary");
   if(a.key)actions.append(btn("项目助手",()=>openBrief(a.key,a.focus||"",q),"book","link"));
   if(a.key)actions.append(btn("查看项目",()=>project(data.projects.find(p=>p.key===a.key)),"folder","link"));
   if(a.total>start+a.items.length)actions.append(gap(),btn("下一组",()=>ask(q,a.key,choice,words,start+a.items.length)));
   if(actions.childElementCount)card.append(actions);
  }catch(e){card.lastChild.textContent=e.message}
  finally{if(id===turn){send.disabled=scope.disabled=false;feed.scrollTop=card.offsetTop-feed.offsetTop;input.focus({preventScroll:true})}}
 }
 form.onsubmit=e=>{e.preventDefault();const q=input.value.trim();if(q&&!send.disabled){input.value="";ask(q)}}
}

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
 bar(btn("项目助手",()=>openBrief(p.key),"chat","primary project-helper"),btn("项目说明",()=>read(p.key,"readme"),"doc"),btn("搜索项目资料",()=>go("search",{key:p.key}),"search"),btn("版本记录",()=>projectVersions(p),"manager")),paths,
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
const areaOrder=["需求与协议","设计方案","BOM 与采购","电气图纸","EPLAN","PLC","HMI","机器人","I/O 与网络",
 "系统集成","机械图纸","调试验证","调试工具","参考资料","项目交付","历史归档","项目说明","收件箱"];
function compareAreas([a],[b]){
 const rank=v=>!v?-1:areaOrder.includes(v)?areaOrder.indexOf(v):99;
 return rank(a)-rank(b)
}
function search(){
 const output=div("results"),facets=div("project-facets");
 let timer;
 if(opts.key&&!opts.group)opts.group="项目资料";
 const form=searchBox(opts.q||"",q=>{opts.q=q;render()});
 const input=form.querySelector("input");
 input.placeholder="搜索项目、文件名、型号或文档内容";
 function typing(e){
  if(e.isComposing)return;
  clearTimeout(timer);opts.q=input.value.trim();serial++;
  timer=setTimeout(()=>{if(form.isConnected)render()},120)
 }
 input.oninput=typing;input.oncompositionend=typing;
 function set(k,v){
  opts[k]=v;opts.q=input.value.trim();
  if(k==="key"||k==="group"){
   if(k==="group")opts.topic=opts.area="";
   if(k==="key"&&v)opts.group="项目资料";
   if(k==="group"&&v!=="项目资料")opts.key="";
   projectFilter.value=opts.key||"";groupFilter.value=opts.group||""
  }
  if(k==="area")opts.topic="";
  render()
 }
 function breakdown(tree){
  facets.replaceChildren();
  if(opts.group!=="项目资料")return;
  const line=(label,key,entries)=>{
   const strip=div("facet-choices");
   if(opts[key]&&!entries.some(([k])=>k===opts[key]))entries.unshift([opts[key],0]);
   for(const [name,n] of [["",entries.reduce((sum,x)=>sum+x[1],0)],...entries]){
    const b=btn(name||"全部",()=>set(key,name),"","facet-option");
    b.setAttribute("aria-pressed",String((opts[key]||"")===name));
    b.append(span("",count(n)));strip.append(b)
   }
   facets.append(div("facet-line",sub(label),strip))
  };
  const values=Object.entries(tree).map(([k,v])=>[k,Object.values(v).reduce((a,b)=>a+b,0)]);
  values.sort(compareAreas);
  if(values.length||opts.area)line("专业分类","area",values);
  if(opts.area)line("资料类型","topic",Object.entries(tree[opts.area]||{}).sort((a,b)=>b[1]-a[1]))
 }
 const groups=["项目资料","设备资料","工程知识","程序库","Skill 与工具","软件与模板","其他资料","AI 工作规范"];
 const groupFilter=select("全部分类",[],"",v=>set("group",v));
 const projectFilter=select("全部项目",[],"",v=>set("key",v));
 const protocol=select("通信协议",[],"",v=>set("protocol",v));
 const format=select("全部格式",[],"",v=>set("ext",v));
 const menus={group:groupFilter,key:projectFilter,protocol,ext:format};
 const projects=new Map(data.projects.map(p=>[p.key,p.name]));
 const label=(k,v)=>k==="key"?projects.get(v)||v:k==="ext"?v.toUpperCase():v;
 function fillChoices(choices){
  for(const [k,menu] of Object.entries(menus)){
   const value=opts[k]||"",counts=choices[k];
   const entries=Object.entries(counts).filter(([v])=>v);
   if(k==="group")entries.sort(([a],[b])=>groups.indexOf(a)-groups.indexOf(b));
   else if(k==="key")entries.sort(([a],[b])=>label(k,a).localeCompare(label(k,b),"zh"));
   else entries.sort((a,b)=>b[1]-a[1]);
   if(value&&!counts[value])entries.unshift([value,0]);
   menu.options.length=1;
   for(const [v,n] of entries)menu.add(new Option(label(k,v)+" ("+count(n)+")",v));
   menu.value=value;
   menu.disabled=!entries.length;
   menu.title=menu.disabled?"当前范围暂无可选项":"数量已按其他条件筛选"
  }
 }
 function noMatches(){
  const actions=div("facet-choices");
  for(const k of ["protocol","ext","topic","area","key","group"]){
   if(opts[k])actions.append(btn("清除 "+label(k,opts[k]),()=>set(k,""),"","facet-option"))
  }
  if(opts.q)actions.append(btn("清除关键词",()=>{input.value="";set("q","")},"","facet-option"));
  return div("panel no-matches",head(actions.children.length?"当前条件没有交集，可放宽筛选":"当前索引暂无可搜索资料"),actions)
 }
 const filters=bar(groupFilter,projectFilter,protocol,format,btn("重置",()=>go("search"),"refresh","link"),gap(),
 btn("设备检索",()=>go("device",{q:$("query").value,protocol:opts.protocol}),"device"),btn("独立搜索",()=>tool("search"),"launch"));
 filters.classList.add("search-filters");
 async function render(start=0){
 clearTimeout(timer);const id=++serial;
 try{
 const {q,group,key,protocol:channel,ext,area,topic}=opts;
 const r=await api("query",{q,group,key,protocol:channel,ext,area,topic,start});
 if(serial!==id)return;
 fillChoices(r.choices);
 breakdown(r.facets);
 const rows=div("panel");
 const pager=bar(head(count(r.total)+" 条结果"),sub(opts.protocol?"协议来自资料标识，设备支持情况请核对原件":"常用文件，配套文件请到搜索中心查找"),gap());
 if(r.total>40){
  if(start>0)pager.append(btn("上一页",()=>render(start-40)));
  pager.append(span("date",(start/40+1)+" / "+Math.ceil(r.total/40)));
  if(start+40<r.total)pager.append(btn("下一页",()=>render(start+40)))
 }
 for(const x of r.items){
  const row=div("row result",icon("doc"),div("caption",el("strong","",x.name),sub([...new Set([x.project||x.section,...(x.category||[]),x.kind,x.detail,x.match].filter(Boolean))].join("  /  ")),sub(x.path)),gap());
  if(x.protocols.length)row.append(span("tag blue protocol-tag",x.protocols.join(" · ")));
  if(/\.md$/i.test(x.name))row.append(btn("预览",()=>read(x.path,"preview"),"","link"));
  row.append(starButton("file",x.path),copyButton(absolute(x.path)),btn("定位",()=>run("locate",{path:x.path}),"folder"));rows.append(row)
 }
 output.replaceChildren(pager,r.total?rows:noMatches());
 window.scrollTo(0,0)
 }catch(e){if(id===serial)output.replaceChildren(empty(e.message))}
 }
 page.append(form,filters,facets,output);render();$("query").focus()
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
function notesButton(key,label="Obsidian",cls="btn"){
 const b=btn(label,()=>openNotes(key,b),"notes",cls+" obs-link","在 Obsidian 打开本地导航");
 return b
}
async function openNotes(key,button,action="open"){
 if(button)button.disabled=true;
 try{
  const r=await api("obsidian",{key,action});
  if(action==="folder"||action==="manager")return;
  if(r.opened){if(dialog.open&&$("inside").querySelector(".obs-setup"))dialog.close();toast("已请求在 Obsidian 中打开导航");return}
  const call=(title,op,kind,style="btn")=>{
   const b=btn(title,()=>openNotes(key,b,op),kind,style);return b
  };
  modal("Obsidian · 本地导航",div("note obs-setup",r.ready?"导航库已关联":"复制下方路径，点“管理仓库”，选择“打开本地仓库”并粘贴路径。首次启动时也可选 Open folder as vault。"),
   div("path",r.path,gap(),copyButton(r.path)),
   sub("仅同步导航标题、状态与链接。原库和工程文件保持原位。"),
   bar(call("打开文件夹","folder","folder"),!r.ready?call("管理仓库","manager","launch"):null,gap(),
    call(r.ready?"打开导航":"检查关联并打开","open","notes","primary")))
 }catch(e){
  if(dialog.open)$("inside").prepend(div("warn",e.message));else toast(e.message)
 }
 finally{if(button)button.disabled=false}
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
 if(current==="code")page.append(bar(btn("查看程序关系",()=>go("book",{tab:"module",graph:true}),"book"),notesButton("module")))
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
