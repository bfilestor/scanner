"""OpenAI API client: model testing and image analysis with streaming + proxy support."""

import base64
import json
import logging
import mimetypes
import os
import requests

# ---- Logging setup ----
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scanner.log")

logger = logging.getLogger("scanner")
logger.setLevel(logging.DEBUG)

# File handler — detailed debug log
fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
logger.addHandler(fh)

# Console handler — also print to terminal
ch = logging.StreamHandler()
ch.setLevel(logging.DEBUG)
ch.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"
))
logger.addHandler(ch)


def _headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/event-stream",
    }


def _read_error_body(resp) -> str:
    """Read error body from a streaming response (resp.text may be empty with stream=True)."""
    try:
        body = resp.content.decode("utf-8", errors="replace")[:1000]
        if body:
            return body
        # If content is empty, try to read from the stream
        parts = []
        for chunk in resp.iter_content(chunk_size=4096, decode_unicode=True):
            parts.append(str(chunk))
            if len("\n".join(parts)) > 1000:
                break
        return "".join(parts)[:1000] if parts else "(empty response body)"
    except Exception as e:
        return f"(failed to read body: {e})"


def _read_stream(resp, on_progress=None) -> str:
    """Read an SSE streaming response and assemble the full content."""
    # Force UTF-8 encoding to prevent Chinese garbled text
    resp.encoding = "utf-8"
    full_content = ""
    chunk_count = 0
    for line in resp.iter_lines(decode_unicode=True):
        if not line:
            continue
        if line.startswith("data: "):
            data_str = line[6:]
            if data_str.strip() == "[DONE]":
                logger.debug("Stream: received [DONE]")
                break
            try:
                chunk = json.loads(data_str)
                choices = chunk.get("choices", [])
                if choices:
                    delta = choices[0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        full_content += content
                        chunk_count += 1
                        if on_progress and chunk_count % 3 == 0:
                            on_progress(f"📥 接收数据中... 已接收 {len(full_content)} 字符")
            except json.JSONDecodeError:
                logger.warning(f"Stream: failed to parse chunk: {data_str[:200]}")
                continue
    logger.debug(f"Stream: assembled content length = {len(full_content)}")
    return full_content


def test_model(api_url: str, api_key: str, model: str, proxies: dict | None = None) -> tuple[bool, str]:
    """
    Test if the model is accessible by sending a simple prompt.
    Returns (success: bool, message: str).
    """
    url = f"{api_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello, reply with 'OK' only."}],
        "max_tokens": 10,
        "stream": True,
    }
    logger.info(f"=== TEST MODEL ===")
    logger.info(f"URL: {url}")
    logger.info(f"Model: {model}")
    logger.info(f"Proxies: {proxies}")
    logger.debug(f"Payload: {json.dumps(payload, ensure_ascii=False, indent=2)}")

    try:
        resp = requests.post(
            url, headers=_headers(api_key), json=payload,
            timeout=30, stream=True, proxies=proxies,
        )
        logger.info(f"Response status: {resp.status_code}")
        if resp.status_code == 200:
            reply = _read_stream(resp)
            logger.info(f"Test model reply: {reply}")
            return True, f"模型可用！回复: {reply}"
        else:
            body = _read_error_body(resp)
            logger.error(f"Test model FAILED: {body}")
            return False, f"请求失败 (HTTP {resp.status_code}): {body}"
    except requests.RequestException as e:
        logger.error(f"Test model connection error: {e}")
        return False, f"连接错误: {e}"


def _encode_image_to_base64(filepath: str) -> tuple[str, str]:
    """Read a local image file and return (base64_data, mime_type)."""
    mime, _ = mimetypes.guess_type(filepath)
    if not mime:
        mime = "image/png"
    with open(filepath, "rb") as f:
        data = base64.b64encode(f.read()).decode("utf-8")
    logger.debug(f"Encoded image: {filepath}, mime={mime}, base64_len={len(data)}")
    return data, mime


def _download_image_to_base64(url: str, proxies: dict | None = None) -> tuple[str, str]:
    """Download an image from URL and return (base64_data, mime_type)."""
    logger.info(f"Downloading image from URL: {url}")
    resp = requests.get(url, timeout=30, proxies=proxies, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    resp.raise_for_status()

    # Determine MIME type from Content-Type header or URL
    content_type = resp.headers.get("Content-Type", "")
    if "image/" in content_type:
        mime = content_type.split(";")[0].strip()
    else:
        mime, _ = mimetypes.guess_type(url)
        if not mime:
            mime = "image/png"

    data = base64.b64encode(resp.content).decode("utf-8")
    logger.info(f"Downloaded image: mime={mime}, size={len(resp.content)} bytes, base64_len={len(data)}")
    return data, mime


def analyze_image(
    api_url: str,
    api_key: str,
    model: str,
    image_source: str,
    template: str | None = None,
    proxies: dict | None = None,
    on_progress: callable = None,
) -> tuple[bool, str]:
    """
    Analyze an image using OpenAI vision API with streaming.
    image_source: local file path OR a URL string.
    template: optional JSON template string to guide the output.
    proxies: optional requests-compatible proxies dict.
    Returns (success: bool, result_text: str).
    """
    url = f"{api_url.rstrip('/')}/chat/completions"

    logger.info(f"=== ANALYZE IMAGE ===")
    logger.info(f"URL: {url}")
    logger.info(f"Model: {model}")
    logger.info(f"Image source: {image_source[:100]}")
    logger.info(f"Proxies: {proxies}")
    logger.info(f"Template: {template[:200] if template else '(none)'}")

    # Build the prompt
    prompt_parts = ["请分析这张图片，返回 JSON 格式的解析结果。"]
    if template and template.strip():
        prompt_parts.append(f"请严格按照以下JSON模板的结构和字段格式返回结果:\n```json\n{template}\n```")
        prompt_parts.append("重要说明：模板中数组内的元素仅为格式示例，实际返回时请根据图片内容返回检查结果中完整的所有项目，不要遗漏任何一项检查结果。")
    prompt_parts.append("只返回JSON数据，不要包含其他文字说明。请确保返回的JSON中所有中文字符正确显示，不要使用Unicode转义序列。")
    prompt_text = "\n".join(prompt_parts)

    logger.debug(f"Prompt text:\n{prompt_text}")

    # Build image content — always convert to base64 (API proxies often reject external URLs)
    try:
        if image_source.startswith(("http://", "https://")):
            if on_progress:
                on_progress("📥 正在下载图片...")
            b64_data, mime = _download_image_to_base64(image_source, proxies=proxies)
            image_content = {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{mime};base64,{b64_data}",
                    "detail": "auto",
                },
            }
            logger.info(f"Image type: URL → downloaded → base64 ({mime})")
        elif os.path.isfile(image_source):
            if on_progress:
                on_progress("📂 正在读取本地图片...")
            b64_data, mime = _encode_image_to_base64(image_source)
            image_content = {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{mime};base64,{b64_data}",
                    "detail": "auto",
                },
            }
            logger.info(f"Image type: local file (base64, {mime})")
        else:
            logger.error(f"Invalid image source: {image_source}")
            return False, f"无法识别的图片来源: {image_source}"
    except requests.RequestException as e:
        logger.error(f"Failed to download image: {e}")
        return False, f"图片下载失败: {e}"

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    image_content,
                ],
            }
        ],
        "max_tokens": 4096,
        "stream": True,
    }

    # Log payload without the full base64 data for readability
    payload_log = json.loads(json.dumps(payload))
    for msg in payload_log.get("messages", []):
        content = msg.get("content", [])
        if isinstance(content, list):
            for item in content:
                if item.get("type") == "image_url":
                    img_url = item.get("image_url", {}).get("url", "")
                    if img_url.startswith("data:"):
                        item["image_url"]["url"] = img_url[:60] + f"...(truncated, total {len(img_url)} chars)"
    logger.debug(f"Payload (image truncated):\n{json.dumps(payload_log, ensure_ascii=False, indent=2)}")

    try:
        if on_progress:
            on_progress("🚀 正在发送请求到AI模型...")
        logger.info("Sending POST request...")
        resp = requests.post(
            url, headers=_headers(api_key), json=payload,
            timeout=120, stream=True, proxies=proxies,
        )
        logger.info(f"Response status: {resp.status_code}")
        logger.debug(f"Response headers: {dict(resp.headers)}")

        if resp.status_code == 200:
            if on_progress:
                on_progress("📥 AI 正在分析图片，接收数据中...")
            reply = _read_stream(resp, on_progress=on_progress)
            logger.info(f"Analysis reply (first 500 chars): {reply[:500]}")
            if on_progress:
                on_progress("🔄 正在解析返回的JSON数据...")
            # Try to extract JSON from markdown code block if present
            cleaned = _extract_json(reply)
            return True, cleaned
        else:
            body = _read_error_body(resp)
            logger.error(f"Analysis FAILED!\nHTTP {resp.status_code}\nResponse body:\n{body}")
            return False, f"请求失败 (HTTP {resp.status_code}): {body}"
    except requests.RequestException as e:
        logger.error(f"Analysis connection error: {e}")
        return False, f"连接错误: {e}"


def _extract_json(text: str) -> str:
    """Extract JSON from a markdown code block if present, otherwise return as-is."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first line (```json) and last line (```)
        start = 1
        end = len(lines)
        for i in range(len(lines) - 1, 0, -1):
            if lines[i].strip() == "```":
                end = i
                break
        text = "\n".join(lines[start:end]).strip()
    # Validate it's valid JSON and pretty-print
    try:
        parsed = json.loads(text)
        return json.dumps(parsed, indent=4, ensure_ascii=False)
    except json.JSONDecodeError:
        return text
