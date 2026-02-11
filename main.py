"""Image Scanner — Main application window."""

import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
from PIL import Image, ImageTk

from settings_manager import load_settings, save_settings, get_proxies
from template_manager import load_template, save_template
from api_client import analyze_image
from settings_dialog import SettingsDialog
from template_dialog import TemplateDialog
from test_dialog import TestDialog


class MainWindow:
    """Main application window."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("🔍 AI 图片解析工具")
        self.root.geometry("900x780")
        self.root.minsize(750, 650)

        self.settings = load_settings()
        self.template = load_template()
        self.image_path: str | None = None  # local file path or URL
        self.tk_image = None  # keep reference to prevent GC

        self._apply_theme()
        self._build_ui()

    # ------------------------------------------------------------------ theme
    def _apply_theme(self):
        style = ttk.Style()
        style.theme_use("clam")

        # Custom colours
        bg = "#f0f2f5"
        accent = "#4a90d9"
        self.root.configure(bg=bg)

        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, font=("Microsoft YaHei", 10))
        style.configure("TButton", font=("Microsoft YaHei", 10))
        style.configure(
            "Accent.TButton", font=("Microsoft YaHei", 10, "bold"),
            foreground="white", background=accent,
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#3a7bc8"), ("disabled", "#a0a0a0")],
        )
        style.configure("Header.TLabel", font=("Microsoft YaHei", 12, "bold"))

    # ------------------------------------------------------------------- UI
    def _build_ui(self):
        # Menu bar
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        config_menu = tk.Menu(menubar, tearoff=0)
        config_menu.add_command(label="⚙️ API 设置", command=self._open_settings)
        config_menu.add_command(label="📋 模板编辑 (弹窗)", command=self._open_template)
        config_menu.add_separator()
        config_menu.add_command(label="🧪 API 测试对话", command=self._open_test)
        menubar.add_cascade(label="配置", menu=config_menu)

        # Main scrollable area
        container = ttk.Frame(self.root, padding=15)
        container.pack(fill=tk.BOTH, expand=True)

        # ---- Row 1: Image source ----
        src_frame = ttk.LabelFrame(container, text=" 📷 图片来源 ", padding=10)
        src_frame.pack(fill=tk.X, pady=(0, 8))

        row1 = ttk.Frame(src_frame)
        row1.pack(fill=tk.X)

        self.pick_file_btn = ttk.Button(row1, text="📂 选择本地图片", command=self._pick_file)
        self.pick_file_btn.pack(side=tk.LEFT)
        ttk.Label(row1, text="  或  ").pack(side=tk.LEFT)

        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(row1, textvariable=self.url_var, width=45)
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.url_entry.insert(0, "粘贴图片URL...")
        self.url_entry.bind("<FocusIn>", self._url_focus_in)
        self.url_entry.bind("<FocusOut>", self._url_focus_out)

        self.use_url_btn = ttk.Button(row1, text="🔗 使用URL", command=self._use_url)
        self.use_url_btn.pack(side=tk.LEFT)

        self.source_label = ttk.Label(src_frame, text="未选择图片", foreground="gray")
        self.source_label.pack(anchor=tk.W, pady=(5, 0))

        # ---- Row 2: Model selection + Analyze ----
        ctrl_frame = ttk.Frame(container)
        ctrl_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(ctrl_frame, text="模型:").pack(side=tk.LEFT)
        self.model_var = tk.StringVar()
        models = self.settings.get("models", [])
        self.model_combo = ttk.Combobox(
            ctrl_frame, textvariable=self.model_var,
            values=models, state="readonly", width=28,
        )
        selected = self.settings.get("selected_model", "")
        if selected in models:
            self.model_combo.set(selected)
        elif models:
            self.model_combo.current(0)
        self.model_combo.pack(side=tk.LEFT, padx=(5, 15))
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_change)

        self.analyze_btn = ttk.Button(
            ctrl_frame, text="🚀 开始解析", style="Accent.TButton",
            command=self._analyze,
        )
        self.analyze_btn.pack(side=tk.LEFT)

        self.status_label = ttk.Label(ctrl_frame, text="", foreground="gray")
        self.status_label.pack(side=tk.LEFT, padx=(15, 0))

        # ---- Progress bar (always in layout, inner widgets shown/hidden) ----
        self._progress_frame = ttk.Frame(container)
        self._progress_frame.pack(fill=tk.X, pady=(0, 8))

        self.progress_bar = ttk.Progressbar(
            self._progress_frame, mode="indeterminate", length=300,
        )
        self.progress_label = ttk.Label(
            self._progress_frame, text="", foreground="#4a90d9",
            font=("Microsoft YaHei", 9),
        )
        # Hidden by default — inner widgets not packed
        self._progress_visible = False

        # ---- Row 3: Preview + Template (side by side) ----
        mid_pane = ttk.Frame(container)
        mid_pane.pack(fill=tk.BOTH, expand=False, pady=(0, 8))

        # Image preview
        preview_frame = ttk.LabelFrame(mid_pane, text=" 图片预览 ", padding=5)
        preview_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.preview_label = ttk.Label(preview_frame, text="暂无预览", anchor=tk.CENTER)
        self.preview_label.pack(fill=tk.BOTH, expand=True)

        # Template — directly editable with save button
        tpl_frame = ttk.LabelFrame(mid_pane, text=" 📋 JSON 模板 (可直接编辑) ", padding=5)
        tpl_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))

        self.tpl_text = tk.Text(
            tpl_frame, height=10, font=("Consolas", 10),
            wrap=tk.WORD, bg="#fffff0",
        )
        self.tpl_text.pack(fill=tk.BOTH, expand=True)
        self.tpl_text.insert("1.0", self.template)

        tpl_btn_frame = ttk.Frame(tpl_frame)
        tpl_btn_frame.pack(fill=tk.X, pady=(4, 0))

        self.tpl_status = ttk.Label(tpl_btn_frame, text="", foreground="gray")
        self.tpl_status.pack(side=tk.LEFT)

        ttk.Button(tpl_btn_frame, text="💾 保存模板", command=self._save_template_inline).pack(side=tk.RIGHT)
        ttk.Button(tpl_btn_frame, text="格式化", command=self._format_template_inline).pack(side=tk.RIGHT, padx=(0, 5))

        # ---- Row 4: Result ----
        result_frame = ttk.LabelFrame(container, text=" 📄 解析结果 ", padding=8)
        result_frame.pack(fill=tk.BOTH, expand=True)

        result_toolbar = ttk.Frame(result_frame)
        result_toolbar.pack(fill=tk.X, pady=(0, 4))
        ttk.Button(result_toolbar, text="📋 复制结果", command=self._copy_result).pack(side=tk.RIGHT)
        ttk.Button(result_toolbar, text="🗑 清空", command=self._clear_result).pack(side=tk.RIGHT, padx=(0, 5))

        result_scroll = ttk.Scrollbar(result_frame)
        result_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.result_text = tk.Text(
            result_frame, font=("Consolas", 11), wrap=tk.WORD,
            yscrollcommand=result_scroll.set, bg="#1e1e2e", fg="#cdd6f4",
            insertbackground="white",
        )
        self.result_text.pack(fill=tk.BOTH, expand=True)
        result_scroll.config(command=self.result_text.yview)

    # ------------------------------------------------------------- callbacks
    def _url_focus_in(self, _event):
        if self.url_var.get() == "粘贴图片URL...":
            self.url_entry.delete(0, tk.END)

    def _url_focus_out(self, _event):
        if not self.url_var.get().strip():
            self.url_entry.insert(0, "粘贴图片URL...")

    def _pick_file(self):
        filetypes = [
            ("图片文件", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff"),
            ("所有文件", "*.*"),
        ]
        path = filedialog.askopenfilename(title="选择图片", filetypes=filetypes)
        if path:
            self.image_path = path
            self.source_label.config(text=f"📁 {os.path.basename(path)}", foreground="#333")
            self._show_preview(path)

    def _use_url(self):
        url = self.url_var.get().strip()
        if not url or url == "粘贴图片URL...":
            messagebox.showwarning("提示", "请输入图片URL")
            return
        if not url.startswith(("http://", "https://")):
            messagebox.showwarning("提示", "请输入有效的URL (以 http:// 或 https:// 开头)")
            return
        self.image_path = url
        self.source_label.config(text=f"🔗 {url[:60]}...", foreground="#333")
        self.preview_label.config(text="(URL 图片 — 预览不可用)", image="")
        self.tk_image = None

    def _show_preview(self, filepath: str):
        try:
            img = Image.open(filepath)
            # Resize to fit preview area
            max_w, max_h = 320, 200
            img.thumbnail((max_w, max_h), Image.LANCZOS)
            self.tk_image = ImageTk.PhotoImage(img)
            self.preview_label.config(image=self.tk_image, text="")
        except Exception as e:
            self.preview_label.config(text=f"预览失败: {e}", image="")
            self.tk_image = None

    def _on_model_change(self, _event):
        model = self.model_var.get()
        self.settings["selected_model"] = model
        save_settings(self.settings)

    # ---- Inline template editing ----
    def _get_current_template_text(self) -> str:
        """Get the current template text from the editor, and update self.template."""
        text = self.tpl_text.get("1.0", tk.END).strip()
        self.template = text
        return text

    def _save_template_inline(self):
        """Save the template from the inline editor."""
        import json
        text = self._get_current_template_text()
        if not text:
            self.tpl_status.config(text="⚠ 模板为空", foreground="orange")
            return
        # Validate JSON (warn but allow saving)
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            result = messagebox.askyesno(
                "JSON 格式警告",
                f"模板不是有效的JSON格式:\n{e}\n\n是否仍然保存？",
            )
            if not result:
                return
        save_template(text)
        self.tpl_status.config(text="✅ 模板已保存", foreground="green")

    def _format_template_inline(self):
        """Format the template text as pretty JSON."""
        import json
        raw = self.tpl_text.get("1.0", tk.END).strip()
        try:
            parsed = json.loads(raw)
            formatted = json.dumps(parsed, indent=4, ensure_ascii=False)
            self.tpl_text.delete("1.0", tk.END)
            self.tpl_text.insert("1.0", formatted)
            self.template = formatted
            self.tpl_status.config(text="✅ 已格式化", foreground="green")
        except json.JSONDecodeError as e:
            messagebox.showerror("JSON 格式错误", f"无法解析JSON:\n{e}")

    def _refresh_template_preview(self):
        self.tpl_text.delete("1.0", tk.END)
        self.tpl_text.insert("1.0", self.template)

    def _open_settings(self):
        SettingsDialog(self.root, on_save_callback=self._on_settings_saved)

    def _on_settings_saved(self, new_settings: dict):
        self.settings = new_settings
        models = new_settings.get("models", [])
        self.model_combo.config(values=models)
        selected = new_settings.get("selected_model", "")
        if selected in models:
            self.model_combo.set(selected)
        elif models:
            self.model_combo.current(0)

    def _open_template(self):
        TemplateDialog(self.root, on_save_callback=self._on_template_saved)

    def _open_test(self):
        TestDialog(self.root)

    def _on_template_saved(self, new_template: str):
        self.template = new_template
        self._refresh_template_preview()

    def _copy_result(self):
        content = self.result_text.get("1.0", tk.END).strip()
        if content:
            self.root.clipboard_clear()
            self.root.clipboard_append(content)
            self.status_label.config(text="✅ 已复制到剪贴板")
        else:
            self.status_label.config(text="没有可复制的内容")

    def _clear_result(self):
        self.result_text.delete("1.0", tk.END)
        self.status_label.config(text="")

    # ------------------------------------------------------------- analysis
    def _analyze(self):
        # Always use the latest template from the editor
        self._get_current_template_text()

        # Validate
        if not self.image_path:
            messagebox.showwarning("提示", "请先选择图片或输入图片URL")
            return

        api_url = self.settings.get("api_url", "").strip()
        api_key = self.settings.get("api_key", "").strip()
        model = self.model_var.get()

        if not api_url or not api_key:
            messagebox.showwarning("提示", "请先在 配置 → API 设置 中配置 API 地址和 Key")
            return
        if not model:
            messagebox.showwarning("提示", "请选择一个模型")
            return

        # Disable button, show progress
        # Disable all input controls
        self._set_input_state(tk.DISABLED)
        self.status_label.config(text="⏳ 解析中，请稍候...")
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert("1.0", "正在发送请求到 AI 模型...\n")

        # Show progress bar
        self._show_progress()
        self.progress_label.config(text="✅ 准备中...")

        proxies = get_proxies(self.settings)

        def _on_progress(msg: str):
            """Thread-safe progress callback."""
            self.root.after(0, lambda: self.progress_label.config(text=msg))

        def _run():
            success, result = analyze_image(
                api_url, api_key, model,
                self.image_path, self.template,
                proxies=proxies,
                on_progress=_on_progress,
            )
            self.root.after(0, lambda: self._on_analysis_done(success, result))

        threading.Thread(target=_run, daemon=True).start()

    def _set_input_state(self, state):
        """Enable or disable all input buttons to prevent duplicate submission."""
        self.analyze_btn.config(state=state)
        self.pick_file_btn.config(state=state)
        self.use_url_btn.config(state=state)
        self.model_combo.config(state="readonly" if state == tk.NORMAL else tk.DISABLED)
        self.url_entry.config(state=state)

    def _show_progress(self):
        """Show the progress bar and label."""
        if not self._progress_visible:
            self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.progress_label.pack(side=tk.LEFT, padx=(10, 0))
            self._progress_visible = True
        self.progress_bar.start(15)

    def _hide_progress(self):
        """Hide the progress bar and label."""
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.progress_label.pack_forget()
        self._progress_visible = False

    def _on_analysis_done(self, success: bool, result: str):
        self._set_input_state(tk.NORMAL)
        self._hide_progress()
        self.result_text.delete("1.0", tk.END)
        if success:
            self.status_label.config(text="✅ 解析完成")
            self.result_text.insert("1.0", result)
        else:
            self.status_label.config(text="❌ 解析失败")
            self.result_text.insert("1.0", f"错误:\n{result}")

    # --------------------------------------------------------------- run
    def run(self):
        self.root.mainloop()


def main():
    app = MainWindow()
    app.run()


if __name__ == "__main__":
    main()
