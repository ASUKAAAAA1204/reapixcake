# REA 脚本索引与复现说明

所有脚本只读本机安装副本，产物写入 `REA\exports\`；不修改安装包、不绕过付费授权、不二次分发素材。

## 环境

| 项 | 值 |
|---|---|
| Python | `D:\programss\REA\tools\pyenv\Scripts\python.exe`（含 `pefile`、`capstone`、`pyelftools`、`lz4`、`apkid`） |
| JDK | Temurin 17（apktool / jadx 用） |
| 客户端 | `D:\programss\REA\像素蛋糕\pixcake_2`（桌面 10.1.0-271） |
| APK | `D:\programss\REA\像素蛋糕\像素蛋糕.apk`（2.1.0 / 20100093） |
| 证据 | `REA\exports\`，规格 `REA\specs\`，大件 `REA\artifacts\` |

约定：脚本内的路径常量已写死为上述位置，换机时改脚本头部的常量即可。

## P0 基线

| 脚本 | 产物 |
|---|---|
| `p0_hash.ps1` | `artifacts\00-baseline\hashes.csv` |
| `p0_snapshot.ps1` | `artifacts\00-baseline\proctree.txt`、`ports.txt` |

## P1 接口面

| 脚本 | 产物 |
|---|---|
| `p1_mcp_dump.py` | `exports\mcp-schema.json`、`exports\mcp-notes.md`（`tools/list` 受 beta 门禁，`tool_count=0`） |
| `p1_mcp_static_extract.py` | `exports\mcp-tools-static.json`（离线从 `pixcake.exe` 提取 58 个 schema、31 个 `[XxxTool]` 类，按引用点配对 39 个 schema） |
| `p1_cdp_probe.py` | `exports\cdp-targets.json`、`exports\cdp-probe.json` |
| `p1_ipc_connect.py` | `exports\ipc-protocol.md` 的实测部分 |

## P2 资源

| 脚本 | 产物 |
|---|---|
| `p2_rcc_extract.py` / `p2_rcc_probe.py` | `exports\rcc\`、`exports\rcc-manifest-*.json` |
| `p2_pixcook_scan.py` | `exports\pixcook-manifest.json`、`exports\pixcook-tar-headers.json` |
| `pixcook_payload_probe.py` | `exports\pixcook-payload-probe.json` |
| `p2_decrypt_all.py` / `p2_decrypt_verify.py` | `exports\effect-decrypted\`（831 份 effect.json） |
| `p2_material_index.py` | `exports\material-index.csv` |
| `p2_pixcook_probe.py` / `p2_capture_v2.py` / `p2_roi_scan.py` / `p2_memscan.py` | 读取行为与内存命中（`exports\capture-v2.jsonl` 等） |
| `p2_*`（`cipher_probe`、`crib_test`、`xor_analyze`、`transform_sweep`、`determinism`、`key_search`、`plain*`、`disasm*`） | P2 期间用于排除错误假设的探测脚本，结论已归档在 `specs\pixcook.md` |

## P3 引擎静态

| 脚本 | 产物 |
|---|---|
| `p3_shader_index.py` | `exports\p3-shader-index.json`（811 shader） |
| `p3_rdoc_frida.py` | 运行期：Frida spawn 预加载 `renderdoc.dll`（probe/run 两模式；目标进程内 `RENDERDOC_GetAPI` 被保护层拦截，仅作留证） |
| `p3_rdc_xml_summary.py` | `exports\p3-rdc-summary.json`（对 `renderdoccmd convert -c xml` 产物做 draw/shader/buffer/texture 汇总） |
| `p3_worker_gl_hook.py` | 运行期：attach `pix-worker`，hook `glGetUniformLocation`/`glUniform*`/`glUseProgram`/`glDraw*`/`glTexImage2D`/`glBufferData`，产物 `exports\worker-gl\worker-gl-<pid>.jsonl` |
| `p3_worker_ipc_hook.py` | 运行期：hook `ReadFile/ReadFileEx` 抓管道报文（负结果：只命中日志写入），产物 `exports\worker-ipc\ipc-<pid>.jsonl` |
| `p3_worker_qt_ipc.py` | 运行期：hook `Qt5Network!QLocalSocket::readData/bytesAvailable/open/close`（负结果：预览阶段 worker 不参与，0 条），产物 `exports\worker-ipc\qtrw-<pid>.jsonl` |
| `p3_worker_nt_ipc.py` | 运行期：hook `ntdll!NtCreateFile/NtReadFile/NtWriteFile`（拿到 worker 打开的 effect.json 路径；异步读停在 `STATUS_PENDING`），产物 `exports\worker-ipc\nt-<pid>.jsonl` |
| `p3_preset_diff.py` | 磁盘差分：`--baseline` 快照 `export_cache\preset`，随后列出新增 preset 并解析 `Params`，产物 `exports\p3-preset-baseline.json`、`p3-preset-diff-<HHMMSS>.json` |
| `p3_liquify_decode.py` | 无 schema 的 FlatBuffers 启发式解析器，用于 `opt_record\liquify\*.bin`（输出 root/vtable/vector 结构树） |
| `p3_liquify_scan.py` | 扫描 `opt_record\liquify\*.bin` 载荷中的 `int16 (x,y)` 平滑序列与 `FF` 哨兵，输出 `exports\p3-liquify-scan.json` |
| `p3_model_scan.py` | 解析 pixcook 数字条目的真实载荷（块头 size 字段按八进制/十进制），统计 2087 条载荷的签名、熵与 FlatBuffers 根表命中，输出 `exports\p3-model-scan.json` |
| `p3_model_locate.py` | 逐条计算数字载荷 md5 并与三个原生二进制内嵌 32-hex 比对（模型清单），同时查本地库配置与外置模型缓存，输出 `exports\p3-model-locate.json` |
| `p3_model_payload_structure.py` | 对 md5 命中的模型载荷做结构剖析（全长熵、字节位置 mod 4 分布、float32 合理性、96 B 常量槽位），输出 `exports\p3-model-payload-structure.json` |
| `p3_model_hook.py` | Frida 挂 `pix-worker.exe` 的 `LookupModelPath(0x3538a0)`/`appendModel(0xf5a7f0)`/`CreateFileW`；`--watch` 可捕获进程启动期，每实例输出 `exports\p3-models\model-hook-*.jsonl` |
| `p3_so_model_decrypt.py` | 静态核验 190 条模型载荷是否走 `PixMemory*`/PIXF（清单入口、Java 部署、加载链调用点、10 种 key × 6 条载荷试解、长度/尾标/公共头/近重复对统计），输出 `exports\p3-model-decrypt-probe.json`；结论＝无 key 可还原 |
| `p3_board_state.py` | 板块 1/2/3/4/5/6/8 取证：工程态 `c_p_f_e`/`c_p_o_p`（`configJsonStr`/`toningJsonStr` 分段计数）、历史归档 zip manifest、`reportcache.db`、着色器 uniform、二进制关键词计数 → `exports\p3-board-state.json` |
| `p3_string_evidence.py` | 从 `pix-worker.exe`/`pixcake.exe` 提取调色/图像/智能消除/AI 超清/污点修复/图层实现符号 → `exports\p3-local-tools.txt` |
| `p3_aigc_capture.py` | AIGC 单次额度采集：`libssl!SSL_write/SSL_read` 原始分片、`QNetworkAccessManager::post` 请求体、`qUncompress` 压缩/解压对、`QImage::fromData` 待解码字节；`--follow` 自动 attach 新 worker → `exports\p3-aigc-shot\` |
| `p3_parse_static.py` | 反汇编 `FbsAIGCResponseHandlerBase::handleResponseParse`（RVA `0x491c382`），解析 172 个 call 与 15 条语义字符串锚点 → `exports\p3-parse-static.json` |
| `p3_preflight.py` | 额度与工程基线快照（进程、日志额度行、工程实例、exe 哈希）→ `exports\p3-aigc-shot\baseline.json` |
| `p3_extract_aigc.py` | 从已重组抓包拆出 `aigc/task/generate` 的 multipart 部件与 `.fbs` 记录 → `exports\p3-aigc-shot\artifacts\` + `extract-report.json` |
| `p3_crypt_probe.py` | 零额度：hook `bcrypt!BCryptDecrypt/Encrypt/GenerateSymmetricKey/ImportKey` 与 `libcrypto!EVP_DecryptInit_ex/CipherInit_ex/DecryptUpdate/AES_*`，验证 `FXIP`/`.fbs` 是否走标准密码库（结果：0 命中，产物 `exports\p3-crypt\`） |

## P4 网络

| 脚本 | 产物 |
|---|---|
| `p4_url_scan.py` / `p4_binary_urls.py` / `p4_api_paths.py` / `p4_log_endpoints.py` | `exports\endpoints.md`、`exports\p4-endpoints.json` |
| `p4_auth_scan.py` | `exports\auth-sign.md`、`exports\oss-flow.md` |
| `p4_capture.py` + `p4_ssl_capture.js` / `p4_unpin.js` | `exports\p4-flows\`、`exports\p4-runtime-sample.json` |
| `p4_native_ssl_hook.py` | 运行期：Frida spawn `pixcake.exe`，hook `Qt5Network!QSslSocket::writeData` + `libssl!SSL_read/SSL_write`，落盘 `exports\p4-flows\native-ssl-rx.jsonl`（明文请求/响应） |
| `p4_cert_aigc_probe.py` | 运行期：`--pid` attach 或 spawn `pixcake.exe`，hook `SSL_CTX_set_verify`/`SSL_get_verify_result`/`SSL_write`/`X509_verify_cert` 与 `QSslSocket::ignoreSslErrors`/`startClientEncryption`，用于证书固定判定与 AIGC 明文请求抓取；产物 `exports\p4-flows\cert-aigc-*.jsonl`（凭证已脱敏）。注意 spawn 模式会让客户端卡在启动，实操用 attach |
| `p4_native_parse.py` | 解析请求方向：按 SSL 连接归并头/体，输出 `exports\p4-flows\native-requests.jsonl`、`exports\p4-native-summary.json`（敏感头脱敏） |
| `p4_native_rx_parse.py` | 解析响应方向：按 `SSL*` 拼接分片、解析 HTTP/响应体并与请求配对，输出 `exports\p4-api-responses.json`、`exports\p4-flows\native-pairs.jsonl`（凭证/JWT 脱敏，并就地清洗原始 jsonl） |
| `p4_db_inspect.py` / `p4_db_scan.py` | 本地库中的端点与令牌 |

## P5 Android

| 脚本 | 产物 |
|---|---|
| `p5_apk_scan.py` | `exports\p5-apk-scan.json`、`exports\p5-dex-strings\` |
| `p5_assets_deep.py` | `exports\p5-assets-deep.json` |
| `p5_ts_probe.py` / `p5_assets_deep.py` | `exports\p5-ts-probe.json` |
| `p5_crosscheck.py` / `p5_effect_crosscheck.py` | `exports\p5-crosscheck.json`（1381 个重合 ID） |
| `p5_android_run.py` + `p5_android_probe.js` | `exports\p5-device\probe-*.jsonl`（**需 arm64 真机 + root**）：模块/符号普查、`PixCookNative` 模型符号调用追踪、`SSLContext.init`/`TrustManagerImpl`/`okhttp3.CertificatePinner` 观测 |

清单与加固（本轮新增）：

```powershell
java -Xmx4g -jar tools\apps\apktool\apktool.jar d -s --no-assets -f `
  -o REA\exports\apk\decode "像素蛋糕\像素蛋糕.apk"
tools\pyenv\Scripts\apkid.exe "像素蛋糕\像素蛋糕.apk" > REA\exports\apk\apkid.txt
```

产物：`exports\apk\decode\AndroidManifest.xml`、`exports\apk\apkid.txt`、汇总 `exports\apk\manifest.md`。

## P6 载荷算法与交付

| 脚本 | 产物 |
|---|---|
| `p6_ts_format_census.py` | `exports\p6-ts-format-census.json` |
| `p6_ts_header_structure.py` | `exports\p6-ts-header-structure.json` |
| `p6_decompress_trial.py` | 旧版（lz4/zstd 分支有缺陷，仅作历史对照） |
| `p6_decompress_trial2.py` | `exports\p6-decompress-trial2.json`（zstd/lz4/brotli/zlib/gzip 按正确 API 复测，0/12） |
| `p6_ts_format_probe2.py` | `exports\p6-ts-format-probe2.json`（单字节 XOR / 偏移 inflate / ASTC-ETC2 块统计 / 96 B 准周期） |
| `p6_ts_record_layout.py` | `exports\p6-ts-record-layout.json`（96 B 记录内 24 个 u32 槽位的字段表与校验和检验） |
| `p6_ts_plaintext.py` | `exports\p6-ts-plaintext\` |
| `p6_mt19937_test.py` / `p6_fixed_keystream_test.py` | 控制台（MT19937-64 试解、同长 XOR） |
| `p6_pixcipher_test.py` | `exports\p6-pixcipher-test.json`（完整变换回归，12×6 组 0 命中） |
| `p6_find_decrypt.py` / `p6_find_decrypt2.py` / `p6_desktop_xref.py` | `exports\p6-crypto-locate*.json`、`exports\p6-desktop-xref.json` |
| `p6_disasm.py <hex_rva> [count]` | 桌面 PE 指定 RVA 反汇编（capstone） |
| `p6_so_disasm.py <hex_va> [count]` | Android so 指定 VA 反汇编（`sh_addr == sh_offset`，可直接切片） |
| `p6_so_xref.py` | `exports\p6-so-xref.json` |
| `p6_so_ts_ref.py` | `exports\p6-so-ts-ref.json`（定位 `"ts_resources"` 字符串的 ADRP+ADD 引用点并反汇编，确认引擎按目录根枚举而非按资源键硬编码） |
| `p6_evidence_check.py` | `exports\p6-evidence-check.json`（扫描 27 份文档的 `file:///` 链接与反引号路径引用，逐条校验存在性；计划表的早期目标产物名计入 `exempt` 例外） |
| `b1_pixmem_hook.py` | 运行期：attach 全部 `pix-worker.exe`，按 RVA hook `0x100e5b0`/`0x306af80`/`0x8c6b7e0`，产物 `exports\b1-worker\pixmem-calls.jsonl` |
| `b1_loader_static.py` | 离线：`0x8c6ae80` 调用方与资源关键词 xref 交集，产物 `exports\b1-loader-static.json`（结论：唯一调用方属 TSPresetManager） |

## 运行期脚本（需在场，非离线可跑）

| 脚本 | 用途 |
|---|---|
| `p2_attach_safe.py` / `p16b_frida_hook.py` / `p16b_frida_exports.py` / `frida_hooks.js` | Frida attach 与导出枚举 |
| `p4_capture.py` / `p4_unpin.js` | 业务请求抓取与 unpinning |
| `p16b_multi.py` | 多进程采集 |
| `b1_pixmem_hook.py` | `pix-worker` 的 PixMemory 加解密入口与 key getter 挂钩（B1） |

## P6 出口核验（2026-11-05）

**脚本可重跑**：对 4 个纯离线脚本连续重跑并比较产物 SHA256（重跑前后一致，均为字节级确定）：

| 脚本 | 产物 | 重跑耗时 | SHA256 一致 |
|---|---|---|---|
| `p6_ts_record_layout.py` | `exports\p6-ts-record-layout.json` | 0.29 s | 是（`53124D72…2B1AF5`） |
| `p6_pixcipher_test.py` | `exports\p6-pixcipher-test.json` | 秒级 | 是（`CF323A22…DA45350`） |
| `p3_shader_index.py` | `exports\p3-shader-index.json`、`p3-effect-mapping.json` | 秒级 | 是（`8C582EA0…B6E0`、`786FC684…179D665`） |
| `p2_rcc_probe.py` | `exports\pixcook-probe.json` | 秒级 | 是（`4329AB99…AC28F7`） |

**证据索引完整**：`p6_evidence_check.py` 扫描 27 份文档（`report.md`、`scripts/README.md`、`specs/*.md`、`exports/*.md`、执行计划），共 413 条引用，**0 条真实悬空**；24 条计入 `exempt`，全部来自执行计划表的早期目标产物名（改名对照见执行计划 §10.2）与已注明清理的旧日志（`runtime-hook-notes.md` 引用的 `runtime-capture.jsonl`）。

复现命令：

```powershell
D:\programss\REA\tools\pyenv\Scripts\python.exe REA\scripts\p6_evidence_check.py
```

## 已知不可复现项

1. MCP 工具清单：服务端对非 beta 账号返回 `Non-beta users cannot use pixcake mcp for now.`，脚本只能记录失败原因，无法取得 schema。
2. 桌面 `PixMemory*` 实现：`0x100e5b0`、`0x306af80` 被 Virbox 虚拟化，静态反汇编只能看到 `jmp` 分发器。
3. 真机动态：无设备，Android hook 一律未执行。
