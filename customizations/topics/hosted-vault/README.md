# hosted-vault

NAccount 第三方账户云端加密托管与个人中心头像能力（`0053_naccount_hosted_vault.sql`、`/api/vault/v1/*`）：
- **第三方账户云端加密托管（`/api/vault/v1/accounts`）**：为已认证的活动用户（限定 `naccount-user-portal` 与已授权的 Loom SPA 客户端）提供第三方平台凭据的列表、单条/批量同步写入、按需解密读取（`reveal`）与删除接口。所有秘密字段在服务端使用 KV `sessionSecret` 经 WebCrypto `HKDF-SHA256` 逐用户逐条目派生密钥，配合 `AES-256-GCM` 与绑定 `(userId, id, platform, authMode)` 的 AAD 加密落盘至 D1，列表接口不返回明文。
- **头像存储与 OIDC 透出**：`naccount_profile` 新增受控 `avatar` 字段，支持个人中心裁剪上传与 `PATCH /account/api/profile` 校验保存，并在 `GET/POST /oauth2/v1/userinfo` 中按标准 `picture` 字段透出；个人中心新增「托管账户」页签用于查看与移除云端托管条目，自助注销与后台删号同步清理托管数据。
- **验证**：`src/__tests__/normal/hosted-vault.test.ts`、`account-profile.test.ts`、`account-security.test.ts`、门户 UI 测试、`tsc --noEmit` 与双端构建。
