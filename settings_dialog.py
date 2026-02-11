"""Settings dialog: configure API URL, API Key, models, proxy, and test connectivity."""

import tkinter as tk
from tkinter import ttk, messagebox
import threading

from settings_manager import load_settings, save_settings
from api_client import test_model


class SettingsDialog(tk.Toplevel):
    """Modal dialog for editing API settings."""

    def __init__(self, parent, on_save_callback=None):
        super().__init__(parent)
        self.title("⚙️ API 设置")
        self.geometry("580x680")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.on_save_callback = on_save_callback

        self.settings = load_settings()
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
        # Scrollable canvas for all content
        canvas = tk.Canvas(self, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        main_frame = ttk.Frame(canvas, padding=20)

        main_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=main_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # --- API URL ---
        ttk.Label(main_frame, text="API 地址:", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W)
        self.url_var = tk.StringVar(value=self.settings.get("api_url", ""))
        url_entry = ttk.Entry(main_frame, textvariable=self.url_var, width=60)
        url_entry.pack(fill=tk.X, pady=(2, 10))

        # --- API Key ---
        ttk.Label(main_frame, text="API Key:", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W)
        key_frame = ttk.Frame(main_frame)
        key_frame.pack(fill=tk.X, pady=(2, 10))

        self.key_var = tk.StringVar(value=self.settings.get("api_key", ""))
        self.key_entry = ttk.Entry(key_frame, textvariable=self.key_var, show="*", width=50)
        self.key_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.show_key = False
        self.toggle_btn = ttk.Button(key_frame, text="👁 显示", width=8, command=self._toggle_key)
        self.toggle_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # --- Models ---
        ttk.Label(main_frame, text="可用模型 (每行一个):", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W)
        self.models_text = tk.Text(main_frame, height=5, font=("Consolas", 10), wrap=tk.NONE)
        self.models_text.pack(fill=tk.X, pady=(2, 10))
        models_str = "\n".join(self.settings.get("models", []))
        self.models_text.insert("1.0", models_str)

        # --- Test Button ---
        test_frame = ttk.Frame(main_frame)
        test_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(test_frame, text="测试模型:").pack(side=tk.LEFT)
        self.test_model_var = tk.StringVar()
        models = self.settings.get("models", [])
        self.test_combo = ttk.Combobox(
            test_frame, textvariable=self.test_model_var,
            values=models, state="readonly", width=25
        )
        if models:
            self.test_combo.current(0)
        self.test_combo.pack(side=tk.LEFT, padx=(5, 5))

        self.test_btn = ttk.Button(test_frame, text="🔌 测试连接", command=self._test_model)
        self.test_btn.pack(side=tk.LEFT)

        self.test_status_label = ttk.Label(test_frame, text="")
        self.test_status_label.pack(side=tk.LEFT, padx=(10, 0))

        # --- Proxy Settings ---
        proxy_sep = ttk.Separator(main_frame, orient=tk.HORIZONTAL)
        proxy_sep.pack(fill=tk.X, pady=(5, 10))

        ttk.Label(main_frame, text="🌐 代理设置", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W, pady=(0, 5))

        # Use proxy checkbox
        self.use_proxy_var = tk.BooleanVar(value=self.settings.get("use_proxy", False))
        proxy_check = ttk.Checkbutton(
            main_frame, text="启用代理", variable=self.use_proxy_var,
            command=self._toggle_proxy_fields,
        )
        proxy_check.pack(anchor=tk.W, pady=(0, 5))

        # Proxy detail frame
        self.proxy_detail_frame = ttk.Frame(main_frame)
        self.proxy_detail_frame.pack(fill=tk.X, pady=(0, 5))

        # Proxy type
        row_type = ttk.Frame(self.proxy_detail_frame)
        row_type.pack(fill=tk.X, pady=2)
        ttk.Label(row_type, text="代理类型:", width=10).pack(side=tk.LEFT)
        self.proxy_type_var = tk.StringVar(value=self.settings.get("proxy_type", "socks5"))
        type_combo = ttk.Combobox(
            row_type, textvariable=self.proxy_type_var,
            values=["socks5", "socks4", "http"], state="readonly", width=12,
        )
        type_combo.pack(side=tk.LEFT, padx=(5, 0))

        # Proxy host
        row_host = ttk.Frame(self.proxy_detail_frame)
        row_host.pack(fill=tk.X, pady=2)
        ttk.Label(row_host, text="代理地址:", width=10).pack(side=tk.LEFT)
        self.proxy_host_var = tk.StringVar(value=self.settings.get("proxy_host", "127.0.0.1"))
        ttk.Entry(row_host, textvariable=self.proxy_host_var, width=30).pack(side=tk.LEFT, padx=(5, 10))
        ttk.Label(row_host, text="端口:").pack(side=tk.LEFT)
        self.proxy_port_var = tk.StringVar(value=self.settings.get("proxy_port", "1080"))
        ttk.Entry(row_host, textvariable=self.proxy_port_var, width=8).pack(side=tk.LEFT, padx=(5, 0))

        # Proxy auth (optional)
        row_auth = ttk.Frame(self.proxy_detail_frame)
        row_auth.pack(fill=tk.X, pady=2)
        ttk.Label(row_auth, text="用户名:", width=10).pack(side=tk.LEFT)
        self.proxy_user_var = tk.StringVar(value=self.settings.get("proxy_username", ""))
        ttk.Entry(row_auth, textvariable=self.proxy_user_var, width=18).pack(side=tk.LEFT, padx=(5, 10))
        ttk.Label(row_auth, text="密码:").pack(side=tk.LEFT)
        self.proxy_pass_var = tk.StringVar(value=self.settings.get("proxy_password", ""))
        ttk.Entry(row_auth, textvariable=self.proxy_pass_var, width=18, show="*").pack(side=tk.LEFT, padx=(5, 0))

        ttk.Label(
            self.proxy_detail_frame, text="(用户名和密码为可选项)",
            foreground="gray", font=("Microsoft YaHei", 9),
        ).pack(anchor=tk.W, pady=(2, 0))

        # Initialize proxy field visibility
        self._toggle_proxy_fields()

        # --- Save / Cancel Buttons ---
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(15, 0))

        ttk.Button(btn_frame, text="💾 保存", command=self._save, width=12).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(btn_frame, text="取消", command=self.destroy, width=12).pack(side=tk.RIGHT)

    def _toggle_key(self):
        self.show_key = not self.show_key
        self.key_entry.config(show="" if self.show_key else "*")
        self.toggle_btn.config(text="🔒 隐藏" if self.show_key else "👁 显示")

    def _toggle_proxy_fields(self):
        """Show/hide proxy detail fields based on checkbox."""
        if self.use_proxy_var.get():
            for child in self.proxy_detail_frame.winfo_children():
                child.pack_configure()
            self.proxy_detail_frame.pack(fill=tk.X, pady=(0, 5))
        else:
            self.proxy_detail_frame.pack_forget()

    def _get_models_list(self) -> list[str]:
        text = self.models_text.get("1.0", tk.END).strip()
        return [line.strip() for line in text.split("\n") if line.strip()]

    def _collect_settings(self) -> dict:
        """Collect all current settings from the UI."""
        models = self._get_models_list()
        return {
            "api_url": self.url_var.get().strip(),
            "api_key": self.key_var.get().strip(),
            "models": models,
            "selected_model": self.settings.get("selected_model", models[0] if models else ""),
            "use_proxy": self.use_proxy_var.get(),
            "proxy_type": self.proxy_type_var.get(),
            "proxy_host": self.proxy_host_var.get().strip(),
            "proxy_port": self.proxy_port_var.get().strip(),
            "proxy_username": self.proxy_user_var.get().strip(),
            "proxy_password": self.proxy_pass_var.get().strip(),
        }

    def _test_model(self):
        """Test the selected model in a background thread."""
        model = self.test_model_var.get()
        if not model:
            messagebox.showwarning("提示", "请先选择要测试的模型", parent=self)
            return

        api_url = self.url_var.get().strip()
        api_key = self.key_var.get().strip()
        if not api_url or not api_key:
            messagebox.showwarning("提示", "请先填写 API 地址和 API Key", parent=self)
            return

        # Collect current proxy settings for the test
        from settings_manager import get_proxies
        current = self._collect_settings()
        proxies = get_proxies(current)

        self.test_btn.config(state=tk.DISABLED)
        self.test_status_label.config(text="⏳ 测试中...")

        def _run():
            success, msg = test_model(api_url, api_key, model, proxies=proxies)
            self.after(0, lambda: self._on_test_done(success, msg))

        threading.Thread(target=_run, daemon=True).start()

    def _on_test_done(self, success, msg):
        self.test_btn.config(state=tk.NORMAL)
        if success:
            self.test_status_label.config(text="✅ 成功")
            messagebox.showinfo("测试成功", msg, parent=self)
        else:
            self.test_status_label.config(text="❌ 失败")
            messagebox.showerror("测试失败", msg, parent=self)

    def _save(self):
        self.settings = self._collect_settings()
        save_settings(self.settings)
        if self.on_save_callback:
            self.on_save_callback(self.settings)
        messagebox.showinfo("提示", "设置已保存！", parent=self)
        self.destroy()
