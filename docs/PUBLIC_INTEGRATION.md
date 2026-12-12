# NAccount 公网接入：给应用开发者和 AI

**生产已于 2026-12-03 切换到 3.5.1。** 原实例迁移和独立 `verify` 均已通过，见[上线回执与验收范围](IMPLEMENTATION_PLAN.md#public-cutover-receipt)。可以按此文档接入；每个应用仍须用自己的客户端完成登录验收。如果匿名预检发现新域不可达、issuer 不符或未声明 `none`，就停止，不要退回旧域。

| 用途 | 地址 | 谁使用 |
| --- | --- | --- |
| 用户中心品牌入口 | `https://account.aiaimimi.com/` | 给用户的链接。浏览器随后在 `auth.aiaimimi.com/account` 显示个人中心 |
| 唯一可信 issuer | `https://auth.aiaimimi.com` | 所有正式客户端。配置值没有尾斜杠 |
| Discovery | `https://auth.aiaimimi.com/.well-known/openid-configuration` | SDK 从这里读取 authorize、token、userinfo、JWKS、revoke、logout |

`account` 不是第二个认证服务器，也不是应用的 callback。它只对根路径的 GET/HEAD 做固定 302，不传 query、不设置会话 Cookie。`Location` 末尾的空 `#` 防止浏览器把原链接 fragment 带入个人中心；实际门户注册的 `redirect_uri` **没有 `#`**。不要向 `account`、管理后台或旧 issuer 发送 token、授权码或密码。

## 1. 先登记，后接入

请 NAccount 管理者为应用登记**独立、启用的 `spa` 客户端**；按环境分开登记。交接三个非秘密值：`client_id`、允许的完整登录回调、允许的登出返回地址。当前两类地址共用 `redirectUris` 列表，逐个登记，不使用通配。生产回调用 HTTPS；桌面端使用系统浏览器，只使用已登记的 loopback 地址和端口或已批准的自定义 scheme。没有自助动态注册承诺。

```text
issuer                   = https://auth.aiaimimi.com
client_id                = <本应用已登记的公开 client ID>
redirect_uri             = https://app.example.org/auth/callback
post_logout_redirect_uri = https://app.example.org/signed-out
response_type            = code
scope                    = openid profile
code_challenge_method    = S256
```

示例业务地址必须替换；不要借用 `naccount-user-portal`、管理员或其他产品的 client。需要长期会话且已获许可时才加 `offline_access`。服务到服务的 `client_credentials` 是另一种流程，不能用它表示某个用户，更不能把其 secret 发给浏览器或桌面安装包。

## 2. 从登录到业务会话

**邮箱邀请注册（3.7.0）：** 推荐继续使用托管 `/login?screen=signup` 并带齐授权参数。
由 NAccount 收集邮箱、密码和邀请码，接入应用不在 URL、OAuth state、日志或客户端配置中传递邀请码。
第三方和无密码登录仅适用于已有身份，不能用于新建账号。正常登录和换令牌的协议不变。

已获准直接使用嵌入式注册的客户端，发布前需适配 `POST /embedded-auth/v1/:sessionId/sign-up`：
在原 JSON 请求中增加必填字段 `invitationCode`（六位 ASCII 数字**字符串**，保留前导零），
与 `email`、`password` 同级，不放在 `attributes`。托管表单提交同名字段。
邀请码缺失、格式不符或校验失败返回 `403 NACCOUNT_INVITATION_INVALID`；
遇到 `429 SECURITY_RATE_LIMITED` 时提示稍后再试，不自动重放注册请求。

1. **开始交易。** 每次生成独立随机 `state`、PKCE `code_verifier`；`code_challenge = BASE64URL(SHA256(ASCII(code_verifier)))`，无 `=` 填充。将 `state`、verifier、创建时间、原 client 和 redirect 绑定本次本地交易；只把 challenge 送上浏览器。跳转至 discovery 的 `authorization_endpoint`，附上表中参数、`state`、`code_challenge`。需要托管面板的注册、找回密码按钮时可改用同 issuer 的 `/login`，参数及安全要求不变；见[面板及发起代码](UNIFIED_LOGIN.md#框架无关的发起示例)。
2. **回调。** 只接受登记的 origin/path，拒绝重复 `code`/`state`/`error`、成功与错误并存、缺少或不匹配的 `state`、过期或已消费的交易。错误回跳同样校验 `state`。交易只消费一次，处理后从地址栏移除这些参数，禁止记入日志。
3. **换令牌。** POST 到 discovery 的 `token_endpoint`，`Content-Type: application/x-www-form-urlencoded`。发送 `grant_type=authorization_code`、`code`、`code_verifier`、**原** `client_id`、**原** `redirect_uri`。用 form 编码器，不手拼参数。公开客户端选择 `token_endpoint_auth_method=none`：不加 `client_secret`，不发 Basic header。
4. **验证身份。** 使用经过验证的 OIDC/JWT 库；只从固定 issuer 的可信 discovery/JWKS 挑选匹配 `kid` 的公钥，限定 `RS256`，校验签名、`iss` 精确匹配、`aud` 包含本 client、`azp`（存在时须为本 client）、`exp`、`iat`、非空 `sub`。不要信任 token 自带的 key URL，不要仅解码就创建会话。**本版 ID Token 没有 `nonce` 回传合同**；若所用 SDK/策略强制要求，请停止接入并说明需求，不要伪造 nonce 或关闭库的签名/issuer/交易检查。
5. **建立自己的业务会话。** 持久身份键用 **`(iss, sub)`**。`GET userinfo_endpoint` 带 `Authorization: Bearer <有 profile scope 的 access_token>`；核对返回 `sub` 与已验证 ID Token 的 `sub` 一致。不要拿 ID Token 调业务 API。昵称、签名、电话等均可能为空或缺失，不以昵称或邮箱做主键。优先让后端/BFF 保管 refresh token，前端只持有受保护的本应用会话；不要记录 token、code、verifier 或回调完整 URL。

## 3. 刷新、撤销、登出是三件事

| 操作 | 请求 / 预期 |
| --- | --- |
| 刷新 | 向 `token_endpoint` POST form：`grant_type=refresh_token`、`client_id`、`refresh_token`。本版返回新 access token，**不轮换 refresh token**；不要用响应中缺失的 refresh token 覆盖原值 |
| 撤销 | 向 `revocation_endpoint` POST form：`token=<refresh_token>`、`token_type_hint=refresh_token`。这个端点要求 `Authorization: Basic BASE64(client_id + ":")`，即有冒号、密码为空；这不是 token 端点的 Basic 登录，不需要分发 secret |
| 退出 | 清理本应用会话；如持有 refresh token 则主动撤销。需要同时退出 NAccount SSO 时，通过浏览器访问 `end_session_endpoint`，传 `client_id`、已登记的 `post_logout_redirect_uri` 和单次退出 `state`，在返回时核对。未登记的地址会回退到此 client 第一项已登记回调。SSO logout 不替代撤销，也不清除其他产品自己的会话 |

## 4. 切换旧产品与验收

- 旧域签发的 ID Token，即使签名公钥相同，也**不能**按新 issuer 接受。切换时清除本应用旧 discovery 缓存和未完成交易，要求用户重新登录；不要把旧 refresh token 转送新域。不需要把 Cookie 域扩大到 `.aiaimimi.com`。
- 原账号库保留不代表业务库里的 `(旧 iss, sub)` 自动变成 `(新 iss, sub)`。要沿用业务记录，须在核实同一实例和主体后执行应用方受控映射，或走有归属证明的重新关联；**不能按邮箱自动合并账户**。
- Passkey 的 RP ID 取 issuer 主机名。旧域登记的凭据不应当作新域凭据；先确认用户有其他可用的登录/恢复方式，再在新域登记。旧邮件链接、外部 OAuth 应用的回调和 JavaScript origin 也需要区分；Google/GitHub 的精确新值见[用户中心 OAuth 配置](USER_CENTER.md#oauth-配置)。

**无凭据预检**（PowerShell，仅读，不能代替真实登录）：

```powershell
curl.exe -sS -D - -o NUL "https://account.aiaimimi.com/?state=probe"
curl.exe -fsS "https://auth.aiaimimi.com/.well-known/openid-configuration"
curl.exe -fsS "https://auth.aiaimimi.com/.well-known/jwks.json"
curl.exe -fsS "https://auth.aiaimimi.com/account/config"
```

首条不要加 `-L`：应为 302，`Location: https://auth.aiaimimi.com/account#`，无 `state`、无 `Set-Cookie`。Discovery 的 `issuer` 与所有端点必须在上述唯一 issuer，支持 `S256` 和 token 认证方法 `none`；JWKS 有可验证的 RSA 公钥；门户配置的 `redirectUri` 精确为 `https://auth.aiaimimi.com/account`。再用**本应用实际登记**完成一次系统浏览器登录、验签、userinfo、刷新（如申请）、撤销、登出及错误回跳。匿名检查、合成测试、邮件已投递和真实第三方授权分别记录。

## 5. 可选的服务端退出通知

3.7.0 默认无接收方。只在目标实例明确登记、本应用完成接收端验收且 discovery 同时声明
`backchannel_logout_supported` 和 `backchannel_logout_session_supported` 时依赖该机制。
它不同于第 3 节通过浏览器访问的退出返回地址。参考 [OIDC Back-Channel Logout](https://openid.net/specs/openid-connect-backchannel-1_0.html)。

1. 让管理员为本环境的 client 登记独立、可直接 POST 的可信 HTTPS 路径。不要从登录请求、回调参数、
   浏览器或令牌内容选择地址。旧登录不回填；参与应用在验证 ID Token 后，用 `(iss, client_id, sid)`
   关联本地业务会话，用户身份仍用 `(iss, sub)`。不要把 sid 当作凭据或用户主键。
2. 接收 `application/x-www-form-urlencoded` 的单个 `logout_token`。独立验证受信 JWKS 的
   `RS256`、`kid`、`typ=logout+jwt`、精确 issuer 和本 client audience、近期 `iat`、`exp`、
   非空 `jti` 和 `sid`。要求 `events` 含 `http://schemas.openid.net/event/backchannel-logout`
   对应的空对象，禁止 `nonce`。不得接受 ID Token、access token 或使用通知建立新登录。
3. 按上述会话键幂等失效所有匹配的本地会话，保留其他账号和其他浏览器。原子记录已处理的
   `(iss,jti)`，短时保留已注销 sid 防止迟到的登录回调重建会话。成功或已经失效返回 200/204；
   不要重定向、返回敏感细节或记录原始令牌。通知超时或重试可能重复，重试会生成新的签名和 jti。
4. 验收同一人双浏览器、另一用户、单个/其他/全部退出、失效签名与不同 audience、重复通知、暂时不可用。
   没有 sid、没有订阅或通知失败时保留本应用过期策略；敏感访问继续在线检查。示例接收逻辑仅见
   `server/src/tests/logoutReceiver.ts` 测试夹具，不是生产接收服务。
