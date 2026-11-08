# 风控与防护面（P4-6）

## 已确认存在

| 机制 | 位置 | 证据 |
|---|---|---|
| 设备/登录验证 | `pixuser-api.pixcakeai.com/v2/app/verify` | 日志调用记录 |
| 会话令牌 | `Authorization: <JWT HS256>` + `base.db:user.tokenV2` | `exports/p4-auth-header-hits.jsonl`、`exports/p4-base-db-samples.json` |
| 令牌刷新 | `/v1/api/user/get_global_refresh_channel_token` | `exports/p4-endpoints.json` |
| 预签名有效期 | OSS URL `Expires` ≈ 24 h | `exports/oss-flow.md` |
| 功能开关 | `unleash.pixcakeai.com` | `exports/p4-binary-urls.txt` |
| 崩溃/异常上报 | `sentry-o566200.pixcakeai.com` | 同上 |
| 行为埋点 | `ingest-api.pixcakeai.com /v1/event/send` | `exports/p4-endpoints.json` |
| 二进制完整性 | `pixcake.exe` VMProtect；对内部 `.text` 下断点即退出 | P2 阶段两次复现（`exports/p2-decrypt-verify.txt` 背景记录） |
| 云端版本/配置校验 | `api.pixcakeai.com /v2/api/config`、`/v1/url/info?name=cake_config` | 日志 |

## 未观察到 / 未验证

| 项 | 状态 |
|---|---|
| 图形验证码 / 滑块 | 当前日志无 captcha 相关请求 |
| HTTP 429 / 频控提示 | 未出现 |
| 请求级 HMAC、nonce、时间戳签名 | 二进制与日志均无 |
| TLS 证书绑定（pinning） | 已部分验证：mitmproxy CA 装入用户根库后，`unleash.pixcakeai.com` 可完成握手（`exports/p4-runtime-sample.json`）；业务 API 未在窗口内产生请求，无法判定 |
| 多设备互踢 / 异地登录 | 未验证 |
| 授权失败后的降级行为 | 未触发 |

## 结论

风控主要依赖**服务端签发的短期令牌 + 设备验证 + 预签名 URL 时效**，客户端侧没有额外的请求签名层；二进制完整性由 VMProtect 承担。

P4-1/P4-2 实测补充：功能开关请求可被中间人解密并通过系统根证书校验，说明至少该链路没有证书固定；但业务 API 在两个抓包窗口内未产生流量（用户仅操作本地项目），且 `libssl` 明文钩子无输出，说明业务 API 使用另一套网络栈（CEF/BoringSSL 或自研 HTTP）。因此“业务 API 无 pinning”仍属未证结论，需在 CEF 请求层或 TsHttp 挂钩后补测。
