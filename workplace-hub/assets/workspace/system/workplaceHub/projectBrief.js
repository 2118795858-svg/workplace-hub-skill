"use strict";
window.showBrief=async function(key,focus,task,hold){
 const d=await api("projectBrief",{key,focus,task});
 if(!dialog.open||!hold.isConnected)return;
 const views=[["overview","项目概览"],["plc","PLC 编程"],["selection","设备选型"],["debug","现场调试"],["robot","机器人"]];
 const root=div("pb"),main=div("pb-main"),tabs=div("pb-tabs");
 const missing=d.categories.filter(c=>!c.examples.length);
 const change=select("选择任务",views,d.focus,f=>openBrief(key,f,task));
 change.remove(0);
 const status=d.status==="未登记"?"":d.status+" · ";
 const title=div("pb-name",el("strong","",d.name),sub(status+"本机只读 · 索引 "+(d.index||"未知")));
 const info=div("pb-banner",title,change);
 let active=0;
 const back=()=>{modal("项目助手",root);render(active)};
 const pathLine=(path,label)=>{
  const name=path.split("/").pop(),row=div("pb-line",div("pb-text",el("strong","",name),sub(label)));
  row.title=path;
  if(path.toLowerCase().endsWith(".md"))row.append(btn("预览",()=>read(path,"preview",back),"","link"));
  row.append(copyButton(absolute(path)),btn("定位",()=>run("locate",{path}),"","link"));
  return row
 };
 function overview(){
  const versions=div("pb-block",bar(head("版本依据"),gap(),btn("博图对照",()=>go("tia",{key}),"arrow","link")));
  for(const v of d.versions){
   versions.append(v.path?pathLine(v.path,v.label):div("pb-line",div("pb-text",el("strong","",v.name),sub(v.label+(v.ok?"":" · 待核对")))))
  }
  if(!d.versions.length)versions.append(sub("还没有明确的工作版本登记。"));
  versions.append(sub("盘点 "+(d.inventory||"暂无")+" · 未连接设备，现场运行版本需另核。"));
  main.append(versions);
  if(d.hints.length)main.append(sub("项目说明线索（待核）　"+d.hints.join(" · ")));
  if(d.todos.length)main.append(div("pb-note",el("strong","","未完成待办"),...d.todos.map(t=>el("p","",t))));
  main.append(bar(head("项目资料"),gap(),sub("各类最多展示 3 个来源")));
  const sources=div("pb-sources");
  for(const c of d.categories){
   const item=el("details","pb-group"),h=el("summary","",span("",c.label),gap(),span(c.examples.length?"pb-num":"pb-muted",c.examples.length?c.count+" 份":"未见候选"));
   item.append(h);
   for(const e of c.examples)item.append(pathLine(e.path,e.source+" · "+date(e.mtime)));
   if(!c.examples.length)item.append(sub("按项目范围确认是否需要此类资料，新增文件后请更新索引。"));
   sources.append(item)
  }
  main.append(sources)
 }
 function checks(){
  main.append(head("需要核对"),...(d.issues.length?d.issues.map(s=>div("pb-note pb-flag",s)):[sub("已检查的登记和链接未见异常。")]));
  if(d.more)main.append(sub("另有 "+d.more+" 项，请先刷新索引复核。"));
  if(missing.length)main.append(div("pb-note",el("strong","","未见可用候选"),el("p","",missing.map(c=>c.label).join("、")),sub("按项目范围复核。集成在同一工程内的组件可能没有独立文件。")));
  main.append(head("关联知识与防错"));
  if(!d.checks.length)main.append(sub("没有匹配的登记。试试切换任务，或在知识库按具体现象搜索。"));
  for(const r of d.checks)main.append(div("pb-check",bar(span("pb-num",r.code),sub(r.state),gap(),btn("原文",()=>read(r.path,"preview",back),"arrow","link")),el("strong","",r.title),sub(r.check)));
  main.append(sub("按登记、说明链接和索引样本检查，未验证程序逻辑、现场接线或文件内容一致性。"))
 }
 function compare(){
  const output=div("pb-output"),a=el("select"),b=el("select");
  a.setAttribute("aria-label","表格 A");b.setAttribute("aria-label","表格 B");
  const kind=select("选择类别",[["io","I/O 点表"],["bom","BOM 清单"]],d.focus==="selection"?"bom":"io",reset);
  kind.remove(0);
  const goBtn=btn("开始比对",async()=>{
   const paths=[a.value,b.value];
   a.disabled=b.disabled=kind.disabled=goBtn.disabled=true;output.replaceChildren(sub("只读解析所选表格…"));
   try{
    const r=await api("compareSheets",{key,paths});
    output.replaceChildren(div("pb-note",el("strong","",r.column+" · "+r.common+" 个共同键 · "+r.changed+" 处值不同"),
      el("p","","仅 A "+r.left+" 项　仅 B "+r.right+" 项　跳过行 A / B　"+r.skipped.join(" / "))));
    if(!r.common)output.append(sub("没有共同键，无法判断对应值是否一致。"));
    if(r.rows.length)output.append(sub("前 24 项差异 · 未匹配也可能是重复键、列格式或公式导致。"));
    for(const row of r.rows)output.append(div("pb-diff",el("strong","",row.key),span("","A　"+row.a),span("","B　"+row.b)))
   }catch(e){output.replaceChildren(div("pb-note pb-flag",e.message))}
   finally{a.disabled=b.disabled=kind.disabled=false;goBtn.disabled=!a.value||!b.value}
  },"","primary");
  function changed(){output.replaceChildren();goBtn.disabled=!a.value||!b.value||a.value===b.value}
  function reset(){
   const docs=d.tables.filter(t=>t.kind===kind.value);
   for(const [sel,id] of [[a,"A"],[b,"B"]]){
    sel.replaceChildren(new Option("选择表格 "+id,""));
    for(const row of docs)sel.add(new Option(row.path.split("/").slice(3).join("/"),row.path));
    sel.onchange=changed
   }
   changed();
   if(docs.length<2)output.append(sub("此类别不足两份可比表格。请核对目录和索引。"))
  }
  main.append(bar(head("同类表格比对"),gap(),kind),sub("I/O 按位地址比较信号名称，BOM 按型号或订货号比较数量。请确保两表的单位与套数相同。"),
   div("pb-pickers",a,b),sub("支持 CSV、TSV 和 XLSX 首张表，单份不超过 4 MB、5000 行。公式、重复键及无法解析的行不参与比对。"),
   bar(goBtn,sub("只在本机读取所选文件")),output);
  reset()
 }
 function context(){
  const brief=el("textarea","pb-summary");brief.value=d.summary;brief.readOnly=true;brief.setAttribute("aria-label","项目摘要");
  main.append(head("新对话摘要"),sub("在工作区新对话中说明项目和任务即可按需检索。跨应用使用时请先检查下方内容，复制不会自动发送。"),brief,
   bar(btn("复制摘要",async()=>{try{await navigator.clipboard.writeText(brief.value);toast("已复制项目摘要")}catch{brief.select();toast("请按 Ctrl+C 复制")}},"copy","primary")))
 }
 function render(i){
  active=i;
  [...tabs.children].forEach((b,j)=>b.setAttribute("aria-pressed",String(j===i)));
  main.replaceChildren();[overview,checks,compare,context][i]();$("inside").scrollTop=0
 }
 ["概览","核对"+(d.issues.length?" "+(d.issues.length+d.more):""),"表格比对","新对话"].forEach((label,i)=>tabs.append(btn(label,()=>render(i),"","pb-tab")));
 root.append(info,tabs,main,bar(d.readme?btn("项目说明",()=>read(key,"readme",back),"doc","link"):null,gap(),btn("在项目内搜索",()=>go("search",{key}),"search","btn")));
 back()
};
