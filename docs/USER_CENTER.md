# NA-09：普通用户入口、个人中心与社交身份绑定

从 3.11.0 起，[个人 API 密钥（方案 C）](API_KEYS.md) 说明创建、单密钥登录、应用授权范围、仅 API 调用和撤销规则。

## 通行密钥设置提示与快捷操作（3.12.3）

只有账号可管理通行密钥、且服务端确认没有有效通行密钥时，首页才建议设置设备解锁。已设置的账号即使用密码登录也不再提示，仍可通过快捷入口管理。邮箱验证提醒优先。关闭通行密钥管理窗口后重新核对当前账号状态。

普通资料接口只返回布尔值 `hasPasskey`，不返回凭据内容；状态未知时不提示。0059 仅为未删除的 `user_passkey` 记录增加用户索引，复用原资料查询，不增加首页请求或 D1 查询次数。

搜索框与快捷按钮等高，过滤时保持搜索框宽度不变。按回车优先打开名称完全匹配的设置，例如“密码”打开修改密码，“无密码”仍可找到通行密钥。

## 绑定失败后重试（3.12.1）

Google 和 GitHub 绑定会分别提示授权取消、平台请求失败或绑定未完成。旧授权链接只能使用一次。请回到账号中心的社交账号绑定区，重新选择平台并完成授权。如果该身份已绑定其他账号，重新授权不会覆盖原有绑定。

### GitHub 暂时限流（3.12.2）

如果 GitHub 暂时限制请求，社交账号区会显示可重试时间。请留在原浏览器，等按钮恢复后再点「继续绑定」。这会重新发起 GitHub 授权，不会重放旧授权码。系统不会自动请求 GitHub，也不会保存第三方令牌。

只有原浏览器会话、账号和验证条件不变，且首次绑定的五分钟验证窗口仍有效时，才允许免重复验证一次。等待过长、再次限流或验证失效时，请在等待结束后点「绑定」并重新验证。

## 账号首页与快捷登录（3.12.0）

- 登录弹窗和独立登录页先展示可用方式，选择邮箱或 API 密钥后只展示对应表单。返回时保留邮箱、清除密码并恢复按钮焦点；只开放邮箱时直接显示表单。Google 和 GitHub 使用等宽深色按钮。
- 右上角显示当前语言「中文」或「English」。在登录弹窗切换语言时，账号页同步更新，保留当前分区和进行中的授权。首页可在本地搜索设置，直接打开邮箱、密码、通行密钥、设备和近期活动等当前账号可用的功能。
- 历史账号即使通过邮箱二次验证，旧流程也只记录本次登录成功，不写入 `user.emailVerified`。新流程在校验真实邮箱验证码后，按原账号、邮箱和安全版本条件写入；密码、已记住的浏览器和通行密钥均不证明邮箱所有权。未验证的旧账号可以直接验证当前邮箱，也可以在下次通过邮箱验证码登录时确认，不按历史记录批量补标。
- 在私人设备上，可在登录页勾选「在此设备上保持登录 30 天」。在同一浏览器重新打开用户中心时可自动恢复；静默登录、切换应用和刷新令牌都不会重置 30 天倒计时。主动退出、撤销会话或清除网站数据后需要重新登录。API Key 登录只能恢复只读身份，密钥提前过期或被停用时不能继续续期。各应用自身的登录时长由应用决定。
- 在私人设备上打开「通行密钥」，按提示重新验证身份并使用系统解锁方式创建。下次在登录界面选择通行密钥，不用先填邮箱和密码。取消或换到没有可用凭据的设备时，仍可用原密码和二次验证。使用密码时，可以在二次验证步骤主动选择记住这台设备 30 天；这不是保持登录 30 天。共用设备请勿勾选。敏感变更、指定强制验证方式的应用不享受上述简化。
- Google / GitHub 绑定需要本地密码、已验证邮箱和完整的[平台配置](#oauth-配置)。服务未配置与账号条件不足分别提示。手机号是联系人资料，不是短信免密登录入口。未配置短信服务时不发送、不允许绑定。

设计参考：[Google 通行密钥](https://support.google.com/accounts/answer/13548313?hl=zh-Hans)、[两步验证](https://support.google.com/accounts/answer/185839?hl=zh-Hans)与[设备和会话](https://support.google.com/accounts/answer/3067630?hl=zh-Hans)。优先采用设备解锁、可选的受信任浏览器、替代登录方式和安全活动入口；不把 Google 设备推送等依赖平台基础设施的能力显示为已支持。

## 用户中心加载与长列表（3.11.2）

- `/account` 并行读取公开配置和加载门户，失败后点「重试」会重新请求配置。登录、注册或身份复核时才加载认证表单，设置验证器时才加载二维码模块。关闭弹窗会取消未完成的初始化请求。
- 直接打开 `#apps` 时，`GET /account/api/profile?include=apps` 在同一次身份校验后并行读取名片和应用目录；资料页只附带社交绑定状态，`#vault` 两者均不附带。切页时取消未完成的列表读取，返回时重新获取当下的授权或绑定状态。密钥登录仍是只读名片，仅读取昵称和签名，不读取头像、手机、社交信息或应用目录。
- 首次目录返回 `[]` 表示没有应用，`null` 表示获取失败，用户可手动重试，不影响登录；兼容旧服务端未返回 `apps` 字段时的单独读取。普通令牌的本地用例中，资料和应用目录的 D1 `prepare` 次数从 6 降到 4，KV `get` 从 2 降到 1。没有跨请求缓存权限。
- 应用和托管账户列表每页显示 10 条，搜索与翻页在本地完成，不改变接口返回量。撤销授权或移除托管账户需要确认，收到成功回执后才更新列表。移除托管项不删除第三方平台上的账号。
- 续期会话先过滤失效记录，复用本次请求已校验的门户名称，其他应用名合并为一次 D1 查询；没有其他应用时不查。会话列表只渲染当前页的 10 条，未减少会话枚举的 KV 读取。撤销前显示应用和到期时间，退出所有会话需另行确认，未确认成功不自动重放写请求。
- API 密钥的「最近活动」只在展开时渲染和格式化，收起后移除记录节点。展开和收起不会重新读取目录；读取失败可以重试，不会重发密钥操作。

**第一轮**以 `melody-auth` 的 `70dffaa3` 为基线，使用相同 Vite `client` 生产构建配置。以 100 个已授权应用直接进入 `/account#apps`，统计首次显示列表前实际加载的模块，逐文件 gzip 后 JS 从 155,336 B 降到 35,848 B，CSS 从 9,828 B 增至 10,268 B。两者合计减少 72%。
在独立 jsdom 环境中使用相同模拟响应，各预热一次，再按 `ABBA BAAB BAAB ABBA` 交替运行。从执行入口到列表写入 DOM 的中位耗时为 199.8 ms → 106.8 ms（各 8 次）；不包含网络、浏览器布局或绘制，不代表线上延迟。

**第二轮**与第一轮本地构建对比。登录页直接引用共享的 `Policy` 枚举，不再打包服务端 DTO 和校验库，服务端校验不变。按入口及其静态依赖去重后逐文件 gzip：

| 加载场景 | 第一轮 | 第二轮 |
| --- | ---: | ---: |
| 独立登录页 JS | 121,753 B | 73,843 B |
| 用户中心打开登录弹窗的累计 JS | 147,547 B | 101,101 B |
| 用户中心首屏 JS + CSS | 46,116 B | 47,712 B |

新增会话确认、分页和响应校验等使门户首屏增加 1,596 B，仍比 `70dffaa3` 少 71%。在本地 Chromium 中用 100 个已授权应用、每个模拟接口延迟 40 ms、禁用缓存的 gzip 资源，按上述顺序各测 8 次；从文档导航开始到前 10 行写入 DOM，`fetch` 从每次 4 个降为 3 个，中位耗时从 432.1 ms 降到 297.3 ms。单次耗时波动较大（352.2–546.4 ms / 226.2–596.6 ms），不等同于绘制耗时、真实网络或生产环境实测，也不能和第一轮 jsdom 绝对值直接比较。

## 邮箱邀请注册（3.7.0）

- 新账户使用邮箱、密码和六位数字邀请码注册。托管页、门户弹窗和嵌入式接口走同一服务端校验。
  邀请码不替代邮箱验证、MFA 或应用授权。已有账号登录、找回密码、绑定身份不需要邀请码。
- 管理员只能预建未激活的邮箱邀请。激活需同时提供邮件中的个人链接和邀请码，以邀请绑定的邮箱为准。
  个人链接仍有时效且只能使用一次；输错邀请码不消耗链接。
- 无密码、Google、GitHub、Facebook、Discord、Apple、OIDC、SAML 登录不再自动建号。
  存量身份和已显式绑定的账号仍可登录，不按第三方返回的同名邮箱合并账号。
- 默认测试邀请码不设次数和到期时间，只有明确取消或替换时才改变。服务器仅保存 PBKDF2 校验值，
  不向客户端下发。六位共享码可被转发，不是个人身份证明。仅在明确授权后更换默认校验值；
  如使用服务端 `NACCOUNT_REGISTRATION_INVITE_HASH` 覆盖，空值或格式错误时拒绝注册，
  移除覆盖则恢复默认值，不等于永久撤销。线上变更仍须走 SBA 发布。
- 同一来源在 10 分钟内累计 10 次格式正确但校验失败的尝试后，窗口结束前暂时限流。
  校验前原子占位，成功后归还原窗口的名额，成功不累计次数；没有可信来源 IP 的请求共用一个窗口。
  复用 D1 `naccount_security_limit`。

## Neuro 用户界面（3.7.0）

- `/account` 未登录时只显示账号入口与可用操作；登录后在「用户中心」「应用管理」「托管账户」间切换，
  沿用 `#profile`、`#apps`、`#vault`。桌面使用侧栏，窄屏改为顶部分段导航，列表在内容区内滚动。
- 用户中心将资料、账号绑定、账号安全分开。邮箱验证、两步验证、第三方绑定和可编辑状态来自实际响应；
  Passkey、恢复码仍按策略和用户资格展示。删除账户放在独立区域，原有身份复核和确认步骤不变。
- 独立认证页与账号弹窗共用表单样式。独立页仍展示服务端给出的应用名、返回来源和组织品牌；
  同时支持密码和无密码登录时只突出默认提交方式，不改变 Enter 的行为。未引入外部字体或图标服务。
- 浏览器验证使用本地构建与模拟接口，检查中英文、长文本、窄屏、错误重试、键盘焦点和弹窗滚动。
  这不代表生产部署、真实账号登录、第三方授权或设备 Passkey 验收。下文旧版名片布局为历史记录。

## NA-17：全栈安全、边缘性能与多端双语升级（SBA 3.3.0 已导出补丁栈）

- **安全版本全路径闭环与非破坏性手机换绑**：找回密码重置（`resetUserPassword`）、OAuth 策略改密/改邮箱/重置 MFA、管理员停用账号均递增 `securityVersion` 即刻吊销旧令牌；个人中心仅换绑联系人手机号（`naccount_profile.phone`）在原子事务中校验身份快照并保持 `securityVersion` 不变（`signInRequired: false`），不再把用户踢下线。
- **社交墓碑防撞与无邮箱解锁**：修复已注销原生社交账号重新登录触发唯一约束 HTTP 500 的问题（明确返回 403 `UserDisabled`），管理员删号同步清理 `naccount_profile` 与社交标签；尚未绑定验证邮箱的原生社交主账号可在个人中心直接完成邮箱验证绑定与自助注销（注销确认兼容中文 `删除账户` 与英文 `DELETE`）。
- **个人中心新能力与中英双语**：抽离 `pages/account/i18n.ts` 支持 `zh`/`en` 双语切换；新增活跃设备与会话管理弹窗（`GET/DELETE /account/api/sessions`）；应用目录通过 SQLite `0051_naccount_optimization.sql` 支持 `isPublic`、`homepageUrl`、`description` 及自助撤销应用授权（`DELETE /account/api/apps/:clientId/consent`，同步吊销对应 refresh token）；当启用 `ALLOW_PASSKEY_ENROLLMENT` 时开放 Passkey 管理入口；支持新标签页通过非敏感提示标记执行 `prompt=none` 静默恢复会话。
- **边缘计算加速与补丁交付**：密码哈希升级为 WebCrypto `PBKDF2-SHA256`（存量 bcrypt 登录平滑升级），恢复码升级为 `SHA-256`；限流升级为 `DB.batch` 往返合并，过期记录清理与登录日志异步化（`waitUntil`）；前端 Vite 按需分包加载并合并单一 `client.css`。定制提交 `9ba7db9`（`admin-loading`）与 `13e7943505c59898ebb49495ea342fe9985902d1`（`user-portal`）已导出 generation `4f5b4874a029faf51cb5054866b5fdc37700b1a5fdfe5b0149ad914ef37217d8`（共 15 patches）。

## NA-14：首次资料读取性能优化（3.2.6 已上线并真实验收）

3.2.5 的真实隔离账号测试已完成注册、consent、邮箱 MFA 实际收件与验证、退出再登录、
刷新恢复和页面切换；这不覆盖短信、第三方 OAuth 或密码/邮箱变更。邮件 provider 接受与
收件观察分开记录，不开启邮件正文日志。原生产账号和安全策略未改变。

已上线实现使门户首次资料请求显式使用 `GET /account/api/profile?include=social`。
服务端在相同 bearer、portal client、活动用户与 securityVersion 校验后，复用本次 actor，
并行读取资料和社交绑定白名单 DTO。不传该 query 时保持原 DTO；PATCH 不包含附加字段。
健康首屏由 profile→social 两次串行 HTTP 请求减少为一次，KV/D1 查询预算由 2/6 减为 1/4。
可选社交查询失败不阻断资料读取；客户端退回现有社交状态请求和错误展示，不伪造未绑定。

首屏社交状态只用于同次加载，不作为权限缓存：切页返回、重试、解绑后仍重新请求；
退出/安全流程完成清除首屏种子，写操作仍在服务端重新校验。离开应用/社交视图会取消
未完成的只读请求并忽略迟到结果，保留 15 秒请求上限；不取消或重放认证/发码等写操作。
这不会改变表单、样式、MFA 和撤销要求，也不新增迁移或跨请求 JWKS/账号缓存。

151 项聚焦测试、完整 CF 3,149 项、TypeScript 和双构建通过；构建产物的真实 Chrome
合成回归验证首次不重复取社交状态、返回页面重新取值、离开时中止只读请求及零错误提示。
合成回归不代替新版本上线后的真实账号验收。业务提交 `10bccd5` 已生成第 11 项补丁，
标准 export、完整重放 verify、主仓库 catalog-only verify 和 110 项合同测试通过。
性能代码 PR #22 和发布元数据 PR #23 均按正常精确 head CI/PR/main 流程交付，不包含并行主题 UI。
随后经用户明确授权，`v3.2.6` 固定 `0d238a6fee8ce516c9b3cfd2f21f38add7943309`，通过 SpringBok
原实例保数据更新；原更新保留 `deployed-unverified`，独立 verify 为 `succeeded`。原绑定、运行
设置和域名读回一致。未复用旧机器委托或修改访问策略。

新版隔离普通账号已完成真实注册、consent、邮箱 MFA 实际收件与验证、退出再登录及第二次
实际收件/MFA、刷新和三轮导航，最后正常退出，alert=0。首次及刷新均为 profile=1/social=0，
profile 响应包含安全 social DTO；导航返回重新请求 social。真实快速离开 apps 时观察到 GET
`net::ERR_ABORTED`，返回资料正常，未使用 mock 或人工网络延迟。

少量线上样本中，刷新资料/社交 HTTP 耗时合计由 976ms 降为 328ms；三轮 apps 中位数
551→398ms，返回 profile 为 559→478ms。它们不是总体分位数，也不证明全部变化由优化导致。
两次发码 HTTP 约 1.9/2.0 秒，发送成功后的实际收件观察约 13.2/2.3 秒，含同步/轮询开销；
两次验证码真实验证成功，但不能据此宣称邮件投递稳定提速。未覆盖短信、外部 OAuth、安全
资料变更或并发压测；仅见既有 favicon 404，无业务阻塞错误。
任务、脱敏计时与验证状态见 [实施计划 NA-14](IMPLEMENTATION_PLAN.md)。

## NA-12：用户中心内登录/注册（3.2.4 已发布）

用户中心的登录、注册入口现在打开原生模态弹窗，背景保留 Beaver 顶栏和当前用户中心页面，
未登录时不展示私有资料。登录、注册、忘记密码和后续验证码/MFA 复用现有认证组件与服务器，
不使用 iframe，也不将密码转交给新的自建认证接口。样式在弹窗内映射到 Neuro 深色令牌，
独立授权页不受此局部样式影响。

弹窗通过完整验证后的 authorize-view JSON 表示读取公开功能开关与服务器协商语言，
内部 URL 由单个认证上下文保存，界面切换不修改 `/account` 地址或增加浏览器历史。
外部社交授权仍按平台要求离开本站并返回原 callback；不能据此声称已配置真实 provider。
完成后执行现有 state/PKCE/token/profile 链，再收起弹窗显示真实账户资料。
支持 Escape、焦点恢复和背景滚动锁定。关闭时使当前流程失效，迟到响应不能恢复认证界面、
跳转或保存 refresh token；未成功取得资料的流程在关闭时清理本地会话。

本地 661 项认证/UI 测试、110 项仓库/部署测试、TypeScript 和双构建通过，已检查宽/窄屏真实 UI。
PR #17 与 main CI 通过，v3.2.4 经 SpringBok 同实例升级上线，备份/原行保全检查和独立可用性
verify 通过。线上已核对登录/注册/重置密码弹窗和中文样式；用户已通过新版弹窗登录并确认
正常进入个人中心。未单独断言本次登录触发 MFA，真实验证码投递及外部 OAuth 本轮尚未验收。
任务与证据见实施计划 NA-12。

## 安全活动与敏感操作（3.7.0）

- 在个人资料页选择「安全活动」查看最近 30 天内新建的托管浏览器会话和重要安全变更，
  可直接转到「管理会话」。不展示 IP、精确位置、原始设备信息或联系方式；无历史回填。
- 绑定/解绑第三方账号按当前 MFA 要求追加验证。管理 Passkey、重新生成恢复码等高影响托管操作
  要求重新验证本人，一次验证只允许一次修改。关闭或过期后重新开始，不自动提交上次操作。
- 已登记并完成接入的应用可按浏览器会话收到服务端退出通知，并非所有产品自动登出。
  适用范围、迁移、回退和验收见[账号系统对标](ACCOUNT_SYSTEM_BENCHMARK.md)。

## 发布状态（2026-10-10 UTC）

完整用户中心已随 3.2.1 业务补丁发布；3.2.2 仅修复部署校验并从 SpringBok 完成只读收尾，
业务回执 succeeded。用户确认登录成功；真实浏览器核对账户名片与已授权/全部应用列表正常加载。
本次没有替用户修改密码、绑定身份、启停 MFA 或删除账号。Google/GitHub 仍未配置；
真实邮件/短信投递、外部 OAuth 和安全变更业务验收不能以部署成功代替。
具体任务、版本与证据见 [实施计划](IMPLEMENTATION_PLAN.md#na-10-readiness322-发布与只读收尾完成2026-10-10-utc)。

## NA-10-S02/S03：完整自助安全流程（已发布）

此节为最新实现；下方 S01 和 NA-09 保留历史阶段证据，不覆盖当前状态。

### 页面与接口

- 已将密码/邮箱的 OAuth policy 跳转，以及手机/注销的未开放占位，替换为正式二级弹窗。
  `SecurityDialog.tsx` 通过 `GET /account/api/security` 读取真实能力，使用
  `POST /account/api/security/start` 和 `/complete` 完成限时、一次性身份验证和修改。
- 邮箱/独立联系人手机：输入新目标，核验当前身份，发送验证码；只有验证码验证和事务
  成功后才换绑。不使用演示码、不在发送时预先修改。邮箱规范化，手机要求 E.164。
  联系人号码保存到 `naccount_profile.phone`，不复用或改动 `user.smsPhoneNumber` 的 SMS MFA。
- 密码：当前密码复核、新密码强度和双次输入确认；服务端只存新密码 hash。
  成功后清门户会话，必须重新登录，不继续拿旧 access token 假装可用。
- TOTP：当前身份复核、真实 QR/密钥、验证码确认。启用成功写入 secret、verified 和
  `mfaTypes`；禁用须证明现有 TOTP，且不能绕过系统/应用强制 MFA 或唯一必需因素。
  开启 `ENABLE_RECOVERY_CODE` 时提供现有合同的一枚 24 字符恢复码，保存确认后才启用；
  未开启时不显示假恢复码，不宣称能通过恢复码登录。不是原型的多枚演示码。
- 注销：红色风险确认和“删除账户”文字复核；服务端限制当前本人，禁止代登录 token，
  保留最后一名活动超级管理员。事务清除个人资料、密码/MFA、邀请凭据、Passkey、属性、
  组织关系和应用授权；用户保留禁用 tombstone、既有社交身份占用和必要安全日志，
  不是物理擦除全部审计记录。页面准确说明此边界。

### 安全与数据合同

- SQLite `0050_naccount_security.sql` 新增用户 `securityVersion`、请求和限流表、TOTP
  消费唯一约束。请求绑定当前用户、版本和随机 token hash，10 分钟有效，最多 5 次校验。
  验证码存逐请求盐化摘要；发送失败不准备可提交事务，不改变用户资料。
- D1 原子计数实施用户、目标、IP 上限与 30 秒发送冷却；不是 KV get/put 冒充原子限流。
  新安全 API 的 TOTP 消费以 `(userId,secretHash,step)` 唯一约束防并发重放；不宣称
  既有所有登录 TOTP 路径的 KV 防重放已一并改造成 D1。
- SQL trigger 在同一事务中验证原始安全状态、检查目标碰撞和最后管理员、执行修改并
  递增安全版本。旧密码、邮箱/手机验证状态、SMS 目标、OTP、MFA、恢复 hash 或配置变化
  均拒绝继续；同请求/同旧版本并发不能双成功。提交时清掉本人的待处理证明材料。
- 用户 access JWT、refresh、SSO、已 secured 的授权码、普通/embedded MFA 入口和
  remembered-device 都核对证明时的用户版本，不把旧快照升级成新版本。
  社交登录不能绕过用户已启用的本地 MFA。后台活动会话列表过滤旧版本凭据。
  S2S token 明确区分 service，不要求存在同名用户。
- 即时撤销保证覆盖 NAccount 自己的验证/签发入口；外部应用仅离线验 JWT 时仍需其自行
  做短时 token、服务端在线校验或会话撤销，不能据本项目声称外部离线会话即时全部失效。
- 清理过期请求/限流/TOTP 消费记录为后续安全请求触发的惰性清理，不声称存在定时清理服务。

### 配置、验证与交付边界

- 本接口仅 D1；PG 保持失败关闭。邮箱需要当前选中的真实邮件 provider 配置；手机需要
  Twilio account/auth token/sender，未配置会返回不可用，不伪造发送成功。
  系统/portal 应用强制的 OTP、邮箱及 SMS MFA 与个人 enrollment 一并核验。
  无本地密码时可使用当前已验证邮箱证明，仍须继续所有要求的 MFA；无可用证明则拒绝。
  既有原生社交主账号不通过本接口转换为本地密码登录账号；它仍用第三方登录，密码动作
  明确不可用。普通注册账号绑定 Google/GitHub 不受此限制。
- 完整验证运行于 `linshi/naccount-user-center-20261009/source/server`；发送测试使用显式
  provider mock，未发送真实邮件/短信。SAML 使用该隔离目录内新生成的一天有效测试证书。
  结果见 `security-full-regression.log`、`security-typecheck.log`、`security-build.log`。
- 最终 `npm run test:check:cf`：148 个文件、3072 项全部通过（标准脚本排除独立 key-rotate
  套件）；TypeScript、客户端/Worker build、两仓库 `git diff --check` 通过。
  57 个业务变更文件与测试/浏览器副本逐字节一致且无 BOM，见 `security-verification.json`。
  测试日志仍有 jsdom 导航未实现提示和工具弃用告警，退出码为 0；不把这些日志称为真实浏览器导航验收。
- 本地浏览器入口仍为 `http://localhost:4888/account`，使用原合成 fixture 和本地 D1；
  密码/TOTP/注销弹窗均为正式源码。浏览器未提交凭据变更或注销，写入和失败分支由接口测试覆盖。
  浏览器已核对密码字段、注销危险确认、Escape 后焦点恢复；390px 视口 document scrollWidth
  为 375px，没有横向溢出。截图 `security-password-dialog.jpg` 和 `security-delete-mobile.jpg`。
  本地没有配置 OAuth、邮件及短信 provider，不能据此当作真实外部投递/授权验收。
- 未创建本轮定制提交、未 export 新 generation、未推送、未升级线上；既有生成补丁不含本轮修改。
  后续发布前按仓库规则取得本轮提交/导出及部署授权，再验证正式升级和真实 provider。

## NA-10-S01：确认后的 Neuro 用户中心（2026-10-09，本地实现）

本节是 S01 历史阶段记录，完整流程接续实现见上方 S02/S03；当时仅开发与本地验证，未发布。

- 正式源码在 `melody-auth/server/src/pages/account/`，不是继续修改独立 HTML。
  Beaver SVG 原样来自本地 Beaver 品牌资源；520px 名片/应用卡片、无侧栏、图标菜单、
  原位编辑与语义控件颜色按已确认设计接入。没有复制预览用户 ID、等级、验证码或演示身份。
- `GET/PATCH /account/api/profile` 使用门户专用 client、profile scope、活动用户检查。
  DTO 白名单不含 password、OTP secret 或恢复码。SQLite `0049_naccount_profile.sql`
  独立保存昵称（40 字符上限）与签名（120），不覆盖 firstName/lastName。PATCH 只允许
  一个字段，拒绝身份字段、控制字符、越界和大包，尊重 blocked update_info；成功回执后才更新 UI。
  目前沿用 D1-only actor；PG 不支持本接口，不宣称 PG 已验证。
- `GET /account/api/apps` 返回当前用户自己的有效 SPA consent，加显式
  `NACCOUNT_PUBLIC_APP_IDS` 字符串数组中登记的活动 SPA。未配置数组时不枚举其他应用。
  自己已授权的内部 SPA 可见，不代表向其他用户公开；S2S、已删除/停用应用、门户自身不返回。
  输出仅 clientId/name/authorized，不返回 client secret 或 redirect URI；不把 consent 当登录历史，
  不提供未实现的撤销会话或应用跳转功能。
- Google/GitHub 保持真实后端绑定合同，当前密码移到二级弹窗，解绑用应用内红色确认，
  不再调用 `window.confirm`。缺 provider 配置或身份条件不足时禁用；取消不发写请求，失败清空密码。
- 密码、邮箱换绑、MFA/恢复码/Passkey 仍复用受保护 OAuth policy，不降低验证要求。
  页面使用“管理两步验证”，不把 reset_mfa 冒充启用/禁用。手机号与注销入口只显示未开放状态，
  不发后台写请求。原型中的完整验证码弹窗、TOTP 三步启停、自助注销尚未实现。

### 本地验证与边界

运行目录 `linshi/naccount-user-center-20261009/source/server`：TypeScript、10 文件 161 项
Vitest（门户、资料 API、社交后端、既有 Main/SignIn）与客户端/Worker 构建通过。
`na10-tests.log`、`na10-build.log` 为本轮 UTF-8 证据。依赖复用锁文件匹配的缓存，未新安装。
新增资料/目录 22 项测试覆盖真实 SQLite 迁移、独立用户数据、长度/身份字段/控制字符拒绝、
client/scope/停用用户/blocked policy/PG 拒绝、目录隐私和响应白名单。

浏览器副本 `linshi/naccount-user-center-20261009/browser` 仅本地新增 0049 表，保留原 fixture。
`http://localhost:4888/account` 使用真实 Worker 开发入口和合成测试账号，通过 PKCE 登录、
昵称签名保存、刷新持久化、应用分类、弹窗关闭和焦点恢复、退出后重新登录，390px 窄屏无横向溢出。
浏览器样式引擎已检查选中/未选中 tab 的 hover 配色；没有使用线上账号或 provider。
开发服务器已修复 Hono 拦截 Vite SVG import 导致 404 的问题。

新业务代码仍是 `naccount/main` 工作区修改；未创建定制提交或导出新 generation，
不能用旧补丁部署此页面。真实邮件/短信、provider 授权、生产升级及完整安全流程仍需后续验收。

负责人：主 AI。状态：普通用户门户、Google/GitHub 自助绑定与部署集成本地实现完成，未发布、未进行云端写入。

## 验收边界

- NA-09-S01：在认证服务的 `/account` 提供普通用户入口，不依赖管理员后台或管理员权限。使用独立 SPA client、Authorization Code + PKCE，登录后展示当前用户资料并接入既有资料/安全 policy。第一阶段使用现有认证域名，不新增域名、Worker 或公开管理员后台。
- NA-09-S02：登录用户主动绑定第三方身份；第一批已由用户确认为 Google/GitHub。绑定必须同时证明本地账号与第三方身份的控制权，并绑定短期、一次性 state/nonce；不能按邮箱自动合并。第三方身份唯一归属一个本地账号，冲突拒绝，重复回调不重放。
- NA-09-S03：绑定后第三方登录返回原账号的 authId 和权限，不创建平行业务账号。不继承第三方独立账号的管理员权限，不通过开放 S2S 管理接口完成自助绑定。解绑不能删除最后一种可用登录方式。
- NA-09-S04：补丁导出、独立门户 client 的 SBA 配置/更新、隔离构建及浏览器回归。真实发布、OAuth 应用配置及用户验收另记。

## 已核实的基础

源码已有注册、邮箱验证与修改个人资料/密码/邮箱/MFA/Passkey policy。管理员后台的 account 页面不是普通用户入口。
既有 `linkedAuthId` 是两个独立用户之间的关联，userinfo 仍返回原 authId 和 linkedAccount；不能直接当作多个社交身份登录同一个账号的实现。

## 配置与安全

门户的 `NACCOUNT_PORTAL_CLIENT_ID` 是公开的独立 SPA client ID，不是管理员 client，也不是 secret。回调为 `AUTH_SERVER_URL/account`，客户端必须启用且登记精确回调；缺配置时返回明确不可用状态，不猜测管理员 client。
门户只请求 openid/profile/offline_access；没有 S2S secret，不调用管理员 API。普通登录的 refresh token 与 PKCE 状态使用门户独立命名空间的 sessionStorage，access token 仅保留在内存中。localStorage 只存恢复提示，不存令牌或 API Key。普通登录通过 SSO Cookie 和新的 PKCE 流程恢复；勾选保持登录的 API Key 使用独立的 Secure、HttpOnly、SameSite=Strict Cookie 及对应的摘要提示，仅可向同源 `/account/api/key-session` 请求只读续期或退出，不创建通用 SSO 会话。
Gmail 管理员资料不等于 Google OAuth 应用；未完成第三方应用配置时，不能宣称社交登录已启用。

## 非目标

不重建数据库、不重置管理员密码、不改 Cloudflare Access，不自动合并历史账号，不新增付费/会员/运营模块。
本文件及开发计划记录实际完成边界；后续不以单元测试或构建成功替代真实第三方授权、邮件和用户验收。

## NA-09-S01 本地证据（2026-10-09）

已实现 `/account` 页面及严格白名单的 `/account/config`，注册按钮直达现有注册视图，普通登录与资料/安全操作复用既有 OAuth/policy。个人中心只读取 userinfo，不使用管理员角色。配置缺失、已停用、S2S client 或回调不匹配时拒绝启用。

浏览器事务使用独立命名空间、随机 state、S256 PKCE、十分钟时限和单次消费；拒绝重复/缺失参数、跨 client 与损坏状态，回调失败也清除授权 URL，不回退成另一个账号。刷新凭据与 portal client 绑定；请求十五秒超时，错误不回显服务端原始内容，退出不相信服务端返回的外部跳转地址。

隔离目录 `C:/Users/Public/nas_home/AI/GameEditor/linshi/naccount-user-center-20261009/source/server`：
- `npm run type:check` 通过。
- 主仓库 `python -m unittest discover -s tests -v`：95/95 通过，包含补丁精确恢复/重放与既有 SBA 编排回归；不是云端部署测试。
- `vitest run src/pages/account src/routes/account.test.ts src/pages/Main.test.tsx src/pages/blocks/SignIn.test.tsx`：107/107 通过（40 项新增门户测试、67 项现有登录视图回归）。
- `npm run build`：客户端与 Worker 构建通过。后续仅新增测试，产品源码未变化。
- 使用 SHA-256 相同的 server/package-lock.json 对应既有依赖缓存；不是 fresh npm install、依赖安全扫描或完整应用测试。

本阶段当时未完成的 SBA client、社交绑定与统一身份登录，已由下述 S02/S03/S04 实现；此处 107/95 项与旧提交/generation 保留为 S01 历史证据，不代替当前版本证据。

用户已明确允许本地定制提交与补丁导出；此授权不包括 GitHub 推送或真实部署。SpringBok 本轮无代码及 SBA 合同改动，因此其 ai-docs/pages 无协议同步改动；后续变更部署合同需要重新评估。

已创建定制提交 `2774512cf4eb50bd0a51120e5d896dab425cd2ee`，带 `NAccount-Patch-Topic: user-portal`。
`naccount.ps1 export` 与 `verify` 均通过；新 generation 为 `d88c6ec5846ec3eb31b978dc6560ff0a22b8c724e1cf7d7647a1bddcf8a31ebb`，补丁栈共 3 项，既有 generation 未删除。

## NA-09-S02/S03/S04 本地交付（2026-10-09）

- 个人中心提供 Google/GitHub 状态、绑定与解绑。需要活动本地账号、已验证邮箱与当前密码；复用登录失败锁定机制。不支持无密码的原生社交账号自助绑定管理，不伪装成所有账号都支持。
- 绑定事务有效期五分钟，包含一次性 state、浏览器 HttpOnly/Secure cookie 绑定、PKCE 和 Google nonce；D1 原子消费后才换取 provider 身份。验证期间账号停用、删除、密码变化或 client 停用均拒绝。
- Google 校验签名、issuer、aud/azp、nonce、sub、时间与已验证邮箱；GitHub 使用 provider 数字 ID，不依据邮箱归并。provider token 不持久化。
- 社交登录先解析绑定表，返回原账号 authId、邮箱和角色；不创建第二账号、不转移管理员权限。停用/已删除 owner 不会回退注册。
- 数据库同时防止绑定与原生社交身份冲突，包含已删除身份；解绑保留密码和原生主身份。SQLite 0047 新唯一索引遇到历史重复主体会失败关闭，发布前必须备份并检查，不自动合并或选赢家。
- 绑定写入仅支持 Cloudflare D1；PG 附带身份读取表迁移，但本轮未运行 PG 实例，不能宣称 PG 绑定支持。
- SQLite 0048 创建固定公开 client `naccount-user-portal`，仅授予 openid/profile/offline_access。SBA 3.1.0 在认证发布前配置精确 `/account` 回调，正常部署不会偷偷恢复已停用 client；preview 仅恢复隔离副本并改为 preview 回调，清除生产 secretNames。admin-only repair 不执行本配置写入或迁移。

### 验证

隔离源码与运行产物：`linshi/naccount-user-center-20261009/`。

- 主仓库 `python -m unittest discover -s tests -v`：100/100 通过（含部署子套件 84 项，不重复累加）。
- 门户/社交聚焦及既有 provider Vitest：221/221（包括先前 146 项，不重复累加）；Google proof 使用本地真实 RSA 签名，外部 provider HTTP 是 mock。
- OAuth、JWT、identity-main 注册/密码登录/退出等扩展回归：181/181。
- TypeScript、客户端与 Worker 构建通过。依赖使用相同 lockfile 的既有缓存，不是新安装或依赖漏洞审计。
- 本地真实浏览器：注册入口进入注册页；合成普通用户完成密码登录及 PKCE 回调，显示资料、打开修改资料 policy，Google/GitHub 未配置按钮禁用；退出后回到登录/注册入口。注册提交由后端回归覆盖，不等于浏览器注册或真实邮件验证。
- 未验：真实 Google/GitHub 授权往返、真实邮箱投递、PG 运行、线上升级和最终用户验收。

### OAuth 配置

Gmail 管理员资源不提供 OAuth client。以下是 **3.5.0 新 issuer** 对应的提供商配置，不是已经修改 Google/GitHub 控制台或完成授权的证明。普通应用的登录回调应登记在应用自己域下，见[公网接入](PUBLIC_INTEGRATION.md)。

| 平台 | 公开 Worker vars | Worker secret | 精确 callback |
| --- | --- | --- | --- |
| Google | `GOOGLE_AUTH_CLIENT_ID` | `GOOGLE_AUTH_CLIENT_SECRET` | `https://auth.aiaimimi.com/account/social/google/callback` |
| GitHub | `GITHUB_AUTH_CLIENT_ID`、`GITHUB_AUTH_APP_NAME` | `GITHUB_AUTH_CLIENT_SECRET` | `https://auth.aiaimimi.com/identity/v1/authorize-github` |

Google 同时配置 JavaScript origin `https://auth.aiaimimi.com`，用于既有 GIS 登录；绑定采用服务端 code exchange。不要登记 `account.aiaimimi.com` 代替 issuer。preview 需要独立的 OAuth 应用配置，不复用生产秘密。

SpringBok 当前只接收声明中的 Cloudflare/管理员初始化 secrets，没有通用 optional OAuth secret 输入/传递合同。本轮保持平台合同不变：公开参数放部署 vars，秘密由管理员单独配置到认证 Worker，或使用 standalone `.sba/deploy.ps1` 的 `server.secretNames` 和受控进程环境。不得把 secret 放公开 vars、JSON、日志或仓库，也不得为绕过平台校验擅加 manifest secret。实际部署后必须再验证秘密配置与真实授权。

官方协议核实：2026-10-09 获取 Google OpenID Connect 与 GitHub OAuth Apps 授权文档，确认 code exchange、精确 redirect_uri 与 GitHub S256 PKCE 支持。单元测试不代替这些应用在真实平台上的注册与启用。

### 本地补丁交付

定制源码提交：`eaa8557390f6ba6d54e5a7cda27b27c1593e17a7`，trailer `NAccount-Patch-Topic: user-portal`。
`naccount.ps1 export`、`verify` 均通过，当前 generation：
`32c8c23027721a42d483795e2e87967c3f0f8ab673818beaf41c52be8750a33b`，补丁栈共 4 项。
退出后再次密码登录已在本地浏览器验证；截图 `linshi/naccount-user-center-20261009/portal-local.jpg` 使用合成测试账号，无线上用户数据。
未推送 GitHub、未发布 3.1.0、未创建/修改 OAuth 应用或 Cloudflare 资源。
