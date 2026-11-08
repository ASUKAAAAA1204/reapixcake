# 桌面端 TLS 证书校验与证书固定（a5）

> 日期：2026-11-06 · 对象：`pixcake.exe`（10.1.0-271，VMProtect）与运行期网络栈
> 关联：`specs/auth-sign.md` §TLS、`exports/endpoints.md` §原生网络栈、`exports/p4-flows/`

## 1. 结论

**桌面客户端未发现代码层证书固定（certificate pinning）的证据。** 业务 API 走 Qt5Network → OpenSSL，没有看到嵌入式证书、指纹比对或自定义校验回调。本轮 attach 到已运行进程完成了运行期直证：OpenSSL 校验模式被置为 `SSL_VERIFY_NONE`（`SSL_CTX_set_verify mode=0, callback=null`），`QSslSocket::ignoreSslErrors` 在每次 TLS 连接时被调用，`SSL_get_verify_result` 从未被查询。可信度：静态＝中高；运行期＝高（见 §5）。

直接推论：用受控 CA 做中间人本应可行，但**桌面业务 API 不读系统代理**，所以代理型抓包只能命中 `unleash`，这与「有无固定」是两件独立的事。

## 2. 静态证据

| 检查项 | 结果 | 说明 |
|---|---|---|
| 静态导入表 | 仅 `Qt5Core/Qt5Gui/Qt5Widgets/Qt5WebEngine*` | `Qt5Network.dll` 为运行期动态加载，TLS 代码不在导入表内 |
| 内嵌证书 | 安装目录与 `pixcake.exe` 内 `.pem` 命中 **0** | 无 `QSslCertificate` 常量、无 base64 证书块 |
| 关键词 | 无 `pinning` / `root certificate` / `CertificatePinner` | 与 Android 主包一致（Android 侧已于 2026-11-05 全量 smali 否证） |
| Qt TLS 符号 | 存在 `QSslSocket`、`sslErrors`、`ignoreSslErrors`、`setPeerVerifyMode` | 说明走 Qt 标准 TLS 状态机，未见额外的指纹校验层 |
| 代理行为 | 业务 API 直连、不读系统代理；仅 `unleash` 走代理 | `exports/endpoints.md`；mitmproxy 两轮只命中 `unleash` |

补充：`unleash` 经代理验证为「无固定」；业务主机未经代理，因此不能由 `unleash` 反推业务主机行为，但静态面同样没找到固定实现。

## 3. 既往运行期观测（间接证据）

| 观测 | 结果 | 与固定判定的关系 |
|---|---|---|
| Frida 钩 `Qt5Network!QSslSocket::writeData/readData` | 启动窗口取得 69 条去重请求 / 9 主机 | 明文在 TLS 前可取 → 校验发生在 OpenSSL 层，非应用层自校验 |
| 改钩 `libssl-1_1-x64!SSL_read/SSL_read_ex` | 21 条响应 / 20 端点 | 说明业务 TLS 由外部 OpenSSL 承载 |
| 云端生成期间 `writeData` / `SSL_write` | **0 命中**（进程已挂 6 条 443 连接） | 生成请求走另一条连接/封装层，不能据此判定固定 |

以上只能证明「校验位置在 OpenSSL/Qt 层」，**不能单独证明无固定**；固定逻辑完全可能以 `SSL_CTX_set_verify` 回调或握手后 `X509` 摘要比对实现。

### 本轮 attach 运行期直证（2026-11-06 19:03–19:06，pid 37412）

探针 `scripts/p4_cert_aigc_probe.py --pid 37412` 只钩外部 DLL（Qt5Network / libssl / libcrypto），不碰 `pixcake.exe` 内部地址。旧的一次性 spawn 会话（`exports/p4-flows/cert-aigc-probe.jsonl`，启动期 13 钩）同样得到 `mode=0`。

| 钩点 | 事件数 | 结果 |
|---|---|---|
| `libssl!SSL_CTX_set_verify` | 5 | **`mode=0`（VERIFY_NONE）、`callback=0x0`** |
| `Qt5Network!QSslSocket::ignoreSslErrors` | 8 | 每次 TLS 连接均被调用（`host` 为空串） |
| `Qt5Network!QSslSocket::startClientEncryption` | 8 | 与 `ignoreSslErrors` 1:1 成对 |
| `libcrypto!X509_verify_cert` | 8 | 返回值 **1**（链校验执行且证书链有效） |
| `libssl!SSL_get_verify_result` | 0 | **从未查询校验结果** |
| `Qt5Network!setPeerVerifyMode` | 0 | 应用未显式设置 peer verify 模式 |
| `Qt5Network!QSslSocket::connectToHostEncrypted` | 0 | 客户端走 `connectToHost` + `startClientEncryption`，主机名由明文 `Host` 头归因 |

观测到的业务主机（来自 TLS 前明文 HTTP `Host`）：`api.pixcakeai.com`（GET `aigc_points`、POST `comfy/aigc/workflows`、POST `aigc/task/generate`、POST `aigc/task/clean`）、`fast.pixcakeai.com`（结果 `.fbs` 下载，见 `specs/aigc-task-request.md`）。原始事件：`exports/p4-flows/cert-aigc-attach.jsonl`（交付前已脱敏）。

解释：若存在证书固定，应出现非空的 `SSL_CTX_set_verify` 回调或握手后的 `X509_digest`/公钥比对；本样本回调为空、校验结果不被查询，且应用无条件忽略 SSL 错误 → **无固定**，同时说明该客户端对这些业务主机实际处于「不校验」状态。

## 4. 若存在固定，静态上应出现的形态（用于自查）

- `SSL_CTX_set_verify` 的第二参数带 `SSL_VERIFY_PEER` 且回调非空；
- 握手后调用 `X509_digest` / `X509_get_pubkey` 与内置常量比较；
- 或 Qt 层 `connect(reply, &QNetworkReply::sslErrors, ...)` 后做指纹判定；
- 二进制内含 DER/PEM 证书或 32/64 位 hex 指纹常量。

本样本上述四类均未命中。因此静态判定为「无固定」，残余风险集中在 VMProtect 虚拟化段（字符串/常量可能被隐藏）。

## 5. 直接验证：已执行项与剩余边界

已执行（attach 到已运行进程，无需重启、不消耗额度）：§3 的 1–3 步全部完成，结果见上表——`mode=0`、`ignoreSslErrors` 无条件调用、`SSL_get_verify_result` 零查询、无自定义回调。由此可判定「无证书固定」，且校验链结果不参与信任决策。

未执行（明确边界）：第 4 步「受控 CA + hosts 重定向到业务主机，观察握手是否被拒」未做。鉴于校验模式已被置为 `VERIFY_NONE` 且应用忽略所有 SSL 错误，预期不会被拒；但该实验需改本机 hosts 与证书环境，不作为交付必要条件。

复现：`& tools\pyenv\Scripts\python.exe REA\scripts\p4_cert_aigc_probe.py --pid <pixcake_pid> --secs 300 --out REA\exports\p4-flows\cert-aigc-attach.jsonl`（仅挂外部 DLL，spawn 模式会让客户端卡在启动，故用 attach）。

## 6. 边界与置信度

- 结论边界：**桌面无代码层证书固定**（静态中高 + 运行期高）；「业务主机在受控 CA 下是否被拒」未实测（预期不拒，因 `VERIFY_NONE` + `ignoreSslErrors`）。
- 不影响 REA 交付主体：证书固定属 P4 安全面，已在 `report.md` Q5 标注为已知边界；本轮不新增额度消耗、不改安装包。
- 交叉参考：`specs/mobile-notes.md` §7（Android 无 `CertificatePinner`、无自定义 TrustManager）。
