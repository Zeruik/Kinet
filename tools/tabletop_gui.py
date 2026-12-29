"""Offline data-only recipient. Changing any input revokes local confirmation."""
import tkinter as tk
from tkinter import ttk,filedialog
from pathlib import Path
from tools import tabletop as app


class Receiver:
    def __init__(self,w):
        w.title("Kinet   /   台面数据接收 · v1")
        w.columnconfigure(1,weight=1)
        w.rowconfigure(10,weight=1)
        ttk.Label(w,text="仅合成台面核查　·　独立来源与凭据　·　不接收事后报告",padding=9).grid(
            row=0,column=0,columnspan=3,sticky="w")
        self.inputs=[]
        for i,title in enumerate(["当前凭据 ticket.json","因果切片 causal.json","来源摘要","当前凭据摘要",
                                  "上版凭据（修订必填）","独立留存的上版摘要"],1):
            v=tk.StringVar()
            self.inputs.append(v)
            ttk.Label(w,text=title,padding=4).grid(row=i,column=0,sticky="w")
            ttk.Entry(w,textvariable=v,width=68).grid(row=i,column=1,sticky="ew")
            if i in (1,2,5):
                ttk.Button(w,text="选择",command=lambda x=v:self.select(x)).grid(row=i,column=2)
        self.consent=tk.BooleanVar()
        self.box=ttk.Checkbutton(w,text="已独立确认合成资料的核查授权和摘要来源。文件自身不证明授权。",
                                 variable=self.consent,command=self.clear)
        self.box.grid(row=7,column=0,columnspan=3,sticky="w")
        bar=ttk.Frame(w)
        bar.grid(row=8,column=0,columnspan=3,sticky="w")
        self.buttons={}
        for k,title in [("read","验收资料"),("save","另存接收回执"),("check","重开复验回执")]:
            b=ttk.Button(bar,text=title,command=lambda op=k:self.run(op))
            b.pack(side="left",padx=5,pady=5)
            self.buttons[k]=b
        self.status=tk.StringVar()
        ttk.Label(w,textvariable=self.status,padding=4,wraplength=810).grid(row=9,column=0,columnspan=3,sticky="w")
        cols=["台面组","会话","分区","决策 ms","映射批准","来源证据","联合状态","记录数"]
        self.table=ttk.Treeview(w,columns=cols,show="headings",height=10)
        for c in cols:
            self.table.heading(c,text=c)
            self.table.column(c,width=113)
        self.table.grid(row=10,column=0,columnspan=2,sticky="nsew")
        sc=ttk.Scrollbar(w,command=self.table.yview)
        sc.grid(row=10,column=2,sticky="ns")
        self.table.configure(yscrollcommand=sc.set)
        for v in self.inputs:
            v.trace_add("write",self.reset)
        self.reset()

    def select(self,v):
        p=filedialog.askopenfilename()
        if p:
            v.set(p)

    def reset(self,*_):
        self.consent.set(False)
        self.clear()

    def clear(self):
        self.current=None
        self.status.set("unknown · 待核验。空窗不补值。")
        self.table.delete(*self.table.get_children())
        self.buttons["save"].configure(state="disabled")

    def run(self,op):
        try:
            if op!="read":
                target=(filedialog.askopenfilename() if op=="check" else
                        filedialog.asksaveasfilename(defaultextension=".json",confirmoverwrite=False))
                if not target:
                    self.status.set("已取消，未写入")
                    return
            ticket,data,source,pin,prior,old=[v.get() for v in self.inputs]
            r=app.review(Path(ticket),Path(data),source,pin,self.consent.get(),
                         Path(prior) if prior else None,old or None)
            card=app.load(Path(ticket),pin)
            rules=card["approval"]["approvals"]
            raw=app.pack(r)
            if op=="check":
                p=Path(target)
                app.check(app.read(p.parent,p.name)==raw,"回执不符")
            if op=="save":
                app.check(raw==self.current,"凭据已改变")
                app.save(target,raw)
            self.clear()
            for s,m,source_info in zip(r["sessions"],rules,card["sources"]["sessions"]):
                for t,status,n in s["frames"]:
                    if m["withdrawn_ms"] is not None and t>=m["withdrawn_ms"]:
                        label="已撤回"
                    elif m["approved_ms"] is None or t<m["approved_ms"]:
                        label="未知"
                    else:
                        label="已批准"
                    self.table.insert("","end",values=(s["group"],s["session"],s["split"],t,label,app.ds.state(source_info,t),status,n))
            self.current=raw
            self.buttons["save"].configure(state="normal")
            self.status.set({"read":"验收通过","check":"复验一致","save":"已另存"}[op]+
                            f" · {r['at_ms']} ms · {r['records']} 条 · 记录数只含有效证据和已批准映射")
        except (ValueError,KeyError,TypeError,IndexError,OSError,RecursionError) as exc:
            self.clear()
            self.status.set("unknown · 拒绝 / "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))


def launch():
    root=tk.Tk()
    Receiver(root)
    root.mainloop()
