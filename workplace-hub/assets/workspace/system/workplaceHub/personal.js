"use strict";
// Account metadata lives in the local service, independent of the launch port.
let personalQueue=Promise.resolve();
const isStarred=(kind,key)=>data.personal.stars.some(x=>x.kind===kind&&x.key===key);
function updateStar(b){
 const {kind,key}=b.dataset,on=isStarred(kind,key);
 b.title=(on?"取消收藏":"加入收藏")+" · "+key.split(/[\\/]/).pop();
 b.setAttribute("aria-label",b.title);b.setAttribute("aria-pressed",String(on))
}
function changePersonal(payload,notify=toast){
 const work=personalQueue.then(async()=>{
  data.personal=await api("personal",payload);
  document.querySelectorAll(".star").forEach(updateStar);
  page.querySelector(".personal-view")?.redraw(payload.action);
  return true
 });
 personalQueue=work.catch(e=>{notify(e.message);return false});
 return personalQueue
}
function visit(kind,key){
 if(data.personal.tracking&&!data.personal.unavailable)changePersonal({action:"visit",kind,key})
}
function starButton(kind,key,notify=toast){
 const b=btn("",async()=>{
  b.disabled=true;
  await changePersonal({action:isStarred(kind,key)?"unstar":"star",kind,key},notify);
  b.disabled=false
 },"shelf","icon star");
 Object.assign(b.dataset,{kind,key});updateStar(b);return b
}
function switcher(items,value,choose){
 const group=div("switcher");
 for(const [id,title,num] of items){
  const b=btn(title,()=>choose(id),"","switch");
  b.setAttribute("aria-pressed",String(value===id));
  if(num!=null)b.append(span("",num));
  group.append(b)
 }
 return group
}
function describeEntry({kind,key}){
 const p=kind==="project"&&data.projects.find(p=>p.key===key);
 const record=kind==="vm"&&data.tia.find(r=>r.vm&&r.path===key);
 const name=p?p.name:key.split(/[\\/]/).pop();
 const device=/^shared\/(devices|electrical-design\/eplan\/parts)\//.test(key);
 function open(){
  if(kind==="project")return p?project(p):toast("未找到原项目，请核对项目目录");
  if(kind==="vm")return record?mappingDetail(record):toast("上次盘点未找到该路径，请核对博图清单");
  if(/\.md$/i.test(key))return read(key,"preview");
  if(device&&/\.pdf$/i.test(key))return run("devicePdf",{path:key.slice(7)});
  return run("locate",{path:key})
 }
 const verb=kind==="project"?"查看项目":kind==="vm"?"查看盘点":/\.md$/i.test(key)?"预览":device&&/\.pdf$/i.test(key)?"打开 PDF":"定位";
 return {name,verb,open,full:kind==="vm"?key:absolute(kind==="project"?"projects/industrial-automation/"+key:key)}
}
function savedRow(x,compact=false,recent=false){
 const {kind,key,time}=x,{name,open,full,verb}=describeEntry(x);
 const b=btn("",open,"","row project",verb+" · "+full);
 b.append(div("folder",icon(({file:"doc",vm:"tia",project:"list"})[kind])),
 div("caption",el("strong","cut",name),el("small",compact?"cut":"",key)),gap(),
 span("date",compact?stamp(time).slice(5):stamp(time)));
 const row=div("saved-row",b);
 if(!compact){
  row.append(btn(verb,open,"","link"),copyButton(full));
 }
 row.append(starButton(kind,key));
 if(recent&&!compact)row.append(btn("×",()=>changePersonal({action:"forget",kind,key}),"","icon","移除此条记录"));
 return row
}
function emptyShelf(mode){
 return empty(mode==="stars"?"点项目或资料旁的星标，即可在这里快速找到它。":
 data.personal.tracking?"在工作台查看项目或资料后，这里会显示最近访问。":"已暂停记录新的访问。")
}
function homeShelf(){
 const panel=div("panel recent personal-view");
 function render(action){
  const mode=opts.view||"updates";
  if(action==="visit"&&mode!=="recent")return;
  const tabs=switcher([["updates","项目更新"],["stars","收藏夹"],["recent","最近访问"]],mode,v=>{opts.view=v;render()});
  panel.replaceChildren(bar(tabs,gap(),link("查看全部",()=>mode==="updates"?go("list"):go("shelf",{view:mode}))));
  if(mode==="updates"){
   for(const p of data.projects.slice(0,5))panel.append(div("saved-row",projectRow(p,true),starButton("project",p.key)));
   if(!data.projects.length)panel.append(empty("请在项目仪表盘新建项目"))
  }else{
   const items=data.personal[mode].slice(0,5);
   panel.append(...items.map(x=>savedRow(x,true)));
   if(!items.length)panel.append(emptyShelf(mode))
  }
 }
 panel.redraw=render;render();return panel
}
function confirmHistory(){
 const b=btn("确认清空",async()=>{
  b.disabled=true;
  if(await changePersonal({action:"clear",confirm:true}))dialog.close();
  b.disabled=false
 },"","primary");
 modal("清空全部访问记录？",el("p","","将清空当前用户的全部访问记录，包括筛选隐藏的条目。收藏、项目进度和原文件都会保留。"),
 bar(gap(),btn("取消",()=>dialog.close()),b))
}
function shelf(){
 const f=field("搜索名称或路径",opts.q||""),panel=div("panel personal-view"),top=bar(),rows=div("saved-list"),info=bar();
 const kind=select("全部类型",[["project","项目"],["file","资料文件"],["vm","虚拟机工程"]],opts.kind,v=>{opts.kind=v;render()});
 function render(){
  const s=data.personal,mode=opts.view||"stars",history=mode==="recent";
  const tabs=switcher([["stars","个人收藏夹",s.stars.length],["recent","最近访问",s.recent.length]],mode,
    view=>{opts.view=view;render()});
  top.replaceChildren(tabs,gap());
  if(history){
   const clear=btn("清空记录",confirmHistory,"","link");
   clear.disabled=!s.recent.length;
   top.append(btn(s.tracking?"暂停记录":"恢复记录",()=>changePersonal({action:"tracking",enabled:!s.tracking}),"clock"),clear)
  }
  const hint=history?(s.tracking?"仅记录工作台内的访问，最多 "+s.limit+" 条，同一条目只保留最近一次。":"已暂停记录，已有记录仍可查看。"):"按收藏时间排列。取消星标会从收藏夹移除该条目，原文件保留。";
  info.replaceChildren(sub(hint),gap(),sub(history?"最近访问时间":"收藏时间"));
  const q=f.value.trim().toLowerCase();
  const items=s[mode].filter(x=>(!opts.kind||opts.kind===x.kind)&&(!q||(x.key+" "+describeEntry(x).name).toLowerCase().includes(q)));
  rows.replaceChildren(...items.map(x=>savedRow(x,false,history)));
  if(!items.length)rows.append(s[mode].length?empty("没有匹配的条目，请调整筛选条件。"):emptyShelf(mode))
 }
 f.oninput=()=>{opts.q=f.value;render()};
 panel.redraw=action=>{if(action!=="visit"||opts.view==="recent")render()};
 panel.append(top,bar(f,kind,btn("重置",()=>go("shelf",{view:opts.view}),"refresh","link")),info,rows);
 page.append(panel);render()
}

function projectPlan(p){
 const item=Object.hasOwn(data.personal.projects,p.key)?data.personal.projects[p.key]:null;
 return item||{status:"未登记",version:"",tasks:[],rev:0}
}
function knownVersion(p,vm){
 const phrase=vm?"用户确认当前使用的虚拟机工作工程":"用户确认的最新本机归档";
 const matches=data.tia.filter(r=>r.vm===vm&&r.key===p.key&&r.note?.includes(phrase)&&r.status!=="已报废");
 return matches.length===1?matches[0].path.split(/[\\/]/).pop().match(/V\d+(?:\.\d+)+/i)?.[0]||"":""
}
function planSummary(p){
 const plan=projectPlan(p),open=plan.tasks.filter(t=>!t.done);
 return div("plan-summary",bar(el("strong","",plan.status),plan.version?"个人登记 "+plan.version:null,
  sub(open.length+" 项待办"),gap(),btn("编辑进度",()=>editPlan(p,true),"edit","link")),
  ...open.map(t=>div("task-preview",t.text)))
}
function editPlan(p,back=false){
 const plan=projectPlan(p);
 const status=select("未登记",data.personal.statuses.slice(1).map(v=>[v,v]),plan.status==="未登记"?"":plan.status,()=>{});
 status.setAttribute("aria-label","项目状态");
 const version=field("例如 V1.0",plan.version);version.type="text";version.maxLength=64;
 const vm=knownVersion(p,true),local=knownVersion(p,false);
 const records=[vm&&"虚拟机工作工程 "+vm,local&&"本机归档 "+local,p.snapshot&&"快照 "+p.snapshot].filter(Boolean);
 const tasks=div("plan-tasks"),add=btn("＋ 添加待办",()=>addTask({text:"",done:false},true),"","link");
 const counter=sub("");
 function recount(){
  const n=tasks.children.length,done=tasks.querySelectorAll(":checked").length;
  counter.textContent=n?"已完成 "+done+" / "+n:"暂无待办";add.disabled=n>=30
 }
 function addTask(t,focus){
  if(tasks.children.length>=30)return;
  const check=el("input");check.type="checkbox";check.checked=t.done;check.setAttribute("aria-label","标为完成");
  const text=field("填写待办，按回车添加下一项",t.text);text.type="text";text.maxLength=160;
  const row=div("plan-task",check,text,btn("×",()=>{row.remove();recount()},"","icon","移除待办"));
  tasks.append(row);check.onchange=recount;
  text.onkeydown=e=>{if(!e.isComposing&&e.key==="Enter"&&text.value.trim()){e.preventDefault();add.click()}};
  recount();if(focus)text.focus()
 }
 for(const t of plan.tasks)addTask(t);
 recount();
 const close=()=>back?project(p):dialog.close();
 const save=btn("保存",async()=>{
  const items=Array.from(tasks.children,row=>({done:row.firstChild.checked,text:row.children[1].value.trim()}));
  if(items.some(t=>!t.text)){toast("请填写或移除空白待办");return}
  save.disabled=true;
  const ok=await changePersonal({action:"save",kind:"project",key:p.key,status:status.value||"未登记",
   version:version.value,tasks:items,rev:plan.rev});
  if(ok&&save.isConnected){close();toast("已保存到个人仪表盘")}
  save.disabled=false
 },"","primary");
 modal(p.name+" · 编辑进度",div("plan-fields",el("label","","项目状态",status),el("label","","工作版本（个人登记）",version)),
 sub((records.length?records.join("　")+"。":"")+"个人登记仅保存在工作台，不更改工程或博图对照。"),
 bar(head("待办"),counter,gap(),add),tasks,
 div("bar save-plan",sub(plan.updated?"上次保存 "+stamp(plan.updated):"每个项目最多 30 项"),gap(),btn("取消",close),save))
}
function dashboard(){
 if(opts.classic)return list();
 const f=field("按项目名称、目录或待办筛选",opts.q||"");
 const filter=select("全部状态",data.personal.statuses.map(s=>[s,s]),opts.status,v=>{opts.status=v;render()});
 const panel=div("panel personal-view board"),rows=div("board-rows"),stats=div("board-stats");
 function render(action){
  if(action==="visit")return;
  const all=data.projects.map(p=>{
   const plan=projectPlan(p),todo=plan.tasks.filter(t=>!t.done);
   const findings=data.report?.findings.filter(x=>x.path?.startsWith("projects/industrial-automation/"+p.key+"/"))||[];
   return {p,plan,todo,findings}
  });
  const groups=[["","全部项目","list",()=>true],["fav","已收藏","shelf",x=>isStarred("project",x.p.key)],
   ["open","有待办","clock",x=>x.todo.length],["archive","有归档","folder",x=>x.p.archives.length||x.p.snapshot],
   ["done","已完成","care",x=>x.plan.status==="已完成"]];
  stats.replaceChildren();
  const mode=opts.mode||"";
  for(const [key,title,i,match] of groups){
   const b=btn("",()=>{opts.mode=key;render()},i,"board-filter stat-"+i);
   b.append(span("",title),el("strong","",all.filter(match).length));
   b.setAttribute("aria-pressed",String(mode===key));stats.append(b)
  }
  const match=groups.find(g=>g[0]===mode)[3],q=f.value.trim().toLowerCase();
  const visible=all.filter(x=>match(x)&&(!opts.status||opts.status===x.plan.status)&&
   [x.p.name,x.p.key,...x.plan.tasks.map(t=>t.text)].join(" ").toLowerCase().includes(q));
  rows.replaceChildren(div("board-line board-head",...["项目","状态","工作版本","归档与快照","待办",""].map(t=>span("",t))));
  for(const {p,plan,todo,findings} of visible){
   const name=btn("",()=>project(p),"","caption board-name",p.name+" · "+p.key);
   name.append(el("strong","",p.name),sub(p.key));
   const vm=knownVersion(p,true),local=knownVersion(p,false);
   const status=btn(plan.status,()=>editPlan(p),"","plan-state","编辑状态 · "+p.name);
   status.dataset.status=plan.status;
   const version=div("caption board-version",span("",plan.version||vm||"—"));
   if(plan.version||vm)version.append(sub(plan.version?(vm?"个人登记 · 虚拟机 "+vm:"个人登记"):"虚拟机"));
   const archive=btn("",()=>{visit("project",p.key);projectVersions(p)},"","caption board-archive","查看版本记录 · "+p.name);
   archive.append(span("",local?"本机 "+local:p.archives.length?p.archives.length+" 份归档":p.snapshot||"暂无归档"));
   if(local||p.snapshot)archive.append(sub([local&&p.archives.length+" 份归档",p.snapshot&&"快照 "+p.snapshot].filter(Boolean).join(" · ")));
   const tasks=div("caption board-tasks");
   const first=todo.length?todo[0].text:plan.tasks.length?"待办已完成":"添加待办";
   const t=btn("",()=>editPlan(p),"","task-btn",first+" · "+p.name);
   if(todo.length)t.append(span("task-count",todo.length));
   t.append(span("cut",first));tasks.append(t);
   if(findings.length)tasks.append(btn("检查提醒 "+findings.length,()=>modal(p.name+" · 检查提醒",...findings.map(x=>btn(x.title,()=>issue(x),"care","row"))),"","link amber"));
   rows.append(div("board-line",div("board-project",starButton("project",p.key),name),status,version,archive,tasks,
    btn("",()=>editPlan(p),"edit","icon board-edit","编辑进度 · "+p.name)))
  }
  if(!visible.length)rows.append(empty("没有符合条件的项目，试试其他分类或重置筛选。"))
 }
 f.oninput=()=>{opts.q=f.value;render()};
 panel.redraw=render;
 panel.append(bar(f,filter,btn("重置",()=>go("list"),"refresh","link"),gap(),btn("项目清单",()=>go("list",{classic:true,q:opts.q}),"list"),
  btn("新建与归档",()=>tool("manager"),"manager","primary")),rows);
 page.append(stats,panel,bar(sub("状态与待办由个人登记。工作版本和归档来自登记与盘点，现场运行版本需另行核实。"),gap(),link("归档说明",()=>read("version"))));
 render()
}
