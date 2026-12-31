"use strict";
function inbox(){
 const session=serial,root=div("inbox-view"),body=div("intake-body"),notice=div("intake-feedback");
 const scan=btn("重新识别",()=>load("inboxScan"),"refresh");
 const intro=div("intake-banner",div("intake-symbol",icon("inbox")),
   div("caption",head("待归档资料"),sub("将文件放入 projects/intake 后重新识别，核对路径并确认后才会移动。")),
   gap(),scan,btn("打开收件文件夹",()=>folder("intake"),"folder","primary"));
 root.append(intro,notice,body);page.append(root);
 const size=n=>n>=1048576?(n/1048576).toFixed(1)+" MB":n>=1024?(n/1024).toFixed(1)+" KB":n+" B";
 const projectName=key=>data.projects.find(p=>p.key===key)?.name||"待确认";
 const labels={"建议":"有建议","核对":"需核对","重复":"内容重复","保护":"已保护"};
 const chip=i=>span("intake-state is-"+i.state,labels[i.state]);
 const where=i=>i.target?.startsWith("shared/")?"共享设备资料":i.project?projectName(i.project):i.candidates.length?"项目待核对":"归属待确认";
 let report,limit=50;
 const chosen=new Set(),drafts=new Map();
 let viewingHistory=false,viewingRules=false;
 const historyButton=btn("归档历史",()=>viewingHistory?render():historyView(),"clock","btn history-toggle");
 intro.insertBefore(historyButton,scan);
 const rulesButton=btn("规则管理",()=>viewingRules?render():openRules(),"list","btn rule-toggle");
 intro.insertBefore(rulesButton,historyButton);
 function openRules(){
  if(!report)return;
  viewingHistory=false;viewingRules=true;
  historyButton.lastChild.textContent="归档历史";rulesButton.lastChild.textContent="返回收件箱";
  filingView(body,report,()=>session===serial&&viewingRules,handle,render)
 }
 function checkBox(label,checked,disabled,changed){
  const c=el("input","intake-check");
  c.type="checkbox";c.checked=checked;c.disabled=disabled;c.setAttribute("aria-label",label);
  c.onchange=()=>changed(c.checked);return c
 }
 function choose(set,id,on){
  if(!on)set.delete(id);
  else if(set.size<limit)set.add(id);
  else toast("每批最多 "+limit+" 个文件")
 }
 function defaults(i){
  if(i.target.startsWith("shared/"))return {project:"@shared",route:i.target};
  if(i.recommendation&&!i.target)return {project:"",route:""};
  const route=Object.entries(report.routes).find(([k,v])=>i.target?i.target.endsWith("/"+v):k===i.kind)?.[0]||"";
  return {project:i.project,route}
 }
 function proposed(v){
  if(!v.project||!v.route)return "";
  return v.project==="@shared"?v.route:"projects/industrial-automation/"+v.project+"/"+report.routes[v.route]
 }
 async function preview(items,undo,back,source){
  source.disabled=true;
  try{
   const plan=await api(undo?"inboxUndoPlan":"inboxPlan",{items});
   if(!source.isConnected||(source.closest("dialog")&&!dialog.open))return;
   const verb=undo?"撤销归档":"归档";
   const memory=rememberChoice(plan);
   const paths=div("move-list");
   for(const entry of plan.items){
    paths.append(div("move-item",el("strong","",entry.source.split("/").pop()),
     div("move-path",sub("从"),span("",absolute(entry.source))),
     div("move-path move-target",sub("到"),span("",absolute(entry.target)))))
   }
   const submit=btn((undo?"确认撤销":"确认归档")+" "+items.length+" 项",async()=>{
    submit.disabled=true;
    try{
     const s=await api("inboxConfirm",{token:plan.token,ids:plan.items.map(e=>e.id),undo,confirm:true,remember:!undo&&memory.input.checked});
     chosen.clear();drafts.clear();
     if(submit.isConnected)dialog.close();
     handle(s)
    }catch(e){toast(e.message);submit.disabled=false}
   },"","primary approve-moves");
   modal("确认"+verb+" · "+items.length+" 项",
    sub((undo?"所选文件将移回收件箱，历史记录保留。":"所选文件将从收件箱移到以下位置。")+"不会覆盖同名文件。"),
    paths,...(undo?[]:[memory.label]),div("bar save-plan",back?btn("返回调整",back):null,gap(),btn("取消",()=>dialog.close()),submit))
  }catch(e){toast(e.message)}finally{source.disabled=false}
 }
 function reviewSelection(){
  const items=report.items.filter(i=>chosen.has(i.id)&&!i.hold);
  if(!items.length){dialog.close();return}
  const lines=div("move-list"),count=sub("");
  const check=btn("核对移动路径",()=>preview(items.map(i=>({id:i.id,...drafts.get(i.id)})),false,reviewSelection,check),"","primary batch-preview");
  function draw(){
   lines.replaceChildren();
   let missing=0;
   for(const i of items){
    if(!drafts.has(i.id))drafts.set(i.id,defaults(i));
    const dest=proposed(drafts.get(i.id));
    if(!dest)missing++;
    const adjust=()=>edit(i,drafts.get(i.id),v=>{if(v)drafts.set(i.id,v);reviewSelection()});
    const remove=btn("×",()=>{chosen.delete(i.id);render();reviewSelection()},"","icon","移出本批 · "+i.name);
    const row=div("move-item",bar(el("strong","",i.name),gap(),btn("调整",adjust,"edit","link"),remove),
      dest?div("move-target",dest+"/"):span("amber","请选择归属和归档类别"));
    if(i.names.length)row.append(span("amber","存在同名不同内容，请点调整核对"));
    lines.append(row)
   }
   count.textContent=missing?missing+" 项尚未指定位置":"已指定 "+items.length+" 个目标位置";
   check.disabled=!!missing
  }
  function pendingChoice(){
   if(projects.value||routes.value){
    check.disabled=true;count.textContent="请先应用到本批或还原建议"
   }else draw()
  }
  const projects=select("保持各自归属",data.projects.map(p=>[p.key,p.name]),"",pendingChoice);
  const routes=select("保持各自类别",Object.keys(report.routes).map(k=>[k,k]),"",pendingChoice);
  const apply=btn("应用到本批",()=>{
   if(!projects.value&&!routes.value){toast("请先选择项目或类别");return}
   if(items.some(i=>drafts.get(i.id).project==="@shared")&&(!projects.value||!routes.value)){
    toast("本批含共享设备资料，改为项目归档时请同时选择项目和类别");return
   }
   for(const i of items){
    const v=drafts.get(i.id);
    drafts.set(i.id,{project:projects.value||v.project,route:routes.value||v.route})
   }
   projects.value="";routes.value="";draw()
  });
  const reset=btn("还原建议",()=>{for(const i of items)drafts.delete(i.id);projects.value="";routes.value="";draw()},"","link");
  draw();
  modal("批量审核 · "+items.length+" 项",sub("保留各自建议，或统一指定项目和类别。此处只修改本次预览。"),
   div("bar batch-fields",projects,routes,apply,reset),lines,
   div("bar save-plan",count,gap(),btn("取消",()=>dialog.close()),check))
 }
 async function historyView(){
  viewingRules=false;rulesButton.lastChild.textContent="规则管理";
  viewingHistory=true;
  historyButton.lastChild.textContent="返回收件箱";historyButton.disabled=true;
  body.replaceChildren(empty("正在读取归档历史…"));
  const chosenUndo=new Set();
  try{
   const history=await api("inboxHistory"),items=history.items;
   limit=history.limit;
   if(session!==serial||!viewingHistory)return;
   const f=field("搜索文件名、路径、日期或批次"),rows=div("history-list");
   const states={pending:"待核验",failed:"未移动",skipped:"未执行"};
   const label=r=>r.undo_pending?"待核验":states[r.state]||(r.parent?"已撤销":r.reversed?"已回退":"已归档");
   const filters=select("全部记录",[["active","可申请撤销"],["undo","撤销记录"],["problem","异常或未执行"]],"",()=>{chosenUndo.clear();draw()});
   const action=btn("撤销所选",()=>undo(Array.from(chosenUndo),action),"refresh","btn undo-selected");
   const summary=sub("");
   const undo=(ids,b)=>preview(ids.map(id=>({id})),true,null,b);
   function detail(r){
    const b=btn("预览撤销",()=>undo([r.id],b),"","btn");
    modal(r.source.split("/").pop(),bar(el("strong","",label(r)),sub(r.stamp),sub(size(r.size))),
     sub("批次 "+r.batch),div("intake-destination",sub("原路径"),absolute(r.source),copyButton(absolute(r.source))),
     div("intake-destination",sub("目标路径"),absolute(r.target),copyButton(absolute(r.target))),
     div("move-path",sub("SHA-256"),span("",r.digest)),
     div("intake-why",r.reason||(r.state==="pending"||r.undo_pending?"此项未收到完成记录，请人工核对两端文件。":"")),
     bar(gap(),btn("关闭",()=>dialog.close()),r.undoable?b:null))
   }
   function draw(){
    const q=f.value.trim().toLowerCase(),groups=new Map();
    for(const r of items){
     if(filters.value==="active"&&!r.undoable||filters.value==="undo"&&!r.parent||filters.value==="problem"&&r.state==="done"&&!r.undo_pending)continue;
     if(![r.source,r.target,r.stamp,r.batch,r.reason].join(" ").toLowerCase().includes(q))continue;
     if(!groups.has(r.batch))groups.set(r.batch,[]);
     groups.get(r.batch).push(r)
    }
    action.disabled=!chosenUndo.size;
    summary.textContent=chosenUndo.size?"已选 "+chosenUndo.size+" 项":items.length+" 条记录";
    rows.replaceChildren();
    if(!groups.size)rows.append(empty(items.length?"没有符合当前筛选的记录":"暂无归档历史。首次确认归档后，文件路径和执行结果会保存在本机。"));
    for(const [batch,group] of groups){
     const first=group[0],eligible=group.filter(r=>r.undoable);
     const title=bar(el("strong","",first.parent?"撤销归档":"归档"),sub(first.stamp),sub(group.length+" 项"),gap(),sub("批次 "+batch.slice(0,8)));
     if(eligible.length){
      const all=eligible.every(r=>chosenUndo.has(r.id));
      title.append(btn(all?"取消选择":q||filters.value?"选中本批可见项":"选中本批",()=>{
       for(const r of eligible)choose(chosenUndo,r.id,!all);
       draw()
      },"","link"))
     }
     const block=div("history-group",title);
     for(const r of group){
      const c=checkBox("选择撤销 "+r.source,chosenUndo.has(r.id),!r.undoable,on=>{choose(chosenUndo,r.id,on);draw()});
      const name=btn("",()=>detail(r),"","history-name");
      name.append(el("strong","",r.source.split("/").pop()),sub((r.parent?"从 ":"到 ")+(r.parent?r.source:r.target).split("/").slice(0,-1).join("/")));
      const b=btn("撤销",()=>undo([r.id],b),"","link");
      const style=r.state!=="done"||r.undo_pending?"is-核对":r.undoable?"is-建议":"";
      block.append(div("history-item",c,name,span("intake-state "+style,label(r)),r.undoable?b:btn("详情",()=>detail(r),"","link")))
     }
     rows.append(block)
    }
   }
   f.oninput=()=>{chosenUndo.clear();draw()};
   body.replaceChildren(div("panel history-panel",bar(head("归档历史"),gap(),summary,action),bar(f,filters),rows),
    sub("撤销前会检查内容、博图引用及重名冲突。仅支持通过新版收件箱归档的文件。"));draw()
  }catch(e){body.replaceChildren(div("warn",e.message))}
  finally{historyButton.disabled=false}
 }

 function explanation(i){
  const info=div("intake-details",bar(chip(i),el("strong","",i.kind),gap(),sub(i.kind==="成套目录"?"目录":size(i.size))),
   div("path","projects/intake/"+i.name,copyButton(absolute("projects/intake/"+i.name))),
   div("intake-meta",...[
    ["品牌",i.brand||"未识别"],["型号 / 系列",i.model||"未识别"],
    ["项目线索",i.candidates.map(projectName).join("、")||"暂无明确线索"],
    ["重复核对",i.kind==="成套目录"?"目录不展开比对":i.duplicates.length?i.duplicates.length+" 处内容相同":i.missed?"有 "+i.missed+" 个文件未能读取":!i.checked?"未比对":i.names.length?"存在同名不同内容":"可比对范围内未发现相同内容"]
   ].map(([k,v])=>div("",sub(k),div("",v)))));
  if(i.hold)info.append(div("note",i.hold));
  if(i.reasons.length)info.append(div("intake-why",...i.reasons.map(x=>div("",x))));
  for(const [name,paths] of [["相同内容",i.duplicates],["同名不同内容",i.names]]){
   if(!paths.length)continue;
   info.append(el("strong","",name));
   for(const path of paths)info.append(div("path",path,copyButton(absolute(path))))
  }
  return info
 }
 function edit(i,choice={},returnToBatch=null){
  const info=explanation(i);
  if(i.hold){
   modal(i.name,info,bar(gap(),btn("打开收件文件夹",()=>folder("intake"),"folder")));return
  }
  const options=data.projects.map(p=>[p.key,p.name]);
  if(i.group)options.unshift(["@shared","共享设备资料"]);
  const initial=defaults(i).project;
  const projectInput=select("选择归属",options,choice.project??initial,draw);
  const routes=Object.entries(report.routes);
  const preset=defaults(i).route;
  const kind=select("选择归档类别",routes.map(([k])=>[k,k]),choice.project==="@shared"?preset:choice.route??preset,draw);
  const choices=Object.entries(report.alternatives[i.group]||{}).filter(([k])=>k!==i.shared).sort((a,b)=>a[1].localeCompare(b[1],"zh-CN"));
  if(i.shared)choices.unshift([i.shared,(i.target===i.shared?"建议 · ":"识别到 · ")+i.brand+" "+i.model]);
  const device=select("选择设备目录",choices,choice.project==="@shared"?choice.route:initial==="@shared"?i.target:i.shared,draw);
  const fields=div("plan-fields",el("label","","资料归属",projectInput),el("label","","归档类别",kind),
    el("label","","设备目录",device));
  const preview=div("intake-destination");
  const next=btn(returnToBatch?"保存到本批":"核对移动路径",async()=>{
   const selection={project:projectInput.value,route:projectInput.value==="@shared"?device.value:kind.value};
   if(returnToBatch){returnToBatch(selection);return}
   next.disabled=true;
   try{
    const plan=await api("inboxPlan",{id:i.id,...selection});
    if(!dialog.open||!next.isConnected)return;
    const memory=rememberChoice(plan);
    const confirm=btn("确认移动此文件",async()=>{
     confirm.disabled=true;
     try{
      const state=await api("inboxConfirm",{token:plan.token,source:plan.source,target:plan.target,confirm:true,remember:memory.input.checked});
      if(confirm.isConnected)dialog.close();
      handle(state)
     }catch(e){toast(e.message);confirm.disabled=false}
    },"","primary");
    modal("确认归档 · 1 个文件",
      div("intake-destination",sub("原位置"),div("",absolute(plan.source))),
      div("intake-destination approved",sub("移动到"),el("strong","",absolute(plan.target))),
      sub(size(plan.size)+"　·　保留文件名，移动后原位置不再有此文件。已存在的文件不会被覆盖。"),
      memory.label,
      bar(btn("返回调整",()=>edit(i,selection)),gap(),btn("取消",()=>dialog.close()),confirm))
   }catch(e){toast(e.message)}finally{next.disabled=false}
  },"","primary");
  function draw(){
   const k=projectInput.value,shared=k==="@shared";
   kind.disabled=shared;
   kind.parentElement.hidden=shared;
   device.parentElement.hidden=!shared;
   const folder=shared?device.value:k&&kind.value?"projects/industrial-automation/"+k+"/"+report.routes[kind.value]:"";
   next.disabled=!folder;
   preview.replaceChildren(sub("归档预览"),div("",folder?folder+"/"+i.name:"选择资料归属和类别后预览完整路径"))
  }
  draw();modal(i.name,info,fields,preview,bar(btn(returnToBatch?"返回本批":"取消",()=>returnToBatch?returnToBatch():dialog.close()),gap(),next))
 }
 function render(){
  viewingRules=false;rulesButton.lastChild.textContent="规则管理";
  viewingHistory=false;historyButton.lastChild.textContent="归档历史";
  if(!report){load("inboxScan");return}
  const selection=div("selection-strip");
  const search=field("搜索文件、项目、品牌或型号",opts.q||""),list=div("intake-rows"),tabs=div("intake-tabs");
  const items=report.items;
  const footer=bar(sub("识别于 "+report.time+"　·　按同大小候选核对完整 SHA-256，范围以本机索引为准。"),gap(),link("使用说明",()=>read("help")));
  function draw(){
   const mode=opts.mode||"";
   tabs.replaceChildren(switcher(["",...Object.keys(labels)].map(x=>[x,labels[x]||"全部",x?items.filter(i=>i.state===x).length:items.length]),mode,x=>{opts.mode=x;chosen.clear();draw()}));
   const q=search.value.trim().toLowerCase();
   const found=items.filter(i=>(!mode||i.state===mode)&&[i.name,i.kind,i.brand,i.model,i.project,where(i),i.target,...i.candidates.map(projectName)].join(" ").toLowerCase().includes(q));
   const eligible=found.filter(i=>!i.hold);
   const toggle=checkBox("选择筛选结果",eligible.length>0&&eligible.every(i=>chosen.has(i.id)),!eligible.length,on=>{
    chosen.clear();if(on)for(const i of eligible.slice(0,report.limit))chosen.add(i.id);draw()
   });
   toggle.indeterminate=chosen.size>0&&chosen.size<eligible.length;
   const review=btn("批量审核"+(chosen.size?" ("+chosen.size+")":""),reviewSelection,"edit","primary review-selection");
   review.disabled=!chosen.size;
   selection.replaceChildren(el("label","",toggle,eligible.length>report.limit?"选前 "+report.limit+" 项":"全选可审核项"),
     sub(eligible.length+" 项可选"),gap(),...chosen.size?[btn("清除选择",()=>{chosen.clear();draw()},"","link")]:[],review);
   list.replaceChildren();
   if(!found.length){
    list.append(empty(items.length?"暂无符合条件的资料":"收件箱为空，放入资料后点击「重新识别」。"));return
   }
   list.append(div("intake-row intake-head",...["文件与类型","品牌与型号","归属与建议","审核"].map(t=>span("",t))));
   for(const i of found){
    const b=btn("",()=>edit(i),"","intake-name",i.name);
    b.append(div("folder",icon(i.kind==="成套目录"?"folder":"doc")),div("caption",el("strong","",i.name),sub(i.kind+(i.kind==="成套目录"?"":" · "+size(i.size)))));
    const device=div("caption",span("",i.brand||"—"),sub(i.model||"型号未识别"));
    const advice=div("caption",span("",where(i)),sub(i.hold||i.target||"请选择归属和类别"));
    if(i.recommendation)advice.append(span(i.target?"rule-note":"rule-note caution",i.recommendation));
    const actions=div("intake-actions",chip(i),link(i.hold?"详情":"审核",()=>edit(i)));
    const c=checkBox("选择 "+i.name,chosen.has(i.id),!!i.hold,on=>{choose(chosen,i.id,on);draw()});
    list.append(div("intake-row"+(chosen.has(i.id)?" picked":""),div("intake-file",c,b),device,advice,actions))
   }
  }
  search.oninput=()=>{opts.q=search.value;chosen.clear();draw()};
  body.replaceChildren(...report.notices.map(x=>div("warn",x)),div("panel intake-panel",bar(tabs,gap(),search),selection,list),footer);
  draw()
 }
 function handle(s){
  if(session!==serial)return;
  scan.disabled=!!s.busy;historyButton.disabled=!!s.busy;rulesButton.disabled=!!s.busy||!s.result;
  chosen.clear();drafts.clear();
  notice.replaceChildren(...(s.message?[div("note",s.message)]:[]));
  if(s.busy){
   body.replaceChildren(div("panel intake-wait",icon("clock"),s.busy));
   setTimeout(()=>{if(session===serial)load("inboxStatus")},500);return
  }
  report=s.result;
  if(report){limit=report.limit;if(viewingRules)openRules();else if(viewingHistory)historyView();else render()}
  else{viewingHistory=false;historyButton.lastChild.textContent="归档历史";body.replaceChildren(empty("请点击重新识别。"))}
 }
 async function load(op){
  scan.disabled=true;historyButton.disabled=true;rulesButton.disabled=true;
  try{handle(await api(op))}
  catch(e){if(session===serial){scan.disabled=false;historyButton.disabled=false;body.replaceChildren(div("warn",e.message))}}
 }
 load("inboxScan")
}
