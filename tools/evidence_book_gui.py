"""Tk workbench for synthetic indoor revisions."""
from tkinter import Tk,ttk,filedialog,StringVar,BooleanVar
from tools import evidence_book as eb

WHY=dict(eligible="可用",withdrawn="回执已撤回",mapping_suspended="映射已暂停",
         missing_receipt="缺少回执",missing_ready="缺少可用时间",confirmation_late="确认迟到",
         missing_processed="处理时间未知",missing_received="收取时间未知",missing_confirmed="缺确认",
         ready_late="可用时间迟到",ready_uncertain="可用上界跨决策",
         unknown_mapping="映射未知",mapping_late="映射当时未知",outside_mapping="超出校准区间",
         visibility_conflict="早于源端可见",confirmation_conflict="可用上界晚于确认")


class Book:
    def __init__(self,w):
        if isinstance(w,Tk):
            w.title("Kinet   /   室内证据工作台")
        w.columnconfigure(1,weight=1)
        w.rowconfigure(10,weight=1)
        ttk.Label(w,text="合成观测    ·    独立校准    /    sim_ns    ·    回顾信息不用于预测",padding=8).grid(
            row=0,column=0,columnspan=3,sticky="w")
        self.inputs=[]
        for i,label in enumerate(["证据簿","独立 SHA-256","预期会话","读者","旧锁窗（可选）","新决策时间"],1):
            v=StringVar()
            self.inputs.append(v)
            ttk.Label(w,text=label,padding=4).grid(row=i,column=0,sticky="w")
            ttk.Entry(w,textvariable=v,width=68).grid(row=i,column=1,sticky="ew")
            if i in (1,5):
                ttk.Button(w,text="选择",command=lambda x=v:self.choose(x)).grid(row=i,column=2)
        self.actions={}
        bar=ttk.Frame(w)
        bar.grid(row=7,column=0,columnspan=3,sticky="w")
        for key,title in [("verify","复验旧锁窗"),("preview","预览新决策"),("save","另存锁窗"),("export","导出已锁窗口")]:
            b=ttk.Button(bar,text=title,command=lambda op=key:self.run(op))
            b.pack(side="left",padx=5)
            self.actions[key]=b
        self.accept=BooleanVar()
        self.box=ttk.Checkbutton(w,text="仅限获准的自造合成项目。我已独立核对映射来源、误差和生效时间",variable=self.accept,command=self.enable)
        self.box.grid(row=8,column=0,columnspan=3,sticky="w")
        self.mapping=StringVar()
        ttk.Label(w,textvariable=self.mapping,wraplength=810,padding=5).grid(row=9,column=0,columnspan=3,sticky="w")
        cols=["序号","判定","修订时刻","确认时刻","可用下界","可用上界"]
        self.table=ttk.Treeview(w,columns=cols,show="headings",height=7)
        for c,size in zip(cols,[48,160,135,135,150,150]):
            self.table.heading(c,text=c)
            self.table.column(c,width=size)
        self.table.grid(row=10,column=0,columnspan=2,sticky="nsew")
        scroll=ttk.Scrollbar(w,command=self.table.yview)
        scroll.grid(row=10,column=2,sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.log=StringVar()
        self.status=StringVar()
        for i,v in enumerate([self.log,self.status],11):
            ttk.Label(w,textvariable=v,padding=6,wraplength=800).grid(row=i,column=0,columnspan=3,sticky="w")
        for v in self.inputs:
            v.trace_add("write",self.reset)
        self.reset()

    def choose(self,x):
        name=filedialog.askopenfilename()
        if name:
            x.set(name)

    def reset(self,*_):
        self.current=self.mode=None
        self.mapping.set("请独立提供证据簿与可信摘要。无旧锁窗时仅可新建。")
        self.status.set("修改任意输入后须重新核对。")
        self.log.set("")
        self.accept.set(False)
        self.table.delete(*self.table.get_children())
        self.enable()

    def enable(self):
        self.box.configure(state="normal" if self.current else "disabled")
        for k,mode in [("save","preview"),("export","verify")]:
            self.actions[k].configure(state="normal" if self.mode==mode and self.accept.get() else "disabled")

    def calculate(self,op):
        path,pin,session,reader,prior,t=[x.get() for x in self.inputs]
        args=[eb.read(path,eb.LIMIT),pin,session,reader]
        if op=="verify":
            eb.need(prior,"请选择旧锁窗")
            return eb.verify(*args,eb.read(prior,eb.LIMIT))
        eb.need(t.isascii() and t.isdigit(),"请输入决策纳秒")
        if prior:
            return eb.extend(*args,int(t),eb.read(prior,eb.LIMIT))
        return eb.evaluate(*args,int(t))

    def run(self,op):
        try:
            if op in ("save","export"):
                eb.need(self.current and self.accept.get(),"请先核对")
                path=filedialog.asksaveasfilename(defaultextension=".json",confirmoverwrite=False)
                if not path:
                    self.status.set("已取消，原件保留")
                    return
                r=self.calculate(self.mode)
                eb.need(r==self.current,"输入已变")
                eb.save(path,eb.pack(r if op=="save" else r["assessment"]["window"]))
                self.status.set("已另存。接续时请选择刚保存的锁窗。")
                return
            self.reset()
            result=self.calculate(op)
            a=result["assessment"]
            m=a["mapping"]
            self.mapping.set("映射缺失或已暂停" if m is None else
                f"{m['source']}  · 代 {m['epoch']} · 本地 [{m['origin']}, {m['end']}]  起点对应 "
                f"[{m['lower']}, {m['upper']}] · ±{m['ppm']} ppm · 可知 {m['known']}")
            for f in a["review"]:
                values=[f["seq"],WHY[f["reason"]],f["changed"],f["confirmed"],*f["intervals"].get("ready",[None,None])]
                self.table.insert("","end",values=["—" if x is None else x for x in values])
            labels=dict(correct="更正",withdraw="撤回",calibrate="校准",suspend="暂停")
            self.log.set("最近修订　"+"  /  ".join(str(e["at"])+" "+labels[e["op"]]+
                (" #"+str(e["seq"]) if e["seq"] else "") for e in result["timeline"][-4:]))
            win=a["window"]
            self.status.set(("旧锁窗复算一致" if op=="verify" else "新决策预览")+
                            f" · {win['decision']} ns · 可用 {len(win['features'])}/{len(a['review'])} · {result['head'][:12]}")
            self.current,self.mode=result,op
            self.enable()
        except (ValueError,OSError) as e:
            self.reset()
            self.status.set("拒绝 · "+(str(e) if isinstance(e,ValueError) else type(e).__name__))


def launch():
    w=Tk()
    Book(w)
    w.mainloop()
