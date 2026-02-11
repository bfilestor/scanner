"""Template dialog: edit and save the JSON analysis template."""

import tkinter as tk
from tkinter import ttk, messagebox
import json

from template_manager import load_template, save_template


class TemplateDialog(tk.Toplevel):
    """Modal dialog for editing the JSON template."""

    def __init__(self, parent, on_save_callback=None):
        super().__init__(parent)
        self.title("📋 JSON 模板编辑")
        self.geometry("560x600")
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()
        self.on_save_callback = on_save_callback

        self._build_ui()
        self._center_on_parent(parent)

    def _center_on_parent(self, parent):
        self.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_x(), parent.winfo_y()
        w, h = self.winfo_width(), self.winfo_height()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
        self.geometry(f"+{x}+{y}")

    def _build_ui(self):
        main_frame = ttk.Frame(self, padding=15)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            main_frame,
            text="输入 JSON 模板 (AI将按照此格式返回解析结果):",
            font=("Microsoft YaHei", 10, "bold"),
        ).pack(anchor=tk.W, pady=(0, 5))

        hint_text = (
            '示例: {"item_name": "物品名称", "quantity": "数量", "price": "价格"}\n'
            "提示: 字段值可以作为对该字段的描述，帮助AI更准确地解析。"
        )
        ttk.Label(
            main_frame, text=hint_text, foreground="gray",
            font=("Microsoft YaHei", 9),
        ).pack(anchor=tk.W, pady=(0, 8))

        # Template text editor
        text_frame = ttk.Frame(main_frame)
        text_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(text_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.template_text = tk.Text(
            text_frame, font=("Consolas", 11), wrap=tk.WORD,
            yscrollcommand=scrollbar.set,
        )
        self.template_text.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.template_text.yview)

        # Load current template
        current = load_template()
        self.template_text.insert("1.0", current)

        # Buttons
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(12, 0))

        ttk.Button(btn_frame, text="格式化 JSON", command=self._format_json, width=14).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="💾 保存", command=self._save, width=12).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(btn_frame, text="取消", command=self.destroy, width=12).pack(side=tk.RIGHT)

    def _format_json(self):
        """Try to format the text as pretty JSON."""
        raw = self.template_text.get("1.0", tk.END).strip()
        try:
            parsed = json.loads(raw)
            formatted = json.dumps(parsed, indent=4, ensure_ascii=False)
            self.template_text.delete("1.0", tk.END)
            self.template_text.insert("1.0", formatted)
        except json.JSONDecodeError as e:
            messagebox.showerror("JSON 格式错误", f"无法解析JSON:\n{e}", parent=self)

    def _save(self):
        raw = self.template_text.get("1.0", tk.END).strip()
        if not raw:
            messagebox.showwarning("提示", "模板不能为空", parent=self)
            return

        # Validate JSON
        try:
            json.loads(raw)
        except json.JSONDecodeError as e:
            result = messagebox.askyesno(
                "JSON 格式警告",
                f"模板不是有效的JSON格式:\n{e}\n\n是否仍然保存？",
                parent=self,
            )
            if not result:
                return

        save_template(raw)
        if self.on_save_callback:
            self.on_save_callback(raw)
        messagebox.showinfo("提示", "模板已保存！", parent=self)
        self.destroy()
