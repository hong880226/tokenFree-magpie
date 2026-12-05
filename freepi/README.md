# freepi for magpie

把 FreePI（[freepi.ai](https://freepi.ai)）账号的每日免费额度，变成 magpie / OpenCode 里可以直接用的模型提供商。不需要部署 Worker，不需要转 API，token 直连 `api.freepi.ai`。

本目录包含两部分：

| 路径 | 作用 | 是否必需 |
|---|---|---|
| [`magpie_plugin/`](./magpie_plugin) | magpie / OpenCode 的 provider 插件，装在 magpie 里 | 是 |
| `freepi_login.py` | 免安装 CLI 的登录取 token 脚本（只用 Python 标准库） | 可选 |
| `freepi_check.py` | token 有效性校验脚本 | 可选 |

插件本身支持三种登录方式，其中「Sign in with email (browser)」不需要这两个脚本；它们只是给不想装 magpie、或者想在终端里单独取 token 的场景准备的。

---

## 快速开始（magpie）

```sh
# 1. 安装插件（把 /path/to/freepi/magpie_plugin 换成实际路径）
magpie plugin add /path/to/freepi/magpie_plugin

# 2. 登录（选 "Sign in with email (browser)"）
magpie plugin login freepi

# 3. 验证
magpie provider test freepi
```

Docker 部署的 magpie 见 [magpie_plugin/README.md](./magpie_plugin/README.md#安装)，那里有 `docker cp` 的完整命令。

> `magpie plugin add github:...` 不支持带子目录。要么用本地路径，要么在仓库根目录放转发用的 `package.json` 后执行 `magpie plugin add github:hong880226/tokenFree-magpie`，细节见插件 README 的「方式三」。

---

## 用 Python 脚本取 token（可选）

适用于：magpie 装在别处、想手动管理 token、或需要一次性检查账号状态。

```sh
# 登录，浏览器里用邮箱确认，token 落到 freepi-token.txt
python freepi_login.py

# 校验 token 是否有效（会打印 iss/exp/handle 和 GET /me 的状态）
python freepi_check.py
```

也可以直接传 token：

```sh
python freepi_check.py "eyJhbGciOi..."
```

`freepi_check.py` 的输出分五段：格式检查、JWT claims、`GET /me`（纯 Bearer）、`GET /me`（带 `x-client-version` / `x-session-id`）、`GET /v1/models`。最后一行给结论——如果 `/me` 是 200 而插件仍报错，问题就在插件侧，不在 token。

### 脚本依赖

只用 Python 3.8+ 标准库，不需要 `pip install`。

如果遇到 `CERTIFICATE_VERIFY_FAILED`：

```sh
python -m pip install -U certifi                  # 优先
set FREEPI_INSECURE=1 && python freepi_login.py   # 兜底（仅排障用）
```

Windows 上如果 Python 的 CA 库过旧，也可以直接用 PowerShell 走系统证书链。

---

## 登录原理

FreePI 网页端用 Clerk 做认证（`accounts.freepi.ai`，邮箱 OTP，密码功能关闭），但 API 只提供两条入口：

- `POST /auth/github/device` —— GitHub 设备码
- `POST /auth/connect/start` —— 浏览器确认流

`/auth/email/*`、`/auth/otp/*` 全部 404，所以邮箱账号不能走「插件里输邮箱收验证码」这条路，只能走浏览器确认流：

```text
POST /auth/connect/start   → session_id / poll_secret / confirm_code / connect_url
浏览器打开链接，用邮箱登录并确认代码
POST /auth/consent         → {"ok":true}
POST /auth/connect/poll    → {"token":"<90 天 JWT>"}
```

这就是 `freepi_login.py` 和插件里 email 登录方法做的事。

---

## 常见问题

**`403 Forbidden` + `Cf-Mitigated: challenge`**
访问的是 `accounts.freepi.ai`（Clerk 账户门户），被 Cloudflare 人机验证拦了。它没有业务 API，不要拿它验证 token。正确的接口是 `api.freepi.ai`。

**`401 unauthorized`**
token 过期或被吊销。token 有效期 90 天，重跑 `freepi_login.py` 或插件里重新登录。

**`region_unavailable`**
账号所在区域不可用，这个无法绕过。

**插件报 `Paste the free-pi CLI's JWT (starts with eyJ). [received: ...]`**
方括号里是 magpie 实际传给插件的参数形状。正常应是 `["key"]` 或 `["value"]`；如果是别的，说明 magpie 版本换了传参方式，把这段贴给插件作者即可。

---

## 安全提示

- token 等同于账号凭证，`freepi-token.txt` 不要提交到 git、不要贴到公开群。
- 脚本只走官方接口，不修改任何服务端数据；但使用第三方客户端可能触碰 FreePI 服务条款，账号存在被限流的风险。
- 建议用测试账号验证流程，确认稳定后再换主账号。

## License

MIT
