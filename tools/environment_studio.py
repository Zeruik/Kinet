"""Kinet Environment · offline synthetic observations, local development build."""
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import environment_pages as pages
from tools import environment_index as index
from tools import environment_result as result

VERSION="K60-dev"


def studio(w):
    from tkinter import ttk, Toplevel, filedialog
    from tools.environment_gui import Importer
    from tools.environment_browser import Browser

    ui=Browser(w)
    w.title("Kinet Environment · "+VERSION+" · 合成观测阅读器")
    top=ttk.Frame(w)
    for widget in w.grid_slaves():
        widget.grid_configure(row=int(widget.grid_info()["row"])+1)
    w.rowconfigure(8,weight=0)
    w.rowconfigure(9,weight=1)
    top.grid(row=0,columnspan=3,sticky="nw",pady=6)
    ui.child=None

    def open_import():
        if ui.child is not None:
            ui.child.w.lift()
            return
        child=Toplevel(w)
        child.transient(w)
        child.grab_set()

        def dismiss():
            ui.child.close()
            ui.child=None

        def ready(source,dest,pin):
            try:
                p,_,_,_=index.inventory(Path(dest),pin)
            except pages.ERRORS as e:
                ui.child.message.set("无法读取 · "+str(e))
                return
            values=ui.values
            for v in values.values():
                v.set("")
            for name,value in dict(store=dest,pin=pin,group=p["group"],session=p["session"]).items():
                values[name].set(value)
            ui.original=Path(source) if source else None
            dismiss()
            ui.message.set("已载入归档。另存检查点后选择来源、采集范围和可见截止时间。")

        panel=Importer(child,ready)
        ui.child=panel
        child.protocol("WM_DELETE_WINDOW",dismiss)
        if ui.original:
            panel.vars[0].set(str(ui.original))
        panel.vars[1].set(ui.values["store"].get())
        panel.vars[2].set(ui.values["pin"].get())

        def sample():
            target=filedialog.asksaveasfilename(parent=child,title="输入全新合成样例目录名")
            if not target:
                return
            try:
                pin=pages.sample(Path(target),1025)
                panel.vars[0].set(target)
                panel.vars[1].set("")
                panel.vars[2].set(pin)
                panel.mode.set("plain")
                panel.message.set("新建 1025 条合成记录。请另选空归档目录，独立核对来源摘要。")
            except pages.ERRORS as e:
                panel.message.set("样例未完成，请选择新目录 · "+str(e))
        button=ttk.Button(child,text="新建合成样例",command=sample)
        button.grid(row=8,columnspan=3,padx=6,pady=5)
        panel.controls.append(button)
        panel.sample=button

    b=ttk.Button(top,text="① 导入原件 / 续传 / 创建样例",command=open_import)
    b.pack(side="left",padx=10)
    ui.buttons["import"]=b
    ui.widgets.append(b)
    ttk.Label(top,text="② 核验并另存检查点     ③ 查询预览     ④ 另存或重开复验").pack(side="left")
    ui.message.set("从左上角开始，或输入既有归档和可信摘要。所有操作均在本地完成。")
    return ui


def main():
    op=sys.argv[1] if len(sys.argv)>1 else "gui"
    if op in ("-h","--help","--version"):
        print("Kinet Environment",VERSION,"| gui | sample | import | status | asof | inspect | query | restore | save | verify")
        return
    if op=="gui":
        from tkinter import Tk
        root=Tk()
        studio(root)
        root.mainloop()
    elif op in ("sample","import","status","asof"):
        return pages.main()
    elif op in ("inspect","query","restore"):
        return index.main()
    elif op in ("save","verify"):
        return result.main()
    else:
        sys.exit("Unknown command. Use --help.")


def entry():
    try:
        sys.exit(main())
    except pages.ERRORS as e:
        sys.exit("unknown / refused: "+str(e))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__=="__main__":
    entry()
