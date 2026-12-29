"""Local page-by-page import. Only a complete verified page advances progress."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog

from tools.environment_pages import scan,ERRORS


class Importer:
    def __init__(self,w,on_ready=None):
        self.w=w
        self.ready=None
        if on_ready:
            self.ready=ttk.Button(w,text="打开已核验归档 → 查询",state="disabled",
                                  command=lambda:on_ready(*[v.get() for v in self.vars]))
            self.ready.grid(row=7,columnspan=3,pady=10)
        w.title("Kinet  ·  环境观测归档")
        w.columnconfigure(1,weight=1)
        self.stream=None
        self.vars=[tk.StringVar() for _ in range(3)]
        self.mode=tk.StringVar(value="plain")
        self.message=tk.StringVar(value="请选择合成数据目录。摘要需独立保管，不能证明身份或授权。")
        ttk.Label(w,text="离线合成观测     /     按页校验，保留原件",font=("TkDefaultFont",14)).grid(
            row=0,column=0,columnspan=3,pady=12)
        self.controls=[]
        for i,name in enumerate(("来源目录","新归档或续传目录","独立 SHA-256")):
            ttk.Label(w,text=name).grid(row=i+1,column=0,padx=10)
            entry=ttk.Entry(w,textvariable=self.vars[i],width=70)
            entry.grid(row=i+1,column=1,sticky="ew",pady=4,padx=6)
            self.controls.append(entry)
            if i<2:
                b=ttk.Button(w,text="浏览",command=lambda i=i:self.choose(i))
                b.grid(row=i+1,column=2,padx=6)
                self.controls.append(b)
        bar=ttk.Frame(w)
        bar.grid(row=4,columnspan=3,pady=10)
        for option,label in (("plain","原文"),("zlib","压缩")):
            b=ttk.Radiobutton(bar,text=label,variable=self.mode,value=option)
            b.pack(side="left",padx=6)
            self.controls.append(b)
        self.start=ttk.Button(bar,text="导入 / 续传",command=lambda:self.run(True))
        self.status=ttk.Button(bar,text="独立核对进度",command=lambda:self.run(False))
        self.cancel=ttk.Button(bar,text="取消",command=self.stop,state="disabled")
        self.controls.extend([self.start,self.status])
        for b in (self.start,self.status,self.cancel):
            b.pack(side="left",padx=8)
        self.progress=ttk.Progressbar(w)
        self.progress.grid(row=5,columnspan=3,sticky="ew",padx=12)
        ttk.Label(w,textvariable=self.message,wraplength=680).grid(row=6,columnspan=3,pady=12)
        for var in [*self.vars,self.mode]:
            var.trace_add("write",self.clear)
        w.protocol("WM_DELETE_WINDOW",self.close)

    def choose(self,i):
        path=filedialog.askdirectory(mustexist=i==0)
        if path:
            self.vars[i].set(path)

    def clear(self,*args):
        if self.ready:
            self.ready.state(["disabled"])
        self.message.set("设置已变更，请重新核对。归档目录须为新路径或同一归档。")
        self.progress["value"]=0

    def run(self,writing):
        source,dest,pin=[v.get() for v in self.vars]
        self.clear()
        if not (dest and pin and (source or not writing)):
            self.message.set("请补全目录和独立摘要")
            return
        self.stream=scan(Path(dest),pin,Path(source) if writing else None,self.mode.get())
        for widget in self.controls:
            widget.state(["disabled"])
        self.cancel.state(["!disabled"])
        self.step()

    def step(self):
        try:
            r=next(self.stream)
            self.progress.configure(value=r["rows"],maximum=r["total"])
            label={"checked":"已复核","append":"已写入","complete":"完整","partial":"尚未完成"}[r["state"]]
            text=f"{label}  {r['rows']} / {r['total']}"
            if "missing" in r:
                self.finish()
                if self.ready and r["state"]=="complete":
                    self.ready.state(["!disabled"])
                text+=f"    缺值 {r['missing']}    可见时间未知 {r['unknown']}   ·   {r['codec']}"
            else:
                self.pending=self.w.after(8,self.step)
            self.message.set(text)
        except ERRORS as e:
            self.finish()
            self.progress["value"]=0
            self.message.set("拒绝 / unknown · "+str(e))

    def finish(self):
        self.stream.close()
        self.stream=None
        for widget in self.controls:
            widget.state(["!disabled"])
        self.cancel.state(["disabled"])

    def stop(self):
        if self.stream:
            self.w.after_cancel(self.pending)
            self.finish()
            self.message.set("已取消。已提交页保留，可核对进度后续传。")

    def close(self):
        self.stop()
        self.w.destroy()


def launch():
    w=tk.Tk()
    Importer(w)
    w.mainloop()
