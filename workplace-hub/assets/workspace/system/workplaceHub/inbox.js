"use strict";
// Avoid browser navigation when a file is released outside the drop target.
for(const type of ["dragover","drop"])document.addEventListener(type,e=>{
 if(current==="inbox"&&e.dataTransfer?.types.includes("Files"))e.preventDefault()
});
// Only the visible inbox checks for new Explorer copies. No background watcher.
window.addEventListener("focus",()=>document.querySelector(".inbox-view")?.dispatchEvent(new Event("resume")));
function inbox(){
 const session=serial,root=div("inbox-view"),body=div("intake-body"),notice=div("intake-feedback");
 const scan=btn("重新识别",()=>load("inboxScan"),"refresh");
 const picker=el("input");picker.type="file";picker.multiple=true;picker.hidden=true;
 const chooseFiles=btn("选择文件",()=>picker.click(),"","primary");
 const dropText=div("caption",head("拖放文件到这里"),sub("离线识别项目与类型，确认后归档。支持 PLC 工程压缩包。"));
 const drop=div("intake-drop",div("intake-symbol",icon("inbox")),dropText,gap(),chooseFiles,picker);
 const imported=div("import-result");imported.setAttribute("role","status");
 const intro=div("intake-banner",head("待归档资料"),gap(),scan,btn("打开收件文件夹",()=>folder("intake"),"folder"));
 root.append(drop,imported,intro,notice,body);page.append(root);
 let uploading=false;
 function operationAvailable(){
  return session===serial&&!dialog.open&&!uploading&&!scan.disabled
 }
 function showFiles(files,folders=0){
  picker.value="";
  if(!operationAvailable()){toast("请等待当前操作完成");return}
  if(!files.length){toast("整套目录请用「打开收件文件夹」完整复制");return}
  if(files.length>50){toast("每次最多选择 50 个文件");return}
  const summary=div("move-list"),pending=[],skipped=[],names=new Set();
  if(folders)skipped.push(folders+" 个目录未加入，请在资源管理器整体复制");
  for(const file of files){
   const n=file.name.toLowerCase();
   let reason=!file.size?"空文件":file.size>2*1024**3?"超过 2 GiB":
    names.has(n)||report?.items.some(i=>i.name.toLowerCase()===n)?"收件箱或本批已有同名项":
    !/\.(pdf|docx?|xlsx?|pptx?|csv|md|txt|png|jpe?g|dwg|dxf|stp|step|edz|eds|gsd|gsdml|esi|xml|zw1|zip|rar|7z|scl|awl|udt|st|l5x|l5k|acd|ls|tp|zap\d+(_\d+)?)$/i.test(n)||
    ["agents.md","readme.md","skill.md"].includes(n)?"不支持直接导入":"";
   if(reason)skipped.push(file.name+" · "+reason);
   else{pending.push(file);names.add(n)}
   summary.append(div("move-item",bar(el("strong","",file.name),gap(),reason?span("amber","跳过 · "+reason):sub(size(file.size)))))
  }
  const button=btn("确认复制 "+pending.length+" 项",()=>{dialog.close();upload(pending,skipped)},"","primary confirm-import");
  button.disabled=!pending.length;
  modal("复制到收件箱",sub("仅复制到本机，不覆盖同名文件。完成后会重新识别，当前勾选和临时调整会清空。"),
    div("move-target",absolute("projects/intake")),summary,
    ...(folders?[sub("目录请在资源管理器中整套复制，避免拆散配套文件。")]:[]),
    bar(btn("打开收件文件夹",()=>folder("intake"),"folder"),gap(),btn("取消",()=>dialog.close()),button))
 }
 async function upload(files,issues){
  uploading=true;chooseFiles.disabled=scan.disabled=historyButton.disabled=rulesButton.disabled=true;
  const status=span("",""),meter=el("progress");meter.max=files.length;meter.value=0;
  imported.replaceChildren(bar(status,meter));body.inert=true;
  let copied=0;
  try{
   for(const [i,file] of files.entries()){
    status.textContent="正在复制 "+(i+1)+" / "+files.length+" · "+file.name;
    try{
     const r=await fetch("/intake-file",{method:"POST",headers:{"X-Workplace":token,"Content-Type":"application/octet-stream","X-File-Name":encodeURIComponent(file.name)},body:file});
     if(r.status===403)throw Error("连接已失效，请重新启动工作台");
     const value=await r.json();
     if(!r.ok||value.size!==file.size)throw Error(value.error||"请核对收件箱");
     copied++
    }catch(e){issues.push(file.name+" · "+(e instanceof TypeError?"传输中断或文件冲突，请核对收件箱":e.message))}
    meter.value=i+1
   }
  }finally{
   uploading=false;body.inert=false;
   if(session===serial){
    const close=btn("关闭",()=>imported.replaceChildren(),"","link");
    imported.replaceChildren(bar(el("strong","","已复制 "+copied+" 项"+(issues.length?"，跳过或未完成 "+issues.length+" 项":"")),gap(),close),
      ...issues.map(x=>sub(x)));
    opts.mode="";opts.q="";viewingHistory=viewingRules=false;
    await load("inboxScan")
   }else toast("收件箱已复制 "+copied+" 项，请重新进入查看")
  }
 }
 picker.onchange=()=>showFiles(Array.from(picker.files));
 root.ondragover=e=>{
  if(!e.dataTransfer.types.includes("Files"))return;
  e.preventDefault();e.dataTransfer.dropEffect=operationAvailable()?"copy":"none";
  if(operationAvailable())drop.classList.add("over")
 };
 root.ondragleave=e=>{if(!root.contains(e.relatedTarget))drop.classList.remove("over")};
 root.ondrop=e=>{
  e.preventDefault();drop.classList.remove("over");
  const entries=Array.from(e.dataTransfer.items||[]).filter(x=>x.kind==="file");
  const files=[];let folders=0;
  for(const entry of entries){
   if(entry.webkitGetAsEntry?.()?.isDirectory){folders++;continue}
   const file=entry.getAsFile();if(file)files.push(file)
  }
  showFiles(entries.length?files:Array.from(e.dataTransfer.files),folders)
 };
 const size=n=>n>=1048576?(n/1048576).toFixed(1)+" MB":n>=1024?(n/1024).toFixed(1)+" KB":n+" B";
 const projectName=key=>data.projects.find(p=>p.key===key)?.name||"待确认";
 const labels={"建议":"有建议","核对":"需核对","重复":"内容重复","保护":"已保护"};
 const chip=i=>span("intake-state is-"+i.state,i.copyMode?"保留原件":labels[i.state]);
 const where=i=>i.target?.startsWith("shared/")?"共享设备资料":i.project?projectName(i.project):i.candidates.length?"项目待核对":"归属待确认";
 let report,limit=50;
 const chosen=new Set(),drafts=new Map();
 let viewingHistory=opts.history===true,viewingRules=false;delete opts.history;
 const historyButton=btn("归档历史",()=>viewingHistory?render():historyView(),"clock","btn history-toggle");
 intro.insertBefore(historyButton,scan);
 const rulesButton=btn("规则管理",()=>viewingRules?render():openRules(),"list","btn rule-toggle");
 intro.insertBefore(rulesButton,historyButton);
 // The provider is opt-in. Switching modes never starts a remote request.
 const modeButton=btn("",settings,"","btn ai-mode");
 intro.insertBefore(modeButton,scan);
 function modeLabel(){
  modeButton.textContent=workplaceAi?"在线辅助 · "+workplaceAi.provider:"离线模式";
  modeButton.classList.toggle("connected",!!workplaceAi);
  modeButton.title="切换分类模式 · 默认离线"
 }
 modeLabel();
 function settings(){return configureAi(modeLabel,()=>aiPreview([],false,false,true),()=>dialog.close())}
 async function aiPreview(ids,history,names=false,test=false){
  const permission=history?"history":"inbox";
  if(!workplaceAi||!workplaceAi.scopes.includes(permission)){
   configureAi(modeLabel,null,()=>{dialog.close();if(workplaceAi.scopes.includes(permission))aiPreview(ids,history,names,test)},permission);return
  }
  if(!test&&(!ids.length||ids.length>10)){toast("每次勾选 1 至 10 项");return}
  const active=workplaceAi;
  try{
   const plan=await api("inboxAiPreview",{session:active.session,ids,history,names,test});
   if(session!==serial||active!==workplaceAi)return;
   const toggle=checkBox("附加脱敏文件名线索",names,false,checked=>{toggle.disabled=send.disabled=true;aiPreview(ids,history,checked)});
   const summary=div("ai-summary");
   for(const x of plan.packet.items){
    const tags=[x.format.toUpperCase(),x.type,x.platform].filter(Boolean).join(" · ");
    summary.append(div("move-item",el("strong","",x.id+"　"+tags),
     sub("当前分类 "+(x.current||"未指定")+"　项目 "+(x.project||"待定")+"　匹配 "+(x.match||"无")+"　候选 "+(x.candidates.join(" / ")||"无")),
     x.hint?div("ai-hint","附加线索　"+x.hint):null))
   }
   const packet=el("details","ai-detail",el("summary","","查看全部发送字段与类别"),el("pre","ai-packet",JSON.stringify(plan.packet,null,2)));
   const status=sub("仅发送展示的字段和固定分类指令。返回建议后仍需人工审核。");
   const send=btn(test?"确认发送示例":"确认发送 "+ids.length+" 项",async()=>{
    send.disabled=toggle.disabled=true;
    status.textContent="正在等待服务响应，可关闭此窗口继续使用工作台。";
    try{
     const answers=await api("inboxAiAsk",{session:active.session,token:plan.token,confirm:true});
     if(!dialog.open||!send.isConnected||session!==serial||active!==workplaceAi)return;
     if(test){dialog.close();toast("连接成功，示例分类返回正常");return}
     aiSuggestions(plan.rows,answers,history)
    }catch(e){
     if(!dialog.open||!send.isConnected)return;
     status.textContent=e.message+"。没有移动任何文件。";
     send.replaceWith(btn("重新预览",()=>aiPreview(ids,history,names,test)));toggle.disabled=false
    }
   },"","primary ai-send");
   modal(test?"测试连接 · 虚构示例":"发送前核对 · "+ids.length+" 项",
    div("ai-box",head(active.provider+" · "+active.model),sub(active.host+" · 请核对发送字段，文件正文及压缩包留在本机。")),
    ...(test?[]:[el("label","ai-toggle",toggle,"附加脱敏文件名线索"),sub(names?"文件名仍可能含客户信息，请逐项检查下方附加线索。":"默认隐藏文件名，项目用代号表示。线索不足时可选择附加。")]),
    summary,packet,status,bar(btn("取消",()=>dialog.close()),gap(),send))
  }catch(e){toast(e.message)}
 }
 function aiSuggestions(rows,answers,history){
  const list=div("move-list ai-results"),edits=new Map();
  const next=btn("核对路径",()=>preview([...edits.values()],false,draw,next,history,true),"","primary ai-next");
  function update(){
   next.disabled=!edits.size;next.textContent="核对路径 · "+edits.size+" 项"
  }
  rows.forEach((r,n)=>{
   const a=answers[n],shared=Object.entries(report.alternatives[r.group]||{});
   if(r.project==="@shared"&&!shared.some(([v])=>v===r.route))shared.unshift([r.route,"原目录"]);
   const projects=data.projects.map(p=>[p.key,p.name]);
   if(shared.length)projects.unshift(["@shared","共享设备资料"]);
   const p=select("选择归属",projects,a.project||r.project,()=>{sync();change()});
   const type=batchRoutes(change);
   const device=select("选择设备目录",shared,r.project==="@shared"?r.route:"",change);
   type.value=a.route||r.route||"";
   if(!type.value)type.value="";
   const path=div("move-target"),use=checkBox("采用 "+r.name,false,false,change);
   function sync(){
    type.hidden=p.value==="@shared";device.hidden=!type.hidden
   }
   function change(){
    const item={id:r.id,project:p.value,route:type.hidden?device.value:type.value};
    const dest=proposed(item);
    const same=history&&dest===r.old;
    use.disabled=!dest||same;
    if(use.disabled)use.checked=false;
    if(use.checked)edits.set(r.id,item);else edits.delete(r.id);
    path.textContent=same?(a.route?"位置未变":"暂无明确建议，可手动调整"):dest?"拟归档到 "+dest:"请选择项目与类别";
    update()
   }
   sync();change();
   list.append(div("move-item",el("label","ai-toggle",use,el("strong","",r.name)),
    sub((history?"目前位置":"离线建议")+" · "+(r.old||"暂无")),
    div("ai-reason","AI 建议 · "+(a.route||"类别待核对")+(a.project?" / "+projectName(a.project):"")+"　"+(a.reason||"请自行核对")),
    div("ai-fields",p,type,device),path))
  });
  function draw(){
   modal(history?"复核已归档资料":"复核收件箱",sub("可修改归属和类别。只对勾选项生成移动预览，未勾选项保持原样。"),
     list,bar(btn("取消",()=>dialog.close()),gap(),next))
  }
  update();draw()
 }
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
 const families=[
  ["PLC 程序",["PLC 工程压缩包","博图归档","PLC 单文件工程","PLC 源程序","PLC 导出","PLC 文档"]],
  ["自动化",["I/O 点表","HMI 资料","机器人程序"]],
  ["采购与图纸",["采购清单","成本预算","电气图纸","EPLAN 归档","机械图纸"]],
  ["项目资料",["技术协议","设计方案","调试记录","项目参考"]]
 ];
 const routeNames={"PLC 工程压缩包":"工程压缩包 · 7Z / ZIP / RAR","博图归档":"博图归档 · ZAP",
  "PLC 单文件工程":"单文件工程 · ACD","PLC 源程序":"源程序 · SCL / AWL / ST / UDT","PLC 导出":"程序导出 · XML / L5X / L5K","PLC 文档":"程序文档"};
 function batchRoutes(change){
  const s=select("统一选择类别（可选）",[],"",change);
  for(const [group,values] of families){
   const block=el("optgroup");block.label=group;
   for(const v of values)block.append(new Option(routeNames[v]||v,v));
   s.append(block)
  }
  return s
 }
 function defaults(i){
  if(i.target.startsWith("shared/"))return {project:"@shared",route:i.target};
  if(i.recommendation&&!i.target)return {project:"",route:""};
  if(report.routes[i.kind]&&(!i.target||i.target.endsWith("/"+report.routes[i.kind])))return {project:i.project,route:i.kind};
  const route=Object.entries(report.routes).find(([k,v])=>i.target?i.target.endsWith("/"+v):k===i.kind)?.[0]||"";
  return {project:i.project,route}
 }
 function proposed(v){
  if(!v.project||!v.route)return "";
  return v.project==="@shared"?v.route:"projects/industrial-automation/"+v.project+"/"+report.routes[v.route]
 }
 async function preview(items,undo,back,source,adjust=false,assisted=false){
  source.disabled=true;
  try{
   const plan=await api(adjust?"inboxAdjustPlan":undo?"inboxUndoPlan":"inboxPlan",{items,assisted});
   if(!source.isConnected||(source.closest("dialog")&&!dialog.open))return;
   const verb=adjust?"调整归档":undo?"撤销":"归档";
   const memory=rememberChoice(plan);
   const paths=div("move-list");
   for(const entry of plan.items){
    paths.append(div("move-item",el("strong","",entry.source.split("/").pop()),
     div("move-path",sub("从"),span("",absolute(entry.source))),
     div("move-path move-target",sub("到"),span("",absolute(entry.target)))))
   }
   const submit=btn(("确认"+verb)+" "+items.length+" 项",async()=>{
    submit.disabled=true;
    try{
     const s=await api("inboxConfirm",{token:plan.token,ids:plan.items.map(e=>e.id),undo,confirm:true,remember:!undo&&!adjust&&!assisted&&memory.input.checked});
     chosen.clear();drafts.clear();
     if(submit.isConnected)dialog.close();
     handle(s)
    }catch(e){toast(e.message);submit.disabled=false}
   },"","primary approve-moves");
   modal("确认"+verb+" · "+items.length+" 项",
    sub((adjust?"将直接调整已归档文件的位置，保留历史。":undo?"将按以下路径撤回。":"所选文件将从收件箱移到以下位置。")+"不会覆盖同名文件。"),
    paths,...(undo||adjust||assisted?[]:[memory.label]),div("bar save-plan",back?btn("返回调整",back):null,gap(),btn("取消",()=>dialog.close()),submit))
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
  const initial=new Map();
  for(const i of items)initial.set(i.id,drafts.get(i.id)||defaults(i));
  function pendingChoice(){
   if([...initial.values()].some(v=>v.project==="@shared")&&!!projects.value!==!!routes.value){
    check.disabled=true;count.textContent="含共享设备资料，请同时指定项目和归档类别";return
   }
   for(const i of items){
    const v=initial.get(i.id);
    drafts.set(i.id,{project:projects.value||v.project,route:routes.value||v.route})
   }
   draw()
  }
  const projects=select("统一选择项目（可选）",data.projects.map(p=>[p.key,p.name]),"",pendingChoice);
  const routes=batchRoutes(pendingChoice);
  const reset=btn("还原建议",()=>{
   for(const i of items)initial.set(i.id,defaults(i));
   projects.value="";routes.value="";pendingChoice()
  },"","link");
  draw();
  modal("批量审核 · "+items.length+" 项",sub("上方选择立即更新整批预览，也可以逐项调整。核对并确认后才会移动。"),
   div("bar batch-fields",projects,routes,reset),lines,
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
   const states={copied:"已复制",pending:"待核验",failed:"未移动",skipped:"未执行"};
   const label=r=>r.undo_pending?"待核验":states[r.state]||(r.reversed?"已回退":({adjust:"已调整",restore:"已还原",assisted:"AI 辅助",undo:"已撤销"})[r.action]||"已归档");
   const filters=select("全部记录",[["local","离线及旧版归档"],["active","可申请撤销"],["copies","复制归档"],["undo","撤销记录"],["problem","异常或未执行"]],"",()=>{chosenUndo.clear();draw()});
   const action=btn("撤销所选",()=>undo(Array.from(chosenUndo),action),"refresh","btn undo-selected");
   const audit=btn("AI 复核",()=>aiPreview([...chosenUndo],true),"","btn ai-history");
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
     if(filters.value==="local"&&(!r.undoable||r.action!=="archive")||filters.value==="active"&&!r.undoable||filters.value==="undo"&&!(["undo","restore"].includes(r.action))||filters.value==="copies"&&r.state!=="copied"||filters.value==="problem"&&["done","copied"].includes(r.state)&&!r.undo_pending)continue;
     if(![r.source,r.target,r.stamp,r.batch,r.reason].join(" ").toLowerCase().includes(q))continue;
     if(!groups.has(r.batch))groups.set(r.batch,[]);
     groups.get(r.batch).push(r)
    }
    action.disabled=audit.disabled=!chosenUndo.size;
    summary.textContent=chosenUndo.size?"已选 "+chosenUndo.size+" 项":items.length+" 条记录";
    rows.replaceChildren();
    if(!groups.size)rows.append(empty(items.length?"没有符合当前筛选的记录":"暂无归档历史。首次确认归档后，文件路径和执行结果会保存在本机。"));
    for(const [batch,group] of groups){
     const first=group[0],eligible=group.filter(r=>r.undoable);
     const title=bar(el("strong","",({adjust:"调整归档",restore:"撤销调整",undo:"撤销归档",assisted:"AI 辅助归档"})[first.action]||(first.state==="copied"?"复制归档":"归档")),sub(first.stamp),sub(group.length+" 项"),gap(),sub("批次 "+batch.slice(0,8)));
     if(eligible.length){
      const all=eligible.every(r=>chosenUndo.has(r.id));
      title.append(btn(all?"取消选择":q||filters.value?"选中本批可见项":"选中本批",()=>{
       for(const r of eligible)choose(chosenUndo,r.id,!all);
       draw()
      },"","link"))
     }
     const block=div("history-group",title);
     for(const r of group){
      const c=checkBox("选择记录 "+r.source,chosenUndo.has(r.id),!r.undoable,on=>{choose(chosenUndo,r.id,on);draw()});
      const name=btn("",()=>detail(r),"","history-name");
      name.append(el("strong","",r.source.split("/").pop()),sub((r.action==="undo"?"从 ":"到 ")+(r.action==="undo"?r.source:r.target).split("/").slice(0,-1).join("/")));
      const b=btn("撤销",()=>undo([r.id],b),"","link");
      const style=!["done","copied"].includes(r.state)||r.undo_pending?"is-核对":r.undoable?"is-建议":"";
      block.append(div("history-item",c,name,span("intake-state "+style,label(r)),r.undoable?b:btn("详情",()=>detail(r),"","link")))
     }
     rows.append(block)
    }
   }
   f.oninput=()=>{chosenUndo.clear();draw()};
   body.replaceChildren(div("panel history-panel",bar(head("归档历史"),gap(),summary,audit,action),bar(f,filters),rows),
    sub("勾选成功归档的记录后可复核。撤销调整会返回调整前的目录。复制记录、已撤回和受保护项不能调整。"));draw()
  }catch(e){body.replaceChildren(div("warn",e.message))}
  finally{historyButton.disabled=false}
 }

 function explanation(i){
  const info=div("intake-details",bar(chip(i),el("strong","",i.kind),gap(),sub(i.kind==="成套目录"?"目录":size(i.size))),
   div("path","projects/intake/"+i.name,copyButton(absolute("projects/intake/"+i.name))),
   div("intake-meta",...[
    ["品牌",i.brand||"未识别"],i.platform?["工程平台",i.platform]:["型号 / 系列",i.model||"未识别"],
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
 function copyReview(i,initial=""){
  const directory=i.copyMode==="folder";
  const options=data.projects.map(p=>[p.key,p.name]);
  if(directory)options.unshift(["@software","共享软件库"]);
  const target=div("intake-destination"),tip=sub("");
  const dest=select("选择归属",options,initial||(directory?"@software":i.project),draw);
  const next=btn("预览复制",async()=>{
   next.disabled=true;tip.textContent="正在核对文件内容…";
   try{
    const plan=await api("inboxCopyPlan",{id:i.id,project:dest.value});
    if(!dialog.open||!next.isConnected)return;
    const yes=btn("确认复制归档",async()=>{
     yes.disabled=true;
     try{
      const s=await api("inboxCopyConfirm",{confirm:true,token:plan.token,source:plan.source,target:plan.target});
      dialog.close();handle(s)
     }catch(e){yes.disabled=false;toast(e.message)}
    },"","primary");
    modal("确认复制归档",sub(plan.count+" 个文件 · "+size(plan.size)+" · 已核对来源"),
     div("intake-destination",sub("保留原件"),absolute(plan.source)),
     div("intake-destination approved",sub("新增副本"),absolute(plan.target)),
     sub("只创建副本，不改博图对照或源文件。复制会记入归档历史，不支持移动撤销。"),
     bar(btn("返回调整",()=>copyReview(i,dest.value)),gap(),btn("取消",()=>dialog.close()),yes))
   }catch(e){tip.textContent=e.message}finally{next.disabled=false}
  },"","primary");
  function draw(){
   const k=dest.value;
   const folder=k==="@software"?"shared/software":k?"projects/industrial-automation/"+k+(directory?"/references":"/automation/plc/backups"):"";
   next.disabled=!k;tip.textContent="";
   target.replaceChildren(sub("复制到"),div("",folder?folder+"/"+i.name:"请选择归属项目"))
  }
  draw();modal(i.name,explanation(i),sub(directory?"完整复制目录和配套文件。可选共享软件库或项目参考资料。":"保留博图引用路径，只向所选项目的 PLC 备份目录复制一份。"),
   dest,target,tip,bar(btn("打开收件文件夹",()=>folder("intake"),"folder"),gap(),btn("取消",()=>dialog.close()),next))
 }
 function edit(i,choice={},returnToBatch=null){
  if(i.copyMode){copyReview(i);return}
  const info=explanation(i);
  if(i.hold){
   modal(i.name,info,bar(gap(),btn("打开收件文件夹",()=>folder("intake"),"folder")));return
  }
  const options=data.projects.map(p=>[p.key,p.name]);
  if(i.group)options.unshift(["@shared","共享设备资料"]);
  const initial=defaults(i).project;
  const projectInput=select("选择归属",options,choice.project??initial,draw);
  const preset=(choice.project==="@shared"?null:choice.route)??defaults(i).route;
  const group=select("选择归档类别",families.map(([v])=>[v,v]),families.find(([,xs])=>xs.includes(preset))?.[0],()=>{fill("");draw()});
  const kind=select("选择资料类型",[],"",draw);
  function fill(v){
   kind.options.length=1;
   for(const x of families.find(([name])=>name===group.value)?.[1]||[])kind.add(new Option(routeNames[x]||x,x));
   kind.value=v;kind.disabled=!group.value
  }
  fill(preset);
  const choices=Object.entries(report.alternatives[i.group]||{}).filter(([k])=>k!==i.shared).sort((a,b)=>a[1].localeCompare(b[1],"zh-CN"));
  if(i.shared)choices.unshift([i.shared,(i.target===i.shared?"建议 · ":"识别到 · ")+i.brand+" "+i.model]);
  const device=select("选择设备目录",choices,choice.project==="@shared"?choice.route:initial==="@shared"?i.target:i.shared,draw);
  const fields=div("plan-fields intake-routes",el("label","","资料归属",projectInput),el("label","","归档类别",group),el("label","","资料类型",kind),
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
   group.parentElement.hidden=shared;
   fields.classList.toggle("is-shared",shared);
   kind.disabled=shared||!group.value;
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
     sub(eligible.length+" 项可移动 · "+found.filter(i=>i.copyMode).length+" 项可复制"),gap(),...chosen.size?[btn("清除选择",()=>{chosen.clear();draw()},"","link")]:[],...(chosen.size?[btn("AI 复核",()=>aiPreview([...chosen],false),"","btn ai-incoming")]:[]),review);
   list.replaceChildren();
   if(!found.length){
    list.append(empty(items.length?"暂无符合条件的资料":"收件箱为空，可拖入文件或点击「选择文件」。"));return
   }
   list.append(div("intake-row intake-head",...["文件与类型","品牌与型号","归属与建议","审核"].map(t=>span("",t))));
   for(const i of found){
    const b=btn("",()=>edit(i),"","intake-name",i.name);
    b.append(div("folder",icon(i.kind==="成套目录"?"folder":"doc")),div("caption",el("strong","",i.name),sub(i.kind+(i.kind.endsWith("目录")?"":" · "+size(i.size)))));
    const device=div("caption",span("",i.brand||"—"),sub(i.platform||i.model||"型号未识别"));
    const advice=div("caption",span("",where(i)),sub(i.hold||i.target||"请选择归属和类别"));
    if(i.recommendation)advice.append(span(i.target?"rule-note":"rule-note caution",i.recommendation));
    const actions=div("intake-actions",chip(i),link(i.copyMode?"复制归档":i.hold?"详情":"审核",()=>edit(i)));
    const c=i.copyMode?null:checkBox("选择 "+i.name,chosen.has(i.id),!!i.hold,on=>{choose(chosen,i.id,on);draw()});
    list.append(div("intake-row"+(chosen.has(i.id)?" picked":""),div("intake-file",c,b),device,advice,actions))
   }
  }
  search.oninput=()=>{opts.q=search.value;chosen.clear();draw()};
  body.replaceChildren(...report.notices.map(x=>div("warn",x)),div("panel intake-panel",bar(tabs,gap(),search),selection,list),footer);
  draw()
 }
 function handle(s){
  if(session!==serial)return;
  modeButton.disabled=chooseFiles.disabled=scan.disabled=!!s.busy;historyButton.disabled=!!s.busy;rulesButton.disabled=!!s.busy||!s.result;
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
  catch(e){if(session===serial){chooseFiles.disabled=scan.disabled=false;historyButton.disabled=false;body.replaceChildren(div("warn",e.message))}}
 }
 root.addEventListener("resume",async()=>{
  const idle=()=>report&&operationAvailable()&&!viewingRules&&!viewingHistory&&!chosen.size&&!drafts.size;
  if(!idle())return;
  const before=report;
  try{
   const stamp=await api("inboxStamp");
   if(before===report&&idle()&&stamp!==report.stamp)load("inboxScan")
  }catch{if(idle())toast("未能核对收件夹，请点重新识别")}
 });
 load("inboxScan")
}
