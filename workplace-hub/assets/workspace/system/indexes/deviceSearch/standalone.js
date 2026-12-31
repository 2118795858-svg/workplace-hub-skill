// Reuse the same device view from file://. Keep the original standalone interface
// working if the catalog has not been regenerated yet, or a shared asset is absent.
(async()=>{
 const data=window.deviceCatalog;
 if(!window.WorkplaceDevices||!Array.isArray(data?.rows)||(data.rows.length&&data.rows[0].length<13))return;
 const doc=document;
 const makeNode=(tag,cls,text)=>{
  const el=doc.createElement(tag);el.className=cls;if(text)el.textContent=text;return el
 };
 function toggle(){
  location.hash=location.hash==="#classic"?"":"classic";location.reload()
 }
 const swap=makeNode("button","btn",location.hash==="#classic"?"新版检索":"经典检索");
 swap.onclick=toggle;
 if(location.hash==="#classic"){doc.querySelector("header .bar").append(swap);return}
 const sheets=["../system/workplaceHub/ui.css","../system/indexes/deviceSearch/devices.css"];
 const links=await Promise.all(sheets.map(href=>new Promise(resolve=>{
  const link=doc.createElement("link");link.rel="stylesheet";link.href=href;link.media="not all";
  link.onload=()=>resolve(link);link.onerror=()=>resolve(null);doc.head.append(link)
 })));
 if(!links.every(Boolean))return;
 const main=makeNode("main","offlineDevices");
 const header=makeNode("header",""),root=makeNode("div","offlineContent");
 header.append(makeNode("span","offlineBrand","Workplace"),makeNode("h1","","设备资料"),makeNode("div","spacer"),swap);
 const buttons=makeNode("div","bar"),folderLink=makeNode("a","btn","资料目录");
 folderLink.href="devices/";folderLink.target="_blank";folderLink.rel="noopener";
 buttons.append(folderLink);
 main.append(header,root);
 const url=rel=>new URL(rel.split("/").map(encodeURIComponent).join("/"),location.href);
 doc.getElementById("originalStyles").disabled=true;
 links.forEach(l=>l.media="all");
 doc.body.replaceChildren(main);
 WorkplaceDevices.mount(root,{
  links:buttons,locate:"文件夹",
  load:async()=>({...data,total:data.rows.length}),
  full:rel=>decodeURIComponent(url(rel).pathname).replace(/^\/(?!\/)/,"").replaceAll("/","\\"),
  action:(op,rel)=>{
   if(!rel.startsWith("devices/")&&!rel.startsWith("electrical-design/eplan/parts/"))return;
   if(op==="pdf"&&!rel.toLowerCase().endsWith(".pdf"))return;
   const target=op==="pdf"?rel:rel.slice(0,rel.lastIndexOf("/")+1);
   window.open(url(target).href,"_blank","noopener")
  }
 });
 window.addEventListener("keydown",e=>{
  if(e.ctrlKey&&e.key.toLowerCase()==="k"&&!doc.querySelector("dialog[open]")){
   e.preventDefault();doc.getElementById("query").select()
  }
 })
})();
