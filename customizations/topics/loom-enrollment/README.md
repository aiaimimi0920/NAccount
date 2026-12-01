# loom-enrollment

Loom 安装注册与受限一次性入网凭据（`0052_naccount_loom_enrollment.sql`、`/api/loom/v1/*`）：
- 提供基于 Ed25519 签名证明与用户绑定（`loom.bind`）的只读注册发现及一次性票据签发/核销（`loom.enroll.consume`）。
- 所有变更均在 SQLite 语句内核验活动用户、`securityVersion`、启用应用及 `user_app_consent`，被撤销绑定不可复用或自动恢复。
- 验证：`src/__tests__/normal/loom-enrollment.test.ts` 覆盖真实 RSA JWT、Ed25519、并发核销与权限边界。
