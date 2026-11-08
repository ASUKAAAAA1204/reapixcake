# 像素蛋糕 REA 本地化重建 · 搭建计划 v1

> 目标：输出一套**完整可用、质量优先**的本地流程，按像素蛋糕 UI 1:1 复刻，最终交付一个可独立运行的桌面应用程序。
> 前置事实来自：[像素蛋糕REA_交接文档.md](像素蛋糕REA_交接文档.md)、[像素蛋糕REA_逆向执行计划.md](像素蛋糕REA_逆向执行计划.md)、[REA/specs/board-repro.md](REA/specs/board-repro.md)。

---

## 0. 结论先行

1. 原版引擎（pixcook 2.06 GB + 190 条模型载荷 + 加壳 worker）已判定**离线不可达**，因此**不复刻原引擎**，改为「**同能力、同交互、不同实现**」的本地重建。
2. 桌面形态确定为 **Electron + React + WebGL 前端 / Python FastAPI 后端 / ComfyUI 生成引擎**。理由：原版本身是 Qt5 + QtWebEngine + CEF 双 Web 内核，Web 层做像素级 1:1 复刻最接近；图像处理与扩散模型必须落在 Python。
3. 生成式能力（板块 11/12）用 **SDXL + ControlNet + IP-Adapter** 本地替代云端 AIGC，**零额度、可离线、可复用**。
4. 交付物 = 一个可双击启动的桌面应用：导入 → 调色/后调色 → 图像处理 → 智能消除 → AI 超清 → 污点修复 → 生成式场景 → 历史/图层 → 导出。

---

## 1. 范围

### 1.1 实现（8 个板块）

| # | 板块 | 原版实现位置（已逆向确认） | 本地方案 |
|---|---|---|---|
| 1 | 调色 | `toningJsonStr.Common` 216 参数 + `AILook` + 滤镜 LUT | OpenCV + 16/33³ LUT + 参数化色彩链；WebGL 实时预览 |
| 2 | 后调色 | `toningJsonStr.AfterEffect` 216 参数 + `Local[]` 局部层 | 同一色彩链 + 蒙版局部层（`MainBody`/`Background`） |
| 3 | 图像 | BgClean / BgBalance / BgDeMoire / BgEnhance / BgReplace | 本地：去背景脏迹/去摩尔纹/背景增强（GL 复刻为 OpenCV）；场景替换走 11/12 |
| 4 | 智能消除 | 快速=`AIEraseNativeProcess`；生成式=云端 | 快速：OpenCV Telea/Navier + 边缘融合；生成式：ComfyUI inpaint |
| 5 | AI 超清 | `CraftFormulaUltraClearNodeModel` + `FaceRestoration` | Real-ESRGAN x4 + GFPGAN 人脸修复 |
| 6 | 污点修复/修补/仿制图章 | `SpotHealingProcess` / `PoissonClone` / `CloneStampBlendEffect` | OpenCV 泊松融合 + 仿制章笔刷 |
| 8 | 历史/图层 | 工程态 + `opt_record` + `craft.json` 图层栈 | 图层栈 + 非破坏性操作历史（可回滚到任意工具调用） |
| 11 | 创意·生成式 AIGC | 云端 `/aigc/task/generate` | ComfyUI 本地工作流（inpaint / 扩图 / 消除 / 风格化） |
| 12 | 图像·场景生成 | 云端同链（`spring_cherry_blossom_weather`） | ComfyUI + ControlNet + IP-Adapter 场景合成 |

### 1.2 不做（用户已明确排除）

- 7 裁剪（仅保留基础旋转/裁剪交互，不做原版裁切体系）
- 9 宠物、13 联机（相机联动）、14 导出（原版计费导出链）
- 安卓端、工具命名

### 1.3 合规边界

仅使用自研实现与开源模型；不内嵌、不二次分发像素蛋糕的专有二进制、模型与素材。UI 参考仅取布局与交互结构。

---

## 2. 架构

```
┌──────────────────────────────────────────────────────────────┐
│ Electron 主进程 (main.js)                                     │
│  · 窗口/菜单/文件对话框/原生拖放                                │
│  · 生命周期托管：Python 后端 + ComfyUI 子进程                 │
└───────────────┬──────────────────────────────────────────────┘
                │ IPC / HTTP 127.0.0.1
┌───────────────▼──────────────────────────────────────────────┐
│ React + TypeScript + Vite 渲染层                              │
│  · 1:1 复刻 UI：左侧工具栏 / 中间画布 / 右侧参数面板           │
│  · 胶片条 / 底部状态栏 / 历史面板                              │
│  · WebGL2 画布：LUT、曲线、局部蒙版实时预览                    │
└───────────────┬──────────────────────────────────────────────┘
                │ REST + SSE (任务进度)
┌───────────────▼──────────────────────────────────────────────┐
│ FastAPI 后端 (127.0.0.1:8765)                                 │
│  · 工程/图层/历史状态机（SQLite + 文件）                        │
│  · 图像算子：调色链、后调色、消除、超清、污点修复               │
│  · 任务队列：长任务异步 + 进度推送                              │
└───────────────┬──────────────────────────────────────────────┘
                │ HTTP /prompt /history /view
┌───────────────▼──────────────────────────────────────────────┐
│ ComfyUI (127.0.0.1:8188)                                      │
│  · SDXL base / inpaint / ControlNet / IP-Adapter              │
│  · Real-ESRGAN 超分节点                                        │
└──────────────────────────────────────────────────────────────┘
```

端口约定：后端 `8765`、ComfyUI `8188`（避开原版 CEF 的 `9004`）。

---

## 3. 环境与依赖

| 项 | 现状 | 决策 |
|---|---|---|
| GPU | RTX 5070 Ti Laptop，12 GB（已被占用 3.5 GB） | fp16 + `--lowvram` 兜底；单任务串行 |
| Python | 系统 3.13（torch 为 CPU 版） | 用 uv 建两套隔离环境：`app/.venv`(3.12) 与 `third_party/ComfyUI/.venv`(3.12) |
| Node | v22.22.2 / npm 10.9.7 | 直接使用 |
| 磁盘 | D 盘剩 ~191 GB | 模型放 `app/models`，约 15 GB |
| 网络 | GitHub / hf-mirror / PyPI 均可达 | HF 走 `HF_ENDPOINT=https://hf-mirror.com`；torch 走官方 cu128 源 |

### 3.1 模型清单

| 用途 | 模型 | 体积 |
|---|---|---|
| 基础生成 | `sd_xl_base_1.0.safetensors` (fp16) | ~6.9 GB |
| 局部重绘/消除/扩图 | SDXL base + `VAEEncodeForInpaint`（必要时补 1.5 inpaint） | 复用 |
| 结构约束 | `controlnet-canny-sdxl-1.0`、`controlnet-depth-sdxl-1.0` | ~2.5 GB ×2 |
| 风格/参考图 | `ip-adapter-plus_sdxl_vit-h.safetensors` + CLIP-ViT-H 图像编码器 | ~3.5 GB |
| 超分 | `RealESRGAN_x4plus` / `realesr-general-x4v3` | ~100 MB |
| 人脸修复 | `GFPGANv1.4` | ~350 MB |
| 人脸检测/蒙版 | `buffalo_l` (InsightFace) | ~280 MB |

---

## 4. 目录结构

```
d:\programss\REA\app\
  backend\
    pyproject.toml
    rea_api\            # FastAPI 应用
      main.py           # 启动、CORS、路由挂载
      state.py          # 工程/图层/历史
      routers\          # project / adjust / image / retouch / upscale / generate / export
      engine\           # color.py retouch.py erase.py upscale.py heal.py
      comfy\            # ComfyUI 客户端 + 工作流模板 + 模型管理
    tests\
  frontend\
    package.json  vite.config.ts  tsconfig.json  index.html
    src\
      main.tsx App.tsx
      components\       # Rail 工具栏 / Canvas / Inspector / Filmstrip / History
      gl\               # WebGL 渲染管线 + LUT
      styles\           # 设计令牌（深色专业主题）
      api\              # 后端客户端
  electron\
    main.js  preload.js
  third_party\ComfyUI\
  models\
  data\                 # 工程文件、缓存、日志
```

---

## 5. 搭建阶段与验收标准

| 阶段 | 内容 | 验收 |
|---|---|---|
| **B0 骨架** | uv 环境、FastAPI 空服务、Vite+React、Electron 壳联动 | 双击 Electron 打开窗口并显示 "backend ok" |
| **B1 调色链** | 216 参数模型、白平衡/曲线/HSL/色彩分级/滤镜 LUT | 与参考实现色差 ΔE 可量化；滑块实时预览 ≥30 fps |
| **B2 后调色+局部层** | 局部蒙版、主体/背景分离、两层参数 | 蒙版内外参数独立生效 |
| **B3 精修算子** | 污点修复、仿制章、快速消除、去除摩尔纹、背景增强 | 笔刷交互可用，回滚一致 |
| **B4 超清** | Real-ESRGAN + GFPGAN 串联 | 单张 2048 输出 < 30 s（GPU） |
| **B5 生成** | ComfyUI 部署 + SDXL 工作流 + ControlNet + IP-Adapter | 春日樱花场景端到端出图，结构保持 |
| **B6 UI 1:1** | 按 p3-ui 截图逐屏复刻，含胶片条、面板、状态栏 | 布局/间距/字号/配色与截图可并排对齐 |
| **B7 打包** | Electron Builder 输出 Windows 安装包 | 干净机器双击可启动全链路 |

---

## 6. UI 复刻方法

1. 基准素材：[REA/exports/p3-ui](REA/exports/p3-ui) 的 60+ 张原版截图（`tabs2.png` 主界面、`p-tone.png` 调色、`p-image.png` 图像、`p-heal-tool.png` 污点、`p-history.png` 历史、`rail*.png` 工具栏、`panel2.png` 面板）。
2. 先抽设计令牌（背景层级 #1A1A1C/#232326/#2C2C30、强调色、圆角、8px 栅格、字号 12/13/14），落 `styles/tokens.css`。
3. 组件映射：左侧竖向工具栏（胶片条 thumbnail）、中间画布（棋盘底 + 缩放/平移）、右侧参数检查器（折叠组 + 滑块 + 数值框）、底部状态栏。
4. 截图比对：每完成一屏，用同分辨率截图叠加对比，逐像素修正。

---

## 7. 风险与对策

| 风险 | 对策 |
|---|---|
| 12 GB 显存 + 3.5 GB 占用，SDXL+ControlNet 可能 OOM | fp16、`--lowvram`、分块 VAE、串行队列；必要时降 ControlNet 数量或 768 分辨率生成后超分 |
| torch cu128 与 sm_120 | 显式安装 cu128 轮子并用 `torch.cuda.is_available()` 门禁校验 |
| Electron 打包体积 | 后端与 ComfyUI 以目录形式随包，首次启动自检；模型不打包，走首次引导下载 |
| 长时间下载中断 | 下载脚本幂等（断点续传 + 校验哈希） |
| 色彩链与原版差异 | 以 `specs/board-repro.md` 的参数语义为准，逐族对拍 |

---

## 8. 立即执行顺序

1. 建目录与两套 uv 环境。
2. 后台拉 ComfyUI + cu128 torch + 模型清单（并行）。
3. 后端最小服务 + 调色链。
4. 前端骨架 + WebGL 预览。
5. Electron 壳联通。
6. 逐屏 UI 复刻。
7. 生成工作流联调。
8. 打包交付。
