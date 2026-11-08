# 鉴权与签名（P4-4）

## 结论摘要

| 项 | 结论 | 证据 |
|---|---|---|
| 登录方式 | 账号密码/短信登录，另带设备验证接口 `/v2/app/verify` | 日志 `pixuser-api.pixcakeai.com` 调用 |
| 会话凭证 | 服务端签发 JWT（HS256），请求头 `Authorization: <JWT>`（**无 Bearer 前缀**） | `exports/p4-auth-header-hits.jsonl` |
| 本地存储 | `base.db` 表 `user`，字段 `token`（空）与 `tokenV2`（256 hex = 128 B 不透明令牌） | `exports/p4-base-db-samples.json` |
| 令牌换发 | `/v1/api/user/get_channel_token`、`/v1/api/user/get_global_refresh_channel_token`、`/v1/api/project/get_project_channel_token` | `exports/p4-endpoints.json` |
| 临时云凭证 | `/v2/api/user/sts_token`（link-api）→ STS，供 OSS 上传 | 同上 + `TsOss.dll` |
| 请求签名 | **未发现**请求级 HMAC/时间戳/随机数签名；仅依赖 JWT + 服务端下发签字 URL | 日志与二进制均无 `sign_type`/`X-Sign` 命中 |
| 设备指纹 | 请求头 `Device-Id: 39 字符`（32 hex + 后缀），全部业务请求固定携带；登录链另有 `/v2/app/verify` | `exports/p4-flows/native-requests.jsonl` |

## 一次完整鉴权链（可复述）

1. 启动 → `POST https://pixuser-api.pixcakeai.com/v2/app/login`（账号凭证/设备信息）获得会话。
2. 如需设备校验：`POST /v2/app/verify`。
3. 客户端将返回的 `tokenV2`（128 B 不透明串）写入 `base.db:user.tokenV2`，同时缓存 `user_id`、`merchant_id`、`organizationInfo`。
4. 业务请求由 `api.pixcakeai.com` 等主机发起，统一头 `Authorization: <JWT HS256>`；JWT 由服务端基于 tokenV2/通道令牌签发。
5. 访问云项目/云空间：`link-api` 提供 `/v1/api/cloud/info`、`/v1/api/project/list`，并按需换取项目级通道令牌。
6. 需要对象存储读写：`link-api /v2/api/user/sts_token` 换取临时凭证，或直接取服务端已经签好的 OSS URL（见 `oss-flow.md`）。
7. Token 过期/失效时通过 `get_global_refresh_channel_token` 刷新，无需重新输入密码。

## 安全观察

- JWT 为 HS256：客户端仅持有签发结果，不能自签；密钥在服务端。
- `tokenV2` 为不透明随机串，不是 JWT 本身；两者分离，降低令牌泄露面。
- 未见客户端参与 OSS 签名：`OSSAccessKeyId` + `Signature` 均由服务端生成（服务端持有 AccessKeySecret）。
- 计划中的“反调试/完整性校验”确有：`pixcake.exe` 带 VMProtect，对内部 `.text` 下断点会触发进程退出（P2 阶段已复现两次）。

## 运行期实测请求头（2026-11-04 04:50）

方法见 `exports/endpoints.md`「逐请求明文」：Frida spawn 后 hook `QSslSocket::writeData`，共 69 条请求 / 9 主机。所有业务主机的鉴权形态一致：

```
POST /v2/api/token/info HTTP/1.1
Host: api.pixcakeai.com
Cake-Appid: 1
Authorization: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.<payload>.<sig>   # 343 字符，裸 JWT
X-Request-Id: <毫秒时间戳>-<uuid>-<pid>
Cake-Version: 10.1.0-271
App-Version: 10.1.0-271
If-Range-Mode: 0
Ts-AppId: 1
Ts-Version: 10.1.0-271
Device-Id: <39 字符>
X-Request-Timestamp: <13 位毫秒>
track-point: %7B...%7D   # app/app_device_id/app_type/event_time/os/session_id/source_sid/timezone_offset
Cookie: acw_tc=<token>
Content-Length: 55
Connection: Keep-Alive
Accept-Encoding: gzip, deflate
Accept-Language: zh-CN,en,*
User-Agent: Mozilla/5.0
```

要点：

1. `Authorization` 的 JWT payload claim 键实测为 `account_id / app_id / env / exp / login_tag / machine_id / openid / org_id / phone / session_key / token_type / user_id`（值含手机号与用户 ID，落盘文件已打码/脱敏）。`env` 为 `prod`，`token_type` 为整数。
2. **仍无请求级签名**：`X-Request-Id` / `X-Request-Timestamp` 只是追踪与时钟，`track-point` 是埋点上下文；篡改任一头部不影响请求被受理的形式证据未做（不做越权测试）。
3. `unleash` 使用另一种 69 字符 token（同为裸放 `Authorization`），与业务 JWT（343 字符）不同源 → 功能开关与业务 API 的凭证独立。
4. `link-api` 的 `Authorization` 同为 343 字符（业务 JWT），`sts_token` / `get_channel_token` 仍以该 JWT 调用，返回的通道令牌再用于后续链路。
5. `Cookie: acw_tc` 由服务端下发（阿里云 WAF），客户端不生成。

## 未覆盖

- JWT 的签名密钥与服务端校验逻辑不在客户端（HS256 对称，客户端仅持有签发结果）。
- JWT payload 的完整值（手机号/user_id/org_id/exp）已在落盘文件中脱敏，未做越权或重放测试。
- TLS 证书固定：仅 `unleash` 经代理验证为「无固定」；业务 API 走直连且在内核 TLS 前挂钩，未经过代理，因此桌面“业务主机是否固定证书”仍未直接验证（客户端二进制未见 `cert.pem` 固定证书）。Android 端已于 2026-11-05 全量 smali 静态核验：APP 主包无 `CertificatePinner`、无自定义 TrustManager，`cert.pem` 仅用于 MSA OAID，判**无代码层 pinning**（见 `specs/mobile-notes.md` §7）。
