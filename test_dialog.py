"""Test dialog: send test messages to diagnose API capabilities."""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import json
import requests
import logging

from settings_manager import load_settings, get_proxies

logger = logging.getLogger("scanner")


class TestDialog(tk.Toplevel):
    """Dialog for testing API with different message formats."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("🧪 API 测试对话")
        self.geometry("700x600")
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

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
        main = ttk.Frame(self, padding=15)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="选择测试类型:", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W)

        # Quick test buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(5, 10))

        self.btn1 = ttk.Button(btn_frame, text="① 简单文本", command=self._test_simple)
        self.btn1.pack(side=tk.LEFT, padx=(0, 5))

        self.btn2 = ttk.Button(btn_frame, text="② Content数组(纯文本)", command=self._test_array_text)
        self.btn2.pack(side=tk.LEFT, padx=(0, 5))

        self.btn3 = ttk.Button(btn_frame, text="③ Content数组+图片URL", command=self._test_array_image)
        self.btn3.pack(side=tk.LEFT, padx=(0, 5))

        self.btn4 = ttk.Button(btn_frame, text="④ 自定义Payload", command=self._test_custom)
        self.btn4.pack(side=tk.LEFT, padx=(0, 5))

        # Image URL for test 3
        url_frame = ttk.Frame(main)
        url_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(url_frame, text="测试图片URL:").pack(side=tk.LEFT)
        self.img_url_var = tk.StringVar(value="https://oss.qingchuanyi.com/001.png")
        ttk.Entry(url_frame, textvariable=self.img_url_var, width=55).pack(side=tk.LEFT, padx=(5, 0), fill=tk.X, expand=True)

        # Custom payload editor
        ttk.Label(main, text="自定义 Payload (JSON):", font=("Microsoft YaHei", 9)).pack(anchor=tk.W, pady=(5, 2))
        self.payload_text = tk.Text(main, height=8, font=("Consolas", 10), wrap=tk.WORD, bg="#fffff0")
        self.payload_text.pack(fill=tk.X)

        models = self.settings.get("models", [])
        selected = self.settings.get("selected_model", models[0] if models else "")
        default_payload = json.dumps({
            "model": selected,
            "messages": [
                {"role": "user", "content": "你好，请回复OK"}
            ],
            "max_tokens": 50,
            "stream": True,
        }, ensure_ascii=False, indent=2)
        self.payload_text.insert("1.0", default_payload)

        # Output log
        ttk.Label(main, text="测试结果:", font=("Microsoft YaHei", 10, "bold")).pack(anchor=tk.W, pady=(10, 2))
        self.output = scrolledtext.ScrolledText(
            main, height=15, font=("Consolas", 10),
            wrap=tk.WORD, bg="#1e1e2e", fg="#cdd6f4",
        )
        self.output.pack(fill=tk.BOTH, expand=True)

    def _log(self, text: str):
        self.output.insert(tk.END, text + "\n")
        self.output.see(tk.END)

    def _set_buttons_state(self, state):
        for btn in [self.btn1, self.btn2, self.btn3, self.btn4]:
            btn.config(state=state)

    def _send_request(self, payload: dict, label: str):
        """Send a request in background thread."""
        self._set_buttons_state(tk.DISABLED)
        self.output.delete("1.0", tk.END)
        self._log(f"=== {label} ===")
        self._log(f"Payload:\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n")
        self._log("发送中...\n")

        def _run():
            api_url = self.settings.get("api_url", "").strip()
            api_key = self.settings.get("api_key", "").strip()
            proxies = get_proxies(self.settings)
            url = f"{api_url.rstrip('/')}/chat/completions"

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "text/event-stream",
            }

            try:
                resp = requests.post(
                    url, headers=headers, json=payload,
                    timeout=60, stream=True, proxies=proxies,
                )
                self.after(0, lambda: self._log(f"HTTP Status: {resp.status_code}"))
                self.after(0, lambda: self._log(f"Content-Type: {resp.headers.get('Content-Type', 'N/A')}"))

                if resp.status_code == 200:
                    # Read stream — force UTF-8 to prevent Chinese garbled text
                    resp.encoding = "utf-8"
                    full = ""
                    for line in resp.iter_lines(decode_unicode=True):
                        if not line:
                            continue
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                                choices = chunk.get("choices", [])
                                if choices:
                                    delta = choices[0].get("delta", {})
                                    c = delta.get("content", "")
                                    if c:
                                        full += c
                            except json.JSONDecodeError:
                                pass
                    self.after(0, lambda: self._log(f"\n✅ 成功！回复:\n{full}"))
                else:
                    # Read error body
                    try:
                        body = resp.content.decode("utf-8", errors="replace")[:2000]
                    except Exception:
                        body = "(无法读取)"

                    # Also try reading streamed error
                    if not body.strip():
                        parts = []
                        try:
                            for chunk in resp.iter_lines(decode_unicode=True):
                                if chunk:
                                    parts.append(chunk)
                        except Exception:
                            pass
                        body = "\n".join(parts) if parts else "(空响应体)"

                    self.after(0, lambda: self._log(f"\n❌ 失败 (HTTP {resp.status_code})"))
                    self.after(0, lambda: self._log(f"响应体:\n{body}"))
                    self.after(0, lambda: self._log(f"\n响应头:\n{json.dumps(dict(resp.headers), indent=2)}"))

            except Exception as e:
                self.after(0, lambda: self._log(f"\n❌ 连接错误: {e}"))

            self.after(0, lambda: self._set_buttons_state(tk.NORMAL))

        threading.Thread(target=_run, daemon=True).start()

    def _test_simple(self):
        """Test 1: Simple string content (same as model test)."""
        models = self.settings.get("models", [])
        selected = self.settings.get("selected_model", models[0] if models else "")
        payload = {
            "model": selected,
            "messages": [{"role": "user", "content": "你好，请回复OK"}],
            "max_tokens": 50,
            "stream": True,
        }
        self._send_request(payload, "测试1: 简单文本 (content=string)")

    def _test_array_text(self):
        """Test 2: Array content with text only (no image)."""
        models = self.settings.get("models", [])
        selected = self.settings.get("selected_model", models[0] if models else "")
        payload = {
            "model": selected,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "你好，请回复OK"},
                ],
            }],
            "max_tokens": 50,
            "stream": True,
        }
        self._send_request(payload, "测试2: Content数组格式(纯文本, 无图片)")

    def _test_array_image(self):
        """Test 3: Array content with text + image_url."""
        img_url = self.img_url_var.get().strip()
        if not img_url:
            messagebox.showwarning("提示", "请填写图片URL", parent=self)
            return
        models = self.settings.get("models", [])
        selected = self.settings.get("selected_model", models[0] if models else "")
        payload = {
            "model": selected,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "请简要描述这张图片"},
                    {"type": "image_url", "image_url": {"url": img_url, "detail": "auto"}},
                ],
            }],
            "max_tokens": 200,
            "stream": True,
        }
        self._send_request(payload, "测试3: Content数组格式(文本+图片URL)")

    def _test_custom(self):
        """Test 4: Custom payload."""
        raw = self.payload_text.get("1.0", tk.END).strip()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as e:
            messagebox.showerror("JSON错误", f"Payload格式错误:\n{e}", parent=self)
            return
        self._send_request(payload, "测试4: 自定义 Payload")
