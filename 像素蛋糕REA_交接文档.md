# 像素蛋糕 REA 交接文档

> 目标对象：PixCake 桌面端 10.1.0-271（`D:\programss\REA\像素蛋糕\pixcake_2`）与 Android `像素蛋糕.apk`（880,075,416 B）。
> 性质：只读静态 + 运行期观测分析，不修改安装包、不绕过授权、不二次分发素材与模型。
> 详细结论见 `REA/report.md`；本文件只做交接索引、工具台账、进度与缺口说明。

---

## 一、交接摘要

- 静态结构还原基本完成：资源容器、效果配置、shader、端点、鉴权、OSS 链路、Android 双端对照。
- 运行期证据完成约 75%：请求/响应两侧已抓，参数语义已用磁盘差分实测。
- 引擎与模型本体未还原，且判定为**离线不可达**（原因见第四节）。
- 当前产物是**规格 + 工具链 + 证据**，不是可运行替代程序。

---

## 二、工具台账

工具全部安装在工作区内 `D:\programss\REA\tools\`（`install-tools.ps1`、`manifest.json` 可复现安装）。

| 工具 | 路径 | 实际用途 | 使用状态 |
|---|---|---|---|
| Ghidra 12.2 | `tools/apps/ghidra` | native 反编译、xref、`.rdata` schema 提取 | 主力 |
| jadx | `tools/apps/jadx` | APK → Java 阅读 | 主力 |
| apktool | `tools/apps/apktool` | APK 解包 / smali 全量反编译 | 主力 |
| ImHex | `tools/apps/imhex` | pixcook 容器、模型载荷结构观察 | 主力 |
| RenderDoc | `tools/apps/renderdoc` | GPU 抓帧（结论：抓到的都是主进程合成帧） | 用过，已否证 |
| frida-server | `tools/apps/frida-server` | Android 端 hook 准备 | 未实际接入真机 |
| Netron | `tools/apps/netron` | MNN/ONNX 模型可视化 | 待用（模型未解出） |
| DIE | `tools/apps/die` | 查壳（确认 VMProtect / Virbox） | 主力 |
| pe-sieve | `tools/apps/pe-sieve` | 注入/内存异常检测 | 辅助 |
| Process Explorer / Process Monitor / SystemInformer | `tools/apps/*` | 进程树、文件与注册表观测 | 主力 |
| x64dbg | `tools/apps/x64dbg` | 备选动态调试 | 未使用（反注入失败） |
| ScyllaHide | `tools/apps/scyllahide` | 反反调试备选 | 未使用 |
| Magisk / platform-tools / scrcpy | `tools/apps/*` | Android root、adb、投屏 | 未实际接入真机 |
| JDK 21 / 25 | `tools/apps/jdk21`、`jdk25` | Ghidra / jadx 运行环境 | 已用 |
| Python 环境 | `tools/pyenv`、`tools/requirements.txt` | 全部分析脚本 | 主力 |
| mitmproxy 12.3 | 系统级 | 代理抓包（仅命中 unleash，业务 API 不走系统代理） | 用过，已还原代理 |
| Frida（Python 包） | `tools/pyenv` | 桌面端 spawn + hook `QSslSocket` / `SSL_read` | 主力 |

环境已还原：mitmproxy CA 已从 `CurrentUser\Root` 删除；系统代理恢复为 `127.0.0.1:7890`。

---

## 三、已完成工作

### P0 基线
- 哈希清单 `artifacts/00-baseline/hashes.csv`
- 查壳 `die-*.json`：`pixcake.exe` / `pix-worker.exe` 均 VMProtect
- 进程树 `proctree.txt`：6 类进程（主壳、worker、相机联机、pixd、MCP 桥、两个 Web 内核）
- 端口 `ports.txt`、版本 `versions.md`

### P1 接口面
- MCP：stdio JSON-RPC 2.0 协议打通，`tools/list` 被 `Non-beta users cannot use` 拒绝
- MCP 静态补回：58 个去重 schema、31 个工具类、26 个 MCP 工具、24 个完整入参/出参（`exports/mcp-tools-static.json`）
- CDP：`127.0.0.1:9004` 稳定连接（`exports/cdp-targets.json`）
- QWebChannel RPC 方法名（`exports/qwebchannel-rpc.md`）
- 本地 IPC 5 类消息（`exports/ipc-protocol.md`）

### P2 资源与配置
- Qt RCC 格式还原（`qres` v3，大端，22 B 节点）：`specs/rcc.md`
- 解包 0 失败：Material 751 节点/667 文件；SequenceFrame 3938 节点/3890 文件
- pixcook 2.06 GB 自研容器：3123 个 512 B 头块、3012 文件 + 111 目录、2087 数字 ID 载荷、820 文本条目
- `effect.json` 831/831 全解密（固定 4 字节 XOR，key `EC CD AD CB`）：`specs/effect-json.md`
- 素材索引 12,101 行（`exports/material-index.csv`）

### P3 效果管线
- shader 索引：811 个明文 shader、907 条 `glsl/**` 路径、42 个分组（`exports/p3-shader-index.json`）
- 六族参数映射：Glow / LensBlur / RealGrain / FaceSurgery / FacialRefine / FaceRetouch（`specs/effect-params.md`）
- 抓帧：6 个 `.rdc`，全部为主进程 Qt/OpenGL 合成帧 → GPU 路径**否证**（效果走 CPU）
- 参数语义实测（磁盘差分）：质感磨皮 33→`PT_F 90001=0.33`、美白 21→`90005=0.21`、去瑕疵 43→`PT_F 0=0.43`、色温 2000K→`toning 3008/3022`
- 液化 `.bin`：容器边界、坐标序列 151 段已提取（字段划分未完成）

### P4 云端
- 端点表：18 主机、`api` 74 条路径、`res-pri` 3672 条签字 URL（`exports/endpoints.md`）
- 鉴权：手机号 → `/v2/app/verify` → `tokenV2`(256 hex) → JWT HS256 **裸放 Authorization**（无 Bearer）
- OSS：`sts_token` → STS 临时凭证（12 h）→ V1 预签名 URL（24 h）→ 直下
- 逐请求明文：69 条 / 9 主机；响应 21 条 / 20 端点（`exports/p4-flows/native-pairs.jsonl`）
- 风控：无请求级 HMAC/nonce；VMProtect 完整性检测两次复现（`specs/risk-control.md`）

### P5 Android 对照
- Manifest、8 dex、20 so（仅 arm64）、JNI 133 类 / 437 native 方法（`RegisterNatives`）
- 双端同源：效果目录交集 98、shader 同名 477、资源 ID 重合 1381
- 证书固定：APP 代码层**静态否证**（无 `CertificatePinner`、无自定义 TrustManager；`cert.pem` 是 MSA OAID 证书）
- Android OSS 直传链路逐行还原（`exports/oss-flow.md` §Android）

### P6 收口
- `REA/report.md`（主报告）、`arch/overview.mmd|svg`、`scripts/README.md`
- 模型实体定位：190 条载荷 md5 命中原生模型清单（`exports/p3-model-locate.json`）
- 模型解密 key：**否证**（10 种 key × 6 载荷 0 命中，加载链无 `PixMemory*`）

---

## 四、未完成工作与原因

### A. 受保护，静态不可达
| 未完成 | 原因 | 影响 |
|---|---|---|
| PixCook 引擎调度器 / CPU 管线 | VMProtect + Virbox 虚拟化；外部注入两次被杀 | 无法逐像素等价复刻 |
| 导出编码链（色彩管理、锐化、水印合成） | 在 `pix-worker.exe` 虚拟化段内 | 能修不能原样出片 |
| `ContourFactor[24]` → `u_DstCtrlPoints` 方向与比例尺 | 同上 | 液化位移量不精确 |
| 液化 `opt_record\liquify\*.bin` 字段划分 | 未取得 `PixCook::LiquifyOptTools` 序列化代码；3 个样本在盘 | 只能按经验结构读写 |

### B. 模型不可读
| 未完成 | 原因 |
|---|---|
| 190 个本地模型内部编码 | 静息态熵 8.00、无 FlatBuffers/TFLite/ONNX 根表、无 float32 约束 |
| 模型解密 key | 已否证：加载链无解密步骤，`AIModelDeployService` 原样拷贝，试解 0 命中 |
| MNN 张量布局 / 前后处理 | 需引擎侧解析器，离线不可达 |
| 桌面端模型消费路径 | 5 个 worker 实例 hook `LookupModelPath`/`appendModel` 全程 0 命中；md5 表 190/190 只在 Android so |

结论：这批模型在**桌面端当前安装中未被使用**，属 Android/LAZY 侧资产；桌面人像效果走 PixCook 算法链。

### C. 不在客户端（云端）
| 未完成 | 原因 |
|---|---|
| AIGC 任务提交/轮询/回调协议 | 启动窗口内 `/comfy/aigc/workflows` 返回空体，未触发生成 |
| Comfy 工作流定义、AI 场景生成 | 权重与算力在服务端 |
| 权益/点数门禁逻辑 | 只有路径（`/ai-purchase`、`comfy-buyout-transfer`），无逻辑 |
| 云项目写路径 | 只验证读（`project/list` 空、`space_list` id=0） |

### D. 未采集 / 未验证（可补）
| 未完成 | 原因 | 补齐方式 |
|---|---|---|
| 桌面端 OSS 是否直传 | 启动窗口无真实上传 | 做一次真实上传 + `SSL_read` |
| QWebChannel 全量方法 | 未逐页面操作 | 逐页采集 HAR/调用 |
| `ParamFlag` → UI 文案对照表 | 缺控件树 | 客户端截屏或 MCP `execute_python` |
| Android 真机动态 | 无 arm64 Frida 会话 | 真机 + frida-server |
| anti-VM / anti-debug / Virbox 校验 | 同上 | 同上 |

### E. 边界内主动不做
| 未完成 | 原因 |
|---|---|
| MCP 26 工具实际调用 | beta 门禁；按计划不绕过 |
| 完整性校验绕过 | 合规边界 |

### F. 已判定不可执行（不必再试）
- GPU uniform 实测 / SSIM 重放：6 个 `.rdc` 均非效果帧，worker GL 钩子 0 调用，桌面走 CPU。
- 逐文件 keystream 解密 pixcook：一对 878,501 B 载荷 99.99% 相同（仅 92 处单字节差），已排除。

---

## 五、接手第一步

1. 读 `REA/report.md`（唯一总报告，含全部置信度与证据路径）。
2. 读 `REA/scripts/README.md`（90+ 脚本的用途与调用方式）。
3. 复跑验证顺序：`p2_rcc_extract.py` → `p2_decrypt_all.py` → `p2_pixcook_scan.py` → `p2_material_index.py`。
4. 若继续补采，先看 `artifacts/05-p3/capture-checklist.md` 的止损条件，避免重复踩 RenderDoc 注入被杀。
5. 不要重试：RenderDoc 注入主进程、桌面 worker 模型 hook、pixcook 逐文件 keystream 试解。

---

## 六、资产位置速查

| 资产 | 路径 |
|---|---|
| 主报告 | `REA/report.md` |
| 效果配置（831） | `REA/exports/effect-decrypted/` |
| shader（811） | `REA/exports/pixcook-text/glsl/` |
| RCC 解包 | `REA/exports/rcc/` |
| 素材索引 | `REA/exports/material-index.csv` |
| 端点与鉴权 | `REA/exports/endpoints.md`、`REA/specs/auth-sign.md` |
| OSS 流程 | `REA/exports/oss-flow.md` |
| 模型定位 | `REA/exports/p3-model-locate.json` |
| 抓包原始（已脱敏） | `REA/exports/p4-flows/` |
| APK 反编译 | `REA/exports/apk/` |
| 脚本 | `REA/scripts/` |
