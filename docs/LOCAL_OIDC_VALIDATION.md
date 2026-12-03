# NAccount 3.4.0 本地 OIDC 回归

日期：2026-12-03（Asia/Shanghai）。仅本机合成配置与测试账号，不连接生产、真实邮件或外部登录。

## 固定输入与边界

- 主仓库：`8dc2fc4b6af55586abdcf90a5398b865d08fb8d0`，`.sba/manifest.json` 为 `3.4.0`。
- 独立定制仓库：`naccount/main`，HEAD `65030facd9ce3406adb1992f5584188225146ba6`。
- 官方 `main`：`290efee29e4ff7329804530c61880c9c5d36e7fb`，保持不变。
- 原补丁栈：17 patches，generation
  `3693fdd8e3e6ec8eb0961d58de41388a97c6d0b62574a3a64ac1e4fb6080c827`。
- `docs/VALIDATION.md` 是 2026-10 的初始历史记录，不代表本次 3.4.0 验收。

## 可复跑入口

从主仓库执行：

```powershell
python scripts/validate_local_oidc.py --label baseline
python scripts/validate_local_oidc.py --label candidate
python -m unittest discover -s tests -v
powershell.exe -NoProfile -File ./naccount.ps1 verify --catalog-only
```

`baseline` 使用当前定制 HEAD 的已提交 server 加新增 EasyEmail 回归测试；
`candidate` 额外覆盖明确列出的工作区 handler 和 discovery 测试。不安装或升级依赖。
`baseline` 是工作方式标签，不会回退历史提交；提交修复后，重跑使用新的 HEAD，
原始失败基线仍以本文件列出的旧 HEAD 与保留回执为准。
需要本机现有 `melody-auth/server/node_modules`，不使用任何生产凭据。
每次在 `C:/Users/Public/nas_home/AI/GameEditor/linshi/na340-<label>-*` 创建独立副本。
使用已提交模板中的默认测试配置、内存 SQLite、mock KV/session/fetch 和新生成的测试 RSA。
不复制原工作区 `.env`、PEM、运行数据或环境凭据。Node preload 禁止 socket/TLS/UDP 出站，
原测试 setup 替换 fetch；guard 检查失败则不运行 Vitest。回执含实际命令、cwd、退出码、
耗时、覆盖文件摘要与测试数，测试签名材料只留在可丢弃临时副本，不打印。

## 修复与功能覆盖

Discovery 原本仅声明 `client_secret_basic`，但现有 SPA 授权码与 refresh 路径不要求
client secret。新增合成用例确认兑换成功而 metadata 断言失败；最小修复只补充 `none` 声明。
S2S Basic 认证、PKCE、consent、MFA、账号活动状态和撤销校验未改变。

新增 6 项 EasyEmail 形状的本地用例，覆盖 discovery、标准 authorize、已登记回调、
无 secret 的 S256 兑换、userinfo、refresh、撤销、SSO 恢复、登出 state 回传、
未登记登出返回的既有 fallback，以及停用测试账号后拒绝恢复。
同批包含既有 OAuth、discovery、hosted-login、session/request-latency 与 logout 回归。
测试直接调用真实 Hono 路由，但 session 大部分为内存替身，不是浏览器全流程验收。

首次有效基线 164 项中 162 通过、2 失败：一项是 discovery 缺失 `none`，
另一项为新增夹具误将 refresh 响应当作轮换 refresh token，已按真实契约修正。
更早一次 runner 因 `NODE_OPTIONS` Windows 反斜杠解析报 `MODULE_NOT_FOUND`，
未启动测试，现使用正斜杠。失败回执保留，不以最终结果覆盖。

## 实测结果与回执

| 实际命令 | 退出码 | 结果 |
| --- | --- | --- |
| `powershell.exe -NoProfile -File ./naccount.ps1 verify`（改动前） | 0 | 原 17 patches、基线与定制 HEAD 一致 |
| `python scripts/validate_local_oidc.py --label baseline`（首次） | 1 | preload 路径错误，未运行用例 |
| 同一 baseline 命令（修正路径后） | 1 | 164 项，162 通过、2 失败；`tsc --noEmit` 为 0 |
| `python scripts/validate_local_oidc.py --label candidate` | 0 | 164/164，0 skip；网络 guard、`tsc --noEmit` 均为 0 |
| `python -m unittest discover -s tests -v` | 0 | 120/120，326.444 秒 |
| `powershell.exe -NoProfile -File ./naccount.ps1 verify --catalog-only`（改动后） | 0 | 原 catalog 保持有效，不覆盖工作区改动 |

证据均位于 `C:/Users/Public/nas_home/AI/GameEditor/linshi/`：

- `na340-baseline-lz_g6wtd/receipt.json`：首次启动失败。
- `na340-baseline-afu3q3hi/receipt.json`、`focused.json`：有效基线与断言失败。
- `na340-candidate-tboixw24/receipt.json`、`focused.json`、`typecheck.log`：最终候选。
  `receipt.json` 保存展开后的 Node/Vitest/TypeScript 实际命令与精确 cwd。
- `na340-root-20261203/unittest.log`、`exit-code.txt`：主仓库回归。

主仓库测试内部的 Git commit/rebase 操作只作用于 `linshi` 下新建测试仓库，
不涉及主仓库或独立 `melody-auth` 定制历史。

## 提交与真实环境待办

首次本地验证阶段未提交或导出补丁；用户随后明确授权仅本轮已验改动的提交推送。
提交前重新核对上述回执的 9 个文件摘要，全部一致，未发现额外工作区改动。

- 定制本地提交：`30d233813fadcd59dcd895be8c519e1ae0c96f55`，父提交为原
  `65030facd9ce3406adb1992f5584188225146ba6`；分支仅为 `naccount/main`，
  trailer 为 `NAccount-Patch-Topic: user-portal`。
- 原入口 `naccount.ps1 export`、`naccount.ps1 verify` 均退出 0。新 generation 为
  `4af2ff7570d01a4829b9bba9b7221c72a3963b636c9e29f7328fe32d401d6558`，共 18 patches。
  原 17 项补丁逐字节一致；官方 `main` 保持原基线。没有手改生成物。
- handler 与新增测试的提交 blob 摘要和原回执一致；既有 `other.test.ts` 在提交时由
  Git 将 CRLF 规范化为 LF，仅换行不同。为绑定精确提交态，另以 `30d2338` 归档、
  `OVERLAY=[]`（无工作区文件覆盖）执行同一 runner，164/164、网络 guard 和 TypeScript
  均退出 0。回执为 `linshi/na340-candidate-p7ykrrhx/receipt.json`。
  实际调用为：

  ```powershell
  python -u -c "import runpy,sys; m=runpy.run_path('scripts/validate_local_oidc.py'); m['main'].__globals__['OVERLAY']=[]; sys.argv=['scripts/validate_local_oidc.py','--label','candidate']; sys.exit(m['main']())"
  ```

- 导出后主仓库完整测试再次 120/120，通过退出码 0；回执和日志位于
  `linshi/na340-push-dlb50za6/tests.json`、`unittest.log`。
- GitHub 目标为 `aiaimimi0920/NAccount`。本次读回 `main` 的 `protected=false`、
  rulesets 为空；旧主干 `8dc2fc4` 的 CI run `46617438895` 中 Windows 通过、
  Melody Auth 作业失败，因此采用普通分支/PR 交付，不把本地通过当作 CI 已通过。
  不修改 CI、保护规则或部署入口；最终推送 SHA 与新 CI 状态以独立远端回执为准。
- 定制仓只本地提交，绝不向 Melody Auth 上游推送。主仓只纳入本轮文档、测试入口、
  current 和完整新 generation，不纳入 `melody-auth` 源目录/gitlink、测试密钥或临时产物。

没有读取生产登记，无法确认实际 EasyEmail client ID/type、回调与登出返回。
没有验证 EasyEmail BFF/Cookie、真实浏览器刷新与退出、邮件/MFA 投递、外部 IdP、
Cloudflare/D1/KV、PostgreSQL、正式构建发布或现有线上版本。
合成登记和本地测试通过不解除这些真实环境待办。
