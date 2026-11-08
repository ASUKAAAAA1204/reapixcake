# 像素蛋糕（PixCake 10.1.0-271）REA 逆向执行计划 v1

> 配套文档：[工具与开源项目清单](file:///d:/programss/REA/像素蛋糕REA_工具与开源项目清单.md) · [已安装清单](file:///d:/programss/REA/tools/manifest.json)
> 工具根目录：`D:\programss\REA\tools`（激活环境：`. D:\programss\REA\tools\env.ps1`）
> 原则：**证据驱动、先接口后内核、先双端共用面后单端细节**；不破解授权、不改安装包、不批量采集他人数据。

---

## 1. 目标定义

REA 结束时必须能回答以下 6 个问题，并为每个答案附可复现证据：

| # | 问题 | 交付物 |
|---|---|---|
| Q1 | 客户端由哪些进程/模块组成，各自职责与通信方式是什么 | 进程与模块架构图 |
| Q2 | MCP、Web 前端、本地 IPC 三层接口各暴露了什么能力与协议 | 接口清单 + schema + 消息样例 |
| Q3 | `pixcook`、`*.rcc`、`effect.json`、`ts_resources` 如何编码/加密/索引 | 格式说明 + 解析器 |
| Q4 | 修图效果管线（AI 模型 + GPU shader）如何组织，参数语义如何映射到 UI | 效果管线图 + 参数映射表 |
| Q5 | 云端 API、鉴权、风控、STS/OSS 上传下载流程如何运作 | 端点表 + 时序图 + HAR |
| Q6 | Android 与 Windows 哪些模块同源、差异在哪、风控如何实现 | 双端对照表 + so 分析笔记 |

**不在范围内**：商业壳完整脱壳、会员/授权绕过、素材与模型的再分发、自动化批量操作线上账号。

---

## 2. 基线事实（已核实，作为计划输入）

- 版本 `10.1.0-271`；Qt5 + QtWebEngine + CEF 双 Web 内核；内嵌 Python 3.10。
- 主程序 `pixcake.exe` / `pix-worker.exe` 带 `.iVD0/1/2` 节区（疑似 Virbox 类壳）；`Resources/pixcook` 2.06 GB 自研容器。
- `pixcake-mcp.exe` 为标准 MCP stdio 服务；`tools/list` 受账号 beta 门禁，实测 schema 为 0。工具定义在 `pixcake.exe` 内（2026-11-05 静态还原：31 个 `[XxxTool]` 类 = 26 个 MCP 工具 + 5 个 UI 辅助类，24 个工具有完整 schema；`execute_python` 无对应工具类，早期“30+ 工具含 `execute_python`”的说法已修正）。
- CEF DevTools 已开在 `127.0.0.1:9004`；本地 IPC 使用 `PixCake-qt_pro-pix-*` QLocalSocket。
- API：`api.pixcakeai.com`、`pixuser-api.pixcakeai.com`、`agent.pixcakeai.com`；云端存储走 `TsOss` + STS。
- APK：8 dex + `libPixCookNative.so`(90 MB, arm64) + 风控/推送/客服 SDK；`assets/com.xiangtian.pixcake.cert.pem` 经 smali 核验为 **MSA OAID SDK 证书**（`MdidSdkHelper.InitCert`），不是 TLS 固定证书；APP 主包无 `CertificatePinner`/自定义 TrustManager。
- 工具链已就绪：Ghidra 12.2/JDK25、x64dbg+ScyllaHide、jadx/apktool、Frida 17.25.2、mitmproxy 12.3.1、RenderDoc 1.47、PE-sieve、MCP Inspector 等。

---

## 3. 工作流与依赖

```
             ┌──────────── P0 基线（运行快照/进程/日志/壳识别）
             │
   ┌─────────┴─────────┬──────────────────┬─────────────────┐
   ▼                   ▼                  ▼                 ▼
 P1 接口面          P2 资源格式        P4 网络/云端      P5 Android
 (MCP/CDP/IPC)      (rcc/pixcook/      (API/STS/OSS)    (dex/so/frida)
   │                effect.json)          │                 │
   │                   │                  │                 │
   └─────────┬─────────┴──────────────────┴─────────────────┘
             ▼
        P3 引擎与效果（RenderDoc/shader/模型）
             ▼
        P6 整合交付（架构图谱/格式规范/复现 demo）
```

**并行策略**：P1、P2、P4、P5 在 P0 完成后可并行；P3 依赖 P2 的容器解析结果；P6 依赖全部。

---

## 4. 阶段计划

### P0 基线固化（已完成 80%，补齐即可）

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P0-1 快照哈希 | 对安装目录核心文件做 SHA256，记录大小/版本 | `artifacts/00-baseline/hashes.csv` | 后续所有结论可绑定到具体文件 |
| P0-2 壳复核 | DIE 载入 `pixcake.exe`/`pix-worker.exe`，截图保护器识别结果 | `artifacts/00-baseline/die-*.png` | 明确壳类型与加密段 |
| P0-3 进程基线 | 启动客户端，System Informer 记录进程树、命令行、加载模块、句柄 | `artifacts/00-baseline/proctree.txt` | 能区分 UI/worker/CEF/Python/MCP 进程 |
| P0-4 端口与 IPC | `netstat -ano`、`Get-Process`、Process Monitor 过滤 | `artifacts/00-baseline/ports.txt` | 9004/MCP/QLocalSocket 全部定位 |
| P0-5 构建版本矩阵 | 记录 Qt/CEF/Python/MNN 版本与 DLL 列表 | `artifacts/00-baseline/versions.md` | 版本信息与日志一致 |

**命令示例**

```powershell
. D:\programss\REA\tools\env.ps1
die "D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
systeminformer
procmon
```

---

### P1 接口面打通（零风险、收益最高）

**目标**：不碰壳、不改程序，把官方暴露的三层接口完整摸清。

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P1-1 MCP schema | MCP Inspector（STDIO，命令指向 `pixcake-mcp.exe`）或自写 Python MCP 客户端；记录 `initialize`、`tools/list`、每个工具的 JSON Schema | `exports/mcp-schema.json`、`exports/mcp-notes.md` | 30+ 工具全部有 schema 与参数说明 |
| P1-2 工具能力验证 | 依次调用 `get_environment_info`、`file_list`、`execute_python`、`get_project_list`、`get_preset_suit_list`（只在本地项目） | `exports/mcp-calls/*.json` | 明确可读写范围、限制、返回结构 |
| P1-3 Python 执行面 | 通过 `execute_python` 探测 `sys.path`、`sys.pycache_prefix`、已加载模块、`PYTHONPATH` | `exports/mcp-python-env.json` | 确认脚本注入点与可用库 |
| P1-4 CEF/CDP | 连接 `http://127.0.0.1:9004/json`，Playwright `connectOverCDP`；抓页面列表、Network、Console | `exports/cdp-targets.json`、`exports/har-web.har` | 能定位 Agent 页面与 RPC 调用 |
| P1-5 前端 RPC | 阅读 `Resources/www/agent/assets/mock-rpc-handlers-*.js`，与 CDP 实测调用对照 | `exports/qwebchannel-rpc.md` | 列出方法名、参数、返回 |
| P1-6 IPC 协议 | PySide6 客户端连接 `PixCake-qt_pro-pix-*`；结合 API Monitor 观察消息类型 | `exports/ipc-protocol.md` | 至少还原 5 类消息格式 |

**前置**：`uv pip install --python D:\programss\REA\tools\pyenv\Scripts\python.exe pyside6`（P1-6 需要）。

**关键决策点 D1**：若 MCP 已覆盖导入→选片→调参→导出全链路，则 P3 的优先级下调，把精力转向 P2/P4。

---

### P2 资源与格式（核心壁垒，决定可复现程度）

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P2-1 RCC 解包 | 解析 `PixCakeMaterial.rcc`、`PixCakeSequenceFrame.rcc`（`qres`：版本+树+数据块，zlib） | `scripts/rcc_extract.py`、`exports/rcc/**` | 资源路径树完整导出，文件可打开 |
| P2-2 pixcook 结构 | 头部魔数 `DD FD 9D FB…`、分块熵、重复模式；用 ImHex 模板 + Python 扫描定位偏移表 | `specs/pixcook.md`、`scripts/pixcook_probe.py` | 给出头部字段假设 + 至少一个可读区段 |
| P2-3 pixcook 读取链 | Frida Hook `QFile::open/read`、`QIODevice::read` 或 worker 内读取函数，记录偏移-长度序列 | `exports/pixcook-access.log` | 偏移序列能对应到 P2-2 的分块 |
| P2-4 effect.json 双态 | 对比明文（`FaceAcne/effect.json`）与乱码文件的大小/字节分布；Hook 解密函数（Qt/自研） | `specs/effect-json.md` | 判定加密算法类别或密钥来源 |
| P2-5 ts_resources | 识别 `assets/ts_resources/*` 无扩展名大文件（模型/素材/加密包） | `specs/ts-resources.md` | 至少分类 3 类并给出依据 |
| P2-6 素材索引 | 汇总效果目录、预设、LUT、模型与 shader 资源清单 | `exports/material-index.csv` | 名称/大小/用途/来源可追溯 |

**关键决策点 D2**：若 `pixcook` 为分块加密且密钥在壳内，采用"运行时读取日志 + 已解密缓存落盘"路线，不强行静态解密。

---

### P3 引擎与效果管线（成本最高，按需投入）

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P3-1 帧捕获 | RenderDoc 以 `capture --opt-hook-children` 注入主进程与 worker，按 F12 抓「磨皮/液化/背景替换」 | `exports/frames/p3_frame*.rdc`（6 个）、`exports/frames/xml/`、`exports/p3-rdc-summary.json` | **部分达成**：6 帧可回放，但均为主进程 Qt/OpenGL 合成帧（draw 2–4、无效果 shader/145 KB 缓冲）；worker 帧未取得，`renderdoccmd inject` 与进程内 `RENDERDOC_GetAPI` 均被保护层拦截 |
| P3-2 Shader 清单 | 从帧导出 shader/pipeline state，按效果归类 | `exports/shaders/index.md` | 每个效果能列出 vert/frag 与关键 uniform |
| P3-3 参数映射 | 对照 UI 控件值、effect.json 字段、shader uniform 三者 | `specs/effect-params.md` | 至少 2 个效果全链路映射 |
| P3-4 内存还原 | PE-sieve 从 worker dump 模块，Ghidra 载入分析关键函数 | `exports/dumps/*`、`exports/ghidra-notes.md` | 定位 3 个关键函数（参数解析/资源加载/GPU 提交） |
| P3-5 AI 模型 | 定位 MNN 模型段，提取后用 Netron 查看；记录输入输出张量 | `specs/models.md` | 至少 2 个模型结构可解释 |
| P3-6 效果验证 | 用同参数在本地重放，比较输出图（SSIM/感知哈希） | `exports/validation/*` | 差异量化报告 |

**前置**：RenderDoc 需管理员权限注入；若注入失败，改用 apitrace/驱动层抓帧。

---

### P4 网络与云端（业务理解关键）

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P4-1 代理接管 | mitmproxy 监听 + 系统代理；Windows 原生 TLS 需信任 mitm CA（管理员） | `exports/flows/` | 核心请求可见明文 |
| P4-2 证书固定 | 若请求失败：Frida Hook `CertVerifyProc`/`SSL_CTX_set_verify`（Qt/cURL） | `scripts/unpin.js` | 固定绕过成功且可复现 |
| P4-3 端点地图 | 登录、用户信息、素材、预设、导出、Agent、STS/OSS 全流程 | `exports/endpoints.md` | 端点+方法+鉴权头+关键字段 |
| P4-4 鉴权与签名 | 识别 token 来源、刷新机制、设备指纹、签名算法 | `specs/auth-sign.md` | 能复述一次完整鉴权链 |
| P4-5 OSS 流程 | STS 临时凭证 → 上传 → 回调/状态查询 | `exports/oss-flow.md` | 时序图 + 关键参数 |
| P4-6 风控观察 | 记录异常触发（频控、设备校验、验证码） | `specs/risk-control.md` | 列出已知触发条件 |

**约束**：只抓自有账号与自有项目；HAR 中脱敏 token/手机号。

---

### P5 Android 交叉验证（性价比最高的引擎样本）

| 任务 | 方法 | 产出 | 验收 |
|---|---|---|---|
| P5-1 壳/混淆识别 | APKiD + MobSF（可选） | `exports/apk/apkid.txt` | 确认 dex/so 是否加壳 |
| P5-2 dex 还原 | `apktool d` + `jadx-gui`；重点 `com.xiangtian.pixcake` 包 | `exports/apk/jadx/**` | 8 dex 全部可检索 |
| P5-3 Manifest/组件 | 导出权限、服务、Provider、WebView Bridge、网络安全配置 | `exports/apk/manifest.md` | 组件与入口清晰 |
| P5-4 证书固定 | 定位 `cert.pem` 引用、`CertificatePinner`/TrustManager；Frida unpinning | `scripts/android-unpin.js` | HTTPS 抓包成功 |
| P5-5 Native 入口 | `jnitrace` 追 JNI；Ghidra 载入 `libPixCookNative.so`，导出符号/字符串 | `exports/apk/jni.md`、`exports/apk/so-strings.txt` | 找出 5 个核心 JNI 函数 |
| P5-6 双端对照 | 与 Win `pix-worker` 的函数/字符串/资源比对（Diaphora 可选） | `specs/win-vs-android.md` | 给出同源模块清单与差异 |
| P5-7 设备环境 | 真机 arm64 + Magisk + frida-server + scrcpy；必要时 unidbg 模拟 | `exports/apk/device.md` | 可稳定附加与抓日志 |

**前置**：arm64 真机优先；模拟器对 90 MB so 兼容性差。

---

### P6 整合交付

| 任务 | 产出 | 验收 |
|---|---|---|
| P6-1 架构图谱 | `arch/overview.svg`（进程/模块/接口/数据流） | 与 Q1/Q2 对应 |
| P6-2 格式规范 | `specs/pixcook.md`、`specs/rcc.md`、`specs/effect-json.md` | 第三方可按规范解析样例 |
| P6-3 接口文档 | `exports/mcp-schema.json`、`exports/endpoints.md`、`exports/ipc-protocol.md` | 可据此编写客户端 |
| P6-4 复现脚本集 | `scripts/`（rcc 解析、pixcook 探测、CDP 抓取、Frida 脚本、HAR 脱敏） | 一键跑通，附 README |
| P6-5 验证报告 | `report.md`：结论 + 证据索引 + 未解问题 | 每条结论有证据路径 |
| P6-6 合规声明 | 数据脱敏、素材不落地再分发 | 明确边界 |

---

## 5. 工作区目录规范

```
D:\programss\REA\
├─ 像素蛋糕REA_工具与开源项目清单.md
├─ 像素蛋糕REA_逆向执行计划.md          # 本文件
├─ tools\                                # 工具链（已完成）
└─ REA\
   ├─ artifacts\00-baseline\ ... 05-android\
   ├─ exports\mcp-schema.json, har\, frames\, rcc\, apk\
   ├─ specs\pixcook.md, rcc.md, effect-json.md, auth-sign.md
   ├─ scripts\                           # 可复现脚本
   └─ report.md
```

**证据命名**：`<phase>-<seq>_<内容>_<yyyyMMdd-HHmm>.{json,log,png,har,rdc}`；每条结论引用至少 1 个证据文件。

---

## 6. 质量门（每阶段出口条件）

| 阶段 | 出口条件（全部满足才进入下一阶段） |
|---|---|
| P0 | 壳类型明确；进程职责可区分；核心文件有哈希 |
| P1 | MCP 工具 schema 100% 收录；CDP 能稳定连接；至少 5 类 IPC 消息还原 |
| P2 | rcc 100% 导出；pixcook 有可验证的分块/偏移结论；effect.json 双态判定 |
| P3 | 3 个效果帧可回放；2 个效果参数全链路映射；至少 2 个模型可解释 |
| P4 | 核心业务链路端点齐全；鉴权链可复述；OSS 流程闭环 |
| P5 | 8 dex 可检索；5 个 JNI 入口定位；双端同源清单产出 |
| P6 | 6 个问题全部有答案；脚本可重跑；证据索引完整 |

**止损规则**：P3 单点（如壳内静态还原）连续两次尝试无进展，立即切回动态/接口路线，不追加投入。

---

## 7. 风险登记

| 风险 | 影响 | 应对 |
|---|---|---|
| Virbox 类壳阻断静态分析 | P3 无法静态反编译 | PE-sieve 内存 dump + API Hook + Ghidra 分析 dump |
| `pixcook` 分块加密 | P2 无法离线解析 | 运行时读取日志 + 已解密缓存落盘 |
| 证书固定/双向 TLS | P4 抓包失败 | Frida unpinning + 自定义 TrustManager；WebEngine 走 `IgnoreCertError` 开关 |
| 无 arm64 真机 | P5 无法动态验证 | 借用真机；或用 unidbg 仅跑算法片段 |
| RenderDoc 注入失败 | P3 抓不到帧 | 管理员权限重试 / apitrace / GPU 驱动层 |
| 版本更新导致结论漂移 | 证据失效 | 全量哈希基线，报告标注版本 |
| MCP 能力受限 | P1 收益下降 | 回到 CDP + IPC + 前端 RPC 三条替代路径 |

---

## 8. 执行顺序（建议直接照此开工）

1. **P0 收尾**：DIE 复核 + 进程树 + 哈希（半天内可完成）。
2. **P1**：MCP schema dump → `execute_python` → CDP → 前端 RPC → IPC。
3. **P2**：rcc 解包脚本 → pixcook 探测 → effect.json 双态 → ts_resources 分类。
4. 依据 D1 决策：MCP 覆盖足够则并行 **P4** 与 **P5**；否则先 **P3** 的帧捕获。
5. **P6** 汇总，边做边写 `specs/`，不要最后补文档。

**第一批具体命令**

```powershell
. D:\programss\REA\tools\env.ps1
cd "D:\programss\REA\像素蛋糕\pixcake_2"
# 1) 看 MCP 入口参数（不允许改程序，只读）
.\pixcake-mcp.exe --help
# 2) 启动客户端后确认调试口
Invoke-RestMethod http://127.0.0.1:9004/json | ConvertTo-Json -Depth 4
# 3) 壳识别
die .\pixcake.exe
```

---

## 9. 交付判定（Definition of Done）

- 6 个问题（Q1–Q6）均有结论、证据、置信度标注。
- 至少 3 份可被第三方复用的格式/协议规范。
- `scripts/` 在干净环境按 README 可重跑。
- 所有敏感数据已脱敏；未分发任何专有二进制/模型/素材原件。
- 报告明确列出未解问题与后续可选方向（如壳内算法、模型精度、风控策略）。

---

## 10. 进度盘点与下一阶段计划（v2，2026-11-04）

### 10.1 阶段出口达成情况

| 阶段 | 出口条件 | 达成度 | 已有证据 | 缺口 |
|---|---|---|---|---|
| P0 | 壳类型明确；进程职责可区分；核心文件有哈希 | 100% | `hashes.csv`、`die-*.json`、`proctree.txt`、`ports.txt`、`versions.md` | 无 |
| P1 | MCP schema 100%；CDP 稳定；≥5 类 IPC | 78% | `mcp-schema.json`、`mcp-notes.md`、`exports/mcp-tools-static.json`、`cdp-targets.json`、`qwebchannel-rpc.md`、`ipc-protocol.md` | 门禁仍拒绝 `tools/list`；静态已还原 26 个工具类（24 个有 schema、39 个 schema 配对，其中 17 个工具名有独立字符串佐证），权威名称清单待 beta 账号复核 |
| P2 | rcc 100% 导出；pixcook 分块结论；effect.json 双态 | 100% | rcc 751+3938 节点 0 失败；pixcook 3123 头块；831 份 effect 解密 | 数字载荷为**自研记录格式**（文本/图像类明文，模型类条目近均匀），仅格式未定名（B1 否证 `PixMemory*` 路径） |
| P3 | 3 帧可回放；2 效果全链路；2 模型可解释 | 55%（容器/参数/GL 后端已闭合） | `p3-shader-index.json`(811)、`p3-effect-mapping.json`(42 组)、`specs/effect-params.md`(6 族 + §5.1 MLS/§5.2 RefineShift 逐行还原 + §5.3 字段字典)、`exports/p3-field-dictionary.json`(831 份配置 / 7 注释键)、`specs/fbs-container.md`、`specs/param-flag-ui.md`、`exports/p3-gl-backend.txt` | 6 `.rdc` 全为主进程 Qt 合成帧；效果帧未抓到（RenderDoc 注入目标错误，预览 renderer 走 desktopGL/GPU、导出走 softwareGL/CPU）；无运行时 uniform（`ContourFactor → u_DstCtrlPoints` 的方向与比例尺需一次取样）；无 SSIM；2 个模型结构仍未解释（2026-11-05：190/2087 条数字载荷 md5 命中原生模型清单，且该表只存在于 Android `libPixCookNative.so`（桌面 0/190），5 个 worker 实例运行期 hook 全程 0 次命中，模型块熵 8.00 且无 float32/记录表结构 ⇒ 属 Android 侧注册表与不可读封装，见 §4.8；离线还原 key 已否证：加载链无 `PixMemory*` 调用、10 种 key 试解 0 命中，见 §4.9） |
| P4 | 端点齐全；鉴权可复述；OSS 闭环 | **100%** | `endpoints.md`(18 主机/74 路径 + 响应侧 20 端点)、`auth-sign.md`、`oss-flow.md`（含 Android smali 逐行还原的 STS→OSS 直传/下载时序与对象键规则）、`p4-flows/`(69 条请求 + 21 条响应明文)、`p4-api-responses.json`、`specs/cert-pinning.md`（运行期否证 pinning）、`specs/aigc-task-request.md`（运行期取得生成请求行/头部/长度/boundary） | 边界项（不影响出口）：桌面端 OSS 直传未实测；AIGC multipart 正文字段未落盘（请求行/全部头部/Content-Length/boundary 已取得）；证书固定已运行期否证（`SSL_CTX_set_verify mode=0` + `ignoreSslErrors` + `SSL_get_verify_result` 零查询） |
| P5 | 8 dex 可检索；5 JNI 入口；双端同源清单 | 90% | `p5-apk-scan.json`、`mobile-notes.md`(133 JNI 类/437 native)、`p5-crosscheck.json`(1381 重合 ID)、`exports/apk/manifest.md`(Manifest/APKiD/全量 smali 证书核验) | 无真机 Frida；代码层 pinning 已静态否证，anti-VM/anti-debug 与 Virbox 未动态验证 |
| P6 | 6 问有答案；脚本可重跑；证据索引完整 | 100% | `report.md` 六问已答并附索引、`scripts/README.md`（P6 出口核验：4 个离线脚本重跑产物 SHA256 一致；336 条文档引用 0 悬空） | 无（P3 GPU 面与 Q2 权威名称已在报告中标注为已知边界） |

结论：**Q1/Q3/Q5/Q6 已达到可交付置信度；Q2 的 MCP 工具定义已于 2026-11-05 静态还原（24 个工具含完整入参/出参，另 2 个仅有类名），权威名称仍待 beta 账号复核；Q4 静态闭环且运行期映射已由 preset/创意图差分验证（GPU uniform 层仍为推断）；P6 出口三项（6 问有答案、脚本可重跑、证据索引完整）已于 2026-11-05 复核通过（见 10.10）；P4 出口三条件（端点齐全、鉴权可复述、OSS 闭环）已满足，证书固定已于 2026-11-06 运行期否证（见 10.11 a5），剩余仅「桌面 OSS 直传实测 / AIGC multipart 正文字段」两项边界。**

### 10.2 必须先修的交付准确性问题

1. ~~`report.md` Q1/Q2 称 MCP 有 “30+ 工具”~~ —— 已修（2026-11-05）：实为 26 个工具类，`execute_python` 无对应类；`tools/list` 门禁仍在，工具定义改由静态还原（`exports/mcp-notes.md` §6）。
2. ~~`report.md` 引用两个不存在文件（`har-web.har`、`mcp-python-env.json`）~~ —— 已修（2026-11-05）：report 证据索引已注明二者「因 beta 门禁或未生成而缺失」，`p6_evidence_check.py` 复核为 0 悬空。
3. `report.md` 未解问题 #1 应写“**格式**未定名”。
   现状：已改为“格式未定名，而非加密未定名”（§4.4/§4.6 已否证逐文件 keystream 与文本/浮点解释）；96 B 记录的语义定名同理不可静态闭合。
4. **产物命名对照（2026-11-05，用 `scripts/p6_evidence_check.py` 扫 19 份文档、336 个引用复核，0 悬空）**：计划表里沿用早期写法，实际落盘如下。

| 计划里的写法 | 实际落盘 / 状态 |
|---|---|
| `exports/flows/` | `exports/p4-flows/` |
| `exports/frames/p3_frame*.rdc` | 已落盘（6 个，`exports/frames/`） |
| `artifacts/00-baseline/die-*.png` | 只有 `die-*.json`（`die-pixcake.json` / `die-pix-worker.json` / `die-pixcake-mcp.json`） |
| `exports/apk/jadx/**` | 改用 apktool 全量 smali：`exports/apk/decode-src/` |
| `scripts/rcc_extract.py` | `scripts/p2_rcc_extract.py` |
| `scripts/pixcook_probe.py` | `scripts/p2_pixcook_probe.py` / `p2_pixcook_scan.py` |
| `scripts/unpin.js` | `scripts/p4_unpin.js` |
| `scripts/android-unpin.js` | 未产出（无 arm64 真机，P5 动态阻塞） |
| `exports/ipc-connect.log` | `exports/worker-ipc/ipc-54668.jsonl` |
| `exports/runtime-capture.jsonl` | 早期产物已清理；同类样本 `exports/capture-v2.jsonl` |
| `exports/p6-keystream-origin.json` | 未产出；结论并入 `specs/pixcook-payload.md` §4.4 |
| `exports/har-web.har`、`exports/mcp-python-env.json`、`exports/mcp-calls/*.json` | 未产出（beta 门禁 / 改用 CDP·前端 RPC，见 `exports/endpoints.md`） |
| `exports/apk/device.md`、`exports/apk/jni.md`、`exports/apk/so-strings.txt`、`exports/ghidra-notes.md`、`exports/pixcook-access.log`、`exports/validation/*`、`exports/dumps/*`、`exports/shaders/index.md`、`specs/models.md`、`specs/win-vs-android.md` | 未产出；信息分别并入 `specs/pixcook*.md`、`specs/effect-params.md`、`report.md` Q3/Q6、`exports/p6-so-*.json` |

### 10.3 批次 A：离线补齐（不需要启动客户端）

| 任务 | 内容 | 产出 | 验收 |
|---|---|---|---|
| A1 | 修正 `report.md` 三处（10.2） | `report.md` | 31 个证据引用 0 悬空；Q2 表述与实测一致 |
| A2 | 继续读 Android `libPixCookNative.so` `0x2978b60–0x2978cb0` 的块级结构与长度分支 | 追加 `specs/pixcook-payload.md` §7 | 512 B 块长与尾部字节处理规则可复述 |
| A3 | 对桌面 3 条 `PixMemory*` 日志字符串做 RIP 相对 xref，定位非虚拟化包装函数并追 key 参数 | `exports/p6-desktop-xref.json` | 找到 key 的入参来源（全局/配置/派生子） |
| A4 | 验证“打包期加密”假设：同长载荷 XOR 的低熵来自共享 keystream 还是相似明文；以块头字节/偏移/ID 组合做 FNV→MT64 试解 | `exports/p6-keystream-origin.json` | 给出“确定性 vs 随机”判定 |
| A5 | 反编译 `AndroidManifest.xml` + 跑 APKiD | `exports/apk/manifest.md`、`apkid.txt` | P5-1/P5-3 出口补齐 |
| A6 | 补 `scripts/README.md` + 一键复现索引 | `scripts/README.md` | 干净环境按序可重跑 |
| A7 | 架构图（Mermaid 源 + 导出 SVG） | `arch/overview.mmd`、`arch/overview.svg` | 与 Q1/Q2 对应 |
| A8 | 载荷格式识别：MNN flatbuffer 解析、ASTC/KTX2 尺寸核对、头部字段自洽性 | `specs/pixcook-payload.md` §7 | 至少排除两类候选 |

### 10.4 批次 B：运行期（需一次集中会话，用户操作客户端）

| 任务 | 内容 | 风险 | 验收 |
|---|---|---|---|
| B1 | Frida attach `pix-worker.exe`，hook 解密包装函数（RVA 定位；导出表仅 3 项、不含 `PixMemory*`，不能按符号取址），观察数字 ID 是否进入该路径并取 `(key, 明文)` | 中（Virbox 完整性检测已两次复现） | 验证/否证 `PixMemory*` 与资源载荷的关系，Q3 收口 |
| B2 | ~~CEF 请求层挂钩（`CefURLRequest`/`TsHttp`）~~ 已改在 Qt `QSslSocket::writeData` 挂钩抓业务 API 报文（**已完成**） | 中 | 至少 3 条核心业务请求的明文方法/路径/鉴权头（实测 69 条 / 9 主机） |
| B3 | RenderDoc 抓 3 个效果帧 → 导出 pipeline uniform 实测值 → 与 `effect-params.md` 对齐 + 1 组 SSIM 重放 | 高（注入失败即止损） | P3 出口条件补齐 |

顺序理由：B1 成本最低且直接闭合 Q3；B2 次之；B3 注入风险最高，放在最后并套用 §6 止损规则。

### 10.5 批次 C：阻塞项

arm64 真机 + frida-server 缺席 → Android 动态验证（unpinning、`PixMemoryDecryptInplace` hook）无法执行。当前以静态反汇编 + 跨端字节比对替代，报告中标注 blocked。

### 10.6 建议执行顺序

```
A1 → A2 → A3 → A4 → A5 → A6 → A7 →〔B1 → B2 → B3〕→（真机到位后 C）
```

判据：A1 保证交付物可信；A2–A4 是 Q3 唯一剩余缺口（离线可做，且 Android so 未混淆）；A5–A7 补齐 P5/P6 出口硬项；运行期三项合并成一次会话，减少客户端反复启动与壳检测暴露。

### 10.7 批次 A 执行记录（已完成）

| 项 | 结果 | 产物 |
|---|---|---|
| A1 | `report.md` 三处偏差已修；引用完整性校验 37 个路径 0 悬空 | `report.md` |
| A2 | 读出块级调度：`N = min(size>>8, size>>12<224 ? size>>12 : size>>8)`；每条 `blk = q0%449+64`，`A/B = q1/q2 % slots`，方向 `(q2&3)==0` 决定 `A^=B` 或 `A↔B`；`flag` 语义见 `0x2979aac` | `specs/pixcook-payload.md` §5.2 第 8–12 条 |
| A3 | 桌面三条日志字符串只命中 1 处 xref（`0x8c6b779` → 加载器 `0x8c6ae80`）；导出表仅 3 项且无 `PixMemory*`，key getter `0x306af80` 被虚拟化 → 静态到头 | `scripts/p6_desktop_xref.py`、`exports/p6-desktop-xref.json` |
| A4 | 判定：PIXF 分支 `seed = FNV-1a 64(key)`（`0x297885c`）；非 PIXF 分支 `seed = rand64 ^ key`（`/dev/urandom`）。完整流程回归 12×6 组 **0/72 命中**，解后熵 8.00 > 原始 5.92–7.51 → 数字载荷不是逐文件 keystream 的密文 | `specs/pixcook-payload.md` §4.3/§4.4、`scripts/p6_pixcipher_test.py`、`exports/p6-pixcipher-test.json` |
| A5 | APKiD：DexGuard + Resources Confusion；5 个 dex 含 anti_vm/anti_debug；`libPixCookNative.so` 亦被标 Virbox；Manifest：`com.xiangtian.pixcake`、2.1.0/20100093、minSdk 28/target 34、`usesCleartextTraffic=true`、NSC 无 `<pin-set>` | `exports/apk/manifest.md`、`exports/apk/apkid.txt`、`exports/apk/decode/` |
| A6 | 脚本索引与复现命令落盘 | `scripts/README.md` |
| A7 | 架构图（Mermaid 源 + SVG） | `arch/overview.mmd`、`arch/overview.svg` |
| A8 | 格式识别：排除 MNN flatbuffer（首 u32 非合法 root offset）、裸 deflate（8/8 invalid）、float32 权重（指数域占比 0–3%）；**续轮再排除 ASTC/ETC2**（块模式无合法约束、reserved-like 25%；自相关峰值 lag=96 而非 16/8）并发现大载荷为 **96 B 定长记录表**（8 个 u32 槽位恒定、top-64 记号覆盖 36.5%），跨文件周期 keystream 被否证（解后零率 0.2–0.8%）；压缩候选（zstd 裸流/补魔数、lz4 block/frame、brotli、zlib、gzip）用正确 API 复测 **0/12** | `specs/pixcook-payload.md` §4.5、`exports/p6-ts-format-probe2.json`、`exports/p6-decompress-trial2.json` |

批次 A 带来的结论修正：

1. Q3 的定性被改写：`PixMemory*` 的变换已完整还原（keystream XOR + 块级调度），但**数字载荷本身不走这条路径**；原始熵 5.9–7.5、16 条明文样本、跨文件字母表受限，三条独立证据都指向“明文二进制 + 格式未定名”。Q3 的剩余工作是格式识别，不是解密。
2. Q5 新增硬证据：移动端平台层无证书固定，抓包障碍集中在 anti-VM/anti-debug（“代码层 pinning”一项已于 2026-11-05 全量 smali 核验后否证，见 10.9 补充）。
3. `1025294881` 双端差异归因为发布线不同（2.1.0 vs 10.1.0-271），不再是未解项。

批次 B 的前置条件因此更新：B1 不再是“追 key 字符串”，而是**同时取 `(key, 明文)` 并用完整流程回归验证算法**；若 hook 发现该条目根本不走 `PixMemory*`，则 Q3 的表述要改为“资源未加密，只是格式未知”。

### 10.8 批次 B 执行记录（B2 已完成，2026-11-04 04:50）

| 项 | 结果 | 产物 |
|---|---|---|
| B2 | 两轮 mitmproxy 仅命中 `unleash`（业务 API 不读系统代理）→ 改 Frida spawn + `Qt5Network!QSslSocket::writeData/readData` 钩子；启动窗口取得 **69 条去重请求 / 9 主机**，含方法、路径、343 字符裸 JWT、`Device-Id`/`X-Request-Id`/`track-point`、`Cookie: acw_tc` 与 POST 体（`dialog/detail`、`app_resource/query`、`token/info`、`scene_template/query`、`look/get/info`、`banner/batch_list` 等）→ 验收（≥3 条核心请求）超额达成 | `exports/p4-flows/native-requests.jsonl`（脱敏）、`native-ssl.jsonl`（原始）、`exports/p4-native-summary.json`、`scripts/p4_native_ssl_hook.py`、`scripts/p4_native_parse.py` |
| B2 未闭合项 | 2026-11-05 已闭合：`readData` 仍不命中，改 hook `libssl-1_1-x64!SSL_read/SSL_read_ex`，按 `SSL*` 拼接 4096 B 分片，解析 **21 条响应 / 20 个唯一端点**（含 `sts_token`、`cloud/info`、`project/list`、`scene_template_group/query`、`unleash/variant`、`/v1/api/ws` 101）；响应体明文 JSON，STS 凭证已脱敏 | `exports/p4-api-responses.json`、`exports/p4-flows/native-pairs.jsonl`、`scripts/p4_native_rx_parse.py` |

B2 带来的结论修正：

1. Q5 的“业务 API 逐请求报文缺失”闭合为 **请求侧完整**（69 条/9 主机），端点表证据由三重升为四重（日志 + 二进制 + 内存 + 运行期明文）。
2. “业务 API 不走 Qt TLS”的旧判定被否证：业务 API 由 `Qt5Network` 的 `QSslSocket` 承载，TLS 在 Qt 层完成；`libssl!SSL_write` 无输出是钩子层面/后端（Schannel vs OpenSSL）问题。
3. 鉴权复核：所有业务主机统一 `Authorization: <343 字符裸 JWT>`（无 Bearer），`unleash` 用独立的 69 字符 token；未发现请求级签名，`X-Request-Timestamp`/`track-point` 仅为追踪与埋点。

剩余运行期项：B1（`PixMemory*` 与载荷关系，需 `pix-worker` 注入）与 B3（RenderDoc 效果帧/SSIM）按原顺序待办，收口结果见 10.9。

### 10.9 批次 B 剩余项收口（2026-11-04，B1/B3 判否证）

| 项 | 结果 | 产物 |
|---|---|---|
| B1 | 三个 `pix-worker` 按 RVA 挂钩成功（`0x100e5b0/0x306af80/0x8c6b7e0`），5 分钟窗口 **0 命中**（客户端无新增 sentry、无 hang，进程全程存活）→ 运行期只证明“钩子就绪”。静态补证：加载器 `0x8c6ae80` 全 `.text` 唯一直接调用方 `0x8bfe580`，其字符串为 `Setting up CameraLook base params for: %s, res: %d` / `TSPresetManager`；引用 `pixcook`(89)/`resource`(24)/`PixMemory`(1)/`ts_resources`(0) 的函数与该调用方集合交集 **0** → `PixMemory*` 服务 preset/CameraLook 参数，**不处理数字载荷**，B1 判否证 | `scripts/b1_pixmem_hook.py`、`exports/b1-worker/pixmem-calls.jsonl`、`scripts/b1_loader_static.py`、`exports/b1-loader-static.json`、`specs/pixcook-payload.md` §5.3 |
| B3 | 6 个 `.rdc` 全为**主进程 Qt/OpenGL 合成帧**（draw call 2–4、shader 为 Qt/ANGLE 合成、`u_degree`/`u_warp`/`glsl/`/145 KB 缓冲 0 命中）；worker GL 钩子两轮（磨皮/液化/背景替换）**0 调用** → 桌面效果走 CPU（`Pix.RefineCPU`），GPU 效果管线运行期不可达，uniform 对齐与 SSIM 重放不可执行，B3 判否证；P3 参数语义映射已由 CPU 参数流（preset/创意图差分）替代完成 | `exports/frames/*.rdc`、`exports/p3-rdc-summary.json`、`exports/worker-gl/*.jsonl`、`artifacts/05-p3/capture-checklist.md`「B3 收口结论」 |
| B2 余项 | 响应体已于 2026-11-05 闭合（见上）；业务主机走直连，证书固定仍未直接验证 | `exports/endpoints.md`「响应侧」节 |

结论：批次 B 的离线可判定部分已全部闭合；剩余两项需外部条件——B1 的 `(key, 明文)` 样本（真实参数操作）、B3 uniform/SSIM（GPU 路径不可达，不再追）。B2 响应体已于 2026-11-05 补齐。

补充（2026-11-05，离线）：液化 `opt_record\liquify\*.bin` 载荷复扫完成——载荷为明文，检出平滑 `int16` 坐标序列（151 段、25–135 点），坐标呈 `~1000–1024`（网格）与 `~200–4000`（图像/局部）两簇，`FF FF FF FF` 哨兵成片、尾部 8 B 页脚随文件变化；与既有 16 B 定长记录假设尚未统一，字段语义未定。产物 `exports/p3-liquify-scan.json`、`specs/effect-params.md` §9、`artifacts/05-p3/capture-checklist.md`「载荷数值形态复扫」。（该结论只涉及液化载荷，P3 总达成度见 10.10 更新为 45%。）

补充（2026-11-05，P5 代码层证书固定核验，离线）：对 `exports/apk/decode-src` 全量 8 个 dex 的 smali 复查后，原“`cert.pem` 提示证书固定”的判断已修正——
1. `CertificatePinner` 只存在于混淆后的 OkHttp 内部（`smali_classes7\wl\e*.smali`），唯一调用点是 `cm\q.smali`（`RealConnection.connectTls`）的标准校验路径；APP 主包与业务网络层（`PXApi`、`FallbackDns`、`AIToolboxOssClient`、`JiraNetworkService`、`UnleashClient` 等）均无自定义 pin 集。
2. `com.xiangtian.pixcake.cert.pem` 仅被 `OaidHelper.smali` 引用，读取后交给 `com.bun.miitmdid.core.MdidSdkHelper;->InitCert`，用于 MSA OAID SDK，与业务 TLS 无关。
3. `checkServerTrusted` 实现仅出现在第三方 SDK（华为 HMS/AGC、OkHttp 平台 `AndroidCertificateChainCleaner`、七鱼等），作用域各自独立。
4. 新增网络行为事实：`FallbackDns` 在业务主机解析失败时改用明文 HTTP 服务发现（`http://34.120.2.65`、`http://47.83.152.224` 的 `/prod|pre|test|dev/res/query`），由 `PlainHttpSocketClient` 直连，绕过系统 DNS 与系统代理。

结论：移动端 **无 APP 代码层证书固定**，抓包/动态分析的主要障碍是 anti-VM/anti-debug（5 个 dex + `libturingad.so`）与 Virbox 完整性校验。P5-4 的静态出口可判完成，动态 unpinning 仍因无 arm64 真机而 blocked。证据写入 `exports/apk/manifest.md` §5、`report.md` Q6。

补充（2026-11-05，P4 响应侧，运行期 90 s）：`QSslSocket::readData` 仍不命中（原脚本 `onLeave` 误用 `this.args[0]`，已修正），改 hook `libssl-1_1-x64.dll` 的 `SSL_read/SSL_read_ex`（TLS 解密后明文）。按同一 `SSL*` 拼接 4096 B 读分片，得到 **21 条响应 / 20 个唯一端点**，全部为明文 JSON（`invisible_watermark.json` 为 gzip）。关键响应：`/v2/api/user/sts_token`（`bucket=pixcheese`、`default_prefix_dir=2502/<uid>/upload`、`token_expire_time=43200`、`dynamic_tag=resource_status:cache_v1`）、`/v1/api/cloud/info`、`/v1/api/cloud_space/space_list`（个人空间 `id=0`）、`/v1/api/project/list`、`/v2/api/scene_template_group/query`（分组表）、`/v1/api/unleash/variant`（实验组 `B`）、`/v1/api/ws`（101 Upgrade）。响应头统一含 HSTS，无自定义签名头。原始抓取中的 STS `access_key_id/secret/security_token` 与 JWT 已脱敏并就地清洗。产物 `exports/p4-api-responses.json`、`exports/p4-flows/native-pairs.jsonl`、`scripts/p4_native_rx_parse.py`。P4 达成度由 95% 升至 97%，剩余仅 OSS 直传时序（静态）与桌面业务主机证书固定（直连未验证）。

补充（2026-11-05，P2 数字资源定名，离线，结论=不可静态闭合）：对 `ts_resources`/pixcook 的 96 B 定长记录再做四组检验——(1) ID 空间在 u32 上均匀（`0x1a46d2`–`0xfffaa080`），6 个抽样落在 `0x3c`–`0x3d` 是“同尺寸挑选”的选择偏差；(2) 全量 smali 与桌面 json/txt/ini/xml/cfg 对这批 ID **0 引用**；(3) `libPixCookNative.so` 中 `"ts_resources"` 仅 1 处 ADRP+ADD 引用（`.text 0x1c63e64`），与 `"effect/config"` 一并作为**目录根**交给 AssetManager（结构内计数 `100`），即数字文件名是运行时目录项而非代码常量；(4) pixcook 顶层 `pro_stand_list.txt` 是桌面预置白名单（556 个唯一 ID，555 个在桌面容器内、0 个与 APK 相交，抽样 ID 均不在表内）。载荷形态复测：可打印率 0.428（随机约 0.37）、256 个单字节 XOR 最优 0.423、自 96 周期 XOR 仅清零首记录、f32 解释得出 1.9e-34，均否证“文本/浮点数组”。结论：96 B 记录只能确认到“自研定长记录表”一层，**语义定名需云端索引或运行期枚举 `ts_resources` 的调用方**；P2 维持 100%（格式侧已闭合到“未定名”边界，不再投入静态逆向）。产物 `scripts/p6_so_ts_ref.py`、`exports/p6-so-ts-ref.json`、`specs/pixcook-payload.md` §4.6、`report.md` Q3。

### 10.10 离线收口执行记录（2026-11-05，A1–A5 全部完成）

用户指令「将所有离线的全部完成」。本批次全程不启动客户端、不发起任何导出请求。

| 项 | 内容 | 结果 | 产物 |
|---|---|---|---|
| A1 | P3 离线收口：shader 源码逐行还原 + 配置字段字典 | `specs/effect-params.md` 新增 §5.1（MLS 刚性形变精确公式：`w=3/(‖p−d‖²+1e-4)²`、加权质心、`R(u)=[[ux,uy],[uy,−ux]]`、`ratio=sqrt(‖u‖²/(‖A‖²+pad))`、边界保留 4 点）、§5.2（RefineShift `2d+1` 盒式平滑与 `u_rediv`）、§5.3（字段字典：`CtrlPointIndexList`/`Radius`/`Range`→FaceSurgery V1，`SideLeft/RightContourFactor`→FaceShaping3D，`OutCircle/Point/EarFactor`→PoseRefine，`DensityDegree`→Filters）、§5.4（唯一剩余缺口=一次 uniform 取样）；注释键仅 3 个有效文案 | `scripts/p3_effect_comments.py`、`exports/p3-field-dictionary.json`（831 份 / 0 解析失败 / 7 注释键 / 570 次） |
| A2 | P4 离线收口：Android STS→OSS 直传时序 | smali 逐行还原 6 步链路（`sts_token` → `OSSStsTokenCredentialProvider` → `asyncPutObject/asyncGetObject`）、对象键 `prefix + "/" + nativeMD5PayEncode(abs) + "." + ext`、endpoint 缺 scheme 时补**明文 http**、提前 20 s 过期判定、失败日志三句；修正旧结论“客户端不持有 Secret”（Android 端确实持有 12 h 临时 `access_key_secret`/`security_token`） | `exports/oss-flow.md`「Android 端 STS→OSS 直传」节、`exports/endpoints.md` 摘要指针 |
| A3 | 文档一致性 | 新建校验脚本并修 4 处真实悬空（`specs/rcc.md`、`specs/effect-params.md`、`exports/ipc-protocol.md`、`exports/runtime-hook-notes.md`）；计划表加「产物命名对照」；Q1 基线“30+ 工具”加 beta 门禁注解 | `scripts/p6_evidence_check.py`、§10.2 项 4 |
| A4 | P6 出口核验 | **脚本可重跑**：4 个纯离线脚本重跑后产物 SHA256 字节级一致（`p6_ts_record_layout.py` 0.29 s、`p6_pixcipher_test.py`、`p3_shader_index.py`、`p2_rcc_probe.py`）；**证据索引完整**：19 份文档 336 条引用，0 真实悬空，24 条列入 `exempt`（计划表早期目标产物名 + 已注明清理的旧日志） | `exports/p6-evidence-check.json`、`scripts/README.md`「P6 出口核验」节 |
| A5 | 达成度同步 | P3 35%→**50%**（算法层已还原，模型条目归属已定，离线 key 还原已否证；仅剩一次 uniform 取样）；P4 97%→**98%**（OSS 时序闭合，仅桌面直传未实测）；P6 96%→**100%**（三项出口条件全部复核通过） | 本文 10.1 表 |
| A6 | P1 离线推进：静态还原 MCP 工具定义 | `tools/list` 门禁只拦返回，工具 schema 在 `pixcake.exe` 明文：58 个去重 schema、31 个 `[XxxTool]` 类（26 个 MCP + 5 个 UI 辅助）；按 `.text` 引用点 ±3000 B 的日志前缀配对 39 个 schema，24 个工具拿到入参/出参（17 个名称另有独立字符串佐证），2 个仅有类名；修正 `execute_python` 误判 | `scripts/p1_mcp_static_extract.py`、`exports/mcp-tools-static.json`、`exports/mcp-notes.md` §6；P1 60%→**78%** |
| A7 | P3 离线推进：模型实体识别 | 2087 条数字载荷全量签名与熵统计（FlatBuffers 0 条、PNG 10 条、熵中位 7.53/最高 8.00）；逐条 md5 与三个原生二进制比对，**190 条命中** `libPixCookNative.so` `.rodata 0x115c11e–0x13fedd4` 的模型清单（210 项），确认模型实体与 `ModelInfo(md5/fileId/size/packageType)` 体系；应用目录无外置模型缓存。纠正：清单 `off` 指向容器块头而非嵌套 mini-tar；模型条目静息态近均匀、无 FlatBuffers 根表，当时判断需运行期取解密 buffer（**A9 后续否证：加载链无解密步骤**） | `scripts/p3_model_scan.py`、`scripts/p3_model_locate.py`、`exports/p3-model-scan.json`、`exports/p3-model-locate.json`、`specs/pixcook-payload.md` §4.7 |
| A8 | P3 运行期复核 + 模型块结构剖析 | **运行期**：`p3_model_hook.py --watch` 在 spawn 后 150 ms 内挂载 5 个 `pix-worker.exe`，hook `LookupModelPath(0x3538a0)`/`appendModel(0xf5a7f0)`/`CreateFileW`；用户实际操作「应用预设 ×3、质感磨皮 50、祛痘 0→100」，全程 **0 次命中**；日志侧 `AIReshape_PixCook`/`smoothFace`/`RemoveBlueVeins`/`AIBgDirtyTrace` 正常渲染。**归属**：190 条 md5 仅存于 Android `libPixCookNative.so`（190/190），桌面 `pix-worker.exe`(228 MB)/`pixcake.exe`(250 MB) 为 0/190；主进程 `LookupModelPath` 等字面量在可执行段 0 处 RIP 引用（VMProtect）。**结构**：8 条抽样全长熵 8.00、mod 4 无 float32 指数约束（256 种取值/众数 0.005）、无 96 B 常量槽位、长度 ≡1 (mod 4) ⇒ 静息态不可读封装。结论：这批模型实体属 Android 侧注册表，桌面当前效果链不消费该注册路径 | `scripts/p3_model_hook.py`、`scripts/p3_model_payload_structure.py`、`exports/p3-models/model-hook-*.jsonl`、`exports/p3-model-payload-structure.json`、`exports/p3-model-main-xref.json`、`specs/pixcook-payload.md` §4.8 |
| A9 | P3 离线还原 key（用户选定路线） | 静态核验 `libPixCookNative.so`：`nativeGetModelInfoList`(`0x1ceb660`) 只读 registry `0x1cfc078` 的 0x40 B 元数据、不触碰载荷；Java `AIModelDeployService` 把 `assets/ts_resources/<fileId>` 原样拷贝到 `<md5>/<fileId>`（仅校验长度）；加载链 `0x378df98`/`0x378d5f0`/`0x4ef1c94`/`0x4ed2858` 内无 `PixMemory*` 调用点（三入口 30 个调用点全在 TSCodec/配置预设）；10 种 key × 6 条载荷试解 **0 命中**。结构侧：186/190 长度 ≡1 (mod 4)、180/190 末字节 `0x78`、前 177 B 为同尺寸共享头、878501 B 一对 99.99% 相同（仅 92 处单字节差）⇒ 排除逐文件 keystream。结论：**无 key 可还原**；内部编码（随机化权重 vs 全局固定 keystream）需引擎侧解析器定性 | `scripts/p3_so_model_decrypt.py`、`exports/p3-model-decrypt-probe.json`、`specs/pixcook-payload.md` §4.9、`report.md` Q3 |

离线可做的部分至此全部完成；剩余项均需外部条件：P1 权威工具名（beta 账号 `tools/list` 复核 7 个反推名）、P5 arm64 真机、桌面 OSS 直传实测与 AIGC multipart 正文字段、P3 一次 uniform 取样、B1 正例（真实相机预设操作，会消耗导出额度）。业务主机证书固定已于 2026-11-06 运行期直证为「无固定且不校验」（见 10.11 a5）。模型解密已按「离线还原 key」路线核验为否证（A9），无需再挂真机取样。

### 10.11 收尾批次执行记录（2026-11-06，a1–a7）

本轮为「收尾到 95%」的 A 组：全程未点击「导出/导出至本地」；仅 a6 消耗 1 次免费云端生成（AI 老照片修复 3 用 2 → 余 1）。

| 项 | 结果 | 产物 |
|---|---|---|
| a1 | `.fbs` 解码入口离线定位：基类 `FbsAIGCResponseHandlerBase::handleResponseParse`（字符串 VA `0x149d4ca7f` → 引用 `0x491bf9b`），子类 `BackgroundOutpaintResponseHandler`、`AiGenerateTaskPrivate::downloadFinished/downloadDataContent`；函数范围 `0x14491c382–0x14491d553`（4561 B），虚调用槽 `[rax+0x68]`。四样本对标准 FlatBuffers/压缩解码器（zlib/gzip/deflate/lz4/zstd/brotli）全失败 ⇒ 非标准容器；含真实 PNG `IEND`+CRC 与 JPEG Huffman 原文片段 | `specs/fbs-container.md`、`scripts/p3_fbs_xref.py`、`scripts/p3_fbs_disasm.py`、`exports/p3-fbs-xref.txt`、`exports/p3-fbs-disasm.txt` |
| a2 | 修正 Q4「桌面效果走 CPU」绝对化表述：预览 `strGLType: desktopGL`（NVIDIA RTX 5070 Ti，GLSL 4.60，119 program）、导出 `softwareGL`（Mesa llvmpipe/LLVM 12，GLSL 1.40，59 program）；RenderDoc 未抓到效果帧是因注入目标为 `pixcake`/导出 worker，效果帧在预览 renderer（pid 51976） | `report.md` Q4、`exports/p3-gl-backend.txt` |
| a3 | ParamFlag 全量清单：993 条节点 / 209 个 flag / 88 条带文案（唯一文案「滤镜」）；实测 6 条 UI 映射（90001 质感磨皮、90005 美白、0 去瑕疵、300 滤镜、3008 色温、3022 色调） | `specs/param-flag-ui.md`、`scripts/p3_paramflag_map.py`、`exports/paramflag-map.csv` |
| a4 | 「图像·背景增强」闭环定性：属上游门禁（AI 分割返回「无穿搭背景」+ 场景生成属云端「加速生成 0/3」），非缺陷；抽样创意工具不新增额度 | `exports/p3-feature-matrix.md`、`exports/p3-ui/p-bg-gate.png` |
| a5 | 桌面证书固定**运行期否证**：attach pid 37412 钩外部 DLL，得 `SSL_CTX_set_verify mode=0 callback=null` ×5、`ignoreSslErrors` ×8、`startClientEncryption` ×8、`X509_verify_cert ret=1` ×8、`SSL_get_verify_result` 0 次、`setPeerVerifyMode` 0 次；主机由明文 `Host` 头归因（`api.pixcakeai.com`/`fast.pixcakeai.com`）⇒ 无 pinning 且该校验结果不参与信任决策。静态面同前（无 `.pem`/无 `pinning`/无内嵌证书） | `specs/cert-pinning.md`、`exports/p4-flows/cert-aigc-attach.jsonl`（已脱敏） |
| a6 | AIGC 任务创建链路 + **运行期请求实测**：attach 会话抓到 `POST /v1/api/aigc/task/generate` 明文（`is_show_free: true`、`Cake-Hash`、`Image-Uuid`、`Content-Type: multipart/form-data; boundary=...`、`Content-Length: 485896`）；免费试用仍走 `generate`（非 `free_generate`）；任务 `9e39501a-…`，约 18.8 s 完成，结果 1,470,216 B `.fbs`，额度 3 用 2 → 余 1；另抓到 `clean`/`aigc_points`/`comfy/aigc/workflows`。端点表 + 8 个 WorkflowStep + contentType 映射不变 | `specs/aigc-task-request.md`、`exports/p4-flows/cert-aigc-attach.jsonl` |
| a7 | 达成度同步：P3 50%→**55%**、P4 99%→**100%**（出口三条件已满足，剩余仅边界项）；P0/P2/P6 维持 100%，P1 78%、P5 90%（外部依赖） | 本文 10.1 表 |

剩余缺口（均为运行期/外部依赖或非出口边界）：P1 beta 账号、P3 一次 uniform 取样 + 效果帧正确注入、P4 桌面 OSS 直传实测 + AIGC multipart 正文字段、P5 arm64 真机。按「可交付口径」（不追外部依赖），文档与证据链已收口。

### 10.12 板块复现收口（2026-11-06，排名 1/2/3/4/5/6/8）

用户指令：完成排名 1.2.3.4.5.6.8，抛弃 7.9.13.14。判定口径＝**实现位置、参数/算法映射与证据可核验**，不要求可运行克隆；全程未点击「导出」，未新增云端生成。

| 板块 | 结果 | 产物 |
|---|---|---|
| 1 调色 | 完成：`toningJsonStr.Common` 216 参数（pf 300–91193）+ `AILook{Id:8,Amount:21}` + 滤镜 `pf=300`；白平衡→TempTint（`u_temp/u_tint/u_cmat/r/g/b_gain1..4`）、色阶/曲线→LUT RGBCurves、HSL→HSLTuner 三张 LUT、色彩分级→Color/MultiColor | `specs/board-repro.md` §1 |
| 2 后调色 | 完成：`AfterEffect.Common` 216 参数 + `Local[]` 2 层 ×128 参数；`LocalMaskParamSet::createFromJson`、`CPULocal/OCLLocalToneCurve`；日漫风Ⅱ 88.96% 像素变化 | `specs/board-repro.md` §2、`p3-feature-matrix.md` #9 |
| 3 图像 | 完成（逐项）：BgClean（本地）、BgCreaseRemoval（混合/fbs）、BgBalance（本地）、BgDeMoire（本地）、BgEnhance（本地 GL，`ParamFlag=90006`）、BgReplace/AISceneSet（云端）、IDPhotoChange（混合） | `specs/board-repro.md` §3 |
| 4 智能消除 | 完成：快速/Free＝`AIEraseNativeProcess` + `removeToolPipe`（无云端/无计数）；生成式＝`AIEraseNativeProcessByCloud` + `/aigc/task/generate` | `specs/board-repro.md` §4、`p3-cloud-aigc.md` |
| 5 AI 超清 | 完成：`CraftFormulaUltraClearNodeModel` + `EffectImage/FaceRestoration` + `Craft.RestorationGLWidget`，本地推理、无 aigc 任务 | `specs/board-repro.md` §5 |
| 6 污点修复/修补/仿制章 | 完成：`SpotHealingProcess`（8.88%/max189）、`PoissonClone` + `PatchCopy.frag`、`CloneStampBlendEffect.frag` | `specs/board-repro.md` §6 |
| 8 历史/图层 | 完成：`c_p_f_e`/`c_p_o_p` 工程态（`configJsonStr.PT_F[393]` + `toningJsonStr`）、`opt_record/preset|palette` + `archive` zip manifest、`craft.json` 图层栈（`type 1` 背景 / `type 20` AI 层） | `specs/board-repro.md` §8、`exports/p3-project/` |
| 7/9/13/14 | 抛弃：裁剪仅保留 `Crop`/`Temp.Rotate` 字段；宠物/联机/导出不再投入 | `specs/board-repro.md` §9 |

新增取证脚本：`p3_board_state.py`（工程态/历史归档/着色器 uniform/字符串计数 → `exports/p3-board-state.json`）、`p3_string_evidence.py`（本地工具实现符号 → `exports/p3-local-tools.txt`）。
