# 个人 API 密钥（方案 C）

适用于 NAccount 3.11.0 起的版本，需要 D1 迁移 0058、服务端和前端一起更新。原应用的 OAuth client secret、部署管理凭据和个人 API 密钥不可混用。

## 如何使用

先用常规方式登录用户中心，在「管理 API 密钥」选择创建。填写用途明确的名称、应用及有效期，按提示完成身份验证。只在创建和轮换成功时显示一次完整密钥。妥善保存在密码管理器或本机凭据存储中，不放进 URL、日志、应用前端配置或仓库。

已有密码且已启用邮箱 MFA 的账号，创建、轮换或重新启用时先输入当前密码，再输入发到当前邮箱的 6 位「账户验证码」（5 分钟内有效）。此流程不改变账号的邮箱验证标记。无密码账号仍须使用已验证邮箱。已要求的验证器和短信验证不会跳过。

- **登录**：选择一个、多个或全部当前可用应用。全部是快照，不自动包含未来的新应用。统一登录页点「使用 API 密钥登录」，只输入密钥。用户中心内只能查看基本资料，无法管理密钥、身份、会话、托管账户或更改安全设置。需要这些操作时请退出后正常登录。
- **仅 API 调用**：按应用勾选具体权限，例如 EasyEmail 的 messages:read。可同时为多个应用配置不同权限；需要全部应用时也必须逐个明确勾选权限。此类密钥不能登录，不签发 ID Token。
- 有效期可选 7、30、90、365 天或永久。永久只表示不按日期失效。最多保留 20 把未撤销密钥（含过期项）。停用可恢复，重新启用和轮换需核验身份；轮换不延长原有效期。撤销不可恢复。若响应丢失，先查列表和最近活动，不能重新获取原密钥。
- 可选目标包括 NAccount 门户和明确登记、已绑定的第一方 SPA。其他应用先正常登录一次，须具备 openid profile、有效绑定及所需同意；只允许目录中启用的 API 权限，不开放 loom.bind。强制交互式 MFA 的目标不可使用密钥替代该步骤。没有密码或可用验证邮箱时不能创建密钥。

## 客户端和 CLI

所有请求走 HTTPS，使用 JSON 请求体，不接受查询参数。只把密钥交给 NAccount，业务应用只拿短期令牌。以下为占位符示例，不能直接用于登录。

~~~http
POST /api/auth/api-key/login
Content-Type: application/json

{"apiKey":"<个人登录密钥>"}
~~~

单应用密钥默认选择该应用；多个应用时默认选择门户（必须已勾选），否则需传目标 clientId。客户端也可显式传入 clientId；登录权限固定为 openid profile。返回 access_token、id_token、client_id、scope、token_type、expires_in、expires_on、not_before。通过 Authorization: Bearer <access_token> 访问 /oauth2/v1/userinfo，按 (iss, sub) 识别用户，不依赖邮箱。门户令牌还可 GET /account/api/profile 获取只读资料。

~~~http
POST /api/auth/api-key/token
Content-Type: application/json

{"apiKey":"<仅 API 调用密钥>","clientId":"easyemail-web","scope":"messages:read"}
~~~

scope 是以空格分隔的权限子集；省略时取该应用已选权限。请求任何超出范围的权限都会被拒绝，不降级为其他授权。仅 API 令牌使用 typ=naccount-api-key+jwt、tokenType=api_key_access、aud=该应用登记的 audience、azp=目标 clientId。**业务 API 需要明确接入**：使用 NAccount 公钥校验 RS256 签名、类型、签发方、目标 aud 和 azp、时效、主体以及每个操作的 scope，不能当普通登录令牌、Orchestrator 委派令牌或通用管理员凭据。仅签发成功不代表目标应用已支持。

## 浏览器与生命周期

- 普通登录策略、无 org、HTTPS 注册回调、S256 PKCE。登录页把密钥和当前授权参数 POST 到 /api/auth/api-key/authorize，沿用现有 state 回调，只有一次性授权码回到应用。60 秒内通过 /oauth2/v1/token 兑换，校验原 redirect_uri、code_verifier 及传入的 client_id。授权码与普通身份流程分开保存，不能用于安全策略操作。
- 登录令牌的 tokenType 为 api_key，aud 与 azp 均为授权客户端，amr 包含 api_key。不附带角色；不写全局 SSO，不发 refresh_token。浏览器原请求中的 offline_access 不授予。下游不能自行把这种登录升级为长期会话或敏感操作的二次验证。
- 两种令牌均最长 300 秒，且不超过密钥剩余寿命和配置的 SPA 令牌寿命。NAccount 在线核验密钥状态、代次、账户安全版本和当前授权；停用、轮换、撤销会阻止旧令牌继续访问 NAccount。仅离线验证签名的服务在令牌到期前仍可能接受已签发令牌。账户安全版本变化会撤销全部密钥；撤回应用绑定会移除对应授权。
- 管理路径 GET/POST /account/api/keys，仅接受常规门户身份。创建传 action=create、name、kind=login 或 access、grants（按 clientId 和 scopes 组成的数组；登录也可用字符串 all）、expiresAt（毫秒时间戳或 null）及所需 password/otp。其他动作 rotate、disable、enable、revoke 传 id 和当前 generation。若返回 202，按 required 用 challenge 和 emailCode/smsCode POST /account/api/keys/confirm，5 分钟内最多尝试 5 次。
- 密钥和授权码只存摘要，列表展示末四位、最近使用时间与应用。最近活动返回本人最新 30 条，不包含密钥或验证码。登录与换令牌共享按来源 IP 的限流；遇到 429 请稍后再试，不自动循环重放。
