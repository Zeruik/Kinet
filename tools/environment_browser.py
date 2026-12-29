"""Read-only archive browser with separate, explicitly requested copy destinations."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk,filedialog

from tools.environment_index import inspect,load,query,restore,ERRORS,check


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
        self.task=None
        w.protocol("WM_DELETE_WINDOW",self.close)

    def field(self,parent,key,width):
        var=tk.StringVar()
        self.values[key]=var
        var.trace_add("write",self.clear)
        entry=ttk.Entry(parent,textvariable=var,width=width)
        self.widgets.append(entry)
        return entry

    def choose(self,key):
        name=filedialog.askdirectory() if key=="store" else filedialog.askopenfilename()
        if name:
            self.values[key].set(name)

    def clear(self,*args):
        self.table.delete(*self.table.get_children())
        self.message.set("请重新核验或查询")

    def start(self,op):
        self.clear()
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
        if op in ("save","restore") and not out:
            self.message.set("已取消")
            return

        self.output=out
        def work():
            store,pin=Path(d["store"]),d["pin"]
            if op=="restore":
                return restore(store,pin,Path(raw),Path(out))
            index=None
            if op=="bounded" or (op=="inspect" and (d["index"] or d["digest"])):
                check(d["index"] and d["digest"],"need detached index and digest")
                index=load(Path(d["index"]),d["digest"],pin)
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
                data=r["data"]
                for row in data["items"]:
                    self.table.insert("","end",values=[row[k] for k in self.table["columns"]])
                self.message.set(f"{len(data['items'])} 条 · {data['unit']} · 核验 {len(r['checked'])}/{r['pages']} 页 · {r['integrity']}")
            else:
                if "checkpoint" in r:
                    self.values["index"].set(self.output)
                    self.values["digest"].set(r["checkpoint"])
                self.message.set(f"{r['state']} · 已核验 {r['verified']}/{r['total']} · 临时文件 {r['temporary_files']} · 请独立保存摘要")
        except ERRORS as exc:
            self.message.set("unknown / 拒绝 · "+str(exc))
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
