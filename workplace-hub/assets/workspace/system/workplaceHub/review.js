"use strict";
function review(){
 const session=serial,scopes={common:"全部资料类别",devices:"设备资料",projects:"项目资料",software:"软件与模板"};
 const box=div("panel rev-control"),out=div("rev-output");
 const size=n=>{
  let u=0;while(n>=1024&&u<4){n/=1024;u++}
  return (u?n.toFixed(n>=10?1:2):String(n))+" "+["B","KiB","MiB","GiB","TiB"][u]
 };
 const displayName=p=>p.split("/").pop();
 const scope=el("select","");
 scope.setAttribute("aria-label","检测范围");
 for(const [value,t] of Object.entries(scopes))scope.add(new Option(t,value));
 scope.value=opts.scope||"common";
 scope.onchange=()=>opts.scope=scope.value;
 const extra=el("input","");extra.type="checkbox";extra.checked=!!opts.include;
 extra.onchange=()=>{opts.include=extra.checked;start.textContent=extra.checked?"开始完整检测":"开始检测"};
 const start=btn(extra.checked?"开始完整检测":"开始检测",()=>{
  if(extra.checked&&!window.confirm("将额外读取所选范围内的软件和工程配套文件，可能需要数分钟。继续检测？"))return;
  update("duplicateStart")
 },"search","primary");
 const cancel=btn("取消检测",()=>update("duplicateCancel"),"","btn");
 const commands=bar(scope,el("label","rev-check",extra,"包含配套文件"),gap(),start);
 const help=btn("检测说明",()=>modal("检测说明",
  div("note","只读比对。工作台不会自动删除、移动、合并文件，也不会指定要保留的版本。"),
  el("p","","从统一索引选择设备、项目、软件、模板和其他资料。默认跳过软件及工程配套文件，知识库、程序库和工具目录不参与。新增或移动资料后请先更新索引。"),
  el("p","","核对实际文件大小，只对同样大小的候选文件计算完整 SHA-256。空文件和同一实体的硬链接不重复计入。报告截至检测时间，后续变化需重新检测。"),
  el("p","","每组多于一份的文件计为重复副本。重复体积按文件长度累计，实际占用可能不同。安装包、程序依赖、项目交付及备份都可能需要独立副本。"),
  el("p","","检测在本机运行，可切到其他页面，结束前请保留工作台标签页。取消或失败时保留上一份完整报告。")),"help","link");
 box.append(commands,bar(sub("按文件内容比对，保留所有原件"),gap(),help));
 page.append(box,out);
 let request=0;
 async function update(op="duplicateStatus"){
  const token=++request;
  if(op==="duplicateStart"){start.disabled=true;opts.start=0;opts.q="";opts.filter=""}
  try{
   const s=await api(op,{scope:scope.value,include:extra.checked});
   if(session!==serial||token!==request)return;
   scope.disabled=extra.disabled=start.disabled=s.running;
   if(s.running){
    if(start.isConnected)start.replaceWith(cancel);
    const p=s.progress,indicator=el("progress","");
    if(p.total){indicator.max=p.total;indicator.value=p.done}
    out.replaceChildren(div("panel rev-running",bar(head(p.stage),gap(),sub(p.total?count(p.done)+" / "+count(p.total):"准备中")),indicator,
     sub("可继续使用工作台，检测完成后在此查看结果。")));
    setTimeout(()=>{if(session===serial&&token===request)update()},750);return
   }
   if(cancel.isConnected)cancel.replaceWith(start);
   out.replaceChildren();
   if(s.message)out.append(div("warn",s.message));
   if(s.report)render(s.report);
   else out.append(empty("尚无报告。选择范围后点击“开始检测”。"))
  }catch(e){
   if(session!==serial||token!==request)return;
   start.disabled=scope.disabled=extra.disabled=false;
   out.replaceChildren(div("warn",e.message,btn("重试",()=>update(),"refresh","link")))
  }
 }
 function groupDetails(g){
  const body=[bar(head(g.files.length+" 份相同内容"),gap(),sub("单份 "+size(g.size))),
   div("note",g.packaged?"包含软件、备份或配套路径，请保留工程依赖和版本副本。":"同一份资料可能用于多个项目，处理前请核对每个位置的用途。")];
  for(const file of g.files){
   const kind=file.project||file.area;
   body.push(div("rev-path",bar(el("strong","",kind),file.aux?span("tag blue","配套文件"):null,gap(),sub(date(file.mtime)),
    copyButton(absolute(file.path)),btn("定位",()=>run("duplicateLocate",{path:file.path}),"folder")),
    el("code","",absolute(file.path))))
  }
  body.push(div("rev-digest",sub("SHA-256"),el("code","",g.sha256)));
  modal("路径对照",...body)
 }
 function render(d){
  const summary=div("rev-stats");
  for(const [label,value] of [["核对文件",count(d.files)],["重复组",count(d.groups.length)],["重复副本",count(d.copies)],["重复体积",size(d.extra)]]){
   summary.append(div("",sub(label),el("strong","",value)))
  }
  const detail=btn("检测明细",()=>modal("检测明细",
   div("note","索引时间　"+d.index+"　　检测完成　"+stamp(d.time)),
   el("p","","检测范围内共 "+count(d.files)+" 个文件，参与内容比对 "+count(d.candidates)+" 个，空文件 "+count(d.empty)+" 个，重复硬链接 "+count(d.links)+" 个。耗时 "+d.elapsed+" 秒。"),
   head("未完成比对 "+d.skipped.length+" 项"),...d.skipped.map(v=>div("rev-path",sub(v.reason),el("code","",v.path)))),"","link");
  const label=scopes[d.scope]+(d.include?"（含配套）":"（常用）");
  out.append(div("panel rev-report",bar(head("最近一次检测"),sub(label+"　"+stamp(d.time)),gap(),detail),summary,
   sub("每组按多出的副本计算体积，实际可释放空间需另行确认。")));
  if(d.skipped.length)out.append(div("warn",d.skipped.length+" 项因权限或文件变化未完成比对，请查看检测明细。"));
  if(!d.groups.length){out.append(empty("该范围内未发现内容相同的非空文件。"));return}
  const f=field("文件名、目录或项目",opts.q||"");f.id="query";
  const rows=div("panel rev-list");
  const kinds=[["cross","跨项目或类别"],["renamed","文件名不同"],["packaged","软件包或备份"]];
  const filters=bar(f,select("全部重复组",kinds,opts.filter,v=>{opts.filter=v;opts.start=0;draw()}),
   select("按重复体积", [["count","按份数"],["length","按单份大小"]],opts.sort,v=>{opts.sort=v;opts.start=0;draw()}),
   gap(),btn("重置",()=>go("review",{scope:scope.value,include:extra.checked}),"refresh","link"));
  function draw(){
   const terms=f.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
   const data=d.groups.filter(g=>(!opts.filter||g[opts.filter])&&terms.every(t=>g.files.some(r=>
     [r.path,r.area,r.project].join(" ").toLowerCase().includes(t))));
   if(opts.sort==="count")data.sort((a,b)=>b.files.length-a.files.length);
   if(opts.sort==="length")data.sort((a,b)=>b.size-a.size);
   const n=14,offset=(opts.start||0)>=data.length?0:opts.start||0;
   const pager=bar(sub(count(data.length)+" 组"),gap());
   if(data.length>n){
    const turn=delta=>{opts.start=offset+delta;draw();filters.scrollIntoView({block:"start"})};
    const prev=btn("",()=>turn(-n),"","icon","上一页"),next=btn("",()=>turn(n),"arrow","icon","下一页");
    const left=icon("arrow");left.classList.add("rev-left");prev.append(left);
    prev.disabled=offset===0;next.disabled=offset+n>=data.length;
    pager.append(prev,sub((offset/n+1)+" / "+Math.ceil(data.length/n)),next)
   }
   rows.replaceChildren(pager);
   if(!data.length){rows.append(empty("未找到匹配项，试试其他名称或重置筛选。"));return}
   rows.append(div("rev-grid rev-head",span("","文件与来源"),span("","位置"),span("","份数"),span("","重复体积"),span("","")));
   for(const g of data.slice(offset,offset+n)){
    const title=displayName(g.files[0].path),origins=[...new Set(g.files.map(v=>v.project||v.area))];
    const b=btn("",()=>groupDetails(g),"","rev-grid rev-item","查看路径对照　"+title);
    b.append(div("rev-name",icon(g.renamed?"review":"doc"),div("caption",el("strong","cut",title),sub(origins.join(" / ")+(g.renamed?"　含不同文件名":"")))),
     span("rev-type "+(g.packaged?"protected":g.cross?"shared":""),g.packaged?"软件包或备份":g.cross?"跨项目或类别":"同类资料"),
     span("rev-num",g.files.length+" 份"),el("strong","rev-num",size(g.extra)),icon("arrow"));
    rows.append(b)
   }
  }
  f.oninput=()=>{opts.q=f.value;opts.start=0;draw()};
  out.append(filters,rows);draw()
 }
 update()
}
