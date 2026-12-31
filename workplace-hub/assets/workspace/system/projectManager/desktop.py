"""Desktop interface for Workplace project management."""
import ctypes
import os
from pathlib import Path
from queue import Queue, Empty
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk, simpledialog
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manager as core

NAV, TEAL, WHITE, BG = "#13283c", "#006f68", "#ffffff", "#f1f5f8"
INK, DIM, MINT = "#173047", "#526a7e", "#9ce8d4"
FACE = "Microsoft YaHei UI"
INTERVAL = 300


def fmt(n):
    if n >= 1024**3:
        return f"{n / 1024**3:.2f} GB"
    if n >= 1024**2:
        return f"{n / 1024**2:.1f} MB"
    return f"{n / 1024:.1f} KB"


def change_lines(diff):
    lines=[]
    for category, names in diff.items():
        if names:
            lines.extend([f"{category}   {len(names)} 项", *["    "+s for s in names],""])
    return "\n".join(lines) or "两个版本的文件内容和目录相同。"


class App(tk.Tk):
    def __init__(self, manager=None):
        super().__init__()
        self.m=manager or core.Manager()
        self.title("Workplace  ·  项目与版本管理")
        self.configure(bg=BG)
        self.factor=self.winfo_fpixels("1i")/96
        px=self.px
        self.geometry(f"{min(px(1140),self.winfo_screenwidth()-36)}x{min(px(770),self.winfo_screenheight()-100)}")
        self.minsize(px(880),px(580))
        if self.winfo_screenheight()/self.factor < 730:
            self.state("zoomed")
        self.option_add("*Font",(FACE,10))
        self.option_add("*TCombobox*Listbox.font",(FACE,10))
        s=ttk.Style(self)
        s.theme_use("clam")
        s.configure("Treeview",background=WHITE,fieldbackground=WHITE,foreground=INK,
                    rowheight=px(34),font=(FACE,10),borderwidth=0)
        s.configure("Treeview.Heading",background="#e3ecf2",foreground=DIM,
                    padding=px(6),font=(FACE,9,"bold"),relief="flat")
        s.map("Treeview",background=[("selected","#d1f1ea")],foreground=[("selected",TEAL)])
        s.configure("TCombobox",padding=px(6))
        s.map("TCombobox",fieldbackground=[("readonly",WHITE)])
        self.events=Queue()
        self.busy=False
        self.next_run=time.monotonic()+INTERVAL
        self.last_auto="本次尚未执行自动检查。"
        self.buttons=[]
        self.key=""
        self.build()
        self.reload()
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.after(500,self.tick)

    def px(self,n):
        return int(self.factor*n)

    def label(self,frame,title,size=10,color=INK,bold=False):
        return tk.Label(frame,text=title,font=(FACE,size,"bold" if bold else "normal"),
                        anchor="w",bg=frame["bg"],fg=color,bd=0)

    def btn(self,frame,title,cmd,primary=False):
        b=tk.Button(frame,text=title,command=cmd,bg=TEAL if primary else WHITE,
                    fg=WHITE if primary else TEAL,font=(FACE,10,"bold"),bd=0,relief="flat",
                    padx=self.px(12),pady=self.px(7),cursor="hand2",activebackground=MINT)
        b.pack(side="left",padx=(0,self.px(8)))
        self.buttons.append(b)
        return b

    def row(self,frame,space=8):
        r=tk.Frame(frame,bg=frame["bg"])
        r.pack(fill="x",pady=(0,self.px(space)))
        return r

    def build(self):
        px=self.px
        top=tk.Frame(self,bg=NAV,padx=px(22),pady=px(16))
        top.pack(fill="x")
        self.label(top,"WORKPLACE",14,MINT,True).pack(side="left")
        self.label(top,"    /    项目与版本管理",13,WHITE,True).pack(side="left")
        self.label(top,"本机存储    ·    独立恢复",10,"#b9cedb").pack(side="right")
        body=tk.Frame(self,bg=BG)
        body.pack(fill="both",expand=True,padx=px(22),pady=px(16))
        pick=self.row(body,12)
        self.combo=ttk.Combobox(pick,state="readonly",width=41,font=(FACE,11))
        self.combo.pack(side="left",padx=(0,px(12)))
        self.combo.bind("<<ComboboxSelected>>",lambda e:self.select())
        self.btn(pick,"＋ 新建项目",self.create,True)
        self.btn(pick,"打开项目",lambda:os.startfile(str(self.m.project(self.key)),"explore"))
        self.btn(pick,"刷新",lambda:self.reload(self.key))
        card=tk.Frame(body,bg=WHITE,padx=px(15),pady=px(12))
        card.pack(fill="x",pady=(0,px(13)))
        self.path=self.label(card,"",10,DIM)
        self.path.pack(fill="x")
        self.metrics=self.label(card,"",13,INK,True)
        self.metrics.pack(fill="x",pady=(px(5),px(9)))
        actions=self.row(card,0)
        self.btn(actions,"创建快照",self.save,True)
        self.btn(actions,"归档预检",self.preview)
        self.toggle=self.btn(actions,"启用自动归档",self.enable)
        self.btn(actions,"自动检查记录",lambda:self.popup("最近一次自动检查",self.last_auto))
        self.btn(actions,"打开版本目录",self.show_folder)
        info=self.row(body,8)
        self.label(info,"快照历史",12,INK,True).pack(side="left")
        self.label(info,"项目快照独立计数，原生工程版本以软件归档为准。",9,DIM).pack(side="right")
        foot=tk.Frame(body,bg=BG)
        foot.pack(side="bottom",fill="x",pady=(px(8),0))
        self.hint=self.label(foot,"",10,DIM)
        self.hint.pack(fill="x",pady=(0,px(8)))
        ops=self.row(foot)
        self.btn(ops,"变更清单",self.details)
        self.btn(ops,"对比两版",self.diff)
        self.btn(ops,"校验快照",self.verify)
        self.btn(ops,"恢复为副本",self.restore)
        self.btn(ops,"原有归档",self.originals)
        self.btn(ops,"使用说明",lambda:self.popup("使用说明",Path(__file__).with_name("README.md").read_text(encoding="utf-8")))
        self.status=self.label(foot,"就绪",10,TEAL,True)
        self.status.pack(fill="x")
        self.clock=self.label(foot,"自动归档仅在本窗口运行时检查已启用的项目。",9,DIM)
        self.clock.pack(fill="x",pady=(px(3),0))
        panel=tk.Frame(body,bg=WHITE)
        panel.pack(fill="both",expand=True)
        cols=("v","time","type","count","bytes","note")
        self.table=ttk.Treeview(panel,columns=cols,show="headings",selectmode="extended")
        for k,title,w in zip(cols,("快照","创建时间","方式","文件数","原始大小","说明"),(85,162,74,76,99,260)):
            self.table.heading(k,text=title,anchor="w")
            self.table.column(k,width=px(w),stretch=k=="note",anchor="w")
        bar=ttk.Scrollbar(panel,command=self.table.yview)
        bar.pack(side="right",fill="y")
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill="both",expand=True)
        self.table.bind("<Double-1>",lambda e:self.details() if not self.busy and self.table.identify_row(e.y) else None)
        self.empty=self.label(panel,"还没有快照。可先做归档预检，再创建首版。",10,DIM)

    def popup(self,title,text):
        win=tk.Toplevel(self)
        win.title(title)
        widget=tk.Text(win,wrap="char",width=83,height=22,font=(FACE,10),fg=INK,bg=WHITE,
                       padx=16,pady=12,relief="flat")
        scroll=ttk.Scrollbar(win,command=widget.yview)
        scroll.pack(side="right",fill="y")
        widget.configure(yscrollcommand=scroll.set)
        widget.insert("end",text)
        widget.configure(state="disabled")
        widget.pack(fill="both",expand=True)

    def reload(self,key=""):
        names=self.m.names()
        self.keys=list(names)
        self.combo.configure(values=[f"{title}   /   {k}" for k,title in names.items()])
        if not names:
            self.key=""
            self.combo.set("")
            self.metrics.configure(text="请选择新建项目")
            return
        self.combo.current(self.keys.index(key) if key in names else 0)
        self.select()

    def select(self):
        self.key=self.keys[self.combo.current()]
        self.path.configure(text=str(self.m.projects/self.key))
        self.table.delete(*self.table.get_children())
        self.empty.place_forget()
        self.status.configure(text="就绪")
        self.hint.configure(text="双击查看文件变更，按住 Ctrl 选择两版进行对比。")
        try:
            enabled=self.m.enabled(self.key)
            self.toggle.configure(text="关闭自动归档" if enabled else "启用自动归档")
            versions=self.m.versions(self.key)
            self.metrics.configure(text=f"共 {len(versions)} 版     /     自动归档{'已开启' if enabled else '已关闭'}")
            for v in reversed(versions):
                data=self.m.read(self.key,v)
                values=(v.replace("_",".").upper(),data["created"][:16].replace("T"," "),
                        "自动" if data["automatic"] else "手动",len(data["files"]),fmt(core.size(data)),data["note"])
                self.table.insert("","end",iid=v,values=values)
            if versions:
                self.table.selection_set(versions[-1])
            else:
                self.empty.place(relx=.5,rely=.6,anchor="center")
        except Exception as e:
            self.metrics.configure(text="版本记录异常")
            self.status.configure(text=str(e))

    def create(self):
        key=simpledialog.askstring("新建项目","英文小驼峰目录名，例如 demoCell",parent=self)
        if not key:
            return
        title=simpledialog.askstring("新建项目","项目显示名称，例如 示例单元",parent=self)
        if not title:
            return
        dest=self.m.create(key.strip(),title)
        self.reload(dest.name)
        self.status.configure(text="项目已创建。搜索中心按 F5 更新索引后可检索。")

    def preview(self):
        k=self.key
        def done(item):
            body=[str(self.m.projects/k),f"{item['files']} 个文件，{item['dirs']} 个目录，原始大小 {fmt(item['bytes'])}",
                  f"工作区磁盘剩余空间 {fmt(core.shutil.disk_usage(self.m.system).free)}",
                  "预检仅核对目录和文件属性。归档时将读取和校验文件内容。",
                  "", "不重复打包的兼容联接", *item["skippedJunctions"],"", "跳过的办公临时文件",*item["skippedLocks"]]
            self.popup("项目归档预检","\n".join(body))
        self.task(lambda:self.m.preview(k),done)

    def originals(self):
        rows=self.m.originals(self.key)
        lines=[f"{self.key}   ·   原有归档和压缩包候选  {len(rows)} 份",
               "来源为工作区搜索索引。修改时间仅供定位，运行版本以实际工程为准。",
               "索引有滞后时请在搜索中心按 F5 重建。",""]
        for rel,length,modified in rows:
            lines.append(time.strftime("%Y-%m-%d %H:%M",time.localtime(modified))+"    "+fmt(length))
            lines.append(str(self.m.projects/self.key/rel))
            lines.append("")
        self.popup("原有归档位置","\n".join(lines))

    def save(self):
        k=self.key
        versions=self.m.versions(k)
        note=simpledialog.askstring("创建快照","请先保存并关闭相关工程。输入本次变更说明，可留空。",parent=self)
        if note is None:
            return
        major=False
        if versions:
            major=messagebox.askyesnocancel("版本号","是否升级主版本？\n选择“否”递增次版本。内容相同会自动跳过。",parent=self)
            if major is None:
                return
        self.task(lambda:self.m.snapshot(k,note,major,progress=lambda msg:self.events.put(("progress",msg))),
                  lambda s:self.status.configure(text="已生成并校验 "+s if core.VERSION.fullmatch(s) else s))

    def enable(self):
        k=self.key
        on=not self.m.enabled(k)
        if on and not messagebox.askyesno("启用当前项目自动归档",
                f"{k}\n窗口开启时每 5 分钟检查一次。首次检查会创建完整基线，以后有变更时保存整套项目。"
                "\n建议仅在工程已保存、关闭并且磁盘空间充足时启用。不会清理旧版本。",parent=self):
            return
        self.m.enable(k,on)
        self.select()

    def show_folder(self):
        v=self.m.vault(self.key)
        if not v:
            self.status.configure(text="尚未产生版本目录")
            return
        os.startfile(str(v),"explore")

    def chosen(self,n=1):
        sel=sorted(self.table.selection(),key=core.number)
        core.require(len(sel)==n,"请先选择一个版本" if n==1 else "按住 Ctrl 选择两个版本")
        return sel

    def details(self):
        v,=self.chosen()
        m=self.m.read(self.key,v)
        text=[m["package"],m["created"],m["note"],"ZIP SHA-256",m["packageSha256"],"",
              "相对于 "+(m["parent"] or "空目录"),change_lines(m["changes"]),
              "跳过的兼容联接及临时锁文件",*m["skippedJunctions"],*m["skippedLocks"]]
        self.popup("版本详情  "+v,"\n".join(text))

    def diff(self):
        a,b=self.chosen(2)
        self.popup(a+" → "+b,change_lines(core.compare(self.m.read(self.key,a),self.m.read(self.key,b))))

    def verify(self):
        v,=self.chosen()
        k=self.key
        self.task(lambda:self.m.verify(k,v),lambda s:self.status.configure(text=s))

    def restore(self):
        v,=self.chosen()
        k=self.key
        if messagebox.askokcancel("恢复为独立副本",f"校验并恢复 {k} / {v} 到 system\\projectRecovery 下的新目录。原项目保持不变。",parent=self):
            self.task(lambda:self.m.restore(k,v),lambda path:self.popup("恢复副本已校验",str(path)))

    def task(self,work,finish,auto=False):
        if self.busy:
            return
        self.busy=True
        self.auto_job=auto
        self.finish=finish
        self.status.configure(text="正在自动检查…" if auto else "正在处理，请稍候…")
        self.combo.configure(state="disabled")
        for b in self.buttons:
            b.configure(state="disabled")
        def run():
            try:
                self.events.put(("done",work()))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        threading.Thread(target=run,daemon=False).start()
        self.after(100,self.poll)

    def poll(self):
        try:
            while True:
                event,value=self.events.get_nowait()
                if event!="progress":
                    break
                self.status.configure(text=value)
        except Empty:
            self.after(100,self.poll)
            return
        self.busy=False
        self.combo.configure(state="readonly")
        for b in self.buttons:
            b.configure(state="normal")
        if self.auto_job:
            self.next_run=time.monotonic()+INTERVAL
        if event=="error":
            self.status.configure(text="操作失败，未发布新版本")
            if self.auto_job:
                self.last_auto=value
            else:
                messagebox.showerror("项目管理",value,parent=self)
        else:
            if not self.auto_job or any(core.VERSION.fullmatch(s) for s in value.values()):
                self.reload(self.key)
            self.finish(value)

    def tick(self):
        if not self.busy and not self.grab_current() and time.monotonic()>=self.next_run:
            def done(report):
                self.last_auto=time.strftime("%Y-%m-%d %H:%M")+"\n"+("\n".join(f"{k}  {s}" for k,s in report.items()) or "尚未启用任何项目")
                failed=sum(s.startswith("失败") for s in report.values())
                self.status.configure(text=f"已检查 {len(report)} 个启用项目，{failed} 个失败。详见自动检查记录。")
            self.task(self.m.auto,done,auto=True)
        self.after(1000,self.tick)

    def close(self):
        if self.busy:
            self.status.configure(text="请等待当前任务结束后再关闭。")
        else:
            self.destroy()

    def report_callback_exception(self,kind,error,tb):
        messagebox.showerror("操作未完成",str(error),parent=self)


if __name__=="__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    App().mainloop()
