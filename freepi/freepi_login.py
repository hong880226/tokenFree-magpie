#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
freepi 免安装登录取 token
复现 free-pi-cli 的 connect 授权流，只依赖 Python 标准库。

用法：
    python freepi_login.py

流程：
    1. 向 api.freepi.ai 申请一个登录会话，拿到 connect_url
    2. 脚本自动打开浏览器（打不开就手动复制打印出来的链接）
    3. 用你的邮箱登录并确认页面上的 code
    4. 脚本自动轮询，拿到 JWT 并保存为 freepi-token.txt
"""

import base64
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import webbrowser

BASE = "https://api.freepi.ai"
CONSENT_VERSION = "4"
CLI_VERSION = "0.6.30"
OUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "freepi-token.txt")


def ssl_context():
    """优先使用 certifi 的 CA 包，避免 Windows 上 Python 自带的根证书过期。"""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


CTX = ssl_context()
INSECURE = os.environ.get("FREEPI_INSECURE") == "1"


def call(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        headers={
            "content-type": "application/json",
            "user-agent": "free-pi-cli/%s" % CLI_VERSION,
            "x-freepi-signin-exp": "1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, json.loads(body or "{}")
    except ssl.SSLError as e:
        if INSECURE:
            ctx = ssl._create_unverified_context()
            try:
                with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                    return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
            except Exception as e2:
                return 0, {"error": str(e2)}
        return 0, {"error": "SSL: %s" % e, "hint": "系统时间/杀毒软件HTTPS扫描/certifi 过旧，可 pip install -U certifi 或设 FREEPI_INSECURE=1"}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body)
        except Exception:
            pass
        return e.code, body
    except Exception as e:  # 网络异常
        return 0, {"error": str(e)}


def decode_payload(token):
    try:
        p = token.split(".")[1]
        p += "=" * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p).decode("utf-8"))
    except Exception:
        return {}


def main():
    print("[1/4] 申请登录会话 ...")
    status, start = call(
        "/auth/connect/start",
        {
            "consent_version": CONSENT_VERSION,
            "client": {
                "os": "windows" if os.name == "nt" else "linux",
                "cli_version": CLI_VERSION,
            },
        },
    )
    if status != 200 or "connect_url" not in start:
        print("申请失败：HTTP %s %s" % (status, start))
        print("可能是区域限制（region_unavailable）或接口变更，可先重试一次。")
        return 1

    sid = start["session_id"]
    secret = start.get("poll_secret")
    url = start["connect_url"]
    code = start.get("confirm_code", "")
    interval = start.get("interval", 2)
    expires_in = start.get("expires_in", 1800)

    print("[2/4] 请在浏览器中用邮箱登录并确认：")
    print("      链接: %s" % url)
    if code:
        print("      确认码: %s" % code)
    print("      会话有效期 %d 秒" % expires_in)

    try:
        webbrowser.open(url)
    except Exception:
        pass

    print("[3/4] 提交同意记录 ...")
    call("/auth/consent", {"session_id": sid, "consent_version": CONSENT_VERSION})

    print("[4/4] 等待授权完成（不要关闭本窗口）...")
    deadline = time.time() + expires_in
    token = None
    while time.time() < deadline:
        status, body = call(
            "/auth/connect/poll",
            {
                "session_id": sid,
                "poll_secret": secret,
                "timezone": "Asia/Shanghai",
                "locale": "zh-CN",
            },
        )
        if isinstance(body, dict) and body.get("token"):
            token = body["token"]
            break
        if status not in (200, 429, 500, 502, 503, 504) and status != 0:
            print("轮询失败：HTTP %s %s" % (status, body))
            return 1
        time.sleep(max(interval, 2))

    if not token:
        print("超时，未拿到 token。重新运行本脚本即可（会话只有 30 分钟）。")
        return 1

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write(token)

    info = decode_payload(token)
    exp = info.get("exp")
    print()
    print("登录成功，token 已保存到: %s" % OUT_FILE)
    print("token 前 40 位: %s..." % token[:40])
    if exp:
        print("过期时间: %s" % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(exp)))
    print("aud: %s" % info.get("aud"))
    print()
    print("把 freepi-token.txt 里的整串内容粘贴到 magpie 的 FreePi token 输入框。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
