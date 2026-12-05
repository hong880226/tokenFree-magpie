#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
freepi token 有效性校验
用法:
    python freepi_check.py                 # 读取同目录 freepi-token.txt
    python freepi_check.py <token>         # 直接传入
    python freepi_check.py --file x.txt    # 指定文件

检查项:
    1. 格式清洗: 去掉引号/空白/Bearer 前缀, 报告是否被清洗过
    2. JWT 结构: 解出 iss / aud / exp / handle / user_id / sid
    3. GET /me           (纯 Bearer, 插件就是这么调的)
    4. GET /me           (附加 x-client-version / x-session-id, 模拟插件 loader)
    5. GET /v1/models    (附 x-client-version)
"""

import base64
import json
import os
import ssl
import sys
import urllib.error
import urllib.request

BASE = "https://api.freepi.ai"
CLIENT_VERSION = "0.6.16"
UA = "free-pi-cli/0.6.30"


def ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


CTX = ctx()
INSECURE = os.environ.get("FREEPI_INSECURE") == "1"


def request(method, path, token, extra=None, timeout=15):
    headers = {"authorization": "Bearer " + token, "user-agent": UA}
    if extra:
        headers.update(extra)
    req = urllib.request.Request(BASE + path, headers=headers, method=method)
    contexts = [CTX] + ([ssl._create_unverified_context()] if INSECURE else [])
    last = None
    for c in contexts:
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=c) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")
        except ssl.SSLError as e:
            last = e
            continue
        except Exception as e:
            return 0, str(e)
    return 0, "SSL: %s" % last


def clean(raw):
    s = raw.strip().strip('\ufeff')
    changed = []
    if s != raw:
        changed.append("首尾空白/BOM")
    for q in ('"', "'"):
        if s.startswith(q) and s.endswith(q):
            s = s[1:-1]
            changed.append("外层引号")
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
        changed.append("Bearer 前缀")
    if s != raw.strip().strip('\ufeff'):
        pass
    return s, changed


def claims(token):
    out = {}
    try:
        p = token.split(".")[1]
        p += "=" * (-len(p) % 4)
        out = json.loads(base64.urlsafe_b64decode(p).decode("utf-8"))
    except Exception as e:
        out = {"_error": str(e)}
    return out


def main():
    args = sys.argv[1:]
    raw = None
    if args and args[0] == "--file":
        raw = open(args[1], encoding="utf-8").read()
    elif args:
        raw = args[0]
    else:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "freepi-token.txt")
        if not os.path.exists(path):
            print("找不到 freepi-token.txt，请传 token 或 --file")
            return 2
        raw = open(path, encoding="utf-8").read()

    token, changed = clean(raw)
    print("=" * 60)
    print("1) 格式检查")
    print("   长度: %d" % len(token))
    print("   段数: %d (正常 JWT 为 3)" % len(token.split(".")))
    print("   以 eyJ 开头: %s" % token.startswith("eyJ"))
    print("   清洗项: %s" % (", ".join(changed) if changed else "无"))
    if not token.startswith("eyJ") or len(token.split(".")) != 3:
        print("   !! 这串不是有效 JWT, 插件的前缀校验会直接失败")
        return 1

    info = claims(token)
    print()
    print("2) JWT claims")
    for k in ("iss", "aud", "sub", "sid", "handle", "user_id", "exp", "iat"):
        if k in info:
            v = info[k]
            if k in ("exp", "iat") and isinstance(v, (int, float)):
                import time as _t
                v = "%s (%s)" % (v, _t.strftime("%Y-%m-%d %H:%M:%S", _t.localtime(v)))
            print("   %-8s %s" % (k, v))

    tests = [
        ("3) GET /me (纯 Bearer, 插件实际调用)", "GET", "/me", None),
        ("4) GET /me (+ x-client-version / x-session-id)", "GET", "/me",
         {"x-client-version": CLIENT_VERSION, "x-session-id": str(info.get("sid", ""))}),
        ("5) GET /v1/models (+ x-client-version)", "GET", "/v1/models",
         {"x-client-version": CLIENT_VERSION}),
    ]
    ok_me = None
    for title, m, path, extra in tests:
        st, body = request(m, path, token, extra)
        print()
        print(title)
        print("   HTTP %s" % st)
        print("   " + body[:400].replace("\n", " "))
        if path == "/me" and extra is None:
            ok_me = st

    print()
    print("=" * 60)
    if ok_me == 200:
        print("结论: token 有效 (GET /me 返回 200)。插件仍报错 -> 问题在插件侧或粘贴内容。")
    elif ok_me == 401:
        print("结论: token 被服务端拒绝 (401)，可能已过期/被吊销，重新跑 freepi_login.py。")
    elif ok_me == 403:
        print("结论: 403，通常是区域限制或风控，不是格式问题。")
    else:
        print("结论: 未拿到明确结果，看上面每项的 HTTP 状态。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
