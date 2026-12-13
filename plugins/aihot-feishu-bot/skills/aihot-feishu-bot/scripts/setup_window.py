"""Optional Windows UI. Credentials stay in the user's own window and DPAPI vault."""
from brief import Failure
from private_store import configure, exclusive


def launch(home):
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
    except (ImportError, RuntimeError):
        raise Failure("本机缺少 Tk，请在本人终端运行 configure。", 2) from None
    root.title("AIHOT飞书机器人 · 飞书设置")
    root.resizable(False, False)
    panel = tk.Frame(root, bg="#f7f7f1", padx=30, pady=25)
    panel.pack()

    def label(text, size=10, color="#193333", bold=False):
        widget = tk.Label(panel, text=text, bg="#f7f7f1", fg=color, justify="left",
                          font=("Microsoft YaHei UI", size, "bold" if bold else "normal"))
        widget.pack(anchor="w", pady=4)
        return widget

    label("AIHOT飞书机器人", 17, bold=True)
    label("先在目标群的自定义机器人中开启签名校验。")
    label("仅由当前 Windows 账户加密保存，不会向飞书发消息。", color="#156755")
    fields = {}
    for key, name in (("hook", "Webhook 地址"), ("secret", "签名密钥"),
                      ("keyword", "群关键词（选填，会显示在消息标题中）")):
        label(name, bold=True)
        entry = tk.Entry(panel, width=47, font=("Microsoft YaHei UI", 11), relief="solid", bd=1,
                         show="" if key == "keyword" else "●", exportselection=False)
        entry.pack(fill="x", ipady=6, pady=(0, 7))
        fields[key] = entry
    state = label("请在这里录入，勿粘贴到聊天或日志。", color="#526664")
    result = 2

    def submit():
        nonlocal result
        try:
            replace = (home / "credentials.dpapi").exists()
            if replace and not messagebox.askyesno("更换机器人", "确认替换当前账户的本机凭据？", parent=root):
                return
            with exclusive(home):
                configure(home, replace=replace, values={k: f.get().strip() for k, f in fields.items()})
        except Failure as error:
            state.configure(text=str(error), fg="#a33b17", wraplength=420)
            return
        except Exception:
            state.configure(text="未保存。请检查本机账户和目录权限。", fg="#a33b17")
            return
        for f in fields.values():
            f.delete(0, "end")
            f.configure(state="disabled")
        result = 0
        state.configure(text="已加密保存。可以关闭窗口并运行 check。", fg="#156755")
        button.configure(text="完成", command=root.destroy)

    button = tk.Button(panel, text="加密保存", command=submit, relief="flat", bg="#10544c", fg="white",
                       font=("Microsoft YaHei UI", 11, "bold"))
    button.pack(fill="x", ipady=6, pady=(6, 0))
    fields["hook"].focus_set()
    root.mainloop()
    return result
