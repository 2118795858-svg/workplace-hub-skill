"""Interactive local checks. Only periodic read-only audits run on the timer."""
import ctypes
import os
from pathlib import Path
from queue import Empty, Queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

sys.path.insert(0,str(Path(__file__).resolve().parent))
import care

NAV,TEAL,WHITE,BG,INK,DIM="#13283c","#006f68","#ffffff","#f1f5f8","#173047","#526a7e"
FACE="Microsoft YaHei UI"
PERIOD=3600


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Workplace · 检查与维护")
        self.configure(bg=BG)
        scale=self.winfo_fpixels("1i")/96
        self.px=px=lambda x:int(x*scale)
        self.geometry(f"{min(px(1070),self.winfo_screenwidth()-40)}x{min(px(730),self.winfo_screenheight()-95)}")
        self.minsize(px(780),px(550))
        if self.winfo_screenheight()/scale<700:
            self.state("zoomed")
        self.events=Queue()
        self.auto=tk.BooleanVar(value=True)
        self.auto_index=tk.BooleanVar(value=False)
        self.busy=False
        self.last=None
        self.buttons=[]
        self.due=time.monotonic()+PERIOD
        top=tk.Frame(self,bg=NAV,padx=px(20),pady=px(15))
        top.pack(fill="x")
        self.label(top,"WORKPLACE",14,"#9ce8d4",True).pack(side="left")
        self.label(top,"     /     检查与维护",13,WHITE,True).pack(side="left")
        self.label(top,"本地运行    ·    不连接设备",9,"#c5d7df").pack(side="right")
        body=tk.Frame(self,bg=BG)
        body.pack(expand=True,fill="both",padx=px(20),pady=px(16))
        row=tk.Frame(body,bg=BG)
        row.pack(fill="x")
        for name,cmd in [("立即检查",self.start),("深度检查",lambda:self.start(True)),
                         ("查看报告",self.report),("更新索引",self.rebuild)]:
            b=tk.Button(row,text=name,command=cmd,font=(FACE,10,"bold"),bg=WHITE if self.buttons else TEAL,
                        fg=TEAL if self.buttons else WHITE,bd=0,cursor="hand2",padx=px(12),pady=px(7))
            b.pack(side="left",padx=(0,px(9)))
            self.buttons.append(b)
        tk.Checkbutton(row,text="自动更新索引",variable=self.auto_index,command=self.opt_in,
                       bg=BG,fg=INK,font=(FACE,10),activebackground=BG).pack(side="right")
        tk.Checkbutton(row,text="每小时检查",variable=self.auto,command=self.reset_clock,
                       bg=BG,fg=INK,font=(FACE,10),activebackground=BG).pack(side="right")
        self.summary=self.label(body,"正在读取工作区",14,INK,True)
        self.summary.pack(fill="x",pady=(px(18),px(4)))
        self.metrics=self.label(body,"",10,DIM)
        self.metrics.pack(fill="x",pady=(0,px(12)))
        foot=tk.Frame(body,bg=BG)
        foot.pack(side="bottom",fill="x")
        self.status=self.label(foot,"",10,TEAL,True)
        self.status.pack(fill="x",pady=(px(10),0))
        self.timer=self.label(foot,"窗口关闭后停止自动检查。",9,DIM)
        self.timer.pack(fill="x")
        self.notes=tk.Text(foot,height=5,font=(FACE,10),relief="flat",wrap="char",padx=px(12),pady=px(8),
                           fg=INK,bg=WHITE,state="disabled")
        self.notes.pack(side="top",fill="x",pady=(px(10),0))
        panel=tk.Frame(body,bg=WHITE)
        panel.pack(expand=True,fill="both")
        style=ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview",rowheight=px(33),font=(FACE,10),background=WHITE,fieldbackground=WHITE,borderwidth=0)
        style.configure("Treeview.Heading",background="#e2ecf2",foreground=DIM,font=(FACE,9,"bold"),padding=px(6))
        style.map("Treeview",background=[("selected","#d4eee9")],foreground=[("selected","#034c48")])
        self.table=ttk.Treeview(panel,columns=("level","area","title","path"),show="headings",selectmode="browse")
        for col,title,w in zip(self.table["columns"],["级别","检查项","发现","位置"],[82,115,205,310]):
            self.table.heading(col,text=title,anchor="w")
            self.table.column(col,width=px(w),minwidth=px(50),stretch=col=="path")
        for level,color in zip(care.LEVELS,["#ac2b2b","#915300",DIM]):
            self.table.tag_configure(level,foreground=color)
        bar=ttk.Scrollbar(panel,command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y")
        self.table.pack(expand=True,fill="both")
        self.table.bind("<<TreeviewSelect>>",lambda e:self.details())
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.after(100,self.start)
        self.after(500,self.tick)

    def label(self,p,s,size,fg,strong=False):
        return tk.Label(p,text=s,anchor="w",fg=fg,bg=p["bg"],font=(FACE,size,"bold" if strong else "normal"))

    def reset_clock(self):
        self.due=time.monotonic()+PERIOD
        if not self.auto.get():
            self.auto_index.set(False)

    def opt_in(self):
        if not self.auto_index.get():
            return
        if self.busy or not self.auto.get():
            self.auto_index.set(False)
            self.status.configure(text="请在任务完成并开启每小时检查后选择自动更新。")
            return
        if not messagebox.askokcancel("仅本次窗口生效",
                "每小时检查发现索引差异时，重建设备或统一搜索索引，再复查一次。若有风险则跳过。"
                "\n不会更新博图归档或知识内容。关闭窗口后停用。",parent=self):
            self.auto_index.set(False)

    def tick(self):
        now=time.monotonic()
        if not self.busy and self.auto.get() and now>=self.due and not self.grab_current():
            self.start(scheduled=True)
        msg="下一次日常检查约在 "+str(max(1,int((self.due-now+59)//60)))+" 分钟后" if self.auto.get() else "自动检查已暂停"
        self.timer.configure(text=msg+"    ·    关闭窗口后停止    ·    "+("已允许自动更新索引" if self.auto_index.get() else "默认仅检查"))
        self.after(1000,self.tick)

    def report(self):
        os.startfile(str(care.OUT/"latest.html"))

    def rebuild(self):
        if not self.last or not self.last["fixes"]:
            self.status.configure(text="没有发现需要重建的搜索索引。")
            return
        names="设备索引和统一索引" if "设备索引" in self.last["fixes"] else "统一索引"
        if messagebox.askokcancel("手动维护",f"将重建{names}并复查。仅替换生成的索引，不修改资料文件。",parent=self):
            self.start(maintain=True)

    def start(self,deep=False,maintain=False,scheduled=False):
        if self.busy:
            return
        self.busy=True
        permitted=scheduled and self.auto.get() and self.auto_index.get()
        for b in self.buttons:
            b.configure(state="disabled")
        self.status.configure(text="正在准备检查…")
        def run():
            try:
                def report(msg):
                    self.events.put(("progress",msg))
                if maintain:
                    care.maintain(self.last,report)
                value=care.execute(deep,report)
                updated=maintain
                if permitted and value["fixes"] and not value["counts"].get("风险"):
                    care.maintain(value,report)
                    value=care.execute(False,report)
                    updated=True
                self.events.put(("updated" if updated else "done",value))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        threading.Thread(target=run,daemon=False).start()
        self.after(120,self.poll)

    def poll(self):
        try:
            while True:
                event,value=self.events.get_nowait()
                if event!="progress":
                    break
                self.status.configure(text=value)
        except Empty:
            self.after(120,self.poll)
            return
        self.busy=False
        self.reset_clock()
        for b in self.buttons:
            b.configure(state="normal")
        if event=="error":
            self.auto_index.set(False)
            self.status.configure(text="检查或维护未完成，请查看下方说明。")
            self.text(value)
            return
        self.last=value
        self.summary.configure(text="      ".join(f"{k}  {value['counts'].get(k,0)}" for k in care.LEVELS))
        self.metrics.configure(text="    /    ".join(f"{k}  {value['metrics'].get(k,'—')}" for k in
                                                ["工控项目","文件盘点","ZAP 归档","可用空间"]))
        self.table.delete(*self.table.get_children())
        for i,row in enumerate(value["findings"]):
            self.table.insert("","end",iid=str(i),values=[row[k] for k in ["level","area","title","path"]],tags=[row["level"]])
        if value["findings"]:
            self.table.selection_set("0")
        self.details()
        mode="深度" if value["deep"] else "日常"
        task="索引已更新并完成复查" if event=="updated" else mode+"检查完成"
        self.status.configure(text=f"{task}   {value['time'][:19].replace('T',' ')}    ·    耗时 {value['seconds']} 秒    ·    点击条目查看处理建议")
        self.buttons[3].configure(state="normal" if value["fixes"] else "disabled")

    def text(self,value):
        self.notes.configure(state="normal")
        self.notes.delete("1.0","end")
        self.notes.insert("1.0",value)
        self.notes.configure(state="disabled")

    def details(self):
        selected=self.table.selection()
        if not selected or not self.last:
            self.text("没有发现待处理项。详细检查范围见报告。")
            return
        row=self.last["findings"][int(selected[0])]
        self.text("\n".join([row["action"],row["path"],row["detail"]]))

    def close(self):
        if self.busy:
            self.status.configure(text="当前任务完成后可以关闭窗口。")
        else:
            self.destroy()


if __name__=="__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    Window().mainloop()
