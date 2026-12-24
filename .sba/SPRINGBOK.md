# SpringBok 联合部署接入

## 3.10.0 接入步骤

依据 SpringBok `90e346cf` 的 SBA v3 pipeline、检查点和结果合同。保留 `naccount-cloudflare`、Windows 2025 / PowerShell 5.1 / Python 3.12 / Node 22、资源声明 v2 和已有修复白名单。以下是**上线前提**，不是线上已完成的操作。

1. **审阅并锁定候选。** `python -B .sba/preflight.py --describe` 输出必须等于 `manifest.pipeline`。`lockDigest` 为当前 `stack.lock.json` 的 SHA-256（锁定源树与两套 npm 锁）；工具链、非秘密参数、入口与制品格式按 `preflight.pipeline` 计算。变更输入时重新审阅摘要，破坏制品兼容性时同时升模块版本；不要手改补丁生成物。控制面先切换支持 pipeline、检查点和阶段诊断的固定执行器。不要改现有实例的 runtime 或 declaration。
2. **登记预检。** 在默认分支启用 `.github/workflows/sba-preflight.yml`。核对 `aiaimimi0920/NAccount`、真实 repositoryId、workflowId 和 `git rev-parse <approved-sha>:.github/workflows/sba-preflight.yml` 得到的 Git blob SHA，在 `SBA_PREFLIGHT_POLICY` 的 `required` 或覆盖目标环境的 `selected` 中登记。保护不可移动的轻量标签 `sba-preflight-<40位提交SHA>`，只在该标签触发 `workflow_dispatch`。必须是同仓同提交、24 小时内首轮成功；普通 CI、重跑、过期证明不算。工作流仅需 contents:read，无 OIDC、生产凭据或桶权限。
3. **发布不可变制品。** 运维侧独立受信发布器从已核准的运行取得唯一原始文件 `module-auth-worker`（不是 zip），核验来源、大小和 SHA-256。由受信侧根据已核准的 `{repository,repositoryId,sourceSha,workflowId,workflowBlobSha,runId,pipeline}` 调用 SpringBok `sdk/builds.mjs` 的 `publishBuild(SBA_BUILDS, identity, {'auth-worker': bytes})`，其中 bytes 是 Uint8Array。不得从候选自报内容推导批准身份或授予候选写桶权限。无索引或无预检必须阻断。
4. **选择全量或差异计划。** 首次接入、首发、域名切换和无业务绑定时需要完整制品。共享控制面若只有 EasyProxy 专用 `SBA_ENGINE`，不能用它判断 NAccount，也不要为此关闭其他应用的绑定；先提供按仓库隔离的适配器或使用独立无绑定环境。差异适配器必须实查该实例版本、绑定、兼容性及完整字节，旧版本没有可验证索引时返回未命中。平台独立复核计划；应用只执行已批准的 `skip`，不自行推测命中。
5. **核验回执。** 执行器只下发未跳过的 `SBA_BUILD_DIR/module-auth-worker`。制品为按键排序、无空白的 ASCII JSON，值为标准 Base64；包含一个 `naccount-auth.mjs` 和入口尾注列出的静态文件。按 `auth_artifact.py` 原样重建，拒绝额外模块、越界路径、链接、截断和大小或摘要差异。发布采用 `no_bundle`，Wrangler dry-run 输出须与批准脚本逐字节一致。跳过上传时在写前从 Cloudflare 单模块响应与公开静态文件重建，核对运行配置和活动版本；所有路径在发布后再查。需要 Worker 设置、版本、域名、脚本、D1 和 KV 的相应读取权限。读取失败或内容不一致即停止，不能转为覆盖发布。

### 写入边界与恢复

正式发布依次为 D1/KV 准备、认证上传（可跳过）、需要更新的后台回调、后台发布设置检查点。每段开始和完成均等待 `SBA_CHECKPOINT_DIR` 的对应空文件确认；序号连续，资源摘要仅基于迁移名称、系统键名集合或 Worker 版本与资源身份，不包含键值、用户数据或导出。检查点仅记录写入进度，不代替数据保全、域名、绑定和线上字节核验。写前失败可核对 `cloud-writes-not-started`；写入可能发生后失败为 `unknown`，保留已确认意图、备份和原任务，人工对账。没有实现写锁转交，不声明 `recover`，也不自动回滚或重复提交。

正式计划默认返回脱敏阶段耗时和失败分类。仅在 `plan-applied`、`modules-verified` 以及更新时的 `backup-created`、`data-preserved` 等核验全部通过后返回 `deployed-unverified`。随后核对平台任务与独立 `verify`，再单独验收真实登录、邮件及回调。

### 本地验证（无云端写入）

在仓库根运行 `python -m unittest discover -s tests -v`、`node .sba/tests/account_entry.test.mjs` 和 `node ../SpringBok/pages/check-example.mjs .`。对已提交的干净候选，可用下列 PowerShell 命令在无部署凭据的固定工具链下构建与检查；本地通过不是 GitHub 预检证明或真实 R2、Cloudflare 验收。

```powershell
$dir = Join-Path 'C:/Users/Public/nas_home/AI/GameEditor/linshi' ('na-check-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $dir | Out-Null
python -B -s .sba/preflight.py --source-sha (git rev-parse HEAD) --output (Join-Path $dir 'module-auth-worker')
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
node .sba/tests/springbok_contract.mjs ../SpringBok $dir
```

## 历史接入记录

3.5.0 正式域名切换请先读 [同实例迁移与验收](README.md#350在原实例切换正式域名)。以下历史记录中的硬性地址、资源与版本仅对应各自当时的实例；不要将其当成当前生产配置。

## NACCOUNT-SBA-V3-S02：SpringBok OPT-01～OPT-08（`d591242`）契约对齐（2026-11-22）

对照新版 SpringBok `main`（`d591242a9046e1583c29bce82b521acd3d83bea1`，含 `OPT-01`～`OPT-08` 及 `OPT-AUDIT-01`）完成 NAccount `.sba/` 全量复核与 `3.3.1` 适配：

1. **保持不变的平台刚性不变式**：
   - `.sba/deployment.json` 与 `manifest.runtime` 保持零改动：`SpringBok/cloud/service-repair.mjs` 要求 `canonicalSba(application.declaration)` 与原实例完全一致，`service-instance.mjs` 要求同实例 `update` 的 `runtime`、公开配置结构、`resources` 与 `targets` 不变；NAccount 使用 Cloudflare 原生邮件绑定（`secretNames: []`），不声明强制非空的 `applicationSecrets`。
   - 执行器版本兼容门控：SpringBok 当前最新执行器标签仍为 `sba-executor-de26192f0be5c1f4df23e82e3ac3104ab59bcf30`（其 `validateResult` 使用严格字段白名单，尚未放行 `OPT-05` 的 `diagnostics` 与 `checks[].durationMs`）。因此 `springbok.py` 默认输出同时兼容 `sba-executor-de26192f` 与 `d591242`；结构化 `diagnostics` 通过 `--diagnostics` 或 `NACCOUNT_SBA_DIAGNOSTICS=1` 按需启用，待 SpringBok 发布并切换新 `sba-executor-<sha>` 标签后可改为默认输出。
2. **本次完成的 `.sba/` 调整**：
   - `cloudflare.py`：支持 `DELETE` 2xx 空正文返回、无显式分页参数 `GET` 列表的 `result_info` 有界自动分页（上限 20 页 / 1,000 条，超限或不一致失败关闭）及 `CloudApiError` 脱敏状态码/数字错误码提取。
   - `lifecycle.py`：`GET /d1/database/{id}` 在带正文 HTTP `404` 下核验 Cloudflare `7404` 错误码后才判定数据库不存在；`preview` 源实例清单兼容只读 `email-routing` 项，副本及清理清单继续拒绝。
   - `manifest.json`（`3.3.1`）与 `repair.py`：补齐三项修复的 `fromActions`，并将 `admin-publish` 的 `fromErrorCodes` 扩展覆盖 `WRANGLER_DEPLOY_*` 与 `WRANGLER_SECRET_EXIT_NONZERO` 精确诊断码，确保后台发布阶段 Wrangler 失败可在 SpringBok 控制面正常匹配“仅补发后台”修复。
   - `diagnostics.py` 与 `springbok.py`：新增 `result_diagnostics()`，按 `OPT-05` 规范生成不含任何原始日志或秘密的 `failedStep`、`providerStatus`、`providerCode` 与 `durationMs`。

## NACCOUNT-SBA-V3-S01：自动资源与预升级生命周期（实现与本地验证完成）

2026-10-08，负责人主 AI，基线 `06fdb8b99e5941a6b899bdc76991beedefc5087a`，
分支 `feat/sba-v3-lifecycle`。用户批准适配 SBA v3，并允许删除无保留要求的测试实例后
重新部署；具体删除清单仍按环境规则等待明确“同意”。不要求旧协议兼容。
范围：manifest v3 / declaration v2、deploy/update/verify/preview/destroy-preview，
应用自有快照、迁移与副作用隔离、精确清单清理及相关测试；固定 GitHub 版本后由
SpringBok 云端执行，不把本地发布当作云执行验收。源账户数据不上传公共日志或制品。
证据：`linshi/naccount-sba-v3-20261008/`。无真实验收前不称部署完成；不修改上游锁定版本。

最终标准 unittest 65/65、上游补丁锁校验、diff-check、actionlint 与 Gitleaks 通过。
SpringBok main `d9b18ef066b767880ab81d691ec01ff4da63ad6e` 的实际 manifest/declaration、
automaticConfiguration、previewInventory、request/result 合同及应用 context 校验通过。
无凭据双端 npm ci、typecheck、build、Wrangler dry-run 通过；最终 bundle 在本地 workerd
运行隔离探针，两端均拦截外发、出站计数为零。Windows 绝对 scriptPath 加载曾报运行器
internal error；传入同一 bundle 原文后通过，未修改 bundle。不能据此宣称线上业务验收。
已补新建/preview 的 Worker 和域名占用预检及构建期间工具摘要漂移拒绝；预检不是供应商
原子 create-only，仍要求执行窗口无外部同名资源写入。源码交付的精确 PR/main 回执另记。
下一停点：正常 PR 审阅、CI、合并与 main 复核；取得具体删除“同意”和有效 SpringBok
管理授权后，再由云端固定版本执行 NAccount 重建及业务验收，不重放旧 unknown 任务。

## DC-03-B：自助部署表单声明（2026-10-07）

主 AI；基线 `f0bba49`，分支 `feat/dc-03-b-deployment-form`。用户要求完成 SpringBok
连接、资源、配置和执行全流程，本项只添加 `.sba/deployment.json` 公开表单及测试。
由应用拥有字段定义，不在平台写死 NAccount 配置。对应 SpringBok declaration v1，
manifest v2 保持不变。表单从固定 GitHub SHA 读取，只有字段声明，没有可执行表达式。

新实例须选择专用的已有 D1/KV、填写两个不同 HTTPS 自定义域名和 Worker 名称。
Cloudflare 账号及 D1 名称/ID、KV ID 由平台资源登记注入；管理员客户端 ID 留空，
由应用实际数据库读取，不猜测。默认 Cloudflare 邮件，需要填写已验证发信地址。
表单不接受 Resend 等其他供应商 secret；使用旧 CLI 的相应配置不受影响。
不添加 R2，因为本应用不消费它。不给现有生产资源预填默认值，避免误操作。

本项不部署 NAccount、不修改现有 D1/KV/Worker/密钥，不重新执行首次部署、不改变
旧 unknown 回执。新增表单不构成应用升级；已有实例不能通过该首次部署表单更新。

验证：标准 unittest 52/52，通过 SpringBok 实际 deploymentDeclaration 跨仓库校验；
没有云凭据或云写入，证据 `linshi/naccount-dc-03-b-20261007/`。

## SBA-05-S08：Windows 无 RTK 的构建入口修复（2026-10-07）

负责人主 AI；基线 `661eb3505f573bb55cae63c57e2a10952b454bac`。真实 SpringBok
task `sba-20261007-naccount-36bca24` / run `37597856049` 已读源码并消费许可，
返回 `unknown/NACCOUNT_EXECUTION_FAILED`；Actions success 仅证明制品已上传。
新鲜目标资源检查仍无 Worker、业务表和 KV keys，但旧回执没有阶段，不能据此
将旧任务改称未执行或自动重放。隔离 exact-SHA checkout、无凭据并模拟无 RTK，
锁定上游初始化和 prepare 成功，首个裸 `npm ci` 启动复现 `WinError 2`。

范围仅为无 RTK 时精确解析 PATH 可执行路径、固定阶段/写入边界结果、runner 临时
目录及回归和无凭据 Windows CI。不改应用上游、目标资源、密钥、迁移或云发布逻辑。
首次可能云写入之后一律保留 unknown；阶段缺失也 unknown，绝不输出原异常/secret。
源码交付与真实部署分开；旧任务恢复需独立管理员批准与副作用核验，不使用 unstarted
恢复，不 rerun、不清 DO/D1/KV。证据 `linshi/springbok-sba-05-s07-20261007/`，
本项新验证另放 `linshi/naccount-sba-05-s08-20261007/`。

本地完整标准发现 47/47 通过，真实 Windows npm version smoke 在禁用 RTK 包装时通过；
fixed checksum actionlint 1.7.12 通过（未额外运行 ShellCheck/Pyflakes），未使用部署凭据或
写入 Cloudflare。阶段回归覆盖 build 前失败无云调用、首次可能写入后仍 unknown、
未知阶段默认 unknown 和异常 secret 不进结果。hosted CI、精确源码交付及真实发布另记回执。

任务 `SBA-03`，负责人主 AI，2026-10-06 开始。范围为 `.sba` 统一入口、测试及说明，
不改上游源码，不提前执行实际云端写入。用户已授权通过云端 SpringBok 从 GitHub
部署 NAccount；本地只开发、测试并推送，不直接发布本地工作区。

采用 SpringBok `docs/sba-contract.md` 定义的 manifest v2。保留 `deploy.ps1` 原有
plan/prepare/build/bootstrap-keys/publish CLI，统一入口为 `springbok.ps1`。
统一入口接收 `-RequestPath` 和 `-ResultPath`，不接收任意 shell 字符串。

应用负责：重建锁定上游、构建 server、首次密钥初始化、迁移前备份、迁移、发布，
然后从实际 D1 中取得唯一的管理后台客户端，追加所需回调，构建和发布 admin。
S2S secret 仅在当前进程环境中传递，禁止写入配置、结果和共享日志。
update 不初始化或轮换签名密钥；资源 ID 从同一环境配置复用，不创建/删除数据库。

资源准备仍在实际发布前核实：Cloudflare account、既有或明确创建的 D1/KV、两个
独立自定义域名、邮件提供方与 secret。平台不替应用推断这些字段。
configuration 沿用 `environments/cloudflare.example.json` 的公开结构，不接受示例 ID。
干净 GitHub checkout 可由 `Stack.initialize()` 重建锁定的 melody-auth；GitHub runner
设置 `NACCOUNT_TEMP` 指向 `RUNNER_TEMP`，不依赖开发者 C 盘路径。

所有动作先核对源码 SHA 与 manifest 身份，只有 `SBA_EXECUTE=1` 才允许 deploy/update。
外部发布过程中失败报告 unknown（可能已部分写入），不自动重试。verify 只验证
OIDC/JWKS 与后台 HTTP 就绪，不冒充注册、邮件和数据保留的完整联合业务验收。
部署成功返回 deployed-unverified；真实业务验收由后续 SBA-05/SBA-08 完成。

原 v1 manifest 的字段不会被静默重新解释；只使用旧 CLI 的调用方不受影响，
读取 manifest 的调用方必须支持 v2 或明确拒绝。测试执行 `python -m unittest discover -s tests -v`。

## 本次证据与剩余范围

- 标准测试入口已执行：40 项通过（219 秒，包含未修改的补丁栈回归）。随后新增公开
  配置拒绝用例并补齐凭据前置检查，当前 `.sba/tests` 28 项再次全部通过；不重复运行
  未改变的完整上游 Git 场景。PowerShell 语法解析、`git diff --check` 通过。
- 当前 manifest 已通过 SpringBok main 的 `validateManifest`，标识
  `naccount-cloudflare`、应用版本 `1.0.0`。这是跨仓库契约检查，不是实际发布。
- 本子项为 `SBA-03-S01`（应用统一入口）；后续 `SBA-03-S02` 从推送后的干净 GitHub
  checkout 重建/构建，`SBA-04` 接入云端任务和 GitHub runner。不从本地开发目录发布。
- Cloudflare 只读盘点未发现 NAccount 的 D1/KV；未找到已提供的 Resend/SMTP 凭据。
  已请求确认域名和邮件发送配置；本项未创建云资源、数据库行、密钥或部署。

## 后续资源与邮件核查（2026-10-06）

- `SBA-03-S01` 已通过 NAccount PR #1 正常合并；main 为
  `f7194d268ff91a3579c7ae60cd79aece46aff717`。仓库 Actions workflow 数为 0，
  仅记录实际本地检查，不声称远端 CI 通过。Checks API 的现有 PAT 返回 403，
  未扩大权限，合并使用正常 SHA 绑定接口，未绕过保护。
- 用户随后确认采用 `auth.aiaimimi.com` 与 `accounts-admin.aiaimimi.com`，授权使用
  已提供的 Cloudflare 密钥开通所需服务，不购买或升级套餐。
- 独立创建 D1 `naccount-production`：`05aef985-6154-4fcb-9fa7-a8a91d235597`；
  KV `naccount-production-kv`：`7d38e86188f44943b12be684549b3d9c`。未删除其他资源，
  未写业务表或初始化密钥。这些持久资源 ID 在后续更新中必须复用。
- 从 GitHub 干净检出上述 main 到 `linshi/naccount-sba-03-github-f7194d2`，
  `scripts/stack.py init` 成功，锁定上游与重建 head 均为
  `290efee29e4ff7329804530c61880c9c5d36e7fb`。没有用本地开发源码冒充 GitHub 来源。
- 已联网核实 Cloudflare 官方 Email Service 与 pricing：任意收件人发送要求
  Workers Paid，含每月 3,000 封，超额按官方价格收费；只发往已验证地址的免费转发
  不能替代产品邮件。账户订阅 API 已确认现有 Workers Paid，无需新购买。
- Email Sending API 已核实 `tx-mail.aiaimimi.com` 为 enabled，ID
  `ca904a03977844dcb4f81cff7e73fad1`；优先复用现有发信域，不覆盖其 DNS 配置。
  尚未执行发信测试，不将 enabled 当作已送达证据。
- 当前领取 `SBA-03-S02` 的 Cloudflare 邮件适配，负责人主 AI：在应用补丁栈增加
  email binding provider，并由 `.sba` 生成绑定配置，不在线上应用放账户管理 token。
  完成后重新从 GitHub 固定版本构建，再通过 SpringBok 执行实际发布。

官方依据（本轮 HTTP 200）：
- <https://developers.cloudflare.com/email-service/index.md>
- <https://developers.cloudflare.com/email-service/platform/pricing/index.md>
- <https://developers.cloudflare.com/email-service/get-started/send-emails/index.md>
- <https://developers.cloudflare.com/api/resources/email_sending/index.md>

## SBA-03-S02 邮件适配验证

- Cloudflare 原生邮件 provider 已进入独立上游补丁提交
  `67c0882f81bb25cd2cfb8ff18dca25a83506b36f`，topic 为 `cloudflare-email`。
  已通过 `stack.py export` 和 `verify`，主仓库只保存补丁、bundle 和锁定信息。
- 当时的 `.sba/environments/cloudflare.production.json` 保存的是早期环境，非当前 SpringBok 生产实例；3.5.0 已移除此可执行快照。当前资源身份只取自实例 `service-state.configuration`。
  应用通过 `CLOUDFLARE_EMAIL` binding 发信，限制为指定发件地址。
  manifest 仅要求部署所需 `CLOUDFLARE_API_TOKEN`，不再要求未使用的 Resend 密钥。
- 隔离源码中的 TypeScript 类型检查及邮件 provider 的 3 项 Vitest 测试通过；
  `.sba/tests` 29 项通过，源码 `git diff --check` 通过。错误或缺少 messageId 不报发送成功。
  新生成的 patch 被作为文件整体检查时，空白上下文标记有两处 trailing whitespace
  提示；这是 Git patch 格式的上下文空行，不手工修改生成文件。
- 生产配置的 server 构建及 Wrangler dry-run 通过，回执位于
  `linshi/naccount-release-950sc394/release.json`，源码 head 为上述补丁提交，
  `state=built`、`cloudWrites=false`。这只是本地构建检查，不是 GitHub 正式部署。
- 待本子项合并后，从新的 GitHub 固定 SHA 重建；后续由云端 SpringBok 发起
  GitHub runner 执行实际发布。邮件送达、注册、登录和后台授权仍待 SBA-05 验收。

DC-04 对接补充：声明 targets 明确两个 Worker 与两个域名，使平台能够持久占用目标，
阻止切换环境标识后把同一目标再当首次部署。仅表单元数据，不改执行脚本。
