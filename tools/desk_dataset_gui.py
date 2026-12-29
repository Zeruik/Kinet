"""Data-only review, with separate historical and causal destinations."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from tools import desk_dataset as ds


class Panel:
    def __init__(self,w):
        w.title("Kinet · 台面研究数据交接 / v1")
        w.columnconfigure(1,weight=1)
        w.rowconfigure(6,weight=1)
        ttk.Label(w,text="合成台面实验   /   仅交接数据，不训练模型",padding=8).grid(row=0,column=0,columnspan=3,sticky="w")
        self.inputs=[]
        for i,label in enumerate(("原件目录 / 接收文件","独立 SHA-256","截止毫秒（导出）"),1):
            ttk.Label(w,text=label,padding=5).grid(row=i,column=0,sticky="w")
            v=tk.StringVar()
            self.inputs.append(v)
            ttk.Entry(w,textvariable=v,width=68).grid(row=i,column=1,sticky="ew")
        ttk.Button(w,text="原件目录",command=lambda:self.choose(True)).grid(row=1,column=2)
        ttk.Button(w,text="接收文件",command=lambda:self.choose(False)).grid(row=2,column=2)
        bar=ttk.Frame(w)
        bar.grid(row=4,column=0,columnspan=3,sticky="w")
        self.actions={}
        for op,title in [("preview","复验原件"),("causal","另存因果切片"),("history","另存事后报告"),("verify","仅验收因果文件")]:
            b=ttk.Button(bar,text=title,command=lambda k=op:self.run(k))
            b.pack(side="left",padx=5,pady=5)
            self.actions[op]=b
        ttk.Label(w,text="事后报告含未来记录和拒绝原因，禁止用于预测。未知 / 撤回窗口保留为空。",foreground="#973000").grid(
            row=5,column=0,columnspan=3,sticky="w")
        cols=["台面组","会话","分区","决策 ms","证据状态","可用条数"]
        self.table=ttk.Treeview(w,columns=cols,show="headings",height=11)
        for c in cols:
            self.table.heading(c,text=c)
            self.table.column(c,width=120)
        self.table.grid(row=6,column=0,columnspan=2,sticky="nsew")
        scroll=ttk.Scrollbar(w,command=self.table.yview)
        scroll.grid(row=6,column=2,sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.status=tk.StringVar()
        self.digest=tk.StringVar()
        ttk.Label(w,textvariable=self.status,padding=6).grid(row=7,column=0,columnspan=3,sticky="w")
        ttk.Entry(w,textvariable=self.digest,state="readonly").grid(row=8,column=0,columnspan=3,sticky="ew")
        for v in self.inputs:
            v.trace_add("write",self.reset)
        self.reset()

    def choose(self,folder):
        p=filedialog.askdirectory() if folder else filedialog.askopenfilename()
        if p:
            self.inputs[0].set(p)
            self.inputs[1].set("")

    def reset(self,*_):
        self.table.delete(*self.table.get_children())
        self.current=None
        self.digest.set("")
        self.status.set("导出时核对 sources.json 的摘要。接收时核对因果文件的独立摘要。")
        for k in ("causal","history"):
            self.actions[k].configure(state="disabled")

    def run(self,op):
        try:
            path,pin,t=[x.get() for x in self.inputs]
            if op in ("causal","history"):
                ds.check(self.current,"请先复验")
                file=filedialog.asksaveasfilename(initialfile=op+".json",confirmoverwrite=False)
                if not file:
                    self.status.set("已取消，未写入")
                    return
                result=ds.produce(Path(path),pin,int(t))
                ds.check(result==self.current,"原件已变化")
                payload=ds.pack(result[op=="history"])
                ds.save(file,payload)
                self.status.set("已保存事后报告 · 禁止因果输入" if op=="history" else "已保存因果切片 · 请独立传递摘要")
                self.digest.set(ds.sha(payload))
                return
            self.reset()
            if op=="verify":
                cut=ds.open_cut(Path(path),pin)
                self.status.set("因果切片验收通过 · 无需事后报告")
            else:
                self.current=ds.produce(Path(path),pin,int(t))
                cut=self.current[0]
                for k in ("causal","history"):
                    self.actions[k].configure(state="normal")
                self.status.set("已复验原件与锁窗。请分开保存和传递。")
            for s in cut["sessions"]:
                for f in s["frames"]:
                    self.table.insert("","end",values=(s["group"],s["session"],s["split"],f["decision_ms"],
                        {"active":"有效","withdrawn":"已撤回","unknown":"未知"}[f["status"]],len(f["items"])))
            self.digest.set(ds.sha(ds.pack(cut)))
        except (ValueError,TypeError,OSError,IndexError,KeyError,RecursionError) as e:
            self.reset()
            self.status.set("拒绝 · "+(str(e) if isinstance(e,ValueError) else type(e).__name__))


def launch():
    w=tk.Tk()
    Panel(w)
    w.mainloop()
