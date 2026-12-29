"""Offline local review. No state is restored without recomputation."""
import tkinter as tk
from tkinter import ttk,filedialog
from tools import clock_evidence as core


class Review:
    def __init__(self,root):
        root.title("Kinet · 室内时钟证据 / Offline v1")
        root.columnconfigure(1,weight=1)
        root.rowconfigure(9,weight=1)
        ttk.Label(root,text="Kinet   /   合成观测　　先核对独立摘要与映射，再确认误差界限",padding=10).grid(
            row=0,column=0,columnspan=3,sticky="w")
        self.values=[]
        for i,name in enumerate(("原始 JSON","独立 SHA-256","预期会话","读者 desk-a / desk-b","决策 sim_ns"),1):
            ttk.Label(root,text=name,padding=5).grid(row=i,column=0,sticky="w")
            v=tk.StringVar()
            self.values.append(v)
            ttk.Entry(root,textvariable=v,width=68).grid(row=i,column=1,sticky="ew")
        ttk.Button(root,text="选择原件",command=self.select).grid(row=1,column=2)
        self.info=tk.StringVar()
        ttk.Label(root,textvariable=self.info,wraplength=740,padding=6).grid(row=6,column=0,columnspan=3,sticky="w")
        self.consent=tk.BooleanVar()
        self.accept=ttk.Checkbutton(root,text="已核对时钟来源与误差界限，缺证据保留未知",
                                    variable=self.consent,command=self.enable)
        self.accept.grid(row=7,column=0,columnspan=3,sticky="w")
        actions=ttk.Frame(root)
        actions.grid(row=8,column=0,columnspan=3,sticky="ew")
        self.buttons={}
        for k,label in [("inspect","导入预览"),("save","另存回顾"),("verify","重开复算"),("window","另存可用窗口")]:
            b=ttk.Button(actions,text=label,command=lambda op=k:self.run(op))
            b.pack(side="left",padx=5,pady=6)
            self.buttons[k]=b
        self.table=ttk.Treeview(root,columns=("n","reason","lo","hi"),show="headings",height=8)
        for k,title,w in zip(self.table["columns"],["序号","判定原因","可用下界 sim_ns","可用上界 sim_ns"],[54,245,170,170]):
            self.table.heading(k,text=title)
            self.table.column(k,width=w)
        self.table.grid(row=9,column=0,columnspan=2,sticky="nsew")
        scroll=ttk.Scrollbar(root,command=self.table.yview)
        scroll.grid(row=9,column=2,sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.status=tk.StringVar()
        ttk.Label(root,textvariable=self.status,padding=8,wraplength=740).grid(row=10,column=0,columnspan=3,sticky="w")
        for v in self.values:
            v.trace_add("write",self.reset)
        self.reset()

    def select(self):
        path=filedialog.askopenfilename()
        if path:
            self.values[0].set(path)

    def reset(self,*_):
        self.current=None
        self.consent.set(False)
        self.info.set("映射待核对　·　历史确认不能代替预测可用记录")
        self.status.set("请选择独立的 kinet.indoor-evidence/1 文件。")
        self.table.delete(*self.table.get_children())
        self.enable()

    def enable(self):
        self.accept.configure(state="normal" if self.current else "disabled")
        for k in ("save","verify","window"):
            self.buttons[k].configure(state="normal" if self.current and self.consent.get() else "disabled")

    def run(self,op):
        try:
            if op=="inspect":
                self.reset()
            else:
                core.need(self.current and self.consent.get(),"请先预览并确认")
                path=(filedialog.askopenfilename() if op=="verify" else
                      filedialog.asksaveasfilename(defaultextension=".json",confirmoverwrite=False))
                if not path:
                    self.status.set("已取消，未写入")
                    return
            file,pin,session,reader,t=[v.get() for v in self.values]
            r=core.audit(core.read(file),pin,session,reader,int(t))
            if op=="inspect":
                self.current=r
                m=r["mapping"]
                self.info.set(("缺少映射，保留未知" if m is None else
                    f"{m['source']} · epoch {r['window']['epoch']} · local_ns [{m['origin']}, {m['end']}] "
                    f"起点对应 sim_ns [{m['lower']}, {m['upper']}] · ±{m['ppm']} ppm · 校准可知 {m['known']} ns"))
                for x in r["review"]:
                    self.table.insert("","end",values=(x["seq"],x["reason"],*x["intervals"].get("ready",["—","—"])))
                self.status.set(f"可用 {len(r['window']['features'])} / {len(r['review'])}　·　仅限合成演示")
                self.enable()
                return
            core.need(self.current==r,"原件已变化")
            if op=="verify":
                core.need(core.read(path,131072)==core.pack(r),"复算不一致")
                self.status.set("复算一致 · "+r["window_sha256"])
            else:
                core.save(path,core.pack(r["window"] if op=="window" else r))
                self.status.set("已另存 · "+r["window_sha256"])
        except (OSError,ValueError) as exc:
            self.reset()
            self.status.set("拒绝 · "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__))


def launch():
    root=tk.Tk()
    Review(root)
    root.mainloop()
