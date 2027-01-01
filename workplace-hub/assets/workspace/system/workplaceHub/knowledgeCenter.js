"use strict";

function knowledgeCenter(){
 const host=div("kc"),tabs=div("kc-tabs"),controls=div("kc-controls");
 const alerts=div("kc-alerts"),list=div("kc-list"),detail=div("kc-detail");
 const results=span("kc-total",""),ordering=select("待核实优先",[["time","最近修改"],["code","按编号"]],opts.sort,v=>{opts.sort=v;update(true)});
 ordering.setAttribute("aria-label","排序方式");
 results.setAttribute("role","status");
 const index=div("kc-index",div("kc-head",results,gap(),ordering),list);
 const pane=div("kc-pane",index,detail);
 const input=field("输入问题、编号或报警码",opts.q||"");
 input.id="query";input.maxLength=160;
 const searchField=div("kc-search",icon("search"),input);
 const narrow=matchMedia("(max-width: 760px)");
 const choices=[["all","全部"],["method","工程方法"],["lesson","问题与检查"],["pending","待核实"],["module","程序模块"]];
 const report=data.report,step=report?.steps?.find(s=>s.area==="知识库健康");
 const relevant=report?.findings?.filter(f=>f.area==="知识库健康"||f.area==="文档链接"&&/^(knowledgeBase|shared\/programLibrary)\//.test(f.path))||[];
 const problems=Math.max(step?.issues||0,relevant.length);
 const health=btn(!step?"检查与维护":problems?"检查异常 "+problems:"上次检查正常",()=>{
  if(!step){go("care");return}
  modal("知识库健康检查",sub("检查时间  "+stamp(report?.time)),
   div("note",step?.summary||"尚无知识库检查结果。请从检查与维护运行一次日常检查。"),
   ...relevant.map(f=>div("warn",el("strong","",f.title),el("p","",f.path),el("p","",f.action))),
   el("p","","待核实表示仍需补充依据或复测，与登记表和链接是否正常分开统计。"),
   bar(btn("检查与维护",()=>go("care"),"care","primary"),report?btn("完整报告",()=>tool("report"),"launch"):null))
 },"care","kc-health"+(problems||!step?" kc-attention":""));
 health.title="知识库健康检查  "+stamp(report?.time);
 function shortcuts(){
  const links=div("kc-links");
  for(const [title,key] of [["工程知识索引","kb"],["历史错误与检查项","lessons"],["电气选型说明","selection"],["程序库说明","library"]]){
   links.append(btn(title,()=>read(key,"document",shortcuts),"doc","btn"))
  }
  for(const [title,key] of [["知识库目录","kb"],["通用模板","templates"],["会议记录","meetings"]])
   links.append(btn(title,()=>folder(key),"folder","btn"));
  links.append(btn("设备检索",()=>go("device"),"device","btn"),
   btn("EDZ 部件库",()=>go("device",{family:"EPLAN 部件"}),"device","btn"),
   btn("工程知识全文检索",()=>go("search",{group:"工程知识",q:input.value}),"search","btn"));
  links.append(btn("Obsidian 导航设置",()=>openNotes("home",null,"sync"),"notes","btn obs-link"));
  modal("资料入口",links)
 }
 const graph=div("kg-map"),trail=[],expandBar=div("kg-terms");
 const toggle=btn("",()=>{opts.graph=!opts.graph;trail.length=0;update()},"","kg-toggle");
 const smart=btn("智能检索",()=>{opts.exact=!opts.exact;opts.terms=[];load(true)},"","kg-smart");
 smart.title="在本机解析自然语言，并匹配登记摘要、关键词和原文";
 const remote=btn("AI 扩展",expand,"","btn kg-remote");
 const mode=btn("",()=>configureAi(modeLabel,null,()=>dialog.close(),"search"),"","kg-mode");
 function modeLabel(){
  mode.textContent=workplaceAi?"在线 · "+workplaceAi.provider:"离线";
  mode.title="配置在线辅助，默认仅使用本机数据"
 }
 modeLabel();
 const indexHead=index.firstChild;
 indexHead.append(toggle);
 index.append(graph);
 function graphNode(selected,offset=0){
  const edges=(selected.links||[]).filter(e=>!opts.direct||e.rank<=2),byId=new Map(items.map(x=>[x.id,x]));
  const node=div("kg-focus",sub(selected.code||selected.kind),el("strong","",selected.title),badge(selected));
  const prev=btn("返回上个节点",()=>graphNode(byId.get(trail.pop())),"","link");
  prev.disabled=!trail.length;
  const direct=btn("只看原文",()=>{opts.direct=!opts.direct;graphNode(selected)},"","kg-toggle");
  direct.setAttribute("aria-pressed",String(!!opts.direct));direct.title="仅显示原文链接或同一原文";
  const top=bar(prev,gap(),direct,sub(edges.length+" 个关联"));
  if(edges.length>6)top.append(btn("换一组",()=>graphNode(selected,offset+6>=edges.length?0:offset+6),"refresh","link"));
  const canvas=div("kg-canvas",node);
  const subset=edges.slice(offset,offset+6);
  for(const [n,edge] of subset.entries()){
   const i=byId.get(edge.id);if(!i)continue;
   const b=btn("",()=>{
    if(trail.length>50)trail.shift();
    trail.push(selected.id);graphNode(i)
   },"","kg-node kg-p"+n+" "+i.group,i.title+" · "+edge.reason);
   b.append(span("",i.code||i.kind),el("strong","",i.title),sub(edge.reason));
   canvas.append(b)
  }
  const open=btn("条目详情",()=>modal("条目详情",info(selected)),"","btn kg-open");
  graph.replaceChildren(top,canvas,bar(sub(edges.length?"点击节点继续查看 · 关联不代表已验证":"暂无关联，可从其他条目开始"),gap(),open));
  if(!edges.length)canvas.classList.add("kg-alone");
  detail.replaceChildren(info(selected));detail.scrollTop=0;
  opts.selected=selected.id;
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("aria-hidden","true");canvas.prepend(svg);
  const paint=()=>{
   const outer=canvas.getBoundingClientRect(),box=node.getBoundingClientRect();
   if(!outer.width)return;
   svg.replaceChildren();
   for(const b of canvas.querySelectorAll(".kg-node")){
    const end=b.getBoundingClientRect(),x=box.left+box.width/2-outer.left,y=box.top+box.height/2-outer.top;
    const u=end.left+end.width/2-outer.left,v=end.top+end.height/2-outer.top;
    const path=document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d","M"+x+","+y+" C"+(x+u)/2+","+y+" "+(x+u)/2+","+v+" "+u+","+v);
    svg.append(path)
   }
  };
  if(graph.observer)graph.observer.disconnect();
  graph.observer=new ResizeObserver(()=>{if(!canvas.isConnected)graph.observer.disconnect();else paint()});
  graph.observer.observe(canvas);paint()
 }
 async function expand(){
  if(!workplaceAi||!workplaceAi.scopes.includes("search")){configureAi(modeLabel,null,()=>{dialog.close();if(workplaceAi.scopes.includes("search"))expand()},"search");return}
  const active=workplaceAi,question=el("textarea","kg-question");
  question.maxLength=160;question.placeholder="输入不含客户资料的问题，最多 160 字";
  question.value=input.value.trim();question.setAttribute("aria-label","将发送的问题");
  const message=sub("只发送下面的问题和固定的检索指令。请先移除敏感信息。不会上传条目、笔记或文件。");
  const send=btn("确认发送问题",async()=>{
   const q=question.value.trim();if(!q){question.focus();return}
   send.disabled=question.disabled=true;message.textContent="正在生成检索词…";
   try{
    const words=await api("knowledgeExpand",{question:q,confirm:true,session:active.session});
    if(!dialog.open||!send.isConnected||!host.isConnected||active!==workplaceAi)return;
    dialog.close();
    if(!input.value.trim())opts.q=input.value=q;
    opts.terms=words;opts.exact=false;load(true)
   }catch(e){message.textContent=e.message;send.disabled=question.disabled=false}
  },"","primary");
  modal("AI 扩展检索",div("ai-box",head(active.provider+" · "+active.model),sub(active.host+(active.agent?"":" · 可能产生 API 费用"))),message,question,
   sub("返回的关键词将在本机检索，可逐个移除。结果以原文和验证状态为准。"),
   bar(btn("在线设置",()=>configureAi(modeLabel,null,()=>dialog.close(),"search"),"","link"),gap(),btn("取消",()=>dialog.close()),send))
 }
 const top=div("kc-top",tabs,gap(),health,notesButton("home"),btn("资料入口",shortcuts,"folder","btn"));
 host.append(top,alerts,controls,expandBar,pane);

 page.append(host);
 list.append(empty("正在读取本地登记表…"));
 let items=[],seq=0,timer,filters=[];
 const unique=key=>[...new Set(items.flatMap(i=>i[key]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
 const chosen=(i,k)=>k==="all"||i.group===k||k==="pending"&&i.pending;
 const badge=i=>span("kc-badge "+(i.pending?"wait":["已复测","有效","已发布","已修正"].includes(i.state)?"done":i.state==="已废弃"?"old":"other"),i.state);
 function reset(){go("book",{})}
 function build(){
  tabs.replaceChildren();
  for(const [id,label] of choices){
   const b=btn(label,()=>{
    opts.tab=id;opts.selected=null;
    for(const f of filters){f.value="";opts[f.dataset.key]=""}
    update(true)
   },"","kc-tab");
   b.dataset.tab=id;
   const n=String(items.filter(i=>chosen(i,id)).length);
   b.setAttribute("aria-label",label+" "+n);
   b.replaceChildren(span("kc-full",label),span("kc-short",({method:"方法",lesson:"检查",module:"模块"})[id]||label),span("kc-n",n));
   tabs.append(b)
  }
  filters=[["domain","全部专题"],["projects","关联项目"],["state","全部状态"]].map(([key,label])=>{
   const values=unique(key);
   if(!values.includes(opts[key]))opts[key]="";
   const s=select(label,values.map(x=>[x,x]),opts[key],v=>{opts[key]=v;update(true)});
   s.dataset.key=key;
   return s
  });
  controls.replaceChildren(searchField,div("kg-tools",smart,remote,mode),...filters,btn("重置",reset,"refresh","link"));
 }
 function info(i){
  const module=i.group==="module";
  const fields=div("kc-fields");
  function line(title,value){if(value)fields.append(div("",sub(title),span("",value)))}
  line("关联项目",i.projects.join("、"));
  line(module?"模块来源":"所属专题",module?i.tags:i.domain);
  line("文档修改",date(i.updated));
  const block=(label,content,highlight=false)=>div(highlight?"kc-action":"kc-evidence",
    el("strong","",icon(highlight?"care":"doc"),label),el("p","",content));
  const open=btn("预览原文",()=>read(i.path,"preview",narrow.matches?()=>modal("条目详情",info(i)):null),"doc","primary");
  open.disabled=!i.available;
  const buttons=div("kc-actions",open,notesButton(i.id),btn("复制路径",()=>copy(absolute(i.path)),"copy","btn"));
  return div("kc-sheet",
    div("kc-label",span("",i.code||i.kind),i.code?span("",i.kind):null,gap(),badge(i)),
    head(i.title),!module?el("p","kc-tags",i.tags):null,
    i.check?block(module?"还需完成":"下次检查",i.check,true):null,
    block(module?"验证范围":"依据摘要",i.evidence),
    fields,buttons,!i.available?div("warn","原文尚未收录或已移走，请核对登记路径与统一索引。"):null)
 }
 function view(item,button){
  opts.selected=item.id;
  for(const b of list.querySelectorAll("button.kc-row"))b.setAttribute("aria-pressed",String(button===b));
  detail.replaceChildren(info(item));
  detail.scrollTop=0
 }
 function update(clear=false){
  const tab=opts.tab||"all";
  for(const b of tabs.children)b.setAttribute("aria-pressed",String(tab===b.dataset.tab));
  const rows=items.filter(i=>i.score>0&&chosen(i,tab)&&(!opts.domain||opts.domain===i.domain)
    &&(!opts.projects||i.projects.includes(opts.projects))&&(!opts.state||opts.state===i.state));
  rows.sort((a,b)=>opts.sort==="time"?(b.updated||0)-(a.updated||0):opts.sort==="code"?
    (a.code||a.title).localeCompare(b.code||b.title,"en"):b.score-a.score||Number(b.pending)-Number(a.pending));
  smart.setAttribute("aria-pressed",String(!opts.exact));
  expandBar.replaceChildren();
  if(opts.terms?.length)expandBar.append(sub("AI 扩展词"),...opts.terms.map(t=>btn(t+" ×",()=>{
   opts.terms=opts.terms.filter(w=>w!==t);load(true)
  },"","kg-chip")));
  const show=!!opts.graph&&rows.length>0;
  graph.hidden=!show;list.hidden=show;ordering.hidden=show;
  if(graph.observer)graph.observer.disconnect();
  toggle.textContent=show?"返回列表":"关系图谱";
  toggle.setAttribute("aria-pressed",String(show));toggle.disabled=!rows.length;
  if(clear)trail.length=0;
  results.textContent=count(rows.length)+" 条结果";
  list.replaceChildren();detail.replaceChildren();
  pane.classList.toggle("kc-none",!rows.length);
  if(clear)list.scrollTop=0;
  if(!rows.length){
   list.append(div("kc-blank",icon("search"),head(items.length?"没有匹配的条目":"暂无已登记条目"),sub(items.length?"试试缩短关键词，或查找文档正文。":"待登记方法、检查项或程序模块后，可在这里探索关联。"),
     bar(btn("清空筛选",reset,"refresh"),btn("全文检索",()=>go("search",{group:tab==="module"?"程序库":"工程知识",q:input.value}),"search","primary"))));
   return
  }
  const selected=(!clear&&rows.find(i=>i.id===opts.selected))||rows[0];
  if(show){trail.length=0;graphNode(selected);return}
  let target;
  for(const item of rows){
   const b=btn("",()=>{
    view(item,b);
    if(narrow.matches)modal("条目详情",info(item))
   },"","kc-row");
   const glyph=item.group==="method"?"book":item.group==="module"?"code":"review";
   const caption=div("kc-text",el("strong","",item.title),
    div("kc-subline",span("",item.code||item.kind),sub(item.reason&&item.reason!=="登记匹配"?item.reason:item.tags)));
   b.append(div("kc-glyph "+item.group,icon(glyph)),caption,badge(item));
   b.onkeydown=e=>{
    const next=e.key==="ArrowDown"?b.nextElementSibling:e.key==="ArrowUp"?b.previousElementSibling:null;
    if(next){e.preventDefault();next.focus();if(!narrow.matches)next.click()}
   };
   list.append(b);
   if(selected===item)target=b
  }
  view(selected,target);
  if(!clear&&!narrow.matches)list.scrollTop=Math.max(0,target.offsetTop-list.clientHeight+target.offsetHeight)
 }
 async function load(clear=false){
  const own=++seq;
  list.setAttribute("aria-busy","true");
  try{
   const reply=await api("knowledge",{q:input.value.trim(),smart:!opts.exact,terms:opts.terms||[]});
   if(!host.isConnected||seq!==own)return;
   items=reply.items;
   alerts.replaceChildren(...reply.warnings.map(t=>div("warn",t)));
   if(!controls.children.length)build();
   update(clear)
  }catch(e){
   if(seq===own&&host.isConnected){items=[];list.replaceChildren();detail.replaceChildren();results.textContent="读取失败";alerts.replaceChildren(div("warn",e.message),btn("重试",()=>load(true),"refresh"))}
  }finally{if(own===seq)list.removeAttribute("aria-busy")}
 }
 input.oninput=()=>{
  opts.q=input.value;opts.terms=[];seq++;clearTimeout(timer);
  timer=setTimeout(()=>{if(host.isConnected)load(true)},120)
 };
 load()
}
