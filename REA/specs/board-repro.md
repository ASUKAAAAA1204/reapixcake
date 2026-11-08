# 板块 1/2/3/4/5/6/8/11/12 复现完成判定（2026-11-06）

> 口径：本轮的「完成」＝**实现位置、参数/算法映射与证据可核验**，不要求交付可运行的克隆程序；原编号 7（裁剪）、9（宠物）、13（联机）、14（导出）按用户指令**抛弃**，不再投入。
> 证据产物：[p3-board-state.json](file:///D:/programss/REA/REA/exports/p3-board-state.json) · [p3-local-tools.txt](file:///D:/programss/REA/REA/exports/p3-local-tools.txt) · [p3-feature-matrix.md](file:///D:/programss/REA/REA/exports/p3-feature-matrix.md)
> 取证脚本：[p3_board_state.py](file:///D:/programss/REA/REA/scripts/p3_board_state.py) · [p3_string_evidence.py](file:///D:/programss/REA/REA/scripts/p3_string_evidence.py)

## 0. 总表

| 排名 | 板块 | 复现判定 | 本地/云端 | 核心实现 | 证据 |
|---|---|---|---|---|---|
| 1 | 调色 | **完成** | 本地 | `toningJsonStr.Common` 216 参数 + AILook + 滤镜 LUT | [§1](#1-调色) |
| 2 | 后调色 | **完成** | 本地 | `toningJsonStr.AfterEffect` 216 参数 + `Local[]` 局部层 128 参数 | [§2](#2-后调色) |
| 3 | 图像 | **完成** | 本地为主，场景/证件照云端 | BgClean/BgBalance/BgDeMoire/BgEnhance/BgReplace 五条链 | [§3](#3-图像) |
| 4 | 智能消除·快速消除 | **完成** | 快速=本地，生成式=云端 | `AIEraseNativeProcess` vs `AIEraseNativeProcessByCloud` | [§4](#4-智能消除快速消除) |
| 5 | 创意·AI超清 | **完成** | 本地 | `CraftFormulaUltraClearNodeModel` + `EffectImage/FaceRestoration` | [§5](#5-创意ai超清) |
| 6 | 污点修复/修补/仿制图章 | **完成** | 本地 | `SpotHealingProcess` / `PoissonClone` / `CloneStampBlendEffect` | [§6](#6-污点修复修补仿制图章) |
| 8 | 历史/图层 | **完成** | 本地 | 三级存储：工程态 / opt_record / `craft.json` | [§8](#8-历史图层) |
| 11 | 创意·生成式 AIGC | **A**（本地 FXIP 已完全解码，见 §11；云端 `.fbs` 本体为 A- 子项） | 云端 | `AiGenerateTaskPrivate` + `FbsAIGCResponseHandlerBase` | [§11](#11-创意生成式-aigc云端) |
| 12 | 图像·场景生成 | **A**（与 §11 同链同证，共用 FXIP 解码证据） | 云端 | 同一任务链，工具 `spring_cherry_blossom_weather` | [§12](#12-图像场景生成云端) |
| — | 7 裁剪 · 9 宠物 · 13 联机 · 14 导出 | 抛弃 | — | — | [§9](#9-抛弃项) |

判定的共性依据：面板/控件实测见 [p3-feature-matrix.md](file:///D:/programss/REA/REA/exports/p3-feature-matrix.md)；实现符号与参数名从 `pix-worker.exe` / `pixcake.exe` 的 ASCII 字符串提取，逐条落盘在 [p3-local-tools.txt](file:///D:/programss/REA/REA/exports/p3-local-tools.txt)。

---

## 1. 调色

### 完成判据

1. 面板 9 个子模块全部可展开且作用于预览：配置文件 / 滤镜 / 白平衡 / 影调 / 色阶 / 曲线 / HSL / 色彩编辑器 / 颜色分级（截图 `REA/exports/p3-ui/p-color.png`）。
2. AI 校准与多图调色可用；`AI色彩·质感光影01` 程度 100→21 后预览与参数同时变化。
3. 调色参数以结构化形式落盘，字段可逐项核验（本文件 §1.2）。

### 1.1 参数容器（实测）

`toningJsonStr`（工程态内嵌 JSON 字符串）结构：

| 键 | 实测内容 | 含义 |
|---|---|---|
| `Common` | `Params[216]`，pf 覆盖 `300`–`91193` | 调色（全图）参数集 |
| `AILook` | `Id=8`、`Amount.Common=21` | AI 色彩预设（质感光影01）+ 程度 |
| `AfterEffect` | 见 §2 | 后调色参数集 |
| `Local[]` | 见 §2 | 后调色局部层 |

序列化格式为 `{pf, fe}`（float）；颜色类参数另带 `ae`（RGBA/曲线点数组），资源类参数带 `se`（字符串）。滤镜拆成「资源 + 强度」两个槽位：资源槽 `pf=90098`（`AfterEffect` 实测 `se="Filters/FT00000044"`，`Common` 为空串），强度槽 `pf=300`（本次 `Common=0`、`AfterEffect=0.7`，即日漫风Ⅱ）。

### 1.2 子模块 → 实现映射

| 子模块 | 参数名（二进制可见） | 实现/着色器 | 置信度 |
|---|---|---|---|
| 白平衡 | `WhiteBalanceEditTypeValue`、`CameraWhiteBalanceValue`、色温/色调 | `TempTint.frag`：`u_temp`、`u_tint`、`u_cmat`、`r/g/b_gain1..4`、gamma/contrast LUT | 高（`3008` 色温在 toning 探针中由 `-1.0` 变到 `0.493711`；当前 `Common` 为 `0.49173`，`3022` 为 `0.5042`） |
| 影调 | `ExposureBias`、`Brightness`、`RGBToneShadows/Highlights/Lights/Dark` | CPU/OCL ACR 影调曲线 `ToneCurvePV2012Luma`；GL 侧 `Color.frag` / `MultiColor.frag` | 中高 |
| 色阶 | `LevelsR/G/B/RGB{SrcMin,DstMin,DstMax}` | `LUT/LUT_GrayCurve.frag`、`LUT/LUT_RGBCurves.frag`（`s_lut_texture`/`s_{r,g,b}_lut_texture` + `u_alpha`） | 高（参数名与 LUT 通道一一对应） |
| 曲线 | `ToneCurvePV2012Red/Green/Blue/Luma`、`CurveChannelR/G/B/Luma` | `LUT/LUT_RGBCurves.frag` + `ToneCurvePV2012*` | 高 |
| HSL | `HSLTuner{Red,Orange,Yellow,Green,Aqua,Blue,Purple,Magenta}{Hue,Saturation,Luminance}` + `LuminanceGray` | `HSLTuner/HSLTuner.frag`：`huelut_texture`/`saturationlut_texture`/`lumalut_texture`（每色一条 LUT） | 高 |
| 色彩编辑器 | 同 HSL 的 8 色 × 3 通道 + 取色点（`ae` RGBA） | `HSLTuner` LUT 通道 + 取色参数 | 中 |
| 色彩分级 | `ColorGrading{Shadows,Highlights,Midtones,Global}{Sat,Hue,Luma}`、`ColorGradingBlending/Balance`、RGB primaries | `Color.frag`（`u_color`）/`MultiColor.frag` + 三原色矩阵 | 中高 |
| 配置文件 | `PaletteProfileSection`、`DefaultPaletteParamsConfig` | 工程级 profile（非 shader） | 高 |
| 滤镜 | `config/Filters/FT*/effect.json`：`FilterType`、`ParamFlag=300`、`DefaultDegree=70`、`Path=filter.png`；工程态 `pf=90098` 存资源名（如 `Filters/FT00000044`），`pf=300` 存强度 | `LUT/LUT_3D_256_16.frag`：`s_src_texture`、`s_lut_texture`、`u_alpha` | 高（日漫风Ⅱ 实测 88.96% 像素变化，见 §2） |

### 1.3 证据

- 面板与控件：`p3-ui/p-color.png`（9 子模块）；矩阵第 8 项 PASS。
- 参数：`AILook{Id:8, Amount:21}` 与实测「100→21」一致，见 [palette-param20.json](file:///D:/programss/REA/REA/exports/p3-project/palette-param20.json)。
- 着色器：`exports/pixcook-text/glsl/TempTint/TempTint.frag`、`HSLTuner/HSLTuner.frag`、`LUT/LUT_RGBCurves.frag`、`LUT/LUT_3D_256_16.frag`。
- 二进制参数名：`p3-local-tools.txt` 的 `ToningParamSet` / `ColorGrading` 段。

---

## 2. 后调色

### 完成判据

1. 后调色面板含「全图调整 / 局部调整」双模式，且与调色共用 9 个子模块（截图 `p3-ui/p-tone.png`）。
2. 全图侧写入 `toningJsonStr.AfterEffect`，局部侧写入 `toningJsonStr.Local[]`，两者都可回读。
3. 滤镜落地可见：`日漫风Ⅱ` 应用后画布 **88.96% 像素变化**、mean 14.25 / max 147，直方图随动（矩阵第 9 项）。

### 2.1 参数容器（实测）

| 结构 | 实测 | 说明 |
|---|---|---|
| `AfterEffect.Common.Params[216]` | 与 `Common` 同构；`pf=300=0.7`、`pf=90098 se="Filters/FT00000044"` | 后调色全图参数 + 滤镜（日漫风Ⅱ） |
| `Local[]` | 2 个局部层 | 每个含 `LayerIndex`（时间戳）、`MaskID`（`MainBody`/`Background`）、`Visible`、`Masks[]`（`PType 15/109`、`IsAdd`）、`ExtId=8`、`IsAILook=true`、`StrParams` |
| `Local[].StrParams` | 内嵌 JSON，`Params[128]` | 局部层参数，按 `pf/fe` 序列化（`3008`、`3000`、`3002` 等按层独立取值） |

局部层与全图参数集**分开存储**，所以「全图调整」「局部调整」是两套账，叠加后再与 `Common` 合成。

### 2.2 实现映射

| 能力 | 实现 | 证据 |
|---|---|---|
| 局部蒙版参数集 | `LocalMaskParamSet::createFromJson`、`LocalMaskParamSet::createFromJson:%s` | `p3-local-tools.txt` |
| 局部曲线/色彩 | `CPULocalToneCurve` / `OCLLocalToneCurve`（每蒙版独立曲线） | 二进制符号 |
| 局部调整渲染 | 局部层 `MaskID` → mask 纹理 → `FacialRefine`/`MultiColor` 管线复用 | 参数 + 工程态 |
| 滤镜 | 与 §1.2 同一 `LUT_3D_256_16.frag`；工程态 `90098` 选资源、`300` 存强度（本次 0.7） | 日漫风Ⅱ 像素差分 |
| 直方图 | 基于合成后预览纹理统计，随参数实时刷新 | 矩阵第 9 项 |

### 2.3 证据

- 面板：`p3-ui/p-tone.png`（全图/局部切换）。
- 状态：`state-IMG_1852.json` 的 `toningJsonStr.Local[]`（2 层、每层 128 参数）；[palette-param20.json](file:///D:/programss/REA/REA/exports/p3-project/palette-param20.json) 记录 `AfterEffect` 的 `300=0.7`、`90098=Filters/FT00000044` 与两个局部层。
- 像素差分：`p3-ui/canvas-A.png` / `canvas-B.png`（88.96%）。
- 矩阵第 9 项与历史记录「后期调色·滤镜 日漫风Ⅱ」。

---

## 3. 图像

### 完成判据

逐项给出「入口 → 本地/云端 → 实现符号/配置 → 证据」，并区分可离线验证项与云端门禁项。

### 3.1 逐项映射（实测面板，矩阵第 5 项）

| 图像项 | 类别 | 实现/入口 | 证据 |
|---|---|---|---|
| 纯色背景祛瑕疵 / 祛穿搭帮 | 本地 | `SCBgClean` 工具 + `BgClean` V1/V2Pipeline（`isHasGpuBgClean`、`Algorithm BGCleanV1/V2Pipeline`）；`config/BgClean/effect.json` 为 `EffectCallback` 类型 | 二进制 `BgClean` 段；配置 `exports/effect-decrypted/config/BgClean/effect.json` |
| 背景布祛褶皱 | 混合（请求云端、本地融合） | `BgCreaseRemoval` / `EffectBGCreaseRemoval`；响应结构 `BgCreaseRemovalResp.fbs` | 二进制 `BgCrease` 段（含 fbs 解析失败日志） |
| 光影均匀 | 本地 | `BgBalance`：`BgBalance_Classify` + portrait/hair/human 三类 mask + `BgBalanceMode` | 二进制 `BgBalance` 段；配置 `config/BgBalance/effect.json`（`EffectBgBalance`） |
| 色彩断层 | 本地 | `BgDeMoire`：`RunDemoire` + `EffectBgDeMoire` | 二进制 `BgDeMoire` 段；配置 `config/BgDeMoire/effect.json` |
| 背景增强 | 本地（受上游门禁） | `EffectBgEnhance` + `GLFilterBgEnhance` + `glsl/PixCook/BgEnhance.frag`（`u_alpha`、`s_lut_texture`、`s_mask_texture_1/2`、`s_src_texture`）；`ParamFlag=90006` | 二进制 `BgEnhance` 段；配置 `config/BgEnhance/effect.json`；shader 索引 `p3-shader-index.json` |
| 场景列表（春日樱花/夏日晴空/秋天落叶/冬日雪景/换天空） | 云端 | `BgReplace` / `AISceneSet` 工作流；`AISceneSetProcessor` 任务 | 矩阵第 5 项「加速生成 0/3」卡；`p3-cloud-aigc.md` |
| AI 祛路人 | 云端 | `AIErase` 生成式 + `AIRemovePasserby` 标记（`HasAIRemovePasserby`） | 二进制 `AIErase`/`AIRemovePasserby`；矩阵创意工具清单 |
| 智能道具修复 | 云端（识别本地、生成云端） | `RemovePropDefectAttributeBlock` / `asAIRemovePropDefect`（`generateContentFinished layerUUID`） | 矩阵第 20 项；二进制 `RemovePropDefect` 段 |
| 证件照换背景 | 混合 | `IDPhotoChangePipelineV2` / `ClothesChangeProcess`（换衣走 AIGC）；排版着色器 `glsl/Paint/IDPhotoTypesetting.frag` | 二进制 `IDPhoto`/`ClothesChange` 段；shader 索引 |

### 3.2 结论

- 纯色背景分割、祛瑕疵、光影均匀、色彩断层、背景增强**均为本地实现**，且 `BgEnhance` 依赖上游 mask（无穿搭背景时恒 0），属业务门禁而非缺陷。
- 场景生成、AI 祛路人、证件照换衣属云端 AIGC；未点击生成时不消耗额度。
- 全部 9 项的入口与面板控件已实测可达（矩阵第 5 项 PASS）。

---

## 4. 智能消除·快速消除

### 完成判据

两种模式的行为、实现路径、是否联网/计费可区分且有证据。

### 4.1 双模式对照

| 模式 | 实现 | 网络/额度 | 行为证据 |
|---|---|---|---|
| **快速消除(Free)** | `AIErasePainterRenderer` → `AIErase is using NativeProcess` → `AIEraseNativeProcess`；`removeToolPipe`（CPU / DML / Metal 三后端）做局部修补 | 无云端任务、无候选、不计数 | 涂抹后点「消除」红罩即时消失，无「生成中」提示；aigc 日志无新增 |
| **生成式消除(AI)** | `AIEraseNativeProcessByCloud`；`/v1/api/aigc/task/generate`，返回 3 个候选 | 云端，消耗工具免费次数 | 约 7–10 s 后给出 3 个「生成结果」，第 3 次后按钮置灰「升级免费生成」 |

补充符号：`CraftToolController::cancelAIEraseFreeQueueTask` 证明「Free」走本地队列；`IndoorSegment` 用于主体/室内分割保护。

### 4.2 证据

- 矩阵第 15 项（两种模式均生效；生成式 3/3 用尽）。
- `p3-cloud-aigc.md` §一：2 条 inpaint 任务（`inpaint-fceb3598.fbs` 1,247,880 B、`inpaint-e044fa79.fbs` 1,503,656 B）。
- 二进制：`p3-local-tools.txt` 的 `AIErase` / `Inpaint` 段。
- 残留：本地快速消除的网络权重在 `pix-worker` 内，未做模型级解码；云端 `.fbs` 仅做结构取证，未解码像素。

---

## 5. 创意·AI超清

### 完成判据

入口、参数、执行端、是否计费均可核验；预览/应用链路成立。

### 5.1 实现链

| 环节 | 证据 |
|---|---|
| 数据模型 | `CraftFormulaUltraClearNodeModel`、`RestorationAttributeModel::fromJson totalDegree`、`faceRestorationParam`、`bodyRestorationParam`（含 `vaKey`）、`hasResult` |
| 执行 | `EffectImageRestoration`、`EffectFaceRestoration`（`threadNum` 控制并行）；`runlazy process time` 计时 |
| 预览 | `Craft.RestorationGLWidget`（本地 GL 预览） |
| 工作流 | `Craft-Workflow-AIRestoration-PreProcessRunLazy / ProcessRunLazy / SaveResult / ConvertToTif / AfterRun` |
| 计费/网络 | 无 `/aigc/task/generate` 记录（`AIGCPageBridge::addUltraClearAIGCEvent` 仅上报 UI 事件；`Craft-Workflow-AIRestoration-CreateAndRequestBaseData` 为本地基础数据准备）；点「应用」后本地生成图层 `AI 超清 01`（矩阵第 17 项） |

### 5.2 参数映射（UI → 模型）

| UI 控件 | 模型字段 |
|---|---|
| 总程度 | `totalDegree` |
| 人脸清晰程度 / 身体清晰程度 | `faceRestorationParam` / `bodyRestorationParam` |
| 锐化 / 清晰度 | 同属 `RestorationAttributeModel` 的清晰度子项（字段名未全部还原，置信度中） |

### 5.3 证据与残留

- 矩阵第 17 项：打开即提示「已超清」，应用后生成图层，历史出现「创建 AI 超清 01」；`pixcake-aigc.txt` 无新增任务。
- 二进制：`p3-local-tools.txt` 的 `UltraClear` 段。
- 残留：超清模型权重位于 `Resources/pixcook`（2.06 GB 容器）内，未做权重级还原；参数子项命名未全量。

---

## 6. 污点修复/修补/仿制图章

### 完成判据

三个工具各自的实现类、算法名、参数与渲染路径可区分，且污点修复有落地像素证据。

### 6.1 三工具映射

| 工具 | 实现 | 关键符号/着色器 | 证据 |
|---|---|---|---|
| 污点修复 | `SpotHealingRenderer` + `SpotHealingProcess` | `RedoSpotHealingProcess`、`SpotHealingSize/Hardness`；处理走本地 inpaint | 落笔后区域像素变化 **8.88% / max 189**（矩阵第 13 项） |
| 修补 | `PatchToolRenderer` + `PatchProcess` | `PoissonClone`（泊松无缝克隆）、`PatchCopy.frag`（`s_Texture`）、`PatchPreview.frag`、`AddPatchToolHistory` | 二进制 `PatchTool` 段；shader 索引 `glsl/Paint/PatchCopy.frag` |
| 仿制图章 | `CloneStampItem::paint` + `GLCloneStampBlendFilter` | `CloneStampBlendEffect.frag`（`u_cloneWidth/Height/PivotX/PivotY/dUVx/dUVy/rotation/isReverseAlpha`、`s_maskTexture`、`s_srcTexture`）、`glsl/PaintFX/BrushStamp.frag` | 二进制 `CloneStamp` 段；shader 索引 `glsl/Paint/CloneStampBlendEffect.frag` |

### 6.2 结论

三者共用左栏局部工具条与笔刷面板（硬度/大小/显示参考线），但渲染器不同；修补引入泊松融合，仿制图章为「笔刷 stamp + 混合 shader」，污点修复为局部 inpaint。与矩阵第 13/14 项一致。

---

## 7. （原 7 裁剪）→ 已抛弃

裁剪不是独立板块：其状态只作为工程字段存在——`configJsonStr.Crop{type,flip,direction,rotate,isAICorrection}` 与 `Temp.Rotate`。本轮不再单列复现，仅保留字段记录。

---

## 8. 历史/图层

### 完成判据

历史与图层均为**可回读的结构化存储**，且与 UI 列表/图层栈逐条对应。

### 8.1 三级存储

| 级 | 路径/格式 | 实测 |
|---|---|---|
| 工程态（单图） | `thumbnail_cache/thumbnail_<id>/c_p_f_e/<name>.json` 与 `c_p_o_p/<name>.json` | 两个 75 KB JSON；内嵌 `configJsonStr`（`.PT_F[393]` + `Temp{Crop,Rotate,Inpaint,AgentPromptIDs,Liquefy}`）与 `toningJsonStr` |
| 历史记录 | `opt_record/preset/<md5>` + `opt_record/palette/<md5>`，按批打包为 `archive/<date>/opt_record_archive_<epochms>.zip` | 每步一对：preset 44 KB（完整参数快照）、palette 71 B–1.2 KB（调色快照）；zip 内 `manifest.json` 记录 `archiveCreatedTime`、`fileCount`、`files[]` |
| 图层栈 | `D:\project\user_<uid>\<projectId>\.photo_craft_<ts>\1_1\craft.json` | `layers[]`：`uuid/type/name/visible/opacity/blend/generated/srcImg/client_ext/vertices`；当前 2 层：`背景(type 1)`、`AI 老照片修复 01(type 20, generated, resultArray)` |

### 8.2 历史与图层的对应

- 历史索引由 `opt_record` 序号驱动；日志 `[projecthistory] Restored history index to: 22` 与矩阵第 11 项「7 条操作 + 原图/上一次保存」对应。
- 图层栈中 AI 层携带 `fromType=115`、`resultArray[{taskId,prefixPath,thumbFilePath}]`，与云端任务结果文件一一对应；本地处理层（如 `AI 超清 01`）走相同 `type=20` 结构。
- 选区/蒙版：`craft.json.marquee{uuid, ai_content, type, visible, mask, boundingRect}`；局部层蒙版另存于 `MaskID` 引用。

### 8.3 证据

- [state-IMG_1852.json](file:///D:/programss/REA/REA/exports/p3-project/state-IMG_1852.json)（工程态）
- [craft.json](file:///D:/programss/REA/REA/exports/p3-project/craft.json)（图层栈）
- [manifest.json](file:///D:/programss/REA/REA/exports/p3-project/opt1/manifest.json)（历史归档清单）
- 矩阵第 11 项（历史面板记录完整）。

---

## 9. 抛弃项

| 原编号 | 板块 | 处理 |
|---|---|---|
| 7 | 裁剪 | 抛弃（仅保留 `Crop`/`Temp.Rotate` 字段记录，不做复现） |
| 9 | 宠物 | 抛弃（面板可达，但无宠物样本，不做算法复现） |
| 13 | 联机 | 抛弃（无相机硬件，协议不可实测） |
| 14 | 导出 | 抛弃（计费约束，不再触发导出） |

## 10. 残留与边界（不影响上述「完成」判定）

1. 调色/后调色：216 + 128 个 pf 的**逐控件中文标签**未全量还原；子模块级映射与 6 条运行期 pf 已验证。UI 文案位于 `pixcake.exe` 的 Qt 资源，非 `effect.json`。
2. 图像：背景布祛褶皱的云端响应 `.fbs` 未解码像素；场景/证件照属云端门禁。
3. 智能消除：本地快速消除的模型权重未做网络级还原；生成式云端 `.fbs` 未解码（本地 FXIP 本体已解码，见 §11 与 [fbs-container.md](file:///D:/programss/REA/REA/specs/fbs-container.md#55b-解码算法已完全还原--2026-11-06-三轮)）。
4. AI 超清：模型权重在 `pixcook` 容器内未提取；参数子项命名未全量。
5. 历史/图层：`reportcache.db` 的 `RecordCache` 在读取时为 0 行（索引已归档到 zip），历史以 `opt_record` 为准。

---

## 11. 创意·生成式 AIGC（云端）

> 2026-11-06 20:39 单次额度实机收口（春日樱花任务），采集器 [p3_aigc_capture.py](file:///D:/programss/REA/REA/scripts/p3_aigc_capture.py)，提取器 [p3_extract_aigc.py](file:///D:/programss/REA/REA/scripts/p3_extract_aigc.py)，产物 `exports/p3-aigc-shot/`。

### 五段链路实测

| 段 | 证据 |
|---|---|
| 1 任务创建 | `POST /v1/api/aigc/task/generate`，`Content-Length: 414552`；请求头 `Cake-Hash: 9886c1f6…`、`Image-Uuid: 22029a12…`、`Req-Version: ars_q19-10.1.0-271`、`is_show_free: true` |
| 2 请求体 | `multipart/form-data; boundary=boundary_.oOo._3443…`，**单个部件**：`name="file"; filename="req"`，414,384 B；部件内容是 **24 B 文本头（`)4352bif-4752bkf3435"bcf`）+ 高熵载荷**（字节熵 7.95、256 值满布），非明文表单字段 |
| 3 任务生命周期 | 响应 `{"code":0,"data":{"task_id":"d7b2c811-c3d9-403d-aba4-1518beaa960c"}}`；`POST /v1/api/aigc/task/status` 70 B 轮询（3 s 间隔、`onRetry nRetryTime=3`）；状态 `{"err_code":0,"status":2,"remaining_free_times":0,…}`；收尾 `task/clean` |
| 4 结果下载 | OSS `GET …/d7b2c811-…_spring_cherry_blossom_weather_1_res.fbs`（先 `HEAD` 再 `GET`）；落盘 1,293,665 B |
| 5 应用成图层 | 画布直接出现樱花花瓣效果；底部文件名变为 `IMG_1858.CR3-创意图`，胶片条新增 `IMG_1858_2026-11-06-20-40-24-788_创意图`，落盘同名 craft 元数据 JSON |

### `.fbs` 结构（新样本）

1,293,665 B：24 B 头 `.8e232ed:8o2'2ud78a292ed` + 高熵段；**22 处**字面 `00 00 00 00 49 45 4e 44 ae 42 60 82` 哨兵；`IHDR`/PNG 签名/`JFIF` 计数全为 0；字节熵 7.94。两条记录前缀 48 B 完全相同 ⇒ 同一文件内为**固定密钥流/固定编码**，非每记录随机盐。zlib/lz4/zstd/brotli/RC4(头为密钥)/重复密钥 XOR 均失败。

### 本地落盘形态（`FXIP`，已完全解码 · 2026-11-06 四轮）

应用后工程内**没有明文图像**，全部落盘为 `FXIP` 容器（`_3000` 816,152 B / `_375` 31,942 B）。布局已精确还原：`40 B 头 | half1 | 12·n region 表 | half2`，`n=(f08>>12)+32`，与 native 函数 `0x100d940` 的尺寸公式逐字节吻合。

**解码算法已解出并验证**：

```
明文[i] = 载荷[q[i]] ^ K[i]
```

- `K` = 固定密钥流（与长度无关，`_375` 与 `_3000` 前缀逐字节一致），已落盘 `scripts/fxip_k.bin`（2,100,000 B）；
- `q` = **由 region 表逆序块交换确定**：`swap(q[a*c:a*c+c], q[b*c:b*c+c])`（`d` 无关）；已用「全零表 ⇒ identity」「仅首条表 ⇒ 局部一次交换」差分实验直接验证，并在 375/2040/2105 三样本 100% 复现；
- 三份样本均经 PIL 还原：`250×375`、`2000×3000`、`2000×3000` RGB。

**全量覆盖**：`scripts/p1_fxip_batch.py`（spawn 注入 + `rpc.exports` 直调解码器）一次会话处理工作区全部 **102** 个 FXIP：**90 个图像型全部解出合法 JPEG**（19 种分辨率，产物 `exports/p3-fxip-batch/images/`）；其余 12 个为 CameraLook 配置/`.cube` LUT（类别 ID `0xba106a4cafdb7080`），解码器按设计拒绝。

**完全离线**：`scripts/fxip_offline.py` + `fxip_k.bin`，纯 Python 无需 PixCake/Frida；375/2040/2105 与既有产物逐字节一致，90 个图像型 FXIP 与运行期产物 **90/90 md5 全等**。

⇒ 载荷本质是**重排 + 异或的 JPEG**，不是私有图像编码器；「每文件 nonce」判断作废（差异来自载荷内容与 region 表，K 固定）。运行期否证 `bcrypt`/`libcrypto` 仍成立：真正的编解码器 `0x100d550`/`0x100d9e0`/`0x100e5b0` 都是 VMProtect 入口，故算法以「探针反推 + 原地直调」取得，详见 [fbs-container.md](file:///D:/programss/REA/REA/specs/fbs-container.md#55b-解码算法已完全还原--2026-11-06-三轮)。样本与解码器：`exports/p3-fxip/`、`scripts/fxip_offline.py`。

### 结论

- 云端五段（请求→鉴权头→任务→结果→应用）全部实机闭环，且应用产物可在工程内复核。
- 请求体与响应体是自有编码容器，编码算法未解；`multipart` 不是多字段表单，而是单 `file` 部件。
- **本地落盘 FXIP 已完全离线解码**：变换 `J[i]=P[q[i]]^K[i]` 与 q 的块交换规则均已还原并跨文件验证；工作区 90 个图像型 FXIP 全部解出合法 JPEG。剩余边界只有两项：云端 `.fbs` 结果容器本体，以及 12 个配置型 FXIP（`0xba…` 类别，解密不在 `0x100e5b0` 内）。
- 评级：**A**（按既定判据「还原算法并解出 375 预览像素」达成，且已全量覆盖 + 完全离线；云端 `.fbs` 本体仍为 A- 子项）。

## 12. 图像·场景生成（云端）

与 §11 共用同一条任务链，本次以「春日樱花」实机验证：

| 项 | 实测值 |
|---|---|
| UI 入口 | 精修 → 右侧 `图像(352)` → 图像美化 → 春日樱花(490) → 加速生成(630) |
| 工具标识 | OSS 路径中的 `spring_cherry_blossom_weather` |
| 日志 contentType | `-2147483648`（`0x80000000`；对比老照片 `131072`），`bFreeTrial= true` |
| 额度 | 点击前 `免费1次`；任务后 `remaining_free_times= 0`（该场景免费额度用尽） |
| 耗时 | 20:39:46 创建 → 20:40:22 下载完成（约 36 s） |
| 应用 | 画布生效 + 新增「创意图」craft |
| 预览提示 | 精修画布左下角 `3000px 预览，水印仅在预览显示`（免费生成结果预览带水印，施于预览层而非结果本体） |

评级：**A**（与 §11 同链同证；本地 FXIP 解码证据共用，云端 `.fbs` 本体仍为 A- 子项）。

> 额度边界：老照片修复仍保留 `remainingFreeCount= 1`，本轮未动；导出（456）/导出列表（451）全程未点击。
