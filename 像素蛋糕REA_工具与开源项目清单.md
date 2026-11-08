# 像素蛋糕（PixCake）REA 逆向：工具与开源项目清单 v1

> 目标：`D:\programss\REA\像素蛋糕` 内的 Windows 客户端 `10.1.0-271` 与 Android APK
> 本文只做**工具盘点与路线清单**，尚未安装/执行任何工具。
> 合规边界见第 7 节：仅针对本机自有副本做分析，不绕过付费授权、不二次分发。

---

## 0. 结论先行

1. **主程序带壳**：`pixcake.exe` / `pix-worker.exe` 存在 `.iVD0/.iVD1/.iVD2` 节区、`ssp` 特征串，疑似 深思数盾 Virbox Protector 类保护 → 直接 IDA/Ghidra 静态反编译性价比低，**先走动态与官方开放接口**。
2. **三个"合法入口"比破壳更值钱**：
   - `pixcake-mcp.exe`：stdio JSON-RPC MCP 服务，日志显示注册了 30+ 工具，含 `execute_python`、`file_list`、项目/图片/导出/预设/相机控制等；
   - CEF 远程调试已开在 `127.0.0.1:9004`（日志 `app-client` 第 2582 行）；
   - 内嵌 **Python 3.10**（`python310.dll` + `Lib/`，`pythonCache` 落在当前工作区），Agent SDK 直接调用。
3. **双端共享引擎**：APK 内 `libPixCookNative.so`（90 MB，arm64-v8a）与 Win 端 `Resources/pixcook`（2.06 GB 单文件）同源，**Android so 是反推引擎/格式的最优样本**（未见明显商业壳迹象，待 APKiD 复核）。

---

## 1. 已核实的事实基线

| 项 | 证据 | 结论 |
|---|---|---|
| 版本 | `info.txt` / 日志 `App Version: "10.1.0-271"` | 10.1.0-271 |
| UI 框架 | `Qt5Core/Gui/Widgets/WebEngine`、`QCefView.dll`、`CefView/` | Qt5 + QtWebEngine + CEF 双 Web 内核 |
| 主进程 | `pixcake.exe` 262 MB，导入仅 Qt5WebEngine* | 大量逻辑在 DLL / worker |
| 工作进程 | `pix-worker.exe` 239 MB，被主进程以多子命令拉起（`CheckSplashScreenProcess`、`CheckUseGPUProcess`、`CheckOpenCLEnvProcess`、`CheckRawSIMDEnvProcess`…） | 引擎/检测/渲染都在 worker |
| 壳 | `.iVD0/.iVD1/.iVD2`、`ssp` 串、`libgenericSdk.dll` | 疑似 Virbox Protector（需 DIE 复核） |
| 内嵌 Python | `python310.dll`、`Lib/`、`DLLs/`、`site-packages`（仅 pip/setuptools）；日志 `[PythonRuntime] pythonHome` | 3.10 运行时，可被业务脚本调用 |
| pycache 落盘 | `Workspace\pythonCache\programss\REA\像素蛋糕\pixcake_2\Lib\*.pyc` | `sys.pycache_prefix` 指向当前工作目录，**运行轨迹可观测** |
| MCP | `pixcake-mcp.exe`（PDB `src\ChildProcess\PixCakeMcp`），字符串 `initialize / jsonrpc / Content-Length / stdin`；日志 `PixCakeMcpServer listen success` | 标准 MCP stdio，可外部直连 |
| Agent 工具面 | `logs\...\agent-sdk-*.txt` 列出的 ToolRegistry | 30+ 工具（见第 2 节） |
| CEF 调试口 | 日志 `DevTools listening on ws://127.0.0.1:9004/devtools/browser/...` | Chrome DevTools Protocol 可用 |
| IPC | `PixCake-qt_pro-pix-1793675290201`、`QtLocalPeer`、`qtsingleapp-PixCak-*` | QLocalSocket / 单实例套接字 |
| 网络 | `api.pixcakeai.com`(v1/v2/v3)、`pixuser-api.pixcakeai.com`、`agent.pixcakeai.com`、`download.pixcakeai.com` | REST + Agent 服务 + OSS 下载 |
| 云端存储 | `TsOss.dll`、日志 `TsOss` 目录、`color_match/sts_token` | 阿里云 OSS + STS 临时凭证 |
| 推理引擎 | `pixcake.exe` 内 `MNN` 命中 819 次 | 阿里 MNN（模型可用 Netron/MNN 工具链） |
| 资源容器 | `Resources/pixcook` 2,060,072,972 B，头 `DD FD 9D FB DF F8 9A F9 D8 FA ...` | 自研/加密容器，非标准归档 |
| Qt 资源 | `PixCakeMaterial.rcc`、`PixCakeSequenceFrame.rcc` 头 `qres` | 标准 Qt RCC，可解包 |
| 效果配置 | `Resources/effect/config/<效果>/effect.json`：部分明文（如 `none-config.json`、`FaceAcne/effect.json`），部分乱码 | **混合加密策略**，需逐目录区分 |
| 着色器 | 日志 `GLShaderProgramService ... glsl/FacialRefine/*.vert/.frag` | GLSL 运行时编译，可从驱动/帧捕获侧提取 |
| 相机 | `EDSdk.dll`(Canon)、`TsSonySDK`、`TsFujiSdk`、`TsCanoSDK`、`libgphoto2` | 相机联动链路可单独分析 |
| APK | 8 个 dex、`lib/arm64-v8a/*`、assets：`effect/`、`ts_resources/`、`com.xiangtian.pixcake.cert.pem`、`keystore_unicorn*` | 包名推断 `com.xiangtian.pixcake`，含证书 pinning 可能 |
| APK 三方 | `libmsaoaidsec`、`libalicomphonenumberauthsdk_core`、`libpns-*`(友盟)、`libqiyu*`(七鱼)、`libpag`、`libsentry`、`libturingad`、AGConnect/HMS | 风控/推送/客服/动画/监控齐全 |

### 1.1 MCP / Agent 已注册工具（可直接调用面）

`file_list`、`execute_python`、`create_projects`、`open_project`、`get_project_list`、`get_environment_info`、`import_images_to_projects`、`batch_export_images`、`get_preset_suit_list`、`get_material_list`、`get_crop_preset_list`、`apply_material`、`apply_preset_suit`、`apply_color_match`、`apply_image_prompt`、`rollback_to_tool_call`、`apply_creative`、`text_to_image`、`image_to_image`、`display_card`、`get_current_project_images`、`get_images_info`、`get_camera_connection_status`、`camera_link_setting`、`apply_crop`、`ai_culling_tool`、`camera_culling`、`batch_set_image_marks`、`get_filter_condition`、`set_filter_condition`、`pointer_navigate`

> 这批工具覆盖"导入 → 选片 → 调色/预设 → 导出 → 相机联动"全链路，是理解产品能力边界与内部参数的第一手材料。

---

## 2. 逆向路径地图（先做什么、用什么工具）

| # | 层面 | 入口 | 首选工具 | 目标产出 | 难度 |
|---|---|---|---|---|---|
| A | MCP 接口 | `pixcake-mcp.exe` stdio | MCP Inspector / 自写 stdio 客户端 / `mcp` SDK | 工具 schema、请求样例、可编程能力清单 | ★ |
| B | Web/前端 | `127.0.0.1:9004` CDP；`Resources/www/agent`（含 `mock-rpc-handlers-*.js`） | Chrome / Playwright / CDP 客户端 | JS bundle、QWebChannel RPC 协议、接口字段 | ★ |
| C | Python 运行时 | `execute_python`；`Lib/`；`pythonCache/*.pyc` | pycdc / xdis / Frida | 业务脚本、pyc 反编译、可注入点 | ★★ |
| D | 本地 IPC | `PixCake-qt_pro-pix-*` QLocalSocket | 自写 Qt/PySide 客户端 + API Monitor | 消息协议、命令枚举 | ★★ |
| E | 网络协议 | REST + STS + OSS | mitmproxy / Wireshark / HTTP Toolkit | 端点表、鉴权头、风控字段、上传流程 | ★★ |
| F | 资源格式 | `pixcook`、`*.rcc`、`effect.json`、`ts_resources/*` | Kaitai / ImHex / 自写解析 / qres 解包 | 容器索引、加密算法、素材分类 | ★★★ |
| G | 引擎/GPU | `pix-worker.exe` + GLSL | RenderDoc / apitrace / API Monitor / x64dbg | 效果管线、shader 清单、参数映射 | ★★★★ |
| H | 双端对照 | `libPixCookNative.so` | Ghidra / IDA / LIEF / unidbg | 引擎符号、JNI 边界、模型加载 | ★★★★ |
| I | Android 应用层 | 8 dex + TheRouter + WebView Bridge | jadx / apktool / MobSF / Frida | 业务逻辑、风控、桥接协议 | ★★★ |

---

## 3. 工具与开源项目清单

状态说明：`已装` = 本机已检测到；`待装` = 需安装；`商业` = 付费/授权工具（有免费替代会注明）。

### 3.1 通用工作台与取证（P0）

| 工具 / 项目 | 类型 | 用途（针对本项目） | 关键用法 | 优先级 | 状态 |
|---|---|---|---|---|---|
| 7-Zip | 开源 | 拆 APK / 安装包 / 资源包 | `7z l/x` | P0 | 待装（系统有 WinRAR） |
| HxD 或 ImHex（`WerWolv/ImHex`） | 免费/开源 | 十六进制查看 `pixcook` 头部、effect.json | 结构化模板 + 书签 | P0 | 待装 |
| Detect It Easy (DIE)（`horsicq/Detect-It-Easy`） | 开源 | 复核壳类型（`.iVD*` 是否 Virbox） | 载入 `pixcake.exe` 看 protector 签名 | P0 | 待装 |
| `pefile` | 开源 | PE 解析、导入表/节区批量脚本化 | `pip install pefile`（已装） | P0 | 已装 |
| `LIEF` | 开源 | PE/ELF/APK 统一解析、so 符号/重定位 | `pip install lief` | P1 | 待装 |
| Git / Python 3.13 / Node / JDK17 | 开源 | 脚本与工具链底座 | 已具备 | P0 | 已装 |
| `uv` | 开源 | 隔离虚拟环境，避免污染系统 Python | `uv venv` + `uv pip` | P0 | 已装 |

### 3.2 Windows 静态分析

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| Ghidra（`NationalSecurityAgency/ghidra`） | 开源 | worker/引擎反编译；配合 `ghidra-headless` 批处理 | 需 JDK17（已有） | P0 | 待装 |
| IDA Pro / IDA Free | 商业/免费 | 复杂引擎与壳交互分析 | 免费版够读 so/小 DLL | P1 | 未装 |
| radare2（`radareorg/radare2`）/ rizin（`rizinorg/rizin`）+ Cutter | 开源 | 命令行批量扫描、字符串/交叉引用 | 适合脚本化 | P1 | 待装 |
| `capa`（`mandiant/capa`） | 开源 | 识别加密/网络/反调试能力 | 对无壳 DLL 有效 | P2 | 待装 |
| `FLOSS`（`mandiant/flare-floss`） | 开源 | 提取混淆字符串（壳内配置） | 自动化 | P2 | 待装 |
| Diaphora（`joxeankoret/diaphora`） | 开源 | Win `pix-worker` 与 Android so 函数比对 | 跨端同源验证 | P2 | 待装 |
| BinDiff | 商业（研究免费） | 同上，图形化更强 | 可选 | P2 | 未装 |

### 3.3 Windows 动态调试 / 注入 / 反反调试

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| x64dbg（`x64dbg/x64dbg`） | 开源 | worker 进程调试、壳后 OEP 追踪 | 必配插件见下 | P0 | 待装 |
| ScyllaHide（`x64dbg/ScyllaHide`） | 开源 | 反反调试（PEB/窗口/时钟） | 针对商业壳 | P0 | 待装 |
| TitanHide（`mrexodia/TitanHide`） | 开源 | 内核级隐藏调试器 | 需签名/测试模式 | P2 | 待装 |
| Frida（`frida/frida`）+ `frida-tools` | 开源 | **主力**：Hook Qt/网络/文件/加密函数，Windows 也可注入 | `pip install frida frida-tools` | P0 | 待装 |
| MinHook（`TsudaKageyu/minhook`）/ Detours | 开源 | 自写 Win 注入器/Hook DLL | 定制抓参 | P1 | 待装 |
| System Informer（`winsiderss/systeminformer`） | 开源 | 进程/句柄/模块/线程监视 | 替代 Process Hacker | P0 | 待装 |
| Process Monitor（Sysinternals） | 免费 | 文件/注册表/网络/进程事件全量采集 | 定位 `pixcook` 读取时序 | P0 | 待装 |
| API Monitor（rohitab） | 免费 | Win32/COM/Crypto API 参数级监控 | 抓 Crypt/文件映射 | P1 | 待装 |
| WinDbg Preview（含 TTD） | 免费 | 时间旅行调试、崩溃/壳异常 | 记录不可复现路径 | P1 | 待装 |
| Cheat Engine | 开源 | 内存扫描参数/许可证标志位（仅分析） | 配合 x64dbg | P1 | 待装 |
| PE-sieve（`hasherezade/pe-sieve`） | 开源 | 从内存 dump 被壳还原的模块 | **破壳替代方案** | P0 | 待装 |
| Process-Dump（`glmcdona/Process-Dump`） | 开源 | 进程内存镜像转 PE | 配合 PE-sieve | P1 | 待装 |
| `procdump64.exe`（随包） | 商业(免费) | 已有，抓 dump 给 Ghidra/WinDbg | 已在安装目录 | P1 | 已有 |

### 3.4 Qt / CEF / Python 专项

| 工具 / 项目 | 类型 | 用途 | 关键用法 | 优先级 | 状态 |
|---|---|---|---|---|---|
| Chrome / Edge DevTools | 免费 | 挂 `127.0.0.1:9004` 看页面、网络、Console | `chrome://inspect` 或直接打开 `http://127.0.0.1:9004` | P0 | 已有浏览器 |
| Playwright（`microsoft/playwright`） | 开源 | CDP 自动化：抓 DOM/RPC/接口 | `connectOverCDP('http://127.0.0.1:9004')` | P0 | 待装（npm） |
| `cefdebug`（`cefdebug/cefdebug`） | 开源 | CEF 调试口发现/枚举 | 端口未开时用 | P2 | 待装 |
| MCP Inspector（`modelcontextprotocol/inspector`） | 开源 | 直连 `pixcake-mcp.exe`，列出 tools/schema | `npx @modelcontextprotocol/inspector` | P0 | 待装（npx） |
| MCP Python SDK（`modelcontextprotocol/python-sdk`） | 开源 | 自写客户端做批量调用与回放 | stdio 传输 | P0 | 待装（uv） |
| Qt 官方 `rcc` / qres 解析 | 开源 | `*.rcc` 解包（本项目两个 rcc 为 `qres` 格式） | 参考 Qt `rcc.cpp`/`qresource.cpp`，可用 Kaitai 自建解析 | P0 | 需自研/脚本 |
| `pycdc`（`zrax/pycdc`） | 开源 | 3.10 pyc 反编译（`pythonCache` / 随包 pyc） | 先用 `xdis` 校验版本 | P0 | 待装 |
| `xdis` / `decompyle3` / `uncompyle6` | 开源 | 字节码版本识别与反编译补充 | 3.10 首选 pycdc | P1 | 待装 |
| Pyarmor-Static-Unpack-1shot（`Lil-House/...`） | 开源 | 若 Python 侧有 PyArmor 混淆则用 | 先探测再决定 | P2 | 待装 |
| `qwebchannel.js`（随包） | 开源 | 已内置，直接读 QWebChannel RPC 定义 | 与 `www/agent/assets/mock-rpc-handlers-*.js` 对照 | P0 | 已有样本 |

### 3.5 引擎 / GPU / 图像 / 格式

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| RenderDoc（`baldurk/renderdoc`） | 开源 | 抓 `pix-worker` GL/ANGLE 帧，导出 shader/纹理/绘制调用 | **效果管线核心工具** | P0 | 待装 |
| apitrace（`apitrace/apitrace`） | 开源 | GL/D3D API 调用序列回放 | 与 RenderDoc 互补 | P1 | 待装 |
| NVIDIA Nsight Graphics / Nsight Systems | 免费 | 帧调试、GPU 时间线（本机 RTX 5070 Ti） | 需 NVIDIA 账号 | P1 | 待装 |
| PIX / GPUView | 免费 | D3D12/性能 | Windows 专用 | P2 | 待装 |
| `glslang` / `spirv-cross` / `shaderc` | 开源 | GLSL 静态校验、反查 uniform 语义 | 配合 RenderDoc 导出 | P1 | 待装 |
| Kaitai Struct（`kaitai-io/kaitai_struct`） | 开源 | 为 `pixcook`/`effect.json`/`ts_resources` 建格式定义 | 生成解析器 | P0 | 待装 |
| `binwalk`（`ReFirmLabs/binwalk`） | 开源 | 2 GB 容器分块识别（熵/文件签名） | 先定位分段边界 | P1 | 待装 |
| LibRaw / `rawpy` | 开源 | RAW 解码与像素校验 | 验证效果输出 | P1 | 待装（rawpy） |
| ExifTool | 开源 | 元数据、导出参数核验 | 批量 | P1 | 待装 |
| `libjxl`（JPEG XL） | 开源 | 项目内 `bg.jxl` 等素材 | 解码素材 | P1 | 待装 |
| ImageMagick / OpenCV / Pillow | 开源 | 图像对比、切图、像素级回归 | 已装 OpenCV/Pillow | P0 | 已装 |
| `colour-science` | 开源 | 色彩空间/白平衡/曲线建模 | 复现调色算法参考 | P1 | 待装 |
| Netron（`lutzroeder/netron`） | 开源 | 查看 MNN/ONNX 模型结构 | 与 MNN 工具链配合 | P0 | 待装 |
| MNN 工具链（`alibaba/MNN`） | 开源 | `MNNConvert`/`MNNDump2Json`/推理 | 引擎内模型分析 | P1 | 待装 |
| `onnxruntime` / `onnx-simplifier` | 开源 | 模型转 ONNX 后验证 | 已装 onnxruntime | P1 | 已装/待装 |

### 3.6 网络与协议

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| mitmproxy（`mitmproxy/mitmproxy`） | 开源 | HTTPS 抓包、脚本改写、导出 HAR | `pip install mitmproxy` | P0 | 待装 |
| Wireshark + Npcap | 开源 | 非 HTTP（QLocalSocket/相机/UDP）与 TLS 指纹 | 本机网卡 | P0 | 待装 |
| HTTP Toolkit（`httptoolkit`） | 开源 | 一键接管桌面进程 + Android | 有 Windows 拦截器 | P1 | 待装 |
| Reqable / Charles / Fiddler | 商业 | 中文界面、移动端抓包（Reqable 好用） | 可选 | P1 | 未装 |
| Burp Suite Community | 免费 | 重放/改包/越权测试 | 需自签 CA | P2 | 未装 |
| `jq` / `yq` | 开源 | 接口响应结构化整理 | 批量 | P1 | 待装 |
| `frida-interception-and-unpinning` | 开源 | 通用证书校验绕过脚本集 | CEF/App 均适用 | P0 | 待装 |

> 客户端已提供 `#IgnoreCertErrorForWebEngine` 开关（`info.txt`），WebEngine 侧抓包可先走该配置；原生 cURL/QtNetwork 侧仍需 hook/CA。

### 3.7 Android 静态

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| jadx（`skylot/jadx`） | 开源 | 8 个 dex 反编译、资源/Manifest 解码 | 首选 | P0 | 待装 |
| apktool（`iBotPeaches/Apktool`） | 开源 | 资源重建、smali、Manifest | 与 jadx 互补 | P0 | 待装 |
| dex2jar + JD-GUI / Vineflower | 开源 | 备用反编译链路 | 复杂混淆时 | P1 | 待装 |
| `androguard` | 开源 | 批量 API/字符串/权限/证书分析 | 脚本化 | P1 | 待装 |
| APKiD（`rednaga/APKiD`） | 开源 | 识别壳/混淆器（确认 `libn.so` 等） | 第一步必跑 | P0 | 待装 |
| MobSF（`MobSF/Mobile-Security-Framework-MobSF`） | 开源 | 静态+动态一站式报告 | Docker 跑最省事 | P1 | 待装 |
| `quark-engine` | 开源 | 恶意/风险行为评分（辅助） | 可选 | P2 | 待装 |
| JEB / IDA Android | 商业 | 强混淆/so 反编译 | 可选 | P2 | 未装 |

### 3.8 Android 动态 / 脱壳 / 风控

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| adb / platform-tools | 开源 | 设备管理、日志、端口转发 | `adb logcat` 抓运行日志 | P0 | 待装 |
| scrcpy（`Genymobile/scrcpy`） | 开源 | 投屏+键鼠操作 | 抓 UI 流程 | P0 | 待装 |
| Magisk / KernelSU | 开源 | root、系统 CA 注入 | 真机优先（arm64） | P0 | 待装（设备侧） |
| LSPosed（`LSPosed/LSPosed`） | 开源 | 模块化 Hook（Java 层） | 配合自写模块 | P1 | 待装 |
| frida-server（arm64）+ `frida-tools` | 开源 | 动态 Hook Java/Native、SSL unpinning | 版本需与 frida 客户端一致 | P0 | 待装 |
| objection（`sensepost/objection`） | 开源 | Frida 便捷封装（pinning/root 检测） | 快速验证 | P1 | 待装 |
| `jnitrace`（`iGio90/jnitrace`） | 开源 | JNI 调用链追踪（Java ↔ so） | 引擎入口定位 | P1 | 待装 |
| unidbg（`zhkl0228/unidbg`） | 开源 | 无设备模拟执行 so / JNI | 适合协议/算法片段 | P1 | 待装 |
| FRIDA-DEXDump / BlackDex / FART | 开源 | 内存脱壳（若动态加载 dex） | 先 APKiD 判断是否需要 | P1 | 待装 |
| Dobby / ShadowHook | 开源 | inline hook（自写 so 插件） | 深度跟踪 | P2 | 待装 |
| `libpag` 预览工具 | 开源 | 解析 `assets/pag`、loading 动画 | 视觉资源 | P2 | 待装 |

### 3.9 AI 效果 / 素材

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| Netron + MNN 工具链 | 开源 | 引擎内模型结构/算子/输入输出 | 先定位 `pixcook` 中模型段 | P0 | 待装 |
| `onnx` / `onnxruntime` / `onnxsim` | 开源 | 模型转换与推理验证 | 已有 runtime | P1 | 已装/待装 |
| MediaPipe / InsightFace | 开源 | 人脸关键点/分割对照，理解修图先验 | 复现效果参考 | P2 | 待装 |
| `libjxl` / `libheif` / `rawpy` | 开源 | 素材与导出格式支持 | 见 3.5 | P1 | 待装 |

### 3.10 验证 / 回归 / 文档

| 工具 / 项目 | 类型 | 用途 | 备注 | 优先级 | 状态 |
|---|---|---|---|---|---|
| pytest + `pytest-image-diff` / `pixelmatch`（`mapbox/pixelmatch`） | 开源 | 参数-效果回归、双端一致性 | 自动判定 | P1 | 待装 |
| `imagehash` / SSIM（scikit-image） | 开源 | 感知哈希、结构相似度 | 效果差异量化 | P1 | 待装 |
| `ffmpeg` | 开源 | 视频/帧序列处理 | 已装（系统有 FFmpeg） | P1 | 已有 |
| `pandoc` / MkDocs | 开源 | 产出报告与站点 | 已有 Pandoc | P2 | 已有 |

---

## 4. 建议安装顺序（P0 先跑通"读接口"，再谈破壳）

> 以下命令仅作参考，未执行；安装前请确认许可与磁盘（C 盘仅剩 27 GB，建议工具装 D 盘）。

```powershell
# 4.1 基础命令行
winget install --id 7zip.7zip -e
winget install --id Wireshark.Wireshark -e
winget install --id Microsoft.Sysinternals.ProcessMonitor -e
winget install --id Microsoft.Sysinternals.ProcessExplorer -e
winget install --id Google.PlatformTools -e
winget install --id Genymobile.scrcpy -e

# 4.2 Python 侧（建议 uv 隔离环境）
uv venv D:\tools\re-venv
uv pip install --python D:\tools\re-venv\Scripts\python.exe `
  pefile lief capstone pyelftools kaitaistruct androguard `
  frida frida-tools mitmproxy requests pycryptodome `
  numpy opencv-python pillow rawpy colour-science imagehash

# 4.3 Node 侧（CEF / MCP）
npm i -g playwright @modelcontextprotocol/inspector

# 4.4 手工下载（无稳定 winget 包）
# Ghidra            https://github.com/NationalSecurityAgency/ghidra/releases
# x64dbg            https://github.com/x64dbg/x64dbg/releases
# ScyllaHide        https://github.com/x64dbg/ScyllaHide/releases
# Detect It Easy    https://github.com/horsicq/Detect-It-Easy/releases
# ImHex             https://github.com/WerWolv/ImHex/releases
# RenderDoc         https://renderdoc.org/
# jadx              https://github.com/skylot/jadx/releases
# apktool           https://github.com/iBotPeaches/Apktool/releases
# APKiD             https://github.com/rednaga/APKiD/releases
# PE-sieve          https://github.com/hasherezade/pe-sieve/releases
# pycdc             https://github.com/zrax/pycdc
# Netron            https://github.com/lutzroeder/netron/releases
# frida-server      https://github.com/frida/frida/releases  (android-arm64)
# Magisk            https://github.com/topjohnwu/Magisk/releases
# unidbg            https://github.com/zhkl0228/unidbg
```

---

## 5. 里程碑 Checklist（可勾选）

### M0 基线固化（已完成，本清单依据）
- [x] 目录清点：Win 安装体 / APK / Workspace / 日志
- [x] 版本与框架识别（Qt5 + CEF + Python 3.10）
- [x] 壳特征初判（`.iVD0/1/2`、`ssp`）
- [x] 资源清单（`pixcook` 2.06 GB、2 个 `qres` rcc、effect 配置）
- [x] 网络端点与本地服务（9004、`pixcake-mcp`、QLocalSocket）
- [ ] 用 DIE 复核壳类型并截图存档

### M1 接口打通（不改程序，性价比最高）
- [ ] `pixcake-mcp` 用 Inspector 列出全部 tool + JSON Schema → `exports/mcp-schema.json`
- [ ] 手工/脚本调用 `execute_python`、`file_list`、`get_project_list` 验证能力边界
- [ ] CDP 连接 `127.0.0.1:9004`，抓 `www/agent` 页面请求与 `mock-rpc-handlers` 实际 RPC
- [ ] 用自写客户端连 `PixCake-qt_pro-pix-*`，记录消息类型
- [ ] 产出《接口与 IPC 备忘录》

### M2 资源与格式
- [ ] 解析 2 个 `.rcc`（qres）全量导出 → 素材/帧序列/UI
- [ ] `pixcook` 头部分块与熵分析（binwalk + Kaitai）→ 还原目录表
- [ ] `effect/config` 明文/密文盘点，定位加密开关与算法
- [ ] `assets/ts_resources` 无扩展名大文件类型识别（模型/素材/加密包）

### M3 引擎与效果
- [ ] RenderDoc 捕获一次"磨皮/液化/换背景"完整帧，导出 shader 与纹理
- [ ] 建立效果参数 ↔ shader uniform ↔ UI 控件映射表
- [ ] 从内存 dump（PE-sieve）提取 worker 被壳还原的代码段，Ghidra 定位关键函数
- [ ] 模型提取与 Netron 可视化（MNN 模型清单）

### M4 协议与业务
- [ ] mitmproxy 抓登录/会员/素材/导出/STS 全链路 → HAR + 端点表
- [ ] 识别鉴权头、设备指纹、风控字段、签名算法
- [ ] OSS 上传/下载与 `sts_token` 流程还原

### M5 Android 交叉验证
- [ ] APKiD 判断壳/混淆；jadx 反编译 8 dex；定位 `com.xiangtian.pixcake`
- [ ] Frida 追 JNI 边界，确认与 Win 端 `pix-worker` 同源模块
- [ ] so 符号/字符串（LIEF）+ Ghidra 反编译关键函数
- [ ] 若需脱壳：FRIDA-DEXDump / BlackDex 流程验证

### M6 交付
- [ ] 《PixCake 架构与能力图谱》
- [ ] 《接口 / 资源格式 / 效果参数说明》
- [ ] 可复现脚本集（MCP 调用、rcc/pixcook 解析、RenderDoc 流程、Frida 脚本）
- [ ] 合规声明与未解问题清单

---

## 6. 缺口与需自研项（现成工具覆盖不到）

| 缺口 | 现状 | 计划 |
|---|---|---|
| `pixcook` 容器 | 2.06 GB 单文件，头 `DD FD 9D FB...`，无公开格式 | 熵分析 + 分块签名 → 自写 Kaitai 定义；必要时 Hook 读取函数 |
| `effect.json` 混合加密 | 同目录部分明文、部分乱码 | 对比明文/密文长度与字节分布，Hook 读取/解密函数 |
| `qres` 解包 | Qt 标准格式但无稳定 CLI 解包器 | 按 Qt `qrc` 格式自写解析（或找社区脚本，需验证） |
| MCP schema | 协议公开、工具已列 | 直接 Inspector dump，无需逆向 |
| QWebChannel RPC | 前端有 `mock-rpc-handlers-*.js` | CDP 抓真实调用 + JS 静态阅读 |
| Virbox 类壳 | 无开源通用脱壳方案 | 动态 dump + API Hook，不追求静态还原 |
| 证书固定 | APK 内置 `com.xiangtian.pixcake.cert.pem` | Frida unpinning + 自定义 TrustManager 定位 |
| 引擎 shader 源码 | 运行时编译，磁盘无 `.glsl` 明文 | RenderDoc 捕获 + 反查 `pixcook` 内嵌资源 |

---

## 7. 合规与边界

- 仅分析本机自行安装的副本与其自带资源；不破解/绕过付费与授权用于商业使用。
- 优先使用官方开放面（MCP、DevTools、日志、公开 API）；破壳与脱壳仅用于**理解互操作与安全评估**。
- 产出物（脚本、报告、格式说明）不包含可再分发的专有二进制/模型/素材原件，只保留哈希、结构与必要片段。
- 抓包仅在自有账号与自有数据上执行，避免采集他人信息。

---

## 8. 下一步（建议立即执行的三件事）

1. **M1-a**：用 MCP Inspector 直连 `pixcake-mcp.exe`，导出全部工具 JSON Schema（零风险、收益最大）。
2. **M1-b**：连 `127.0.0.1:9004` 抓 `www/agent` 的 RPC 与请求，确认前端调用面。
3. **M0**：DIE 复核壳类型 + 对 `pixcook`/`effect.json` 做熵与分块初判，确定 Format 阶段的工作量。

> 完成以上三步后，再决定是否投入 RenderDoc/引擎级逆向（成本最高的一档）。
