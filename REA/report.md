# 像素蛋糕（PixCake 10.1.0-271）REA 交付报告

> 范围：本机自有安装副本 `D:\programss\REA\像素蛋糕\pixcake_2` 与 `像素蛋糕.apk` 的静态/运行期只读分析；不改安装包、不绕过授权、不二次分发素材与模型。
> 结论均附证据路径（相对 `D:\programss\REA\REA`）。置信度：高＝多源印证，中＝单一来源可复现，低＝推断。

## Q1 进程与模块组成

| 进程 | 职责 | 证据 |
|---|---|---|
| `pixcake.exe` | Qt5 主 UI/业务外壳，VMProtect 保护，静态链接 Qt | `artifacts/00-baseline/proctree.txt`、`die-pixcake.json` |
| `pix-worker.exe` | 修图/渲染 worker（PixCook 引擎、AI 推理、导出） | `modules-pix-worker-*.txt`、`die-pix-worker.json` |
| `pix-camera-link.exe` | 相机无线联机 | `modules-pix-camera-link-13716.txt` |
| `pixd.exe` | 本地守护/辅助服务 | `artifacts/00-baseline/proctree.txt` |
| `pixcake-mcp.exe` | stdio ↔ 命名管道 `\\.\pipe\pixcake-mcp` 桥（工具面受账号 beta 门禁） | `exports/mcp-notes.md` |
| `CefViewWing.exe` / `QtWebEngineProcess.exe` | CEF 与 QtWebEngine 双 Web 内核 | `modules-CefViewWing-*.txt`、`modules-QtWebEngineProcess-*.txt` |
| `crashpad_handler.exe` | 崩溃采集 | `modules-crashpad_handler-*.txt` |

通信：MCP 走 stdio；UI↔worker 走本地 QLocalSocket（`PixCake-qt_pro-pix-*`）；Web 前端走 QWebChannel；CEF 调试口 `127.0.0.1:9004`。置信度：高。

## Q2 三层接口

- **MCP**：协议层已打通（stdio JSON-RPC 2.0，`protocolVersion` 2025-06-18）。`tools/list` 被服务端拒绝：`Non-beta users cannot use pixcake mcp for now.`，当前登录态非 beta → `exports/mcp-schema.json` 的 `tool_count` 为 0。真实服务常驻 `pixcake.exe` 的 `PixCakeMcpServer`（命名管道 `\\.\pipe\pixcake-mcp`），`pixcake-mcp.exe` 仅是桥；按计划边界不做门禁绕过。**2026-11-05 已用静态分析补回工具定义**：门禁只拦返回，`pixcake.exe` 的 `.rdata` 内工具 schema 为明文，共 58 个去重 schema、31 个 `[XxxTool]` 类（26 个 MCP 工具、5 个 UI 辅助类）；按 `.text` 引用点 ±3000 B 的日志前缀完成 39 个 schema 配对，24 个工具拿到完整入参/出参定义（17 个工具名另有独立字符串佐证），另 2 个仅有类名。`execute_python` 无对应工具类，此前“含 `execute_python` 的 30+ 工具”不成立。详见 `exports/mcp-notes.md` §6、`exports/mcp-tools-static.json`。
- **Web 前端**：`exports/cdp-targets.json`（9004 稳定连接）、`exports/qwebchannel-rpc.md`；RPC 方法名与参数来自 `Resources/www/agent/assets/mock-rpc-handlers-*.js` 并与 CDP 实测对照；运行期请求样本在 `exports/p4-flows/`（HAR 未生成）。
- **本地 IPC**：`exports/ipc-protocol.md`，至少 5 类消息（项目打开、效果参数、预览请求、导出任务、状态事件）。
- 置信度：协议层高；MCP 工具清单静态还原为中高（schema 内容高、7 个名称待复核）。

## Q3 资源格式

| 格式 | 结论 | 规范 |
|---|---|---|
| Qt RCC | `qres` v3，大端；header 24 B（v3 含 flags），节点 22 B（v2+），name=`len+hash+UTF-16BE`，data=`storedSize+payload`，压缩为 qCompress | [rcc.md](file:///D:/programss/REA/REA/specs/rcc.md) |
| 解包结果 | Material 751 节点/667 文件（469 PNG+198 JPG）；SequenceFrame 3938 节点/3890 文件（3770 JPG+120 PNG），0 失败 | `exports/p2-rcc-summary.json`、`exports/rcc/**` |
| pixcook | 2.06 GB 自研容器；3123 个 512 B 对齐的 GNU-tar 风格头块，size/checksum 非标准；3012 文件+111 目录，2087 个数字 ID 载荷；820 文本条目已导出。数字载荷与 Android `ts_resources` 同 ID 文件逐字节一致；完整流程回归 0/72 命中且原始熵 5.9–7.5，另测得大载荷存在 **96 B 定长记录周期**（lag=96 重合率 0.45–0.52，8 个 u32 槽位恒定），ASTC/ETC2 与跨文件周期 keystream 均被否证，判定为**自研记录格式**（文本/图像类条目明文，模型类条目静息字节近均匀），格式未定名，不走 `PixMemory*` 路径（B1 静态否证：加载器 `0x8c6ae80` 唯一调用方 `0x8bfe580` 属 `TSPresetManager`/CameraLook 参数路径，与资源关键词引用集合交集 0）。数字名语义同样无静态映射：`libPixCookNative.so` 只把 `"ts_resources"`/`"effect/config"` 当目录根交给 AssetManager（`.text 0x1c63e64` 单处引用），全量 smali 与桌面 json/txt/ini/xml/cfg 对该批 ID **0 引用**；pixcook 顶层 `pro_stand_list.txt` 是桌面预置白名单（556 ID，与 APK 零交集）。定名需云端索引或运行期枚举。**2026-11-05 离线补测**：190/2087 条载荷 md5 命中原生模型清单（`exports/p3-model-locate.json`，`libPixCookNative.so` `.rodata 0x115c11e–0x13fedd4` 共 210 项），确认这批数字 ID 即 AI 模型实体（`ModelInfo` 含 md5/fileId/size/packageType=CORE/PRELOAD/LAZY）；这批载荷无 FlatBuffers 根表、熵≈8.0，且加载链无解密步骤（见下文离线还原 key 结论），只能按原样字节交给引擎消费。**运行期复核（2026-11-05）**：5 个 `pix-worker.exe` 实例（含 spawn 后 150 ms 内挂载）hook `LookupModelPath(0x3538a0)`/`appendModel(0xf5a7f0)`/`CreateFileW`，应用预设、质感磨皮 50、祛痘 0→100 全程 **0 次命中**；190 条 md5 只存在于 Android `libPixCookNative.so`（190/190），桌面 `pix-worker.exe`/`pixcake.exe` 为 **0/190**，主进程字符串 0 处 RIP 引用（VMProtect）。模型块 8 条抽样全长熵 8.00、mod 4 取值无 float32 指数约束、无 96 B 常量槽位、长度 ≡1 (mod 4) ⇒ 静息态为不可读封装；结论：这批模型实体属 Android 侧注册表，桌面当前效果链（`AIReshape_PixCook`/`smoothFace`/`RemoveBlueVeins`/`AIBgDirtyTrace`）不消费该注册路径。**离线还原 key 已否证（2026-11-05）**：`nativeGetModelInfoList`（`0x1ceb660`）只读 registry `0x1cfc078` 的 0x40 B 元数据、Java `AIModelDeployService` 把 `assets/ts_resources/<fileId>` 原样拷贝到 `<md5>/<fileId>`（仅校验长度）、模型加载链（`0x378df98`/`0x378d5f0`/`0x4ef1c94`/`0x4ed2858`）内无 `PixMemory*` 调用点，故**不存在可还原的模型解密 key**；10 种 key 形式 × 6 条载荷试解 0 命中。字节结构侧另测得 186/190 长度 ≡1 (mod 4)、180/190 末字节 `0x78`（4 B 对齐体 + 1 B 尾标）、前 177 B 为同尺寸模型共享头，且存在一对 878501 B 载荷 99.99% 相同（仅 92 处单字节差）⇒ 排除逐文件 keystream；但「随机化权重编码 vs 全局固定 keystream」仍需引擎侧格式解析器定性 | [pixcook.md](file:///D:/programss/REA/REA/specs/pixcook.md)、[pixcook-payload.md](file:///D:/programss/REA/REA/specs/pixcook-payload.md)、`exports/pixcook-manifest.json`、`exports/pixcook-text/`、`exports/p3-models/`、`exports/p3-model-payload-structure.json`、`exports/p3-model-decrypt-probe.json` |
| effect.json | 桌面端 831/831 为固定 4 字节周期 XOR，key `EC CD AD CB`，末 12 B 明文签名常量；Android 端 272/272 明文 | [effect-json.md](file:///D:/programss/REA/REA/specs/effect-json.md) |
| ts_resources | Windows 安装期不存在（`/package/*` 增量下发）；Android `assets/ts_resources` 1409 条/669 MB，1381 个数字 ID 与 pixcook 重合 | [ts-resources.md](file:///D:/programss/REA/REA/specs/ts-resources.md)、[ts-static-usage.md](file:///D:/programss/REA/REA/specs/ts-static-usage.md) |
| `.fbs`（云端 AIGC 结果） | 非标准 FlatBuffers 容器：4 个样本对 zlib/gzip/deflate/lz4/zstd/brotli 与 PIL/JPEG 解码全失败；含真实 PNG `IEND`+CRC 片段与 JPEG Huffman 表原文。客户端解码入口已定位到 `FbsAIGCResponseHandlerBase::handleResponseParse` 及两个子类（函数范围 `0x14491c382–0x14491d553`），算法未解，需运行期 dump 入参/返回值 | [fbs-container.md](file:///D:/programss/REA/REA/specs/fbs-container.md)、`exports/p3-fbs-xref.txt`、`exports/p3-fbs-disasm.txt` |

素材索引：`exports/material-index.csv`（12,101 行，含 DB 素材表、两 rcc 清单、pixcook 清单与解密后 effect 目录）。

## Q4 引擎与效果管线

- 引擎：`PixCookEngine`（`ReleaseEngine`/`Pix.RefineCPU` 等符号），pixcook 内 907 条 `glsl/**` 路径（811 个已导出明文），Android 端 599 条 shader 路径编译进 `libPixCookNative.so`，其中 477 个与桌面同名 → 同一引擎代码库移植。置信度：高。
- 参数：UI 控件 → `effect.json` 字段 → shader uniform 已建立静态映射，覆盖 6 个效果族：Glow、LensBlur、RealGrain、**FaceSurgery**（MLS 重塑）、**FacialRefine**（五官网格）、**FaceRetouch**（磨皮/质感/去瑕疵），见 [effect-params.md](file:///D:/programss/REA/REA/specs/effect-params.md)；`exports/effect-decrypted/` 提供 831 份配置结构。
- 引擎参数体系：`u_degree`/`u_alpha` 为总强度，`u_warp_type[12]`+`u_warp_param[84]`（12 节点×7 float）为液化场，`s_mask_texture.r` 为 degree 蒙版；`ParamFlag` 是全配置共用的控件 ID（1356 次 / 209 个值），不是位掩码。
- **P3 抓帧已执行**：RenderDoc 以 `--opt-hook-children` 注入 `pixcake`/`pix-worker`，按 F12 得到 6 个可解析 `.rdc`（`exports/frames/`），但离线转 XML 后确认全部是**主进程 Qt/OpenGL 合成帧**（draw call 2–4、shader 为 Qt 合成 shader、无 `u_degree`/`u_warp`/`glsl/` 关键字、无 145 KB 级缓冲）。效果管线不在主进程 GPU 帧内，换算关系仍未由运行时 uniform 数值验证。**2026-11-04 已用磁盘参数缓存差分完成运行期验证**：`export_cache\preset\<md5>` 里 UI 强度序列化为 `Params.PT_F[{fe,pf}]`，把「质感磨皮」设为 33 后新生成的 preset 恰为 `{"fe":0.33,"pf":90001}`（`fe=UI值/100`），而 `90001` 即 `resources\effect\config\NeutralGray\effect.json` 的 `ParamFlag`；导出 worker 运行期实际加载 7 份 `effect.json`。序列化层置信度：高；GPU uniform 层仍为静态推断。补充批量实测（一次性改多个滑块 → 导出 → 差分 `thumbnail_cache\**\*创意图.json` 内嵌的 `configJsonStr`/`toningJsonStr`）：质感磨皮 33 → `PT_F 90001=0.33`、美白 21 → `PT_F 90005=0.21`、去瑕疵 43 → `PT_F 0=0.43`（共用槽位）、色温 2000K → `toning 3008: -1.0→0.493711` 与 `toning 3022: 0.5→0.825`；其余 0.5 值经差分确认为默认填充。液化点位不进 `Params`，存于 `opt_record\liquify\<md5>.bin`（FlatBuffers 布局，固定头 124 B，载荷 4 字节对齐、dword 数为奇数 → 变长记录流而非网格；载荷内检出平滑 `int16` 坐标序列（151 段、最长 135 点），支持 mesh warp 方向；C 与 `164ebfe97…` 仍在盘，A/B 已被客户端缓存清理；字段划分待静态逆向）。详见 [capture-checklist.md](file:///D:/programss/REA/REA/artifacts/05-p3/capture-checklist.md)。**B3 结论修正（2026-11-06）**：6 个 `.rdc` 全为主进程 Qt/OpenGL 合成帧（draw call 2–4、效果关键字 0 命中），两轮 worker GL 钩子 0 调用；但同一会话的 native 日志证明效果管线**并非全走 CPU**——预览渲染进程为 `strGLType: desktopGL`（NVIDIA RTX 5070 Ti，GLSL 4.60，119 个 shader 程序编译），导出进程为 `strGLType: softwareGL`（Mesa llvmpipe/LLVM 12，GLSL 1.40，59 个 shader 程序编译）；`find_GPU` 在导出进程同样识别到 NVIDIA，但导出管线主动选用软件 GL。因此正确表述是「**交互预览走 GPU shader，导出走 CPU 软件光栅**」，原「桌面效果走 CPU」仅对导出成立；RenderDoc 未抓到效果帧是因为注入目标是 `pixcake` 与导出 worker，而效果帧在独立的预览 renderer 进程（本次 pid 51976）。证据：[p3-gl-backend.txt](file:///D:/programss/REA/REA/exports/p3-gl-backend.txt)、`logs/26_11_06…/preview/native-15_43_32.txt`、`.../export/native-16_41_53.txt`。GPU uniform/SSIM 验证：预览进程具备执行条件，列为 95% 口径外可选深化项。置信度：后端与进程级＝高；uniform 数值仍为静态推断。
- **板块复现完成判定（2026-11-06）**：按用户指令完成排名 1/2/3/4/5/6/8，抛弃 7（裁剪）/9（宠物）/13（联机）/14（导出）。判定口径为实现位置、参数/算法映射与证据可核验，不要求可运行克隆：[board-repro.md](file:///D:/programss/REA/REA/specs/board-repro.md)。核心落点：调色/后调色＝`toningJsonStr` 的 `Common`/`AfterEffect`（各 216 参数）+ `Local[]`（2 层×128）+ AILook + 滤镜 LUT；图像＝BgClean/BgBalance/BgDeMoire/BgEnhance 本地、场景/证件照云端；智能消除＝`AIEraseNativeProcess`（快速/Free）与 `AIEraseNativeProcessByCloud`（生成式）；AI 超清＝`CraftFormulaUltraClearNodeModel` + `EffectImage/FaceRestoration` 本地推理；污点修复/修补/仿制图章＝`SpotHealingProcess` / `PoissonClone` / `CloneStampBlendEffect`；历史/图层＝`c_p_f_e`/`c_p_o_p` 工程态 + `opt_record` 归档 + `craft.json` 图层栈。取证产物：[p3-board-state.json](file:///D:/programss/REA/REA/exports/p3-board-state.json)、[p3-local-tools.txt](file:///D:/programss/REA/REA/exports/p3-local-tools.txt)、[p3-project/](file:///D:/programss/REA/REA/exports/p3-project)。

## Q5 云端 API、鉴权、OSS、风控

- 端点表：`exports/endpoints.md`（主机 18 个，`api` 主业务 74 条路径、`res-pri.pixcheese.com` 3672 条签字 URL）。四重证据：236 个日志、二进制字符串、运行期内存、原生栈逐请求明文。置信度：高。
- 鉴权：手机号登录 → 设备验证 `/v2/app/verify` → `tokenV2`（256 hex）→ JWT HS256 **裸放在 `Authorization`**（无 Bearer）→ channel token → `sts_token` → OSS 预签名。规范：[auth-sign.md](file:///D:/programss/REA/REA/specs/auth-sign.md)。
- OSS：`link-api /v2/api/user/sts_token` → STS 临时凭证 → V1 签名 URL（24 h 有效）→ 直传/直下；时序见 `exports/oss-flow.md`。置信度：高。
- 风控：[risk-control.md](file:///D:/programss/REA/REA/specs/risk-control.md)；无请求级 HMAC/nonce；VMProtect 完整性检测已两次复现。
- 运行时抓包：两轮 mitmproxy 仅命中 `GET unleash.pixcakeai.com/api/frontend`（69 字符 token，401），证明该链路无证书固定；业务 API 不走系统代理。**2026-11-04 04:50 已补齐逐请求明文**：Frida spawn 后 hook `Qt5Network!QSslSocket::writeData`，在启动窗口取得 69 条去重请求 / 9 个主机（`api` 34 条、`download` 22 条、`link-api` 7 条，含 `user/info`、`config`、`menu/list`、`app_resource/query`、`sts_token`、`project/list`、`message/get_un_read_count`、WebSocket `/v1/api/ws` 等），请求头实测统一为 `Authorization: <343 字符裸 JWT>` + `Device-Id/X-Request-Id/X-Request-Timestamp/track-point/Cookie(acw_tc)`，POST 体（`dialog/detail`、`app_resource/query`、`token/info`、`scene_template/query` 等）同步取到。产物 `exports/p4-flows/native-requests.jsonl`（脱敏）、`native-ssl.jsonl`（原始）。置信度：高。
- **2026-11-05 响应侧补齐**：`QSslSocket::readData` 仍不命中，改 hook `libssl-1_1-x64.dll` 的 `SSL_read/SSL_read_ex`，按 `SSL*` 拼接 4096 B 读分片，解析出 21 条响应 / 20 个唯一端点。实测确认 STS 响应字段（`bucket=pixcheese`、`default_prefix_dir=2502/<uid>/upload`、`token_expire_time=43200`、`dynamic_tag=resource_status:cache_v1`）、`cloud_space/space_list` 的 `id=0 个人空间`、`scene_template_group/query` 分组表、`unleash/variant=B`、`push-agent-api /v1/api/ws` 101 Upgrade。响应头统一含 HSTS，无自定义签名头，响应体为明文 JSON（`invisible_watermark.json` 为 gzip）。产物 `exports/p4-api-responses.json`、`exports/p4-flows/native-pairs.jsonl`（凭证/JWT 已脱敏，原始 jsonl 已就地清洗）。置信度：高。
- **AIGC 任务创建链路**：7 个端点（`free_generate`/`generate`/`batch_generate`/`status`/`free_status`/`obj/put`/`clean`）、8 个 WorkflowStep 构造函数、请求字段（`imageUUID`/`cakeHash`/`bFreeTrial`/`contentType`/`formulaModel`/`ossPath`）与 contentType→工具→结果后缀映射已整理。**2026-11-06 运行期实测**：attach 会话经 `libssl!SSL_write` 取得 `POST /v1/api/aigc/task/generate` 明文请求行与全部头部（`is_show_free: true`、`Cake-Hash`、`Image-Uuid`、`Content-Type: multipart/form-data; boundary=...`、`Content-Length: 485896`）；免费试用仍走 `generate`（非 `free_generate`）；单次任务约 18.8 s 完成、结果 1,470,216 B `.fbs`，另观测 `clean`/`aigc_points`/`comfy/aigc/workflows`。multipart 正文字段未落盘（分片未命中探针过滤）。详见 [aigc-task-request.md](file:///D:/programss/REA/REA/specs/aigc-task-request.md)。置信度：端点/字段＝高，请求行/头部＝高（运行期），multipart 正文＝未取得。
- **证书固定（运行期否证）**：attach 到 `pixcake.exe` 钩外部 DLL 观测到 `SSL_CTX_set_verify mode=0 callback=null`（×5）、`QSslSocket::ignoreSslErrors`（×8）、`startClientEncryption`（×8）、`X509_verify_cert ret=1`（×8）、`SSL_get_verify_result` 0 次、`setPeerVerifyMode` 0 次；业务主机 `api.pixcakeai.com`/`fast.pixcakeai.com` 由明文 `Host` 头归因。结论：桌面无证书固定，且校验结果不参与信任决策。详见 [cert-pinning.md](file:///D:/programss/REA/REA/specs/cert-pinning.md)。置信度：高。

## Q6 双端对照

[Android 笔记](file:///D:/programss/REA/REA/specs/mobile-notes.md)：APK 880 MB / 6724 条目 / 8 dex / 20 so（仅 arm64）；包名 `xiangtian.pixcake.*`；dev/pre/test/prod 四套域名；`libPixCookNative.so` 133 个 JNI 类、437 个 native 方法（`RegisterNatives` 动态注册）；效果目录 98/101 与桌面重合，shader 477 个同名；`assets/ts_resources` 与 pixcook 共享 1381 个资源 ID。`assets/com.xiangtian.pixcake.cert.pem` 实为 **MSA OAID SDK 证书**，不是 TLS 固定证书；全量 smali 核验确认 APP 主包无 `CertificatePinner`、业务 OkHttp 客户端（`PXApi`/`FallbackDns`）未设置 pinner 与自定义 TrustManager，移动端**无代码层证书固定**；`FallbackDns` 另有明文 HTTP 服务发现（`http://34.120.2.65`、`http://47.83.152.224` 的 `/prod/res/query`），解析失败时绕过系统 DNS。置信度：高。

## 证据索引

| 阶段 | 证据 |
|---|---|
| P0 | `artifacts/00-baseline/hashes.csv`、`die-*.json`、`proctree.txt`、`ports.txt`、`versions.md` |
| P1 | `exports/mcp-schema.json`、`mcp-notes.md`、`mcp-stderr.log`、`cdp-targets.json`、`cdp-probe.json`、`qwebchannel-rpc.md`、`ipc-protocol.md`（`mcp-calls/`、`mcp-python-env.json`、`har-web.har` 因 beta 门禁或未生成而缺失） |
| P2 | `exports/rcc/**`、`rcc-manifest-*.json`、`p2-rcc-summary.json`、`pixcook-manifest.json`、`pixcook-text/`、`effect-decrypted/`（831）、`material-index.csv`、`pixcook-payload-probe.json`、`p6-ts-format-census.json`、`p6-ts-header-structure.json`、`specs/pixcook-payload.md`、`exports/b1-worker/pixmem-calls.jsonl`、`exports/b1-loader-static.json` |
| P4 | `exports/endpoints.md`、`p4-endpoints.json`、`p4-auth-header-hits.jsonl`、`oss-flow.md`、`p4-runtime-sample.json`、`p4-flows/`（`flows.jsonl`、`native-requests.jsonl`、`native-ssl*.jsonl`、`native-pairs.jsonl`、`cert-aigc-probe.jsonl`、`cert-aigc-attach.jsonl`（均脱敏））、`p4-native-summary.json`、`p4-api-responses.json`、`specs/auth-sign.md`、`specs/cert-pinning.md`、`specs/aigc-task-request.md`、`risk-control.md` |
| P5 | `exports/p5-apk-scan.json`、`p5-effect-crosscheck.json`、`p5-assets-deep.json`、`p5-ts-probe.json`、`p5-crosscheck.json`、`artifacts/mobile-strings.txt`、`exports/apk/apkid.txt`、`exports/apk/decode/AndroidManifest.xml`、`exports/apk/manifest.md`、`specs/mobile-notes.md`、`ts-static-usage.md` |
| P3 | `exports/p3-shader-index.json`、`p3-effect-mapping.json`、`specs/effect-params.md`、`exports/frames/p3_frame*.rdc`（6 个）、`exports/frames/xml/`、`exports/p3-rdc-summary.json`、`artifacts/05-p3/capture-checklist.md`（抓帧均为主进程 Qt/OpenGL 帧；运行期参数映射改由 preset/创意图 JSON 差分验证）、`exports/p3-preset-diff-032830.json`、`exports/p3-preset-baseline.json`、`exports/worker-ipc/nt-37948.jsonl`、`specs/fbs-container.md`、`specs/param-flag-ui.md`、`exports/p3-gl-backend.txt`、`specs/board-repro.md`、`exports/p3-board-state.json`、`exports/p3-local-tools.txt`、`exports/p3-project/` |
| P6 | `report.md`、`arch/overview.mmd`、`arch/overview.svg`、`scripts/README.md` |

脚本：`scripts/`（`p2_rcc_extract.py`、`p2_pixcook_scan.py`、`p2_material_index.py`、`p4_capture.py`、`p4_ssl_capture.js`、`p4_unpin.js`、`p5_apk_scan.py`、`p5_effect_crosscheck.py`、`p5_assets_deep.py`、`p5_ts_probe.py`、`p5_crosscheck.py`、`b1_pixmem_hook.py`、`b1_loader_static.py` 等）。

## 未解问题与后续

1. **pixcook / Android ts_resources 数字载荷：格式未定名，而非加密未定名**。`PixMemory*` 变换已还原为 FNV-1a 64 → MT19937-64 keystream（512 B）+ 块级调度（`A^=B` 或 `A↔B`）并实现于 `scripts/p6_pixcipher_test.py`，但对 12×6 组回归 0/72 命中；原始载荷熵 5.92–7.51 < 8.0，说明它们不是逐文件 keystream 的密文，配合 16 条明文样本与头部低熵，应判为“明文二进制 + 未知格式”。B1 进一步以调用链否证：加载器 `0x8c6ae80` 全 `.text` 唯一调用方 `0x8bfe580` 属 `TSPresetManager`/CameraLook 参数路径，与 `pixcook`/`resource` 关键词引用函数集合交集为 0；运行期 3 个 worker 挂钩窗口 0 命中。详见 [pixcook-payload.md](file:///D:/programss/REA/REA/specs/pixcook-payload.md) §4.4、§5.3、§7。
2. **业务 API 请求/响应两侧已补齐；OSS 链路两端各有结论**：请求侧 69 条、响应侧 21 条 / 20 端点（2026-11-05 由 `SSL_read` 取得，见 Q5）。Android 端 STS→OSS 直传已由 smali 逐行还原（[oss-flow.md](file:///D:/programss/REA/REA/exports/oss-flow.md#L38-L55)）；桌面端是否同样直传仍未实测，是 P4 最后一处空白。证书固定已于 2026-11-06 由 attach 会话运行期否证（`VERIFY_NONE` + `ignoreSslErrors` + 零查询校验结果，见 Q5 与 `specs/cert-pinning.md` §3）；移动端已由全量 smali 静态否证 APP 代码层 pinning（详见 Q6 与 `exports/apk/manifest.md` §5）。
3. **P3 运行期验证已完成，GPU 路径已判否证**：运行期映射改由磁盘参数缓存/创意图 JSON 差分验证（4 类控件已实测，见 Q4）；B3 已用 6 个 `.rdc` + worker GL 钩子否证桌面 GPU 效果管线可达（全为主进程 Qt 合成帧、worker GL 0 调用），uniform 实测与 SSIM 重放不可执行。仍未解的是液化 `opt_record\liquify\*.bin` 字段划分（三样本已留存，需静态逆向），以及 `ContourFactor[24]`/`FactorList[27]` 的 CPU 侧坐标换算（在 VMProtect 的 `pix-worker.exe` 内）；`ParamFlag` 数值到 UI 文案的对照已于 2026-11-06 补齐（209 个 flag / 88 条带文案 / 6 条实测映射，见 `specs/param-flag-ui.md`）。
4. **Android 真机动态**：Manifest、APKiD 与全量 smali 已补齐（[manifest.md](file:///D:/programss/REA/REA/exports/apk/manifest.md)）；代码层证书固定已静态否证（无 `CertificatePinner`、无自定义 TrustManager、`cert.pem` 仅用于 MSA OAID）；仍无 arm64 真机 Frida 会话，anti-VM/anti-debug 与 Virbox 完整性校验未动态验证。
5. **环境清理**：mitmproxy CA 已由用户从 `CurrentUser\Root` 删除；系统代理已还原为 `127.0.0.1:7890`。
