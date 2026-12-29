"""History and synthetic evidence have separate state and explicit save controls."""
import tkinter as tk
from tkinter import ttk,filedialog
from tools import indoor as app
from tools.evidence_book_gui import Book


class History:
    def __init__(self,w):
        w.columnconfigure(1,weight=1)
        w.rowconfigure(7,weight=1)
        ttk.Label(w,text="固定合成归档 · 可选核对单读者日志 · 不推断授权、身份或预测时刻",padding=8).grid(
            row=0,column=0,columnspan=3,sticky="w")
        self.vars=[]
        for i,title in enumerate(["archive.rn1","独立摘要","会话（仅日志）","读者（仅日志）"],1):
            v=tk.StringVar()
            self.vars.append(v)
            ttk.Label(w,text=title,padding=6).grid(row=i,column=0,sticky="w")
            ttk.Entry(w,textvariable=v,width=68).grid(row=i,column=1,sticky="ew")
        ttk.Button(w,text="选择归档",command=self.choose).grid(row=1,column=2)
        ttk.Label(w,text="只读归档请留空会话和读者，填整档摘要。核对日志须同时填会话、读者及组合摘要。").grid(
            row=5,column=0,columnspan=3,sticky="w")
        bar=ttk.Frame(w)
        bar.grid(row=6,column=0,columnspan=3,sticky="w")
        self.consent=tk.BooleanVar()
        self.check=ttk.Checkbutton(bar,text="限合成历史核查",variable=self.consent,command=self.clear)
        self.check.pack(side="left")
        self.actions={}
        for op,title in [("preview","核对原档"),("save","另存历史报告"),("reopen","重开复验")]:
            b=ttk.Button(bar,text=title,command=lambda k=op:self.run(k))
            b.pack(side="left",padx=4,pady=6)
            self.actions[op]=b
        cols=("指标","序号","原值","采集 ns","源可见 ns","该读者送达","处理")
        self.table=ttk.Treeview(w,columns=cols,show="headings",height=10)
        for name,width in zip(cols,(60,52,115,115,115,125,125)):
            self.table.heading(name,text=name)
            self.table.column(name,width=width)
        self.table.grid(row=7,column=0,columnspan=3,sticky="nsew")
        self.status=tk.StringVar()
        ttk.Label(w,textvariable=self.status,padding=10).grid(row=8,column=0,columnspan=3,sticky="w")
        for v in self.vars:
            v.trace_add("write",self.reset)
        self.reset()

    def choose(self):
        name=filedialog.askopenfilename()
        if name:
            self.vars[0].set(name)

    def reset(self,*_):
        self.consent.set(False)
        self.clear()

    def clear(self):
        self.current=None
        self.actions["save"].configure(state="disabled")
        self.table.delete(*self.table.get_children())
        self.status.set("因果特征 0 · 日志缺失不代表没有送达。")

    def run(self,op):
        try:
            app.eb.need(self.consent.get(),"请先确认仅核查合成历史")
            if op!="preview":
                path=(filedialog.askopenfilename() if op=="reopen" else
                      filedialog.asksaveasfilename(defaultextension=".json",confirmoverwrite=False))
                if not path:
                    self.status.set("已取消，未写入")
                    return
            result=app.history(*(v.get() for v in self.vars))
            data=app.eb.pack(result)
            if op=="save":
                app.eb.need(data==self.current,"输入变化")
                app.save(path,data)
            if op=="reopen":
                app.eb.need(data==app.eb.read(path),"报告与原件不符")
            self.clear()
            self.current=data
            j=result["journal"]
            for r in result["archive"]["rows"]:
                row=j["rows"][r["seq"]-1] if j and j["binding"][4]==r["kind"] else {}
                self.table.insert("","end",values=("温度" if r["kind"]==1 else "湿度",r["seq"],
                    r["value"]+" "+r["unit"],r["capture_ns"],r["source_visible_ns"],
                    row.get("delivery","未知"),row.get("processing","未知")))
            self.actions["save"].configure(state="normal")
            self.status.set(dict(preview="核对通过",save="已另存",reopen="复验一致")[op]+
                            " · "+result["profile"]+" · 9 条归档 · 因果特征 0 · 不可转为证据簿")
        except (ValueError,OSError,RecursionError) as e:
            self.clear()
            self.status.set("拒绝 · "+(str(e) if isinstance(e,ValueError) else type(e).__name__))


def create(w):
    w.title("Kinet · 室内研究台  /  "+app.VERSION)
    tabs=ttk.Notebook(w)
    tabs.pack(fill="both",expand=True,padx=10,pady=10)
    left,right=ttk.Frame(tabs),ttk.Frame(tabs)
    tabs.add(left,text="历史核查  ·  零因果")
    tabs.add(right,text="独立合成项目  ·  证据与锁窗")
    h,b=History(left),Book(right)
    def reset(_event):
        h.reset()
        b.reset()
    tabs.bind("<<NotebookTabChanged>>",reset)
    return tabs,h,b


def launch():
    root=tk.Tk()
    create(root)
    root.mainloop()
