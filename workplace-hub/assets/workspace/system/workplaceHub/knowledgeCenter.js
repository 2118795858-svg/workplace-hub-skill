"use strict";

function knowledgeCenter(){
 const rulesOnly=current==="aiRules";
 const host=div("kc"),tabs=div("kc-tabs"),controls=div("kc-controls");
 const alerts=div("kc-alerts"),list=div("kc-list"),detail=div("kc-detail");
 const results=span("kc-total",""),ordering=select("推荐排序",[["pending","待核实优先"],["time","最近修改"],["code","按编号"]],opts.sort,v=>{opts.sort=v;update(true)});
 ordering.setAttribute("aria-label","排序方式");
 results.setAttribute("role","status");
 const index=div("kc-index",div("kc-head",results,gap(),ordering),list);
 const pane=div("kc-pane",index,detail);
 const input=field(rulesOnly?"检索 AI 规则、编号或任务":"输入问题、编号或报警码",opts.q||"");
 input.id="query";input.maxLength=160;
 const searchField=div("kc-search",icon("search"),input);
 const narrow=matchMedia("(max-width: 760px)");
 const choices=rulesOnly?[["rules","AI 工作规范"]]:[["method","技术方法"],["lesson","问题与检查"],["module","程序模块"],["all","全部"]];
 if(opts.tab==="pending"){opts.tab="all";opts.state="_pending"}
 const report=data.report,step=report?.steps?.find(s=>s.area==="知识库健康");
 const relevant=report?.findings?.filter(f=>f.area==="知识库健康"||f.area==="文档链接"&&/^(knowledgeBase|shared\/programLibrary|operations\/aiRules)\//.test(f.path))||[];
 const problems=Math.max(step?.issues||0,relevant.length);
 const health=btn(!step?"暂无检查结果":problems?"检查异常 "+problems:"上次检查正常",()=>{
  modal("知识库健康检查",sub("检查时间  "+stamp(report?.time)),
   div("note",step?.summary||"尚无知识库检查结果。请从检查与维护运行一次日常检查。"),
   ...relevant.map(f=>div("warn",el("strong","",f.title),el("p","",f.path),el("p","",f.action))),
   el("p","","待核实表示仍需补充依据或复测，与登记表和链接是否正常分开统计。"),
   bar(btn("检查与维护",()=>go("care"),"care","primary"),report?btn("完整报告",()=>tool("report"),"launch"):null))
 },"care","kc-health"+(problems||!step?" kc-attention":""));
 health.title="知识库健康检查  "+stamp(report?.time);
 function shortcuts(){
  const links=div("kc-links");
  links.append(btn("AI 规则索引",()=>read("aiRules","document",shortcuts),"aiRules","btn"),
   btn("历史编号与项目提醒",()=>read("historicalChecks","document",shortcuts),"clock","btn"));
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
 const rail=div("kc-rail"),guide=btn("分类与收录",()=>guideView(0),"book","btn kc-guide");
 const top=div("kc-top",tabs,gap(),health,rulesOnly?btn("规则索引",()=>read("aiRules"),"doc","btn"):guide,notesButton(rulesOnly?"rules":"home"),btn("资料入口",shortcuts,"folder","btn"));
 const layout=div("kc-layout",rail,pane);
 host.append(top,alerts,controls,expandBar,layout);
 page.append(host);
 list.append(empty("正在读取本地登记表…"));
 let items=[],fields=[],seq=0,timer;
 const chosen=(i,k)=>k==="all"||i.section===k;
 const badge=i=>span("kc-badge "+(i.pending?"wait":["已复测","有效","已发布","已修正"].includes(i.state)?"done":i.state==="已废弃"?"old":"other"),i.state);
 function reset(){go(rulesOnly?"aiRules":"book",{})}
 async function guideView(section){
  try{
   const doc=await api("document",{key:"knowledgeGuide"});
   if(!host.isConnected)return;
   const chunks=doc.text.split(/^## /m).slice(1);
   const nav=div("kc-guide-tabs"),body=div("kc-guide-body");
   function show(n){
    for(const [j,b] of [...nav.children].entries())b.setAttribute("aria-pressed",String(n===j));
    body.replaceChildren();
    if(n===0){
     const table=div("kc-catalog");
     for(const f of fields){
      if(f.key==="other")continue;
      table.append(div("",el("strong","",f.label),sub(f.topics.join(" · "))))
     }
     body.append(sub("专业领域 / 技术专题 / 知识条目"),table)
    }else{
     for(const line of chunks[n-1].split("\n").slice(1).filter(Boolean))
      body.append(line.startsWith("### ")?el("h3","",line.slice(4)):el("p","",line))
    }
    $("inside").scrollTop=0
   }
   ["专业目录",...chunks.map(t=>t.split("\n")[0].trim())].forEach((t,i)=>nav.append(btn(t,()=>show(i),"","kc-tab")));
   modal("知识分类与收录规范",nav,body,sub("只读说明 · 使用完整编号检索历史入口，AI 工作规范单独管理。"));
   show(section)
  }catch(e){toast(e.message)}
 }
 function changeTab(id){
  opts.tab=id;opts.selected=null;opts.topic=opts.projects=opts.state="";
  update(true)
 }
 function setField(id){
  opts.field=id;changeTab("all")
 }
 const byField=select("全部领域",[],"",setField);
 const filterKeys=[["topic","全部专题"],["projects","来源项目"],["state","全部状态"]];
 const filters=filterKeys.map(([key,label])=>{
  const s=select(label,[],opts[key],v=>{
   if(key==="state"&&v==="_reviewScope"){
    opts.tab="all";opts.topic=opts.projects="";opts.selected=null;opts.state="_pending"
   }else opts[key]=v;
   update(true)
  });
  s.dataset.key=key;return s
 });
 function build(){
  tabs.replaceChildren();
  for(const [id,label] of choices){
   const b=btn("",()=>changeTab(id),"","kc-tab");
   b.dataset.tab=id;
   b.append(span("kc-full",label),span("kc-short",({method:"方法",lesson:"检查",module:"模块",rules:"规范"})[id]||label),span("kc-n",""));
   tabs.append(b)
  }
  controls.replaceChildren(searchField,...(rulesOnly?[]:[div("kg-tools",smart,remote,mode)]),...filters,btn("重置",reset,"refresh","link"));
  if(rulesOnly)filters[0].hidden=true;
 }
 function facets(tab){
  const hits=items.filter(i=>i.score>0),scope=hits.filter(i=>!opts.field||i.field===opts.field);
  const all=[{key:"",label:rulesOnly?"全部规则":"全部领域"},...fields.filter(f=>items.some(i=>i.field===f.key))];
  const names={plc:"code",electrical:"device",robot:"manager",hmi:"tia",standards:"doc",commissioning:"care",communication:"drive"};
  const buttons=div("kc-fields-nav");
  byField.replaceChildren();
  for(const {key,label} of all){
   const n=key?hits.filter(i=>i.field===key).length:hits.length;
   const b=btn(label,()=>setField(key),names[key]||"home","kc-domain");
   b.dataset.field=key;b.setAttribute("aria-pressed",String(key===(opts.field||"")));
   b.append(gap(),span("",String(n)));buttons.append(b);
   byField.add(new Option(label+"  "+n,key))
  }
  byField.value=opts.field||"";
  rail.replaceChildren(div("kc-rail-head",rulesOnly?"任务类型":"专业领域"),buttons,byField,
    rulesOnly?btn("工程知识库",()=>go("book"),"book","link kc-directory"):btn("全部专业目录",()=>guideView(0),"book","link kc-directory"));
  for(const [j,b] of [...tabs.children].entries()){
   const id=b.dataset.tab,n=scope.filter(i=>chosen(i,id)).length;
   b.lastChild.textContent=n;b.setAttribute("aria-label",choices[j][1]+" "+n);
   b.setAttribute("aria-pressed",String(id===tab))
  }
  const base=scope.filter(i=>chosen(i,tab));
  const fits=(i,k)=>!opts[k]||(k==="projects"?i.projects.includes(opts[k]):k==="state"&&opts[k]==="_pending"?i.pending:i[k]===opts[k]);
  filters.forEach((s,j)=>{
   const [k,label]=filterKeys[j];
   const pool=base.filter(i=>filterKeys.every(([t])=>t===k||fits(i,t)));
   const values=[...new Set(pool.flatMap(i=>i[k]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
   if(opts[k]&&opts[k]!=="_pending"&&!values.includes(opts[k]))values.unshift(opts[k]);
   s.replaceChildren(new Option(label,""));
   if(k==="state"){
    if(pool.some(i=>i.pending)||opts.state==="_pending")s.add(new Option("全部待核实","_pending"));
    else if(scope.some(i=>i.pending))s.add(new Option("跨类型查看待核实","_reviewScope"))
   }
   for(const value of values)s.add(new Option(value,value));
   s.value=opts[k]||"";
  });
  return base.filter(i=>filterKeys.every(([k])=>fits(i,k)))
 }
 function info(i){
  const module=i.group==="module";
  const fields=div("kc-fields");
  function line(title,value){if(value)fields.append(div("",sub(title),span("",value)))}
  line("原始分类",i.domain);
  line("来源项目",i.projects.join("、"));
  if(module)line("模块来源",i.tags);
  line("文档修改",date(i.updated));
  const block=(label,content,highlight=false)=>div(highlight?"kc-action":"kc-evidence",
    el("strong","",icon(highlight?"care":"doc"),label),el("p","",content));
  const open=btn("预览原文",()=>read(i.path,"preview",narrow.matches?()=>modal("条目详情",info(i)):null),"doc","primary");
  open.disabled=!i.available;
  const buttons=div("kc-actions",open,notesButton(i.id),btn("复制路径",()=>copy(absolute(i.path)),"copy","btn"));
  return div("kc-sheet",
    div("kc-label",span("",i.code||i.kind),i.code?span("",i.kind):null,gap(),badge(i)),
    div("kc-route",rulesOnly?"AI 工作规范 / "+i.discipline:i.discipline+" / "+i.topic,i.group==="tracking"?span("","历史入口"):null),
    head(i.title),!module?el("p","kc-tags",i.tags):null,
    i.check?block(module?"还需完成":rulesOnly?"执行前核对":"下次检查",i.check,true):null,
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
  const tab=rulesOnly?"rules":opts.tab||(input.value.trim()||!items.some(i=>i.section==="method")?"all":"method");
  const rows=facets(tab);
  rows.sort((a,b)=>opts.sort==="time"?(b.updated||0)-(a.updated||0):opts.sort==="code"?
    (a.code||a.title).localeCompare(b.code||b.title,"en"):opts.sort==="pending"?Number(b.pending)-Number(a.pending)||b.score-a.score:b.score-a.score);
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
   list.append(div("kc-blank",icon("search"),head(items.length?"没有匹配的条目":"暂无已登记条目"),sub(items.length?"试试缩短关键词，或查找文档正文。":rulesOnly?"在 operations/aiRules 下添加本地 Markdown 规范，更新索引后刷新。":"待登记方法、检查项或程序模块后，可在这里探索关联。"),
     bar(btn("清空筛选",reset,"refresh"),!rulesOnly&&/^ai-?\d/i.test(input.value.trim())?btn("转到 AI 工作规范",()=>go("aiRules",{q:input.value}),"aiRules","primary"):btn("全文检索",()=>go("search",{group:rulesOnly?"AI 工作规范":tab==="module"?"程序库":"工程知识",q:input.value}),"search","primary"))));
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
    div("kc-subline",span("",item.code||item.kind),sub(item.reason&&item.reason!=="登记匹配"?item.reason:item.discipline===item.topic?item.topic:item.discipline+" / "+item.topic)));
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
   const reply=await api("knowledge",{scope:rulesOnly?"rules":"engineering",q:input.value.trim(),smart:!opts.exact,terms:opts.terms||[]});
   if(!host.isConnected||seq!==own)return;
   items=reply.items;fields=reply.fields;
   alerts.replaceChildren(...reply.warnings.map(t=>div("warn",t)));
   if(!controls.children.length)build();
   update(clear)
  }catch(e){
   if(seq===own&&host.isConnected){items=[];list.replaceChildren();detail.replaceChildren();results.textContent="读取失败";alerts.replaceChildren(div("warn",e.message),btn("重试",()=>load(true),"refresh"))}
  }finally{if(own===seq)list.removeAttribute("aria-busy")}
 }
 input.oninput=()=>{
  if(!opts.q&&input.value.trim()){opts.tab="all";opts.topic=opts.projects=opts.state=""}
  opts.q=input.value;opts.terms=[];seq++;clearTimeout(timer);
  timer=setTimeout(()=>{if(host.isConnected)load(true)},120)
 };
 load()
}
