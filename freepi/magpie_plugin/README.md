# freepi — FreePI provider plugin for magpie / OpenCode

把 FreePI（[freepi.ai](https://freepi.ai)）账号的每日免费额度，变成 magpie / OpenCode 里可用的模型提供商。没有 Cloudflare Worker，没有中间层，token 直连 `api.freepi.ai/v1`。

本插件处理了上游的三道门：**广告预热**（`ads_required` 403）、**session 槽位**（`concurrent_session` 409/429）、**单账号并发**（`concurrent` 429）。详见下方[能力表](#能力表)。

- 仓库：<https://github.com/hong880226/tokenFree-magpie>
- 本目录：`freepi/magpie_plugin`
- 配套脚本（可选）：[`../freepi_login.py`](../freepi_login.py)、[`../freepi_check.py`](../freepi_check.py)

---

## 安装

### 方式一：本地目录（推荐，最稳）

```sh
git clone https://github.com/hong880226/tokenFree-magpie.git
cd tokenFree-magpie

magpie plugin add "$(pwd)/freepi/magpie_plugin"
magpie plugin login freepi
magpie provider test freepi
```

### 方式二：Docker 部署的 magpie

容器里的 magpie 看不到宿主机的路径，需要先把目录复制进去（下面假设容器名是 `magpie`、家目录是 `/config`）：

```sh
# 1. 复制插件目录进容器
docker cp freepi/magpie_plugin magpie:/config/magpie_plugin

# 2. 注册插件
docker exec magpie magpie plugin add /config/magpie_plugin

# 3. 登录（交互式，需要 -it）
docker exec -it magpie magpie plugin login freepi

# 4. 验证
docker exec magpie magpie provider test freepi
```

先确认容器家目录，如果不是 `/config` 就把上面路径换掉：

```sh
docker exec magpie sh -lc 'echo $HOME'
```

插件安装后的实际位置通常在 `$HOME/.magpie/plugins/freepi` 或 `/config/magpie/plugins/freepi`，可以用 `docker exec magpie magpie plugin list` 核对。

### 方式三：GitHub 直装（需要根目录 shim）

**不能**这样装：

```sh
# ✗ bun 的 github: 只认 用户/仓库[#ref]，不支持子目录
magpie plugin add github:hong880226/tokenFree-magpie/freepi/magpie_plugin
# → GET .../repos/hong880226/tokenFree-magpie/freepi/magpie_plugin/tarball/ - 404
```

原因是 `github:` 规范只有 `github:user/repo[#branch|tag|commit]`，路径段会被当成仓库名。想让直装可用，在**仓库根目录**放一个转发的 `package.json`（内容见仓库根目录 `package.json`，`main` 指向 `./freepi/magpie_plugin/index.mjs`），然后：

```sh
magpie plugin add github:hong880226/tokenFree-magpie
```

bun 会打包整个仓库，`files` 白名单只保留插件文件，magpie 按 `main` 加载入口。如果 magpie 版本要求插件入口必须在包根目录，这条路仍会失败，那就改用方式一/二，或者把插件拆成独立仓库：

```sh
magpie plugin add github:hong880226/freepi-magpie-plugin
```

### 方式四：OpenCode

在 `opencode.json` 里：

```json
{ "plugin": { "freepi": "/absolute/path/to/freepi/magpie_plugin" } }
```

或用 git 地址（同样受子目录支持限制）：

```json
{ "plugin": { "freepi": "github:hong880226/tokenFree-magpie" } }
```

---

## 登录

插件提供三种方式，按你的账号类型选：

### 1. Sign in with email (browser) — 邮箱注册账号用这个

```sh
magpie plugin login freepi
# 选择：Sign in with email (browser)
```

插件会生成一个 `https://freepi.ai/connect#t=...` 链接和 6 位确认码。用**你自己的浏览器**打开链接，用注册 FreePI 的邮箱登录（收验证码），确认页面上的代码。之后插件自动完成轮询，账号直接出现在列表里，**不需要回填任何东西**。

- 会话 30 分钟有效，超时重来一次即可。
- Docker 部署时链接不会自动弹出，复制到本机浏览器打开。
- 这是邮箱账号唯一可用的方式。

### 2. Sign in with GitHub (device code) — GitHub 注册账号用这个

```sh
magpie plugin login freepi
# 选择：Sign in with GitHub (device code)
```

插件申请 GitHub 设备码，打开 `github.com/login/device` 并显示代码，授权后自动完成。GitHub 页面通常会预填代码；如果输入框是空的（例如你中途去登录 GitHub 又跳回来），手动输入 magpie 显示的代码再 Continue。

> 注意：GitHub 身份和邮箱身份是**两个不同的配额池**。用邮箱注册的账号不要点这个，否则会多出一个空账号。

### 3. FreePI token (paste) — 手动粘贴

手里已经有 JWT 时用这个：

```sh
magpie plugin login freepi
# 选择：FreePI token (paste the free-pi CLI's JWT)
```

粘贴纯 JWT 即可（`eyJ...` 开头，206 字符左右）。插件会自动清洗掉 `Bearer ` 前缀、引号、`FREEPI_TOKEN=` 前缀和多余空白，然后调用 `GET /me` 校验，通过才保存，账号名取 `/me` 返回的 `handle`。

没有 token 的话，用 [../freepi_login.py](../freepi_login.py) 取一个，或者用仓库 README 里的 curl 流程。

---

## 验证

```sh
magpie provider test freepi
# ✓ chat · glm-5.3-flash

magpie quota
# FreePI · 剩余额度 / 总额度，及 UTC 重置时间
```

也可以脱离 magpie 单独验：

```sh
python ../freepi_check.py
```

---

## 能力表

| 上游拦截 | 含义 | 插件的处理 |
|---|---|---|
| `ads_required` 403 | 账号必须先产生一次广告曝光才能对话 | 每个进程首次请求前 `GET /ads/next` → `POST /ads/impression`；被拦时重新预热并重试一次 |
| `concurrent_session` 409/429 | 账号的 4 个 CLI session 槽位被占（30 分钟自动释放） | `POST /session/reset` + 按 250/600/1200/2400ms 退避重试 |
| `concurrent` 429 | 同一账号同时只能有一个请求 | 登录第二个账号，由 magpie 的故障转移接管 |

> 广告预热和重试共用同一个 `sessionId`，每轮生成新的 `turnId`——两者不一致会被上游判成「这一轮没看广告」。

---

## 模型

模型列表来自 `GET /client-version`（无需鉴权），名称里带用量倍率，例如：

| 模型 | 倍率 | 说明 |
|---|---|---|
| `solar-pro-4` | ~0.6x | 最便宜 |
| `deepseek-v4-flash` | 1x | 日常默认 |
| `glm-5.3-flash` | ~1.5x | 均衡 |
| `gpt-6-luna` | ~2x | |
| `deepseek-v4-pro` | ~18x | 贵 |
| `gpt-6.1-sol-flex` | ~41x | 最贵 |

`/client-version` 读失败时回退到内置静态列表，不会因为网络抖动导致模型列表为空。

---

## 配额卡

`usage` 钩子从 `GET /me` 读取真实额度，magpie 的配额卡显示：剩余 / 总额度、重置时间。

现行 `/me` 主要返回美元口径（`remaining_usd_today` / `cap_usd_today`），部分账号返回 credits 口径（`allowance_credits` / `remaining_credits_today`），插件两者都兼容，优先 credits，缺失时回退美元。

---

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `Paste the free-pi CLI's JWT (starts with eyJ). [received: ...]` | 没取到粘贴值。方括号里是 magpie 传进来的参数形状 | 正常应为 `["key"]` / `["value"]`；若不是，说明 magpie 版本改了传参，请带上这段提 issue |
| `Token rejected by api.freepi.ai (HTTP 401)` | token 过期（90 天）或被吊销 | 重新登录 |
| `Cannot reach api.freepi.ai` | 网络/DNS/代理 | 容器内 `curl https://api.freepi.ai/me` 自检 |
| `403` 且响应含 `Just a moment...` | 访问的是 `accounts.freepi.ai`，被 Cloudflare 挑战 | 不要用该域名，业务接口是 `api.freepi.ai` |
| `ads_required` 反复出现 | 广告预热失败 | 检查是否被代理拦截 `trygravity.` 的像素请求 |
| `concurrent_session` 持续 | 4 个槽位都被别的客户端占着 | 等 30 分钟，或手动 `POST /session/reset` |
| 模型列表为空 | `/client-version` 失败 | 检查网络，插件会回退静态列表 |

容器内自检：

```sh
docker exec magpie sh -lc 'curl -s -o /dev/null -w "%{http_code}\n" https://api.freepi.ai/me'
```

返回 401 说明网络通、只差 token；返回 000 是网络问题。

---

## 目录结构

```
freepi/
├── README.md              # 目录总览（本文件的上一级）
├── freepi_login.py        # 登录取 token（可选）
├── freepi_check.py        # token 校验（可选）
└── magpie_plugin/
    ├── index.mjs          # 插件实现
    ├── package.json
    ├── README.md          # 本文件
    └── LICENSE
```

## 开发

```sh
node --check index.mjs          # 语法检查
magpie plugin add .             # 本地加载
magpie provider test freepi     # 端到端验证
```

改动 `index.mjs` 后需要重启 magpie 或重新 `plugin add` 才会生效。

## License

MIT
