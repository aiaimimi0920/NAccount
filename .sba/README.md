# Cloudflare 部署与更新

## 3.13.3：修复保持登录的恢复与续期

按同 SHA 预检更新原实例，不新增迁移，不变更域名、资源或既有密钥。核验备份、迁移账本、数据保全及双 Worker；独立验证后，在同一浏览器检查勾选登录后关闭重开和切换应用不会重置到期时间，API Key 仅恢复只读身份，退出或撤销后不可恢复。旧版已丢失的持久登录需重新勾选登录，不自动提升普通会话。

## 3.13.2：30 天可选保持登录

同 SHA 预检后更新原实例，保留域名、资源和既有密钥。备份并核对迁移账本后应用 `0061_naccount_api_key_remember.sql`，仅为短期 API Key 登录授权码增加 `rememberMe` 标记，不回填现有记录。登录页所有常规方式（含 API Key）共用可选勾选；API Key 本身不保存，勾选时只签发最长 30 天且受密钥失效/到期约束的 refresh 凭据。核验迁移与数据保全，再通过隔离制品验证常规登录和 API Key 的选择/未选择、刷新与撤销行为；生产真实登录仍需另行验收。

## 3.13.1：Loom 直连绑定复核

按相同 SHA 预检更新原实例。仅正式认证域、用户入口、Worker 和数据库名称全部匹配时，在备份及迁移核验之后、发布认证模块之前，校验 Loom SPA 的回调并为其登记可申请的 `loom.bind`，不写用户同意。首次配置生成独立 `orchestrator-loom-service`，仅授权 `loom.enroll.consume`、`loom.binding.status`；后续只核对，拒绝自动恢复撤权或轮换密钥。若创建中断，必须人工对账，不能重放。仅经受信管理进程将此专用客户端凭据交给 Orch 的 SpringBok 密钥配置，不使用管理员客户端。新直连写入固定消费者，旧票据失效；既有设备须重新直连。预览、域名和资源声明不变。

## 3.13.0：个人登录密钥增量授权

同 SHA 预检后更新原实例，保持域名、资源和密钥不变。取得备份及恢复点后执行 0060，仅替换 `naccount_key_changed` 审计触发器，既有密钥和授权不回填。核对迁移账本、数据保全、制品及独立验证；再以本人常规会话验收 [Orchestrator 登录诊断与追加授权](../docs/API_KEYS.md)。不得用个人密钥自行扩权或跳过 MFA。

## 3.12.3：通行密钥提示和账号快捷操作

按同 SHA 预检更新原实例，保留域名、D1、KV 和现有密钥。备份并取得恢复点后应用 0059，仅为未删除的通行密钥创建按用户查询的索引，不修改账号或凭据记录。核验迁移账本、数据保全与发布制品，独立验证后检查已设置账号不再收到设置提示，快捷入口仍然可用。

## 3.12.2：GitHub 绑定限流处理

按同 SHA 预检更新原实例，无新增迁移，保留 D1、KV、域名和现有 OAuth 凭据。GitHub 限流时显示可重试时间，在有效的已验证会话中允许用户重新发起一次授权，不重放旧授权码。发布前用正式制品验证限流、成功绑定、拒绝重定向及重复回调；独立验证不代替真实用户授权。

## 3.12.1：修复 Google 和 GitHub 绑定回调

按同 SHA 预检更新原实例，无新增迁移或凭据变更。认证 Worker 在请求第三方接口时显式禁止跟随重定向，避免运行时在出站前拒绝请求。用正式制品在隔离环境验证两家平台的成功回调、重定向拒绝和重复回调拒绝；真实绑定需用户重新授权。

## 3.12.0：分步登录、通行密钥与邮箱验证

按同 SHA 预检流程更新原实例，不新增迁移，不变更存储、域名或 OAuth 凭据。发布前后核对认证 Worker 现有 Google 和 GitHub 绑定，避免用普通变量覆盖已有的同名秘密。独立验证后检查登录方式、邮箱表单和语言切换。开关与验证范围见[交互登录默认值](#交互登录默认值)和[用户中心](../docs/USER_CENTER.md)。

## 3.11.2：用户中心与登录加载优化

按同 SHA 预检流程更新原实例，不新增迁移，保留原域名、存储和密钥。独立验证两个 Worker 后，检查登录表单按需加载、应用目录首屏和长列表翻页。详见[用户中心](../docs/USER_CENTER.md)。

## 3.11.1：修复个人密钥的邮箱二次验证

按同 SHA 预检流程更新原实例，不新增迁移，不改账号验证标记或系统密钥。已有密码并已启用邮箱 MFA 的账号，创建、轮换、重新启用时须验证当前密码和本次邮箱验证码；无密码账号仍要求已验证邮箱。验收时核对验证码送达、一次性签发及密钥登录。

## 3.11.0：个人 API 密钥

按下方同 SHA 预检流程更新原实例，保持资源、域名和系统密钥不变。备份后应用 0058：只新增个人密钥、一次性证明、授权码、活动表及配套索引和触发器，不回填或修改既有账号。发布前检查迁移结构和撤销触发器；后续更新保全密钥与活动，短期证明和授权码不参与行保全。预览在副本核验后、发布前清除这四张表的记录，不影响源库。不要通过降级数据库回滚。使用与业务验收见[个人 API 密钥](../docs/API_KEYS.md)。

## 3.10.0：SpringBok 正式发布使用预检制品

原实例走 `update`，不换运行环境、资源声明、域名、D1、KV 或签名密钥。先按 [SpringBok 接入步骤](SPRINGBOK.md#3100-接入步骤) 核对执行器、预检策略和私有制品库；尚未接入时不要提交生产计划。下文旧版本关于执行器兼容、默认诊断和构建方式的说明仅为历史记录。

- 认证 Worker 和 Vite 静态资源共用一个 `auth-worker` 制品，按精确字节发布。差异计划只能跳过这次认证上传，不能跳过备份、迁移、身份核对、后台发布和最终读回。
- 后台的 `NEXT_PUBLIC_CLIENT_ID` 等必须来自实例。预检仅构建验证后台，不分发测试后台；正式流程读取 D1 中唯一的真实客户端后再构建。管理员密码、S2S 密钥、KV 和数据库快照均不进入制品。
- `verify`、`preview`、`destroy-preview`、定向 `repair` 不接受 `executionPlan`。预演仍使用隔离入口和独立状态。本地 `deploy.ps1` 命令不替代 SpringBok 的批准计划。`deployed-unverified` 不表示登录、邮件或第三方回调已通过真人验收。

## 3.8.0：Loom 绑定状态 S2S 对账与 Orchestrator 公开 SPA 客户端

原实例使用常规 `update`，不改动 `.sba/deployment.json`、`manifest.runtime`、域名、Worker 名、D1、KV 或签名密钥。固定构建新增 `0056_naccount_loom_binding_status.sql`：

1. 注册受限 S2S scope `loom.binding.status`，供受控 Orchestrator 通过 `POST /api/loom/v1/bindings/status`（`loom.binding.status.v1`，30 秒新鲜窗口）只读复核已登记 Loom 的 `{active | denied | revoked}` 状态与软删除账号一致性，不暴露公钥或令牌。
2. 声明式幂等注册 `Orchestrator Hub (SPA)` 公开客户端（`clientId = orchestrator-hub-spa`，`type = spa`，授予 `openid` 与 `profile` scope，精确回调 `https://orch.yamiyu.com/auth/callback`），原数据库全部既有记录由 `snapshot_witness` / `prove_rows` 保全核对，克隆预演继续由 `isolate_apps` 自动停用非后台客户端。

## 3.7.0：0055 与可选的跨应用退出

原实例使用常规 `update`，先备份并核对迁移账本，迁移后与发布后分别核验保全。
不再声明 3.6.1 的一次性只读修复，也不追认此前的历史保全。固定构建必须包含
`0055_naccount_account_security.sql`。迁移新增活动、复核和注销参与表、触发器及两列绑定上下文；
完整对账时读回所需列、索引和触发器。旧版进行中的绑定需重新发起。克隆预演清理来源浏览器会话、
绑定请求、复核证明和通知任务，移除目标登记；安全活动随原数据核对。禁止用历史 repair 应用该迁移。

可选 `vars.NACCOUNT_BACKCHANNEL_LOGOUT` 是管理员维护的非秘密列表，默认缺省。示例仅说明格式：

```json
[{ "clientId": "rp-client", "uri": "https://app.example.org/oidc/logout" }]
```

最多 64 个唯一 client，须单独核对 client 归属、目标为本环境受控公网域名及应用端接收合同；
不得填写内网、元数据地址或代理转发端点。只允许 HTTPS 域名与简单路径，无端口、凭据、query 或 fragment。
不得把示例作为生产配置。配置变更后旧任务不会改投新地址。实际发送不跟随重定向，单次限时 4 秒，
每个成功写请求最多领取 8 个任务，首次失败后最早 30 秒、再失败最早 300 秒后重试，共最多 3 次；
24 小时后停止投递，启用派发时分批清理。无流量时不会定时补发，不能把入队或 2xx 当成远端会话验收。
日志只报 `BACKCHANNEL_LOGOUT_PENDING`、`BACKCHANNEL_LOGOUT_EXHAUSTED` 或
`BACKCHANNEL_LOGOUT_DISPATCH_FAILED`，不含用户、地址和令牌。详见[应用接入](../docs/PUBLIC_INTEGRATION.md)。

## 3.6.1：核验一次保全未确认的 3.6.0 升级

- `repair/preservation-readonly` 只接受 `NACCOUNT_PRESERVATION_FAILED` 的原 `update`
  `dc-ffddb1705dcb45659f81258cba59d911`（run `48667525767`，固定 3.6.0 SHA）。
  只能从 SpringBok 原实例执行，由平台认证父回执并继承原配置、连接和资源。
- 比较该次核验首尾的 D1 schema/行摘要、三个 KV 密钥摘要、双 Worker 活动版本与域名绑定；
  核对完整迁移账本、`0054` 会话 schema、客户端回调、公开 OIDC/JWKS 与管理入口保护。
  值或配置漂移即失败，不重试。D1 查询只读；不发布 Worker、不跑迁移、不还原或建立生产库，
  不初始化或轮换密钥。仅摘要留在内存，回执不含行内容、密钥或其摘要。
- `read-only-verification` 与 `data-preserved` 只覆盖本次前后两次观测，不证明
  3.6.0 升级前后的历史数据保全。回执另列 `historical-preservation-unconfirmed`；
  原任务仍保留 `unknown`，不改写或重跑。3.6.1 是修复程序版本，不代表重新发布了 Worker。
  修复成功由 SpringBok 按既有回执合同释放执行通道；失败时保留新旧任务与占用，停止并核对。

## 3.6.0 候选：浏览器会话与迁移门禁

- 仅通过 SpringBok `update` 更新原实例，不变更域名、Worker 名、D1、KV、发信配置或密钥。候选
  新增 `0054_naccount_browser_session.sql`，只建会话表及索引，不回填旧账号。功能和回退边界见
  [账号系统对标](../docs/ACCOUNT_SYSTEM_BENCHMARK.md#部署与回退)。
- 更新前从当前 `service-state` 核对原实例、当前任务和资源。以固定 SHA 构建中自带的迁移清单为准：
  构建内必须包含 `0054`，原库的 `d1_migrations` 必须是该清单的非空连续前缀；创建导出及 Time Travel 恢复点后再次核对。
  预演只在独立库写入，并要求复制后的迁移账本与源端匹配。
- 应用迁移后、发布 Worker 前，读回完整迁移账本，并只读检查会话表所需列及索引存在。
  `migration-verified` 不等于用户登录成功。写前不匹配直接终止；迁移已尝试后的异常保留 `unknown`，
  不自动重试或回滚。发布成功后另行执行 SpringBok `verify`，再做真实登录与远端退出验收。

## 3.5.1：恢复一次写入前失败的域名切换

3.5.0 的原 `update`（`dc-3738332138b6419db1868b358c5f31aa`，run `47115160239`）回执为 `failed / NACCOUNT_CONFIGURATION_FAILED`，仅有 `cloud-writes-not-started`。原两个 Worker 的域名绑定 ID 实为 40 位小写十六进制；现在单独接受 32 或 40 位域名绑定 ID，不改变账户、Zone、D1 或 KV 标识规则。原失败回执保留。

- 只从原实例发起 `repair/public-domain-cutover`。由平台重新核验父回执，应用固定父任务、run、两个摘要、父 SHA、完整目标配置摘要和补丁栈；普通 `update`、其他配置错误或已部分发布的现场不能借此重试。仅授予 `CLOUDFLARE_API_TOKEN`，不授予初始化密码。
- 先只读核对两个活动 Worker 的原版本、原精确绑定 ID、D1/KV、后台与门户回调、已应用迁移清单、schema 和三项既有密钥。构建双端并取 D1 导出与 Time Travel 点；再次核对无漂移后，才允许修改门户自身那一项回调和发布到原 Worker。**不执行 `d1 migrations apply`、不重置管理员、不初始化/轮换密钥。**
- 新入口通过匿名检查后才按原 ID 撤下旧域；后台域及其绑定 ID 必须不变。发布后再次核对原数据（唯一预期变化为门户回调）、schema、关键材料及活动绑定，再从修复任务单独发起 `verify`。后台可能返回 `admin-access-gated`：仅表示返回了该后台已知的 Access 登录挑战，**不等于**看到了后台页面或已登录；管理 API 匿名拒绝单独验证。
- 任一写后状态不明，停下对账；不复制账号库、不改 DNS、不重置任务，不自动回滚。回退须从保留的旧版本、当前 Worker/绑定和备份重新立案，协调门户回调与两个 Worker（见下一节）。应用接入合同不因这项编排修复而变化。

## 3.5.0：在原实例切换正式域名

`server.url` 是唯一 issuer；可选的 `server.accountUrl` 是同一个认证 Worker 的另一个受管 domain target，只提供用户入口。该字段省略或 `""` 表示没有品牌域，不得从生产继承到预演。后台 Worker、后台地址和发信域独立于这两个公开入口。接入方使用[新版开发文档](../docs/PUBLIC_INTEGRATION.md)。

1. 只能从 SpringBok 当前 `service-state` 取原实例 `id`、最新 `previousTaskId`、完整配置与 D1/KV 标识；不能使用仓库历史上的 `cloudflare.production.json`，它指向不同资源。记录原 issuer、Worker 版本/域名和公开 JWKS，准备其他登录途径。本版不新增业务表迁移。
2. 平台必须支持**显式的同实例注册 Zone 域名变更与可选 domain target**，才能设置 `domainMigration: true`，用 `domains` 分别选择 `server.url=auth`、`server.accountUrl=account`（`aiaimimi.com` Zone），`values` 与 `resources` 均为空对象。审阅 `plan.operation.domainMigration`，其余账号、连接、两个 Worker、管理域、D1/KV、vars 和秘密均不变。若原认证地址是 `workers.dev`，先核实账号子域和原 Worker 确实启用该地址；它没有自定义域 ID，不交给 DELETE。目标三个地址均须为独立自定义域。旧平台拒绝时停下，不改为首次 deploy、不手调 DNS 绕过平台。生产操作须固定已审 SHA；测试、PR 或计划成功都不是发布回执。
3. `update` 在写入前核对已有绑定，取得 D1 备份、Time Travel 点及三项 KV 密钥的内存摘要。只更新门户自己的精确回调。品牌模式禁止 Wrangler 非交互覆盖别人的 DNS，使用不抢占的域名绑定；新入口通过匿名 HTTPS、discovery、JWKS、静态文件和门户回调核验后，才按原 Worker 的精确绑定 ID 撤下旧域。后台根页面返回 200 或语言跳转仅证实页面可达，另验管理 API 对匿名请求拒绝。
4. 查询原任务认证回执，确认 `backup-created`、`data-preserved` 与 `existing-keys-preserved`，再做独立 `verify` 和产品真实登录。域名传播超时或发布部分完成时保留 `unknown`，不新建任务重试。先读回域名绑定、活动 Worker 版本、门户回调、后台依赖和原任务，再制定获批恢复方案；恢复路由/Worker 时必须同时修正门户回调，**不能**只回滚 Worker、重置原用户或自动还原 D1/KV。

如需在切换前验证打包结果，用合成配置（`server.url`、`server.accountUrl` 均在 `.test` 下）执行 `build --component server` 或 `all`，然后从本仓库根运行 `node .sba/tests/public_bundle_smoke.mjs "<构建打印的 Release 绝对路径>"`。该脚本用锁定的 workerd、临时 D1/KV 和本地签名公钥核对入口、真实静态文件字节、discovery、JWKS 与门户；不需要生产凭据，也不代替线上验收。

## 3.3.1：SpringBok 新版（OPT-01～OPT-08 / `d591242`）契约对齐

- **Cloudflare API 删除空正文与有界分页（对齐 `OPT-04` 与删除核对）**：`cloudflare.py` 的 `cloud_api()` 兼容 Worker/自定义域名 `DELETE` 返回 HTTP `200`/`204` 空正文（以随后的独立读回确认删除），并为无显式 `page=`/`limit=` 的 `GET` 列表响应提供基于 `result_info` 的有界自动分页（最多 20 页 / 1,000 条，页数超限、计数漂移或游标截断一律失败关闭）；新增 `CloudApiError` 在抑制原始响应正文的前提下提取单一数字错误码与 HTTP 状态码。
- **D1 `7404` 缺失判定与源清单只读邮件路由兼容**：`lifecycle.py` 在 `GET /d1/database/{id}` 返回带正文的 HTTP `404` 时要求 Cloudflare 标准 `7404` 错误信封，避免代理或路径错误假阳性判定数据库已删除；`preview` 的 `context.source.resources` 允许携带平台只读 `email-routing` 清单项，可写 `context.resources` 与 `destroy-preview` 仍严格禁止。
- **修复路由精确错误码与 `fromActions` 显式声明**：SpringBok 按精确字符串匹配 `manifest.repairs[].fromErrorCodes`，`3.3.1` 为三项修复显式补齐 `fromActions`，并将 `admin-publish` 的可触发错误码扩展至后台发布阶段实际产出的 Wrangler 诊断码（`NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_*` 及 `WRANGLER_SECRET_EXIT_NONZERO`）；`security-migration` 与 `readiness-only` 的固定历史版本/SHA 边界保持不变。
- **结构化脱敏诊断与执行器兼容门控（对齐 `OPT-05`）**：`diagnostics.py` 与 `springbok.py` 实现无凭据结构化 `diagnostics`（`failedStep`、`providerStatus`、`providerCode`、`durationMs`）。因 SpringBok 当前已打标执行器 `sba-executor-de26192f` 的 `validateResult` 尚未合入 `OPT-05` 可选字段白名单，默认回执暂不附带 `diagnostics`（可通过 `--diagnostics` 或 `NACCOUNT_SBA_DIAGNOSTICS=1` 开启），待 SpringBok 部署并切换至 `>= d591242` 的 `sba-executor-*` 标签后可直接默认开启。`.sba/deployment.json` 与 `manifest.runtime` 保持不变，确保既有实例 `update`/`repair` 的 `canonicalSba` 声明一致性。

## 3.3.0：全栈安全、边缘性能与多端双语升级（NA-17）

- **边缘计算放置与可观测性**：非 preview 部署配置为认证与后台 Worker 开启 Cloudflare Smart Placement（`placement.mode = "smart"`）及脱敏 Workers Observability（`observability.enabled = true`）；`_sbaPreview` 自动剥离两项配置，保持隔离副本最小副作用。
- **D1 保全快照性能与瞬态表隔离**：`snapshot_witness` 从 `OFFSET` 分页升级为基于 `WHERE rowid > ?`（无 rowid 表回退主键游标）的 $O(N)$ 游标分页，消除万级用户表的二次方扫描与超时风险；排除 `naccount_security_request`、`naccount_security_limit`、`naccount_otp_use`、`naccount_link_request` 四张短期瞬态表，并在 `preview` 结束校验源库时容忍构建期间线上正常新增行（`exact=False`），避免高并发登录误报 `unknown`。
- **后台多语言回调与新增迁移 0051**：`admin_locales` 白名单纳入 `zh`（`en` / `fr` / `zh`），与 `admin-panel` 新增简体中文路由一致；新增 SQLite 迁移 `0051_naccount_optimization.sql`（瞬态表清理索引与应用目录 `isPublic`/`homepageUrl`/`description` 列）；去重 `d1_query`、`temporary_secret` 并消除 `springbok.py` 重复调用 `portal.configure`。
- 本版定制 HEAD 为 `13e7943505c59898ebb49495ea342fe9985902d1`，generation `4f5b4874a029faf51cb5054866b5fdc37700b1a5fdfe5b0149ad914ef37217d8`（15 patches）；上线升级需执行 D1 备份并应用 `0051` 迁移。

## 3.2.8：统一托管登录与请求等待优化

新增供接入应用使用的 `/login`，复用完整 authorize/PKCE/SSO/MFA/consent 流程，旧
OIDC authorize 保持兼容。无会话时同请求渲染；签发 Access/ID Token 时仅在当前请求
复用签名材料，公私钥并行读取；JWKS 并行读取，默认字体不依赖远端 stylesheet。
修复带查询参数的回调与 state 编码、独立认证页语言回退，不增加跨请求权限缓存。
本版不新增迁移、不改变 provider、账号、密钥、域名或数据资源。用户已授权通过
SpringBok 原实例 update；代码发布、实际更新及独立验证分别记录于实施计划 NA-16。

## 3.2.7：全界面 Neuro 主题

在已上线 3.2.6 的首屏合并读取和请求取消优化之上，统一认证页、用户中心与管理后台的
语义颜色及弹窗键盘行为。同请求复用已解析 branding，组织自定义 branding 保留；不添加
跨请求身份缓存。本版不新增迁移、不改变 provider、账号、密钥、域名或资源。经用户明确
授权，继续通过 SpringBok 原实例 update；部署和独立 verify 证据见实施计划 NA-15。

## 3.2.6：首屏合并读取与离开视图取消

门户首次资料请求可同时取得白名单社交状态，健康路径从两次串行 HTTP、2 KV + 6 D1
减少为一次 HTTP、1 KV + 4 D1。仅复用本请求已验证的 actor，不跨请求缓存身份或权限；
可选社交读取失败退回独立请求和真实错误展示。离开应用/社交视图时取消未完成只读 GET，
保留迟到结果隔离和 15 秒超时，不取消或重放注册、验证码等写操作。
本版不新增迁移、不改变 provider、密钥、密码、域名或数据资源，使用 SpringBok 原实例
update，沿既有流程先备份并核验数据/配置保留。代码、实际升级及真实业务验收分别记录在
`docs/IMPLEMENTATION_PLAN.md` 的 NA-14；发布版本本身不等于生产已更新或性能验收通过。

## 3.2.5：认证、个人中心及后台请求延迟

不使用 SSO session 的展示、token、发码和个人中心路径不再读取 session key 或封装 cookie；
真正授权、认证完成和 logout 保留 SSO。JWT 每请求仍检查当前用户及安全版本，同请求的
个人中心复用该已验证用户；应用列表改为单次参数化查询，不逐个远程查询应用。
后台 bearer-only `/api/v1/*` 与 `/info` 也跳过无用 SSO 工作，API 鉴权保持不变；
没有增加跨请求 JWKS 或权限缓存。
`Server-Timing` 只输出固定阶段名称与数字耗时，区分应用总耗时和邮件 provider 接受耗时；
接口成功不代表邮件已投递。版本不增加迁移、不改 provider、密钥、密码或数据资源。
使用原实例 update；上线和业务性能验证状态见 NA-13，不能把本地回归当成已部署。

## 3.2.4：用户中心内认证弹窗

登录、注册、重置密码及后续 MFA 复用现有认证流程，在用户中心内显示 Neuro 弹窗。
本版不增加迁移、不重置密码、不改变 provider 或域名配置；通过 update 复用现有资源。
独立应用授权页保持原样。开发验证与实际发布证据见 `docs/IMPLEMENTATION_PLAN.md` 的 NA-12。

## 3.2.2：只读核验已发布版本

认证端的静态资源托管没有命名 binding；后台显式声明 ASSETS。发布校验现依据实际
Wrangler assets.binding 声明检查，同时保留 provider assets 托管存在性要求。
3.2.2 不改变 3.2.1 业务补丁。`readiness-only` 仅接续固定 3.2.1 SHA
`ee09fb42efddcf1f96d1a84206ceeec578546c07` 的任务
`dc-9595995db7764b0e88462de04d63b56d` / run `38021757950`，并锁定已观察的双 Worker version。
它只读核对完整迁移、安全 schema、资源/配置/域名、OIDC/JWKS，以及本次前后数据、密钥与部署
摘要一致；不构建、不发布、不迁移、不改密码或回调。任何漂移拒绝；原 unknown 记录保留。
成功后的 data-preserved 仅表示本次只读区间的保全，不追认旧任务的历史保全；service-ready
也不代替 Access 后台登录、普通用户及 provider 的人工业务验收。

## 3.2.1：D1 远程迁移解析与受限续发

3.2.0 的 0050 触发器在 D1 远程 API 上因内层 `CASE ... END;` 被错误分句而返回
`7500 / incomplete input`；本地 SQLite/workerd 不复现。改为等价的 `SELECT RAISE(...) WHERE ...;`，
不减少任何身份、过期、占用和最后管理员检查；远程 `EXPLAIN` 已证明修正语法可编译且零写入。

新增 `security-migration` 正式 repair，仅接受固定 3.2.0 / `a8621252ab167e70f4abae6896cc7458faf17235`
的 `NACCOUNT_SERVER_PUBLISH_COMMAND_CF_7500` 父回执。要求 0001–0049 全部且只这些迁移已执行，
0050 表/列/索引/触发器均未存在，原 D1/KV、两个已发布 Workers、域名和门户/管理员回调有效。
先构建双端，再重复预检、导出备份/取 Time Travel 点、仅应用剩余迁移和发布；原有行投影、
KV 三项关键材料和域名在前后核验，portal 发布强制只读配置。不会初始化管理员、改密码、清锁、
重放旧任务或自动回滚。任何状态漂移失败关闭；迁移后的失败仍为 unknown。
修复成功只证明配置与保全，不代替真实邮件、短信、OAuth 或用户登录验收。

## 交互登录默认值

认证服务生成配置默认启用 `ALLOW_PASSKEY_ENROLLMENT` 和 `ENABLE_MFA_REMEMBER_DEVICE`。两项均可通过实例 `vars` 显式设置布尔值 `false` 关闭，不接受字符串。启用 `ENABLE_PASSWORDLESS_SIGN_IN` 或在 `BLOCKED_POLICIES` 禁止 `manage_passkey` 时关闭通行密钥。无需新建表或批量修改历史邮箱状态。发布后检查 `/account/config` 的策略、在认证域创建并使用通行密钥、普通登录的记住设备选项，以及敏感操作仍要求重新验证。

上述开关不配置 Google、GitHub 或短信服务。社交绑定的回调和凭据边界见 [OAuth 配置](../docs/USER_CENTER.md#oauth-配置)；联系人手机绑定还需要 `TWILIO_ACCOUNT_ID`、`TWILIO_AUTH_TOKEN` 和 `TWILIO_SENDER_NUMBER`。不可将令牌写入普通 vars、打包文件或日志。实际启用后分别用真实授权和短信回执验收。

## 3.2.0 用户中心与中文认证

普通用户中心使用已确认的 Neuro 名片与应用卡片界面，补齐资料编辑、邮箱/联系人手机验证码绑定、密码修改、TOTP 与自助注销；认证页按浏览器语言协商，显式选择优先。真实邮件、短信及社交平台依赖对应 provider 配置，未配置时不提供假成功。

升级复用现有 D1、KV、Workers 和域名。新增迁移 0049 保存昵称与签名，0050 增加联系人手机、安全请求/限流/TOTP 消费表及用户安全版本；迁移本身不删除账号、不改密码。沿既有 update 流程先导出并取得 D1 Time Travel 恢复点，核验原行保全后发布，不自动回滚或重试。旧 S2S access token 需重新签发；用户会话若失效需重新登录，不重置凭据。完整实现和验收边界见 [USER_CENTER.md](../docs/USER_CENTER.md) 与 [AUTHENTICATION_LOCALE.md](../docs/AUTHENTICATION_LOCALE.md)。

## 3.1.0 普通用户门户与社交绑定

认证服务 `/account` 为普通用户入口，不依赖管理员域名。迁移 0048 创建独立公开 SPA client `naccount-user-portal`；发布认证服务前自动校验三项普通用户 scope 并配置精确 `server.url/account`。配置覆盖该 client ID 会被拒绝，正常部署不会恢复已停用 client。迁移 0047 增加社交身份唯一归属；历史 Google/GitHub 重复主体会使迁移失败，必须提前备份并检查，不能自动合并。

Google/GitHub 自助绑定要求当前密码和已验证邮箱，只支持 D1 写入。provider public vars、secret 名称、回调与验收清单见 [普通用户中心](../docs/USER_CENTER.md#oauth-配置)。SpringBok 没有通用 optional provider secret 合同，manifest 保持现有两项 secrets，不把 OAuth secrets 当作公开参数。需另行配置认证 Worker secrets，或通过 standalone CLI 的 `server.secretNames` 从受控环境上传。真实启用和上线需要独立授权与验证。

preview 清除生产 secretNames 并单独配置副本 portal 回调，不复制生产 provider 秘密；未配置时界面显示未配置并禁用绑定。admin-only repair 仍不迁移、不改认证数据库、不重新发布认证服务。

## 3.0.3 后台专用修复

SpringBok 正式 `repair/admin-publish` 仅接受已验证的 `NACCOUNT_ADMIN_PUBLISH_FAILED`
父回执以及更高版本、不同固定 SHA。只允许已有 secret 占位后台、相同认证服务与资源；
读取并复用现有 active SPA/S2S 配置，缺回调或身份漂移拒绝，不修改数据库、初始化账号、
重设密码、轮换密钥、执行迁移或发布认证 Worker。仅向 runner 提供 Cloudflare token。

后台构建后再次核对占位状态；发布前后比较用户表（含迁移表）/schema、三项KV关键材料、
认证Worker当前部署版本/配置/域名。SQLite内部表不包含在用户数据证明内；并发业务写入
可能使保全核验失败，失败保留unknown，不自动回滚或重试。秘密与行内容仅在内存处理，
不写公开结果或备份artifact。

`service-ready` 表示真实部署版本、compatibility、预期vars、ASSETS及自定义域名的
**配置就绪**，并含认证OIDC/JWKS探针；不表示Access后面的后台页面或登录已人工验收。
保留Access，不通过绕过保护或增加机器授权完成探针；最终后台登录沿正常用户流程另验。

> 2026-10-08：`manifest.json` 升级为 SpringBok SBA v3，资源声明为 v2；统一程序入口为
> `springbok.ps1 -RequestPath ... -ResultPath ...`，见 [联合接入](SPRINGBOK.md)。
> 下文 `deploy.ps1` 的人工/旧 CLI 用法继续保留，但末节 v1 JSON stdout 协议只适用于
> 直接调用 CLI，不再描述 manifest v3 的文件结果协议。新增生命周期与验收边界见
> [v3 生命周期](V3.md)。以下人工 CLI 的历史资源准备方式不代表 SpringBok 自动新建流程。

本目录是 NAccount 的唯一部署入口：`deploy.ps1` 是用户、AI 和 SpringBok 的共同调用点，`manifest.json` 是机器可读的动作清单，`AGENTS.md` 是操作规则。本目录把“本地准备/构建”与“外部写入”分开。部署不会隐式拉取最新上游、提交代码、创建 D1/KV 或轮换 JWT 密钥。提供调用协议不代表 SpringBok 已完成端到端接入。迁移后的本地检查见 [验证记录](VALIDATION.md)。

## 阶段和边界

| 命令 | 行为 | 外部写入 |
| --- | --- | --- |
| `plan` | 校验配置和补丁目录，输出锁定版本与计划，不执行网络命令 | 无 |
| `prepare` | 严格验证 checkout，从 Git archive 生成隔离源码和 Wrangler 配置 | 无 |
| `build` | prepare → npm ci → TypeScript 检查 → 构建 → Wrangler dry-run → 哈希回执 | 无 Cloudflare 写入；会下载 npm 依赖 |
| `bootstrap-keys --execute` | 仅在三个 KV 密钥全不存在时初始化；已有完整密钥不写，部分存在则拒绝 | 有，需单独授权 |
| `publish --execute` | 核验已构建产物和脚本哈希，上传显式声明的应用 secrets，发布指定组件 | 有，需单独授权 |
| `publish --execute --migrate` | 发布前先导出远程 D1 备份，再执行迁移 | 有，需审阅迁移 |

命令默认只处理 `server`，可选 `--component admin` 或 `all`。首次环境应先 server，再配置 admin；两组件不是跨 Worker 原子发布，失败时以发布日志中已完成步骤为准。

## 1. 一次性资源准备

这些操作不由本轮脚本自动执行：准备 Cloudflare 账户、D1 数据库、KV namespace、两个 Worker 和两个可用的自定义域名；准备适当权限的 API token 与邮件提供方账号。对资源创建、域名绑定、费用与 token 权限单独审核。

认证和后台使用不同 HTTPS 自定义域名；品牌模式还要求第三个独立用户入口。非品牌模式按 Worker 名校验自有 `workers.dev` 地址（包括预演）。带端口、凭据或非根路径的地址不属于域名合同。

把 `.sba/environments/cloudflare.example.json` 复制为 `.sba/environments/production.local.json`，填写 accountId、D1 ID、KV ID、域名和邮件发送地址。`*.local.json` 已被忽略。使用 UTF-8 无 BOM 保存；示例中的 `REPLACE_*` 占位符会被拒绝。

配置文件只放公开参数和 secret 的名称，不能放值。`server.secretNames` 必须列出实际使用的邮件/短信/社交登录 secrets，发布时由环境变量提供。`vars` 是明确的部署配置源，服务端使用 `keep_vars=false`：请把需要保留的公开 Dashboard 变量同步到配置中，不要依赖手工设置在下次发布后继续存在。

## 2. 计划和构建服务端

从 NAccount 根目录运行：

```powershell
.\naccount.ps1 init
.\naccount.ps1 verify
.\.sba\deploy.ps1 plan --config .\.sba\environments\production.local.json
.\.sba\deploy.ps1 build --config .\.sba\environments\production.local.json --component server
```

记下打印的 `Release:` 绝对路径。配置只写入 `linshi/naccount-release-*/source`，不会修改 `melody-auth/server/wrangler.toml`、lockfile 或安装其 node_modules。

本地构建剥离 Cloudflare 环境凭据以及本配置声明的应用 secrets，不把后台 S2S secret 传入 Next 构建。npm 缓存和 Wrangler 日志默认也保存在该临时 release 下；网络不稳定时可在当前进程设置 `npm_config_cache` 指向已有临时缓存、`npm_config_maxsockets=1` 降低并发，再新建构建。不要修改上游 lockfile 来掩盖下载错误。

构建失败保留现场且回执保持 `prepared`，不能发布。成功后的 `release.json` 记录源提交、源码树、generation、脚本哈希及发布源码/产物清单。源码、配置或编排脚本变更后必须重新构建。

## 3. 首次初始化密钥和发布服务端

以下为**外部写入命令示例，不会因为出现在文档中而自动执行**。先由受控的凭据管理方式设置当前进程的 `CLOUDFLARE_API_TOKEN`，以及 `RESEND_API_KEY` 等已声明 secrets；不要把值写进仓库或共享终端记录。没有显式 token 时拒绝发布，不依赖隐式 Wrangler OAuth 登录。

```powershell
$release = 'C:\Users\Public\nas_home\AI\GameEditor\linshi\naccount-release-实际编号'
.\.sba\deploy.ps1 bootstrap-keys --release $release --execute
.\.sba\deploy.ps1 publish --release $release --execute --migrate
```

初始化只处理 `sessionSecret`、`jwtPublicSecret`、`jwtPrivateSecret`，密钥在内存生成并通过 API 上传；已有完整集合直接跳过。若部分存在，人工调查后处理，不自动覆盖。初始化期间不要并发运行其他密钥生成/轮换工具；KV 不是可用于竞争初始化的事务锁。

日常发布**不要运行上游 `prod:secret:generate`**：它会生成新的 JWT 密钥。迁移前的数据库导出含敏感账号数据，保存在独立的 `naccount-publish-*` 目录中，不提交、不公开。导出失败会阻止迁移和发布；迁移失败会停止发布，不自动回滚数据库。

## 4. 初始化管理后台

服务端数据库迁移会创建 `Admin Panel (SPA)` 和 `Admin Panel (S2S)` 两个 app。通过已授权的 Cloudflare 控制台操作核对实际行，把两个 `clientId` 填到配置的 `admin.spaClientId` / `admin.s2sClientId`；将 S2S 的 secret 交给凭据管理，发布时注入 `SERVER_CLIENT_SECRET`，不要填进 JSON。

在 SPA app 的 `redirectUris` 中配置每种启用语言的后台地址，例如：

```text
https://accounts-admin.example.com/en/dashboard,https://accounts-admin.example.com/zh/dashboard
```

登录和退出回调都必须匹配登记地址。后台构建时固定 `NEXT_PUBLIC_*` 参数，修改域名、SPA Client ID 或语言后需要重新构建。

```powershell
.\.sba\deploy.ps1 build --config .\.sba\environments\production.local.json --component admin
# 完成审核并准备 SERVER_CLIENT_SECRET 后，使用本次 admin Release 路径
.\.sba\deploy.ps1 publish --release '本次 admin Release 绝对路径' --execute
```

SpringBok 3.0.2 部署可选择关联 Gmail 管理员资料：仅首次 `deploy` 使用公开的
`admin.bootstrapEmail` 与一次性 `ADMIN_BOOTSTRAP_PASSWORD` 创建新用户并授予实际
`super_admin` 角色。密码通过隔离 helper 的 stdin生成 bcrypt cost12，不进入构建环境、
Worker secret、配置或回执。同邮箱已存在（含软删除）时拒绝，绝不重设密码或提权旧用户。
邮箱和MFA不自动标为已验证；仍按正常登录流程完成验证。两次D1 REST写入非事务，
部分写入停为unknown，不重试。update/preview/verify/destroy-preview不初始化管理员。
未选择初始化资料时，沿用手动注册、验证邮箱、核对真实用户和角色后授权的流程。
**不要机械执行 `userId=1, roleId=1` 的示例 SQL**。参考锁定源码的 `melody-auth/docs/zh/admin-panel-setup.md`。

## 5. 日常更新

开发、提交定制（需授权）、`export`、`verify` 后重新 `build --component all`；审阅迁移，再显式 `publish`。只有决定吸收官方更新时才先运行 `.\naccount.ps1 update`，不是每次部署都升级。

发布日志会记录 `started`、`failed` 或 `deployed-unverified` 以及已完成步骤。上传 secret 可能已生效，即使后续部署失败；不能把一次命令失败理解为云端完全没变化。回滚需核对当前版本、旧产物与数据库兼容性，不自动恢复备份或轮换密钥。

SBA 的失败回执沿用 `errorCode`，部署子进程可进一步返回固定命令和错误类别，例如
`NACCOUNT_ADMIN_PUBLISH_WRANGLER_DEPLOY_CF_10021`、`WRANGLER_DEPLOY_NETWORK`
或 `WRANGLER_SECRET_EXIT_NONZERO` 后缀。CF 数字仅表示受限输出中出现唯一的 Wrangler
`[code: N]`，不单独证明具体根因；未知格式安全降级为 `EXIT_NONZERO`。原始输出、异常、
命令参数和秘密不进入回执，secret 上传输出完全不解析。固定诊断不改变 `unknown` 语义，
不授权重跑，也不解除 SpringBok 的部署锁。

## 上线验收

本地 dry-run 只验证打包配置，不证明真实账户、资源权限、域名、邮件可用，也不证明注册/登录已经成功。真实发布后至少检查 OIDC discovery、JWKS、注册与邮件验证、后台权限、两个应用登录/退出及 token 刷新。本工程不会把编译或 dry-run 宣称为这些业务流程已通过。

## 程序调用协议

程序先读取 `manifest.json`，选定动作与参数，从非 UNC 的本地或持久映射盘工作目录启动 `powershell.exe -NoProfile -NonInteractive -File <绝对路径到 .sba/deploy.ps1> <动作> ... --json`。`--config` 的相对路径以调用者工作目录为基准；建议程序传绝对路径。Python 3.11+、Git、Node.js 和 npm 按动作准备，不能把 `plan` 的离线结果当作构建或云端验收。

参数语法正确且包含 `--json` 时，stdout 只输出一个 UTF-8 JSON 对象：`schemaVersion=1`、`ok`、`action`，成功时有 `result`，动作执行失败时有 `error.message`；同时检查进程退出码（成功为 0）。参数解析失败可能只有 stderr 和非零退出码。构建与发布的进度日志写到 stderr，不能把 stderr 文本当稳定协议。`plan` 返回 `cloudWrites=false`；`prepare`/`build` 返回 release 和回执路径；`publish` 返回 `deployed-unverified` 与日志目录，仍需业务验收。`bootstrap-keys`/`publish` 的 `--execute` 是防误触门槛，不代替单独授权。以上 stdout 协议仅适用于人工/工具直接调用 `deploy.ps1`；SpringBok 平台正式接入统一调用 `springbok.ps1 -RequestPath ... -ResultPath ...` 并消费 SBA v3 文件回执，详见 [联合接入](SPRINGBOK.md)。
