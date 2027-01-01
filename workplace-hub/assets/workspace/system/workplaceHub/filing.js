"use strict";
function rememberChoice(plan){
 const n=plan.items.filter(e=>e.learnable).length;
 const input=el("input","intake-check");input.type="checkbox";input.checked=n>0;
 const label=n?el("label","remember-choice",input,"记住本次分类"+(plan.items.length>1?"（"+n+" 项可学习）":""),
  sub("下次只推荐，仍需确认")):sub("缺少稳定的分类线索，本次不生成习惯。");
 return {input,label}
}
async function filingView(body,report,active,handle,back){
 const box=div("panel filing-panel");
 body.replaceChildren(box);
 let payload;
 try{payload=await api("inboxRules")}catch(e){
  box.append(div("warn",e.message),btn("返回收件箱",back));return
 }
 if(!active()||!box.isConnected)return;
 let mode="";
 const f=field("搜索关键词、型号或目录"),list=div("filing-list"),tabs=div("filing-tabs");
 const items=payload.items,learned=items.filter(r=>!r.manual);
 const title=bar(head("归档规则"),gap(),btn("新建规则",()=>editor(),"manager","primary new-rule"));
 box.append(title,bar(tabs,gap(),f),list);
 body.append(sub("自定义规则优先。归档习惯仅来自本账户已确认且未撤销的归档。所有推荐都需要核对路径后再执行。"));
 function detail(r){
  const desc=div("intake-details",div("intake-destination",sub("匹配条件"),el("strong","",r.title)),
    div("intake-destination approved",sub("推荐目录"),absolute(r.target),copyButton(absolute(r.target))));
  if(!r.manual)desc.append(div("caption",el("strong","","确认 "+r.count+" 次"),sub("最近确认于 "+r.last),
   div("rule-path",r.example)),sub("撤销归档后，对应记录会退出推荐。忘记习惯会清除这条习惯的学习依据，保留归档历史。"));
  desc.append(div("caption",el("strong","","当前匹配 "+r.hits+" 项"+(r.hits>10?"，显示前 10 项":"")),
    ...r.examples.map(x=>sub(x))),sub(r.enabled?"匹配表示条件相符，实际建议还会核对项目线索和其他规则。":"此规则已停用，匹配的文件不会使用这条推荐。"));
  const action=r.manual?"delete":"forget";
  const remove=btn(r.manual?"删除规则":"忘记习惯",()=>preview({action,id:r.id},()=>detail(r),remove),"","link red");
  modal(r.manual?"自定义规则":"分类习惯",desc,bar(remove,gap(),btn("关闭",()=>dialog.close()),
   r.manual?btn("编辑",()=>editor(r),"edit","primary"):btn("新建优先规则",()=>editor(null,{target:r.target,kind:r.condition.kind,keyword:r.condition.series||r.condition.model||""}),"edit","btn")))
 }
 async function preview(params,previous,b){
  b.disabled=true;
  try{
   const plan=await api("inboxRulePreview",{...params,rev:payload.rev});
   if(!active()||!b.isConnected||b.closest("dialog")&&!dialog.open)return;
   const submit=btn("确认"+plan.action,async()=>{
    submit.disabled=true;
    try{
     const state=await api("inboxRuleConfirm",{token:plan.token,confirm:true});
     if(submit.isConnected)dialog.close();
     handle(state)
    }catch(e){toast(e.message);submit.disabled=false}
   },"","primary confirm-rule");
   const summary=div("intake-details",div("intake-destination",sub("匹配条件"),el("strong","",plan.title)));
   if(plan.previous&&plan.previous!==plan.target)summary.append(div("intake-destination",sub("原推荐目录"),absolute(plan.previous)));
   summary.append(div("intake-destination approved",sub("推荐目录"),absolute(plan.target)),
     div("caption",el("strong","","当前符合条件的文件 · "+plan.count+" 项"),...plan.matches.map(x=>sub(x))),
     sub("此操作仅更改本账户的推荐设置，不移动文件，也不改写归档历史。"));
   modal(plan.action,summary,bar(previous?btn("返回",previous):null,gap(),btn("取消",()=>dialog.close()),submit))
  }catch(e){toast(e.message)}finally{b.disabled=false}
 }
 function editor(r=null,draft=null){
  const initial=draft||{...r?.condition,target:r?.target||""};
  const keyword=field("例如供应商简称、订单前缀或系列名",initial.keyword||"");
  keyword.type="text";keyword.maxLength=80;
  const kind=select("全部资料类型",payload.kinds.map(k=>[k,k]),initial.kind,()=>{});
  const groups={manual:"共享 · 设备手册",fieldbus:"共享 · 设备说明文件",parts:"共享 · EPLAN 部件"};
  const targets={};
  for(const p of data.projects)targets[p.key]=Object.fromEntries(Object.entries(report.routes).map(([k,path])=>["projects/industrial-automation/"+p.key+"/"+path,path==="automation/plc/backups"?"PLC 工程压缩包 / 博图归档":k]));
  for(const key in groups){
   targets["@"+key]={...report.alternatives[key]};
   for(const i of report.items)if(i.group===key&&i.shared)targets["@"+key][i.shared]=i.brand+" "+i.model
  }
  const base=Object.keys(targets).find(k=>Object.hasOwn(targets[k],initial.target));
  const project=select("选择项目或共享分类",[...data.projects.map(p=>[p.key,p.name]),...Object.entries(groups).map(([g,t])=>["@"+g,t])],base,draw);
  const holder=el("label",""),location=div("intake-destination"),fields=div("plan-fields",el("label","","文件名包含",keyword),el("label","","资料类型",kind),
    el("label","","推荐归属",project),holder);
  let route;
  const next=btn("预览规则",()=>{
   const v={keyword:keyword.value.trim(),kind:kind.value,target:route.value};
   preview({action:"save",id:r?.id||"",...v},()=>editor(r,v),next)
  },"","primary preview-rule");
  function path(){
   next.disabled=!route.value||keyword.value.trim().length<2;
   location.replaceChildren(sub("推荐目录"),div("",route.value?absolute(route.value):"请选择已登记的目录"))
  }
  function draw(){
   const choices=Object.entries(targets[project.value]||{}).sort((a,b)=>a[1].localeCompare(b[1],"zh-CN"));
   route=select("选择目录",choices,project.value===base?initial.target:"",path);
   if(!route.value)route.value="";
   holder.replaceChildren("归档类别或设备",route);path()
  }
  keyword.oninput=path;draw();
  modal(r?"编辑规则":"新建规则",sub("文件名关键词至少两个字或数字。忽略大小写、空格和标点，资料类型可选。"),
    fields,location,sub("有多个项目线索或同级规则冲突时，文件将保留在「需核对」。"),
    bar(btn("取消",()=>dialog.close()),gap(),next));keyword.focus()
 }
 function render(){
  tabs.replaceChildren(switcher([["","全部",items.length],["learned","已学习",learned.length],
   ["manual","自定义",items.length-learned.length],["paused","已停用",items.filter(x=>!x.enabled).length]],
   mode,v=>{mode=v;render()}));
  const q=f.value.toLowerCase().trim();
  const shown=items.filter(r=>(!mode||mode==="paused"&&!r.enabled||mode==="manual"&&r.manual||mode==="learned"&&!r.manual)
    &&[r.title,r.example,r.target,data.projects.find(p=>r.target.startsWith("projects/industrial-automation/"+p.key+"/"))?.name].join(" ").toLowerCase().includes(q));
  list.replaceChildren();
  if(!items.length){
   list.append(div("rules-empty",icon("inbox"),el("strong","","还没有归档规则"),
    sub("归档时勾选「记住本次分类」，相似资料下次会显示推荐目录。"),
    btn("返回收件箱",back,"","link")));return
  }
  if(!shown.length){list.append(empty("没有匹配的规则。"));return}
  for(const r of shown){
   const b=btn("",()=>detail(r),"","history-name rule-name",r.title);
   b.append(el("strong","",r.title),sub(r.target));
   const state=span("intake-state "+(r.enabled?r.manual?"is-重复":"is-建议":""),r.enabled?r.manual?"自定义":"已学习":"已停用");
   const toggle=btn(r.enabled?"停用":"启用",()=>preview({action:r.enabled?"disable":"enable",id:r.id},null,toggle),"","link toggle-rule");
   const usage=div("caption rule-use",span("",r.manual?"手动指定":"确认 "+r.count+" 次"),sub("当前匹配 "+r.hits+" 项"));
   const open=btn("详情",()=>detail(r),"","link");
   list.append(div("rule-line",state,b,usage,bar(open,toggle)))
  }
 }
 f.oninput=render;render()
}
