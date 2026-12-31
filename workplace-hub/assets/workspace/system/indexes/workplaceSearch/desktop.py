"""Windows desktop search. No listener, browser, network or persistent service."""
import ctypes
from datetime import datetime
import math
import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent))
import search as catalog

NAV, NAV_HI, NAV_DIM = "#13283c", "#20465b", "#aec6d5"
WHITE, BG, LINE = "#ffffff", "#f1f5f8", "#dce5ea"
INK, DIM, TEAL, MINT = "#173047", "#526a7e", "#006f68", "#9ce8d4"
FACE = "Microsoft YaHei UI"
PAGE = 100
DIRECT = set("pdf doc docx ppt pptx xls xlsx csv jpg jpeg gif png bmp webp tif tiff txt mp4 avi mov dwg dxf elk stp step".split())
TEXT = set("md py ps1 cmd bat js vbs sql log ini xml json s7dcl scl ls src awl yaml yml cs c cpp h udt".split())


def readable(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024


def checked_path(rel):
    path = catalog.ROOT / rel
    if not path.is_relative_to(catalog.ROOT) or ".." in path.parts:
        raise ValueError("路径超出工作区")
    here = catalog.ROOT
    for part in path.relative_to(catalog.ROOT).parts:
        here = here / part
        if catalog.linked(here.lstat()):
            raise ValueError("该路径已变为目录联接或符号链接，请更新索引")
    if not path.is_file() or not path.resolve().is_relative_to(catalog.ROOT):
        raise ValueError("文件位置已改变，请更新索引")
    return path


def launch(rel, folder=False):
    path = checked_path(rel)
    ext = path.suffix[1:].lower()
    windows = Path(os.environ["SystemRoot"])
    if folder or ext not in DIRECT | TEXT:
        subprocess.Popen([str(windows / "explorer.exe"), "/select,", str(path)])
    elif ext in TEXT:
        subprocess.Popen([str(windows / "System32/notepad.exe"), str(path)])
    else:
        os.startfile(str(path), "open")


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Workplace  ·  工作区搜索中心")
        self.factor = self.winfo_fpixels("1i") / 96
        self.configure(bg=BG)
        self.option_add("*Font", (FACE, 10))
        self.option_add("*TCombobox*Listbox.font", (FACE, 10))
        px = self.px
        self.geometry(f"{min(px(1220),self.winfo_screenwidth()-32)}x{min(px(810),self.winfo_screenheight()-100)}")
        self.minsize(px(900), px(630))
        if self.winfo_screenheight() / self.factor < 750:
            self.state("zoomed")
        self.events = Queue()
        self.records, self.found, self.info = [], [], {}
        self.section, self.page, self.timer = "", 0, None
        self.query, self.aux = tk.StringVar(), tk.BooleanVar()
        self.projects = {}
        self.style()
        self.sidebar()
        self.main()
        self.bind("<Control-f>", self.focus_search)
        self.bind("<Escape>", lambda e: self.reset())
        self.bind("<F5>", lambda e: self.refresh(True))
        self.bind("<Return>", lambda e: self.open() if self.focus_get() in (self.entry,self.table) else None)
        self.table.bind("<Control-c>", lambda e: self.copy())
        self.table.bind("<Double-1>", lambda e: self.open() if self.table.identify_row(e.y) else None)
        self.table.bind("<<TreeviewSelect>>", lambda e: self.details())
        self.entry.bind("<Down>", lambda e: self.table.focus_set())
        self.query.trace_add("write", self.delay)
        self.entry.focus_set()
        self.busy = False
        self.refresh(not catalog.DB.exists())

    def px(self, value):
        return int(value*self.factor)

    def style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Treeview", font=(FACE,10), background=WHITE, fieldbackground=WHITE,
                    foreground=INK, rowheight=self.px(34), borderwidth=0)
        s.map("Treeview", background=[("selected","#d1f1ea")], foreground=[("selected","#034c48")])
        s.configure("Treeview.Heading", font=(FACE,9,"bold"), padding=self.px(6),
                    background="#e5edf2", foreground=DIM, relief="flat", borderwidth=0)
        s.configure("TCombobox", padding=self.px(5), arrowsize=self.px(14), bordercolor=LINE,
                    arrowcolor=TEAL, lightcolor=WHITE, darkcolor=WHITE)
        s.map("TCombobox", fieldbackground=[("readonly",WHITE)], foreground=[("readonly",INK)])
        s.configure("Vertical.TScrollbar", background="#ccdae3", troughcolor=WHITE, borderwidth=0)

    def label(self, parent, text, size=10, color=INK, strong=False, **kw):
        return tk.Label(parent, text=text, fg=color, bg=parent["bg"], bd=0, anchor="w",
                        font=(FACE,size,"bold" if strong else "normal"), **kw)

    def button(self, parent, text, command, bg=WHITE, fg=TEAL, size=10):
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, font=(FACE,size,"bold"),
                         cursor="hand2", activebackground="#c8eee6", activeforeground=TEAL,
                         relief="flat", bd=0, padx=self.px(12), pady=self.px(6), anchor="w",
                         highlightthickness=0)

    def sidebar(self):
        px = self.px
        left = tk.Frame(self, bg=NAV, width=px(194))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.label(left,"WORKPLACE",15,MINT,True).pack(fill="x", padx=px(18), pady=(px(25),0))
        self.label(left,"工作区搜索中心",11,WHITE,True).pack(fill="x", padx=px(18))
        self.label(left,"本地索引    /    E 盘",9,NAV_DIM).pack(fill="x", padx=px(18), pady=(px(3),px(24)))
        self.nav = {}
        for section in ("", *catalog.GROUPS):
            item = self.button(left,section or "全部资料",lambda name=section:self.scope(name),NAV,WHITE)
            item.pack(fill="x", padx=px(8), pady=px(2))
            self.nav[section] = item
        self.button(left,"使用说明",self.help,NAV,NAV_DIM,9).pack(side="bottom",fill="x",padx=px(6),pady=px(10))
        self.report = self.button(left,"索引报告",self.report_dialog,NAV,NAV_DIM,9)
        self.report.pack(side="bottom",fill="x",padx=px(6))
        self.update_btn = self.button(left,"更新索引   F5",lambda:self.refresh(True),TEAL,WHITE)
        self.update_btn.pack(side="bottom",fill="x",padx=px(14),pady=px(8))
        self.stamp = self.label(left,"正在准备索引",9,NAV_DIM,justify="left")
        self.stamp.pack(side="bottom",fill="x",padx=px(18))

    def combo(self, parent, values, width):
        box = ttk.Combobox(parent, state="readonly", values=values, width=width, font=(FACE,10), height=18)
        box.current(0)
        box.pack(side="left",padx=(0,self.px(10)))
        box.bind("<<ComboboxSelected>>",lambda e:self.filter())
        return box

    def main(self):
        px = self.px
        main = tk.Frame(self,bg=BG)
        main.pack(fill="both",expand=True,padx=px(23),pady=px(16))
        header = tk.Frame(main,bg=BG)
        header.pack(fill="x")
        self.heading = self.label(header,"全部资料",17,INK,True)
        self.heading.pack(side="left")
        self.stats = self.label(header,"",9,DIM)
        self.stats.pack(side="right")
        searchbar = tk.Frame(main,bg=WHITE,highlightbackground=TEAL,highlightthickness=px(2))
        searchbar.pack(fill="x",pady=(px(12),px(8)))
        self.button(searchbar,"重置   Esc",self.reset,WHITE,DIM,9).pack(side="right",padx=px(3))
        self.label(searchbar,"搜索",10,TEAL,True).pack(side="left",padx=px(12))
        self.entry = tk.Entry(searchbar,textvariable=self.query,fg=INK,insertbackground=TEAL,font=(FACE,13),
                              bg=WHITE,bd=0,relief="flat")
        self.entry.pack(side="left",fill="x",expand=True,pady=px(9))
        examples = tk.Frame(main,bg=BG)
        examples.pack(fill="x",pady=(0,px(10)))
        self.label(examples,"试一试",9,DIM).pack(side="left",padx=(0,px(9)))
        for x in ("PLC","BOM","PROFINET","机器人","设备手册"):
            b = self.button(examples,x,lambda v=x:self.reset(v),"#e0eeef",TEAL,9)
            b.configure(pady=px(3),padx=px(9))
            b.pack(side="left",padx=(0,px(7)))
        filters = tk.Frame(main,bg=BG)
        filters.pack(fill="x")
        self.project = self.combo(filters,["全部项目"],18)
        self.ext = self.combo(filters,["全部格式"],10)
        self.sort = self.combo(filters,["相关度","最近修改","文件名称","文件大小"],9)
        tk.Checkbutton(filters,text="含配套文件",variable=self.aux,command=self.filter,fg=DIM,
                       bg=BG,activebackground=BG,font=(FACE,9),bd=0).pack(side="left")
        self.bar = tk.Frame(main,bg=BG)
        self.bar.pack(fill="x",pady=(px(7),px(4)))
        self.hits = self.label(self.bar,"正在加载…",10,TEAL,True)
        self.hits.pack(side="left")
        self.next = self.button(self.bar,"下一页",lambda:self.turn(1),BG,TEAL,9)
        self.next.pack(side="right")
        self.page_no = self.label(self.bar,"",9,DIM)
        self.page_no.pack(side="right")
        self.prev = self.button(self.bar,"上一页",lambda:self.turn(-1),BG,TEAL,9)
        self.prev.pack(side="right")
        foot = tk.Frame(main,bg=WHITE,padx=px(13),pady=px(10))
        foot.pack(side="bottom",fill="x",pady=(px(10),0))
        self.detail = self.label(foot,"",10,INK,True)
        self.detail.pack(fill="x")
        self.location = self.label(foot,"",9,DIM,justify="left")
        self.location.pack(fill="x",pady=(px(4),px(9)))
        ops = tk.Frame(foot,bg=WHITE)
        ops.pack(fill="x")
        self.open_btn = self.button(ops,"打开文件",self.open,TEAL,WHITE)
        self.folder_btn = self.button(ops,"所在文件夹",lambda:self.open(True),BG,TEAL)
        self.copy_btn = self.button(ops,"复制路径",self.copy,BG,TEAL)
        for b in (self.open_btn,self.folder_btn,self.copy_btn):
            b.pack(side="left",padx=(0,px(8)))
        self.feedback = self.label(ops,"",9,TEAL)
        self.feedback.pack(side="right")
        area = tk.Frame(main,bg=WHITE)
        area.pack(fill="both",expand=True)
        cols = ("name","where","kind","time","size")
        self.table = ttk.Treeview(area,columns=cols,show="headings",selectmode="browse")
        for c,title,w in zip(cols,("文件名 / 文档标题","所属项目 / 分类","类型","修改日期","大小"),(270,148,110,106,78)):
            self.table.heading(c,text=title,anchor="w")
            self.table.column(c,width=px(w),minwidth=px(65),stretch=c=="name",anchor="w")
        self.table.tag_configure("stripe",background="#f6f9fb")
        scroll = ttk.Scrollbar(area,orient="vertical",command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.table.pack(fill="both",expand=True)
        area.bind("<Configure>", lambda e:self.location.configure(wraplength=max(100,e.width-px(30))))

    def refresh(self, rebuild):
        if self.busy:
            return
        self.busy = True
        self.update_btn.configure(text="正在更新…" if rebuild else "正在加载…",state="disabled")
        def task():
            try:
                if rebuild:
                    catalog.build(lambda s:self.events.put(("progress",s)))
                self.events.put(("done",catalog.load()))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        threading.Thread(target=task,daemon=False).start()
        self.after(80,self.poll)

    def poll(self):
        try:
            kind,item = self.events.get_nowait()
        except Empty:
            self.after(100,self.poll)
            return
        if kind=="progress":
            self.stats.configure(text=item)
            self.after(80,self.poll)
            return
        self.busy=False
        self.update_btn.configure(state="normal",text="更新索引   F5")
        if kind=="error":
            self.stats.configure(text="更新失败，可按 F5 重试")
            messagebox.showerror("索引未加载",item,parent=self)
            return
        self.info,self.records = item
        i=self.info
        self.stamp.configure(text="上次更新\n"+i["updated"])
        self.stats.configure(text=f"{len(i['projects'])} 个工控项目    /    {i['total']:,} 个文件")
        self.report.configure(text=f"索引报告   ·   {len(i['errors'])} 项访问异常" if i["errors"] else "索引报告")
        self.projects={v:k for k,v in i["projects"].items()}
        formats=catalog.collections.Counter(r.ext for r in self.records)
        for box, options in [(self.project, ["全部项目", *sorted(self.projects)]),
                             (self.ext, ["全部格式", *[x for x,n in formats.most_common()]])]:
            old=box.get()
            box.configure(values=options)
            box.set(old if old in options else options[0])
        self.scope(self.section)

    def delay(self,*a):
        if self.timer:
            self.after_cancel(self.timer)
        self.timer=self.after(180,self.filter)

    def focus_search(self,e=None):
        self.entry.focus_set()
        self.entry.selection_range(0,"end")
        return "break"

    def reset(self,q=""):
        self.query.set(q)
        self.project.current(0)
        self.ext.current(0)
        self.sort.current(0)
        self.aux.set(False)
        self.scope("")
        self.entry.focus_set()

    def scope(self,name):
        if name != self.section:
            self.project.current(0)
            self.ext.current(0)
        self.section=name
        for k,b in self.nav.items():
            b.configure(bg=NAV_HI if k==name else NAV,fg=MINT if k==name else WHITE)
        self.heading.configure(text=name or "全部资料")
        self.filter()

    def filter(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer=None
        self.page=0
        if not self.info:
            return
        self.found=catalog.search(self.records,self.query.get(),self.section,
                                  self.project.get() if self.project.current()>0 else "",
                                  self.ext.get() if self.ext.current()>0 else "",self.aux.get(),self.sort.get())
        self.draw()

    def turn(self,n):
        self.page+=n
        self.draw()

    def draw(self):
        total=len(self.found)
        pages=max(1,math.ceil(total/PAGE))
        self.hits.configure(text=f"{total:,} 条结果" if total else "无匹配，试试缩短关键词或勾选配套文件")
        self.page_no.configure(text=f"{self.page+1} / {pages}")
        self.prev.configure(state="normal" if self.page else "disabled")
        self.next.configure(state="normal" if self.page+1<pages else "disabled")
        self.table.delete(*self.table.get_children())
        start=self.page*PAGE
        for idx,(r,field) in enumerate(self.found[start:start+PAGE],start):
            name = r.name
            if r.title and (r.ext=="md" or name[:1].isdigit()):
                name = r.title + "  ·  " + name
            vals=("  "+name,r.project or r.section,field+"命中" if field else r.kind,
                  datetime.fromtimestamp(r.mtime).strftime("%Y-%m-%d"),readable(r.bytes))
            self.table.insert("","end",iid=str(idx),values=vals,tags=("stripe",) if idx%2 else ())
        if total:
            self.table.selection_set(str(start))
            self.table.focus(str(start))
            self.table.yview_moveto(0)
        self.details()

    def current(self):
        sel=self.table.selection()
        return self.found[int(sel[0])][0] if sel else None

    def details(self):
        r=self.current()
        self.feedback.configure(text="")
        for b in (self.open_btn,self.folder_btn,self.copy_btn):
            b.configure(state="normal" if r else "disabled")
        if not r:
            self.detail.configure(text="试试项目名、图号、订货号或故障现象")
            self.location.configure(text="用空格组合多个关键词，按 Esc 清除筛选。")
            return
        self.open_btn.configure(text="打开文件" if r.ext in DIRECT else "查看文本" if r.ext in TEXT else "定位文件")
        self.folder_btn.configure(text="所在文件夹")
        detail="   /   ".join(x for x in [r.kind, r.detail or r.title or r.project, r.ext.upper()] if x)
        self.detail.configure(text=detail)
        self.location.configure(text=str(catalog.ROOT / r.path))
        if r.ext not in DIRECT | TEXT:
            self.feedback.configure(text="此格式仅定位，不自动运行")

    def open(self,folder=False):
        r=self.current()
        if not r:
            return
        try:
            if folder:
                path=checked_path(r.path)
                os.startfile(str(path.parent),"explore")
            else:
                launch(r.path)
        except (OSError, ValueError) as exc:
            messagebox.showwarning("无法打开",str(exc)+"\n可尝试复制路径，文件移动后请更新索引。",parent=self)

    def copy(self):
        r=self.current()
        if r:
            self.clipboard_clear()
            self.clipboard_append(str(catalog.ROOT / r.path))
            self.feedback.configure(text="完整路径已复制")

    def report_dialog(self):
        if not self.info:
            return
        i=self.info
        lines=[catalog.summary(i)]
        for key,title in (("errors","无法访问"),("limited","仅索引路径或部分正文"),
                          ("textErrors","未能提取正文"),("edzFallback","EDZ 仅按文件名")):
            lines+=["",title+f"  ({len(i[key])})"]
            lines.extend(s if isinstance(s,str) else s[0]+"   "+s[1] for s in i[key])
        pop=tk.Toplevel(self)
        pop.title("索引报告")
        area=tk.Text(pop,wrap="char",width=88,height=24,padx=18,pady=16,fg=INK,bg=WHITE,font=(FACE,10))
        bar=ttk.Scrollbar(pop,command=area.yview)
        bar.pack(side="right",fill="y")
        area.configure(yscrollcommand=bar.set)
        area.insert("end","\n".join(lines))
        area.configure(state="disabled")
        area.pack(expand=True,fill="both")

    def help(self):
        messagebox.showinfo("搜索提示","Ctrl + F 聚焦搜索，Esc 重置全部筛选，F5 重建索引。\n\n"
            "空格组合关键词，型号支持片段匹配、忽略大小写和连接符。双击或按回车打开当前项。\n\n"
            "默认隐藏工程配套资源。选择“含配套文件”扩大范围。项目筛选只查该项目目录。\n\n"
            "新增、移动或删除资料后请更新索引。搜索中心只读取本地文件。",parent=self)


if __name__=="__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    Window().mainloop()
