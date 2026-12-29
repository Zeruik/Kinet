"""Read-only archive browser with separate, explicitly requested copy destinations."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk,filedialog

from tools.environment_index import inspect,load,query,restore,ERRORS,check
from tools.environment_result import reconcile,pack


def ranges(values):
    spans=[]
    for n in values:
        if spans and spans[-1][1]+1==n:
            spans[-1][1]=n
        else:
            spans.append([n,n])
    return ", ".join(str(a) if a==b else f"{a}–{b}" for a,b in spans) or "无"


class Browser:
    def __init__(self,w):
        self.w=w
        w.title("Kinet · 观测归档核验")
        w.columnconfigure(1,weight=1)
        w.rowconfigure(8,weight=1)
        self.worker=ThreadPoolExecutor(max_workers=1)
        self.values={}
        self.widgets=[]
        self.buttons={}
        self.message=tk.StringVar(value="完整核验读取全部页。索引查询需独立保管的摘要。")
        for i,(key,name) in enumerate([("store","归档目录"),("pin","来源 SHA-256"),
                                        ("index","独立检查点"),("digest","检查点 SHA-256")]):
            ttk.Label(w,text=name).grid(row=i,column=0,padx=8)
            self.field(w,key,70).grid(row=i,column=1,pady=4,sticky="ew")
            if key in ("store","index"):
                b=ttk.Button(w,text="选择",command=lambda k=key:self.choose(k))
                b.grid(row=i,column=2,padx=5)
                self.widgets.append(b)
        line=ttk.Frame(w)
        line.grid(row=4,columnspan=3,pady=8)
        for key,label in zip(("group","session","source","start","end","at"),
                             ("组","会话","来源","采集起 ms","采集止 ms","可见截止 ms")):
            ttk.Label(line,text=label).pack(side="left")
            self.field(line,key,10).pack(side="left",padx=3)
        ttk.Label(w,text="来源 light / surface / mass   ·   仅合成 sim-ms   ·   空结果不补值").grid(row=5,columnspan=3)
        bar=ttk.Frame(w)
        bar.grid(row=6,columnspan=3,pady=7)
        for key,title in zip(("inspect","save","full","bounded","restore"),
                             ("完整核验","另存检查点","全读查询","索引查询","从原件恢复到新目录")):
            b=ttk.Button(bar,text=title,command=lambda k=key:self.start(k))
            b.pack(side="left",padx=5)
            self.buttons[key]=b
            self.widgets.append(b)
        ttk.Label(w,textvariable=self.message,wraplength=780).grid(row=7,columnspan=3,pady=5)
        self.table=ttk.Treeview(w,columns=("seq","capture","visible","value"),show="headings",height=9)
        for k,label in zip(self.table["columns"],("序号","采集 ms","可见 ms","数值")):
            self.table.heading(k,text=label)
        self.table.grid(row=8,columnspan=3,sticky="nsew")
        scroll=ttk.Scrollbar(w,command=self.table.yview)
        scroll.grid(row=8,column=3,sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.preview=None
        ttk.Label(w,text="结果 SHA-256").grid(row=9,column=0)
        self.field(w,"result",70).grid(row=9,column=1,sticky="ew")
        actions=ttk.Frame(w)
        actions.grid(row=10,columnspan=3,pady=6)
        for key,label in (("export","核对原件并另存结果"),("reopen","重开并复验结果")):
            b=ttk.Button(actions,text=label,command=lambda k=key:self.start(k))
            b.pack(side="left",padx=8)
            self.widgets.append(b)
            self.buttons[key]=b
        self.original=None
        self.task=None
        w.protocol("WM_DELETE_WINDOW",self.close)

    def field(self,parent,key,width):
        var=tk.StringVar()
        self.values[key]=var
        var.trace_add("write",self.clear)
        if key=="source":
            entry=ttk.Combobox(parent,textvariable=var,width=width,values=("light","surface","mass"),state="readonly")
        else:
            entry=ttk.Entry(parent,textvariable=var,width=width)
        self.widgets.append(entry)
        return entry

    def choose(self,key):
        name=filedialog.askdirectory() if key=="store" else filedialog.askopenfilename()
        if name:
            self.values[key].set(name)

    def clear(self,*args):
        self.preview=None
        self.table.delete(*self.table.get_children())
        self.message.set("请重新核验或查询")

    def start(self,op):
        previous=self.preview
        if op=="export" and previous is None:
            self.message.set("请先按当前条件执行索引查询")
            return
        d={k:v.get().strip() for k,v in self.values.items()}
        if not d["store"] or not d["pin"]:
            self.message.set("请填写归档位置与独立来源摘要")
            return
        out=raw=None
        if op=="save":
            out=filedialog.asksaveasfilename(title="另存到归档目录之外的新文件")
        if op=="restore":
            raw=filedialog.askdirectory(title="选择原始观测目录")
            if raw:
                out=filedialog.asksaveasfilename(title="输入新目录名，不覆盖现有目录")
        if op in ("export","reopen"):
            if op=="reopen" and not d["result"]:
                self.message.set("请填写独立保存的结果摘要")
                return
            raw=filedialog.askdirectory(title="核对原始 manifest.json 与 raw.jsonl 所在目录")
            if raw:
                out=(filedialog.asksaveasfilename(title="另存查询结果，不覆盖") if op=="export"
                     else filedialog.askopenfilename(title="选择只读结果"))
        if op in ("save","restore","export","reopen") and not out:
            self.message.set("已取消")
            return

        self.clear()
        self.operation=op
        self.output=out
        def work():
            store,pin=Path(d["store"]),d["pin"]
            if op=="restore":
                return restore(store,pin,Path(raw),Path(out))
            if op in ("export","reopen"):
                scope=(d["group"],d["session"],d["source"],int(d["start"]),int(d["end"]),int(d["at"]))
                return reconcile(store,pin,Path(raw),Path(d["index"]),d["digest"],scope,Path(out),
                                 d["result"] if op=="reopen" else None,
                                 previous if op=="export" else None)
            index=None
            if op=="bounded" or (op=="inspect" and (d["index"] or d["digest"])):
                check(d["index"] and d["digest"],"need detached index and digest")
                index=load(Path(d["index"]),d["digest"],pin)
            if op=="save" and self.original:
                from tools.environment_index import outside
                outside(Path(out),self.original)
            if op in ("inspect","save"):
                return inspect(store,pin,Path(out) if out else None,index)
            return query(store,pin,d["group"],d["session"],d["source"],
                         int(d["start"]),int(d["end"]),int(d["at"]),index)

        self.message.set("正在核验…")
        for widget in self.widgets:
            widget.state(["disabled"])
        self.task=self.worker.submit(work)
        self.w.after(15,self.finish)

    def finish(self):
        if not self.task.done():
            self.w.after(15,self.finish)
            return
        try:
            r=self.task.result()
            if "data" in r:
                if self.operation=="bounded":
                    self.preview=pack(r)
                if "result_sha256" in r:
                    self.values["result"].set(r["result_sha256"])
                data=r["data"]
                for row in data["items"]:
                    self.table.insert("","end",values=[row[k] for k in self.table["columns"]])
                checked=set(r["checked"])
                detail=f"定位页 (从 0 起) {ranges(sorted(checked))}"
                if "result_sha256" in r:
                    status="复验通过" if r["verified"] else "已另存，请独立保管结果摘要"
                    detail+=f" · 原件和全部 {r['pages']} 页核验一致 · {status}"
                else:
                    skipped=ranges(i for i in range(r["pages"]) if i not in checked)
                    detail+=f" · 核验 {len(checked)}/{r['pages']} 页 · 未核实页 {skipped}"
                    if skipped!="无":
                        detail+=" · 其余页是否损坏仍未知 (unknown)，交接前请完整核验"
                self.message.set(f"{len(data['items'])} 条 · {data['unit']} · {detail}")
            else:
                if "checkpoint" in r:
                    self.values["index"].set(self.output)
                    self.values["digest"].set(r["checkpoint"])
                advice={
                    "complete":"完整 · 全部归档页与清单一致",
                    "partial":"未完成 · 尾页缺失，回到导入页续传",
                    "gap":"中间缺页 · 保留原档，从原件恢复到新目录",
                    "damaged":"页面损坏或不可读 · 停止交接，核实原件",
                    "truncated":"相对已保存的检查点，页面缺失或变短 · 请从原件另建副本",
                }[r["state"]]
                if self.operation=="restore":
                    advice=f"已恢复到 {self.output} · 原目录未变。请打开新目录并另存检查点"
                if "checkpoint" in r:
                    advice+=" · 已另存检查点，请分开保管摘要"
                self.message.set(f"{r['state']} · 核验 {r['verified']}/{r['total']} · 临时文件 {r['temporary_files']} · {advice}")
        except ERRORS as exc:
            self.message.set("unknown / 拒绝 · "+str(exc)+" · 核对原件与独立摘要，勿覆盖或重签旧结果")
        finally:
            self.task=None
            for widget in self.widgets:
                widget.state(["!disabled"])

    def close(self):
        if self.task:
            self.message.set("请等待当前核验或复制结束")
            return
        self.worker.shutdown()
        self.w.destroy()


def launch():
    root=tk.Tk()
    Browser(root)
    root.mainloop()
