# 效果管线与参数映射（P3-2 / P3-3，静态路线）

> RenderDoc 帧捕获未执行（注入 VMProtect 进程存在退出风险），本文件基于 **pixcook 明文 shader + 已解密 effect.json** 完成静态映射。
> 证据：`exports/p3-shader-index.json`、`exports/p3-effect-mapping.json`、`exports/pixcook-text/glsl/**`、`exports/pixcook-text/Configure/**`、`exports/effect-decrypted/config/**`
> 脚本：`scripts/p3_shader_index.py`

## 1. Shader 清单

- 共 **811** 个明文 shader（`.frag` 为主，`.vert` 统一只有 `u_mvpMatrix`），42 个分组。
- 规模前 12：`glsl/`(455，根级通用)、`LensBlur`(51)、`FaceRetouch`(37)、`FacialRefine`(23)、`Glow`(22)、`LUT`(22)、`OverLay`(17)、`SpecialEffect`(13)、`PoseRefine`(12)、`SpecialEffectBlur`(12)、`FaceSurgery`(10)。

通用约定（出现频次）：

| uniform | 次数 | 用途 |
|---|---|---|
| `u_mvpMatrix` | 240 | 顶点变换（每个 vert 都有） |
| `s_texture` | 208 | 主输入纹理 |
| `s_src_texture` | 114 | 原始/参考图 |
| `s_mask_texture` | 85 | 人脸/皮肤/背景 mask |
| `u_alpha` | 58 | 混合强度 |
| `u_Width` / `u_Height` | 43 / 43 | 目标分辨率 |
| `s_lut_texture` | 41 | 3D LUT |
| `s_extra_mask_texture` | 30 | 补充 mask（如五官分区） |
| `u_degree` | 29 | 效果程度（滑杆归一化值） |
| `u_mvpMaskMatrix` | 25 | mask 空间对齐 |

结论：参数传递遵循「CPU 侧 effect.json 字段 → 归一化 → `u_degree`/`u_alpha`/`u_*ratio` → 具体效果 uniform」的两段式；mask 与 LUT 是独立通道。置信度：高（命名与出现频次可直接计数）。

## 2. Glow（辉光）全链路映射

配置：`exports/pixcook-text/Configure/Glow/effect.json`（明文，13 个字段）。

| UI 控件（推断） | effect.json 字段 | Shader uniform | 所在 shader | 依据 |
|---|---|---|---|---|
| 强度 | `intensity`=100 | `intensity` / `intensity_ratio` | `Glow/Glow_Fuse.frag`、`Glow_BlurSigma.frag` | 同名字段直传；Fuse 用 `intensity`，BlurSigma 用 `intensity_ratio` |
| 模糊半径 | `blur_radius`=20 | `u_sigma` | `Glow/Glow_BlurSigma.frag` | 高斯模糊 sigma 由半径换算 |
| 阈值 | `threshold`=0.5 | `adjust`（高光阈值调节） | `Glow_BlurSigma.frag` | 该阶段唯一阈值型 uniform |
| 亮度 | `brightness`=0 | `brightness_ratio` | `Glow_Exposure.frag`、`Glow_Fuse.frag` | 曝光阶段先做 `brightness_ratio` |
| 色差 | `chromaticAberration`=0 | `chromaticAberration` | `Glow_Fuse.frag` | 字段名与 uniform 名完全一致 |
| 色相/饱和度/明度 | `hue`/`saturation`/`lightness` | `ContrastBrightness`（色彩校正） | `Glow_Fuse.frag` | HSL 调整在 Fuse 阶段合并 |
| 光线数量/细节 | `rayNumber`/`detail` | `u_sample`/`u_step` | `Glow_BlurSigma.frag` | 采样数与步长控制光线形态 |

执行顺序（由 shader 文件名与输入纹理依赖推断）：

```
原图 → Glow_Gamma（线性化，acr3_lut）
     → Glow_Exposure（brightness_ratio 提亮）
     → Glow_BlurSigma（u_sigma + u_sample/u_step 径向模糊）
     → Glow_LayerMerge（大小图层叠加）
     → Glow_Fuse（intensity/chromaticAberration/ContrastBrightness 合成）
     → Glow_GammaInv（回到显示空间）
```

置信度：高（字段同名 + 阶段文件齐全）；`threshold→adjust`、`blur_radius→u_sigma` 为语义推断，中。

## 3. LensBlur（镜头虚化）全链路映射

配置：`exports/effect-decrypted/config/LensBlur/effect.json`（51 个 LensBlur shader）。

| UI 控件（推断） | effect.json 字段 | Shader uniform | 所在 shader |
|---|---|---|---|
| 虚化强度 | `fBlurAmount`=0.5 | `radius_min_ratio` | `LensBlur/LB_Fuse.frag` |
| 散景增强 | `fBokehBoost`=0.5 | `blend_extend_ratio` | `LB_BlendWidthDepth.frag` |
| 焦内范围 | `fNearRate`/`fFarRate` | `depth_th` / `blend_depth_th` | `LBS_Blend.frag`、`LB_BlendWidthDepth.frag` |
| 焦外衰减 | `fFarExp` | `depth_mid` | `LBS_Blend.frag` |
| 光圈形状 | `kernel_info[].math_type`/`blades` | `lb_kernel_size`（kernel 纹理尺寸） | `LB_BoxBlur.frag` |
| 噪点 | `fNoise`=0.4 | `fNoise` + `pNoiseTex` | `LB_Fuse.frag` |
| 暗角/色散 | `fVignetting`/`fCA_Lateral` | `p_hsm`（高光/暗角预乘图） | `LB_Fuse.frag` |

执行顺序：

```
深度图 → LBS_NormalizeAndGammaInv（LUT 归一化）
       → LB_BoxBlur（lb_kernel_size 可变核 + u_coord_offset 采样）
       → LB_BlendWidthDepth（按 depth_th 分层混合）
       → LBS_Blend（大/小图 + mask）
       → LB_Fuse（fNoise、p_hsm、radius_min_ratio 合成）
```

置信度：中（字段与 uniform 语义对应，但 `fBlurAmount→radius_min_ratio` 的具体换算需运行时 uniform 值验证）。

## 4. RealGrain（胶片颗粒）

配置：`exports/pixcook-text/Configure/RealGrain/RealGrain/effect.json`（另有同目录 `configuration.json` 作索引），字段 `GrainStyle/Luminance/Color/Resolution/GrainDensity/Hightlights/Midtones/Shadows/DensityScaleRatio/DensityDegree`。

对应 shader：`RealGrain/NoiseCopy.frag`（`s_texture,width_height`）→ `NoiseBlend.frag`/`NoiseMerge.frag`（`s_noise_tex,s_hsm_weight_tex,strength,threshold,width_height`）。

`GrainDensity→strength`、高光/中间调/阴影权重→`s_hsm_weight_tex`、`Resolution→width_height`。置信度：中。

## 5. FaceSurgery（人脸重塑 / 液化）

配置：`exports/effect-decrypted/config/FaceSurgery/V1/effect.json`（7 段）、`V2/effect.json`（6 段）；`exports/pixcook-text/Configure/HeadNarrow/effect.json`（单模板）。

三类 shader：

| shader | 作用 | 关键 uniform / define |
|---|---|---|
| `FaceSurgery/MovePointMLS.frag` | MLS 形变场（每像素反向求源坐标） | `u_SrcCtrlPoints[POINT_COUNT]`、`u_DstCtrlPoints[POINT_COUNT]`、`u_Scales`、`u_RefSize`、`u_nWidth/u_nHeight`、`u_division_padding_factor`；`POINT_COUNT`、`ENABLE_BORDER_PRESERV` |
| `FaceSurgery/FaceSurgeryProcess.frag` | 按 degree mask 应用形变 | `s_org_texture`、`s_mask_texture`（r=degree）、`u_Width/u_Height`；`DEF_CATMULL_ROM`、`TS_CLAMP_EDGE`、`ENABLE_UVMAP` |
| `FaceSurgery/DegreeMask.frag` | 生成 degree 蒙版 | 顶点色直出，无 uniform |

`MovePointMLS.frag:45-125` 为仿射 MLS：权重 `3/(d²+1e-4)²`，`u_division_padding_factor` 参与归一化与 `ratio` 分母，`ENABLE_BORDER_PRESERV` 额外注入上/左/右/下四边界约束点。
`FaceSurgeryProcess.frag:73-82`：`degree = s_mask_texture.r`，`degree>0.01` 时 `resCoord = src + (shift - src) * degree`。

effect.json → uniform/CPU 的映射：

| 配置字段 | 去向 | 依据 |
|---|---|---|
| `FaceSurgeryType`（`HeadNarrow`/`NeckLocalWarp`/…） | CPU 选模板与控制点集 | `Configure/HeadNarrow` 与 V2 内 `EffectName` × `FaceSurgeryType` |
| `ContourFactor[24]` / `DefaultContourFactor[24]` / `Left`/`Right`/`NormalContourFactor` | 24 个轮廓控制点的位移量 → CPU 算出 `u_DstCtrlPoints[]`（`u_SrcCtrlPoints` 取 landmark 原位） | 数组长度 24 与 MLS 控制点数组对应；`DefaultContourFactor` 全 1.3 为基线 |
| `ExpandFactor`、`ForeheadDisThreshold`、`FaceDistThreshold` | CPU 侧控制点扩张与触发门限，不上送 shader | 语义字段，shader 无同名 uniform |
| `DefaultDegree` / `ParamRange` / `EffectRange` / `EnableDegreeRemap` | 0–100 → 0–1 后写入 degree mask 的 r 通道 | `FaceSurgeryProcess.frag` 读 `s_mask_texture.r` |
| `EnableCatMullRomSample` | `DEF_CATMULL_ROM` | 名同义 |
| `NeedEdgeProtection` | `TS_CLAMP_EDGE`（过程）/ `ENABLE_BORDER_PRESERV`（MLS） | 两文件各有一套边缘保护分支 |
| `EnableDynamicMesh` | `POINT_COUNT` 动态取值 | `MovePointMLS.frag` 的 `#ifndef POINT_COUNT` 可编译期覆盖 |
| `EnableGroupFace` / `FacePoseOpt` / `bPreCompute` | CPU 调度开关 | 无 uniform |
| `Female/Male/Child/Older/SmallFaceDegreeFactor`、`EnableGlobalMaleFactor` | degree 缩放系数 | 乘在 degree 上 |

`PartList`（`NeckLocalWarp`）→ `FacialRefine/Local_Warp*.frag`：

- `PartType`（如 12=NeckLeft）、`ParamRanges`、`EffectiveRanges`、`NegInterval` → 节点有效区间。
- `ControlNodes[{Strength, RadioScale, Eccentricity, Index, Type, OffsetPercent}]` → `u_warp_type[i]` 与 `u_warp_param[7i..7i+6]`。
  `Local_Warp.frag:84-126` 显示每节点 7 个 float：`[dx, dy, strength, max_dist_sq, ori_x, ori_y, aspect]`；`u_warp_type` 取值 `0`=径向缩放、`1`=旋转、`2`=平移，与 `ControlNodes.Type` 一一对应。
  推断换算：`max_dist_sq ≈ (RadioScale × 基准半径)²`，`aspect ← Eccentricity`，`strength ← Strength × degree`。置信度：中。

### 5.1 MLS 形变的精确形式（`MovePointMLS.frag` 逐行核对）

对像素 `p`（先 `(floor(pos)+0.5) * u_Scales` 缩放到参考系）：

- 权重：`w_k = 3.0 / (‖p − d_k‖² + 1e-4)²`（`d_k` 为 `u_DstCtrlPoints[k]`）
- 加权质心：`d* = Σ w_k d_k / W`，`s* = Σ w_k s_k / W`，`W = Σ w_k + u_division_padding_factor`
- `u = p − d*`，`R(u) = [[u_x, u_y],[u_y, −u_x]]`
- `A = Σ w_k · [R(u)·(d_k − d*)] ⊗ (s_k − d*)`（第二项为 `[[v_x, −v_y],[v_y, v_x]]` 的向量旋转，见第 110 行）
- `ratio = sqrt(‖u‖² / (‖A‖² + u_division_padding_factor))`
- 输出：`res = s* + A · ratio − p`（即该像素的反向采样偏移）

`ENABLE_BORDER_PRESERV`（← `NeedEdgeProtection`）：额外注入上 `(x,0)`、左 `(0,y)`、右 `(W,y)`、下 `(x,H)` 四个约束点，权重 `1/(‖p−b‖²+1e-5)²`，以同样方式进入 `s*/d*/A` ⇒ 画布边界固定、不被面部形变拖走。

### 5.2 位移场平滑（`RefineShift.vert`，此前未记录）

把稀疏控制点的位移扩散成连续场：

- 横向取 `2*u_d + 1` 个样本（起点 `x − u_fxOffset`，步长 `u_stepX`）累加；
- 另取两点 `x ∓ (0.5*u_stepX + u_dX)`，合并权重 `u_w`；
- 结果乘 `u_rediv`（应为 `1/(2d+1+2w)`）⇒ 一维盒式平滑，得到 `v_coord`（shift 纹理坐标）。

### 5.3 配置字段字典（本轮回填 `exports/p3-field-dictionary.json`）

831 份解密配置 0 解析失败；内嵌 `"##字段名##": "说明"` 注释键共 7 个、570 次，其中带有效文案的只有 3 个：

- `Type` = 「颅顶重塑」（`SkullEnhance` 等 16 处）
- `FactorList` = 「单圈各个点的权重值」（16 处）
- `ParamList` = 「各圈的权重值」（16 处）
- `NeckLeft` / `ControlIndex` / `DefaultDegreeList` 的注释值为空串（仅作占位）

`FactorList` 的实际形态（`exports/p3-field-dictionary.json` 的 `factor_list`，50 处）：

| 属性 | 观测 |
|---|---|
| 数组长度 | 33（17 次）、27（12 次）、56（3 ）、26（3 ）、48/29/6/4/2/1（各 1–2 次）⇒ **按效果类型而定，不固定 27** |
| 值域 | 约 `[-0.21, 0.12]`，量化步长 0.01 |
| 精度痕迹 | 出现 `2.98e-08` / `0.06999999` ⇒ 原为 f32，由 double 反序列化 |

⇒ `FactorList` 是**带方向的每点径向权重**（不是坐标，也不是 0–1 的归一化权重），与 `u_Scales`、`RefineShift` 的扩散共同决定形变幅度。

新定位的字段与所属配置（本轮全量扫描）：

| 字段 | 配置 | 说明 |
|---|---|---|
| `CtrlPointIndexList`(48) / `CtrlPointCount` / `Radius`214 / `Range`[0,2] | `config/FaceSurgery/V1/effect.json` | MLS 源控制点直接取 landmark 下标 |
| `DefaultContourFactor` / `NormalContourFactor` / `ExpandFactor` | FaceSurgery V1/V2 | 基线 V1=1.3、V2=1.6；`ExpandFactor`=1.1 |
| `SideLeftContourFactor` / `SideRightContourFactor` | `config/FaceShaping3D/effect.json` | 3D 重塑左右轮廓分离 |
| `OutCircleFactor` / `PointFactor` / `EarFactor` / `ExpandFactor` | `config/PoseRefine/effect.json` | 姿态精修外圈/点/耳部 |
| `DensityDegree` | `config/Filters/FT0000008x` | 滤镜侧密度 |
| `OuterContourFactor` / `MinFactor` / `WeightList` | **仅 .so 解析器有字符串，本地配置未见** | 说明存在未下发的云端模板 |

### 5.4 仍缺的一环（已缩到一次运行期取样）

`ContourFactor[i] → u_DstCtrlPoints[i]` 的数值换算由 CPU（`pix-worker.exe`，Virbox 虚拟化）完成，静态不可读。但约束已足够确定其性质：

- `u_SrcCtrlPoints` 取 landmark 原位，`DefaultContourFactor` 是基线（V1 1.3 / V2 1.6），`Range [0,2]` 限定缩放区间 ⇒ 位移是**相对基线的径向缩放**，不是绝对坐标；
- 因此只需运行期取一次 `u_DstCtrlPoints[]`（RenderDoc 抓 `MovePointMLS` 或 hook `glUniform2fv`）即可定出方向与比例尺，成本约一次拖动。

## 6. FacialRefine（五官精修 / 局部网格）

配置：`FaceSurgery/V2/effect.json` 内含 `FacialRefine`、`FacialRefineV2`、`EyeRefine` 三段。

| shader | 关键 uniform / define | 对应配置 |
|---|---|---|
| `FacialRefine_V2Warp.frag` | `s_image_texture`、`s_offset_texture`（人脸网格偏移图）、`u_transform_matrix` | `FacialRefineV2.ControlContent[].Path = face/Grid_20xx_*.png`、`Rectangle`、`MaskIndex` |
| `FacialRefine_V2FuseOffset.frag` | `u_degree` / `u_degree2[2]`（`USE_SPLIT`）、`s_roi_texture` | `EnableSplitLR` 左右分控 |
| `FacialRefine_V2FuseEyeOffset.frag` | `u_scales[2]`、`u_degree` | 双眼独立 scale |
| `Local_Warp*.frag` / `Local_WarpTranslate/Rotate/Scale.frag` | `u_node_num`、`u_warp_type[12]`、`u_warp_param[84]`、`u_ProcWidth/u_ProcHeight`、`f_texture`（`USE_MASK`）、`USE_EG_PRESERV`、`USE_MASK_SRC_PROTECT` | `ControlNodes` → 见第 5 节 |
| `FaceWarp3D.vert/frag` | `u_strength`、`s_mask_texture`、`u_mvpMaskMatrix`（`NOWARPMASK`）、`u_view_position_vec`/`u_light_dir`（`ENABLE_FRESNEL_FACTOR`）、`SHOW_FACTOR` | 3D 网格强度 + Fresnel 权重 |
| `EyeRefine_Liquid.frag` | `u_center`、`u_fRadius`、`u_fInvRadius`、`u_fScale`、`u_fAspectRatio`、`u_fZoomFactor`、`u_rotateVec`、`u_isLeft`（`WARP_HORIZONTAL`/`WARP_VERTICAL`） | `EyeRefine.ControlContent[].ParamFlag 8011–8017` |

`EyeRefine` 的 degree 不走 0–1 线性：`ControlContent` 给 `RenderDegreeRanges`，如「眼睛大小」为 `[-1, 0, 0.15, 1.3]`、`RenderParamRanges [0, 0.5, 0.501, 1]` → 滑杆中点 0.5 映射 0、1.0 映射 1.3（可放大亦可缩小）。这是 `EnableDegreeRemap` 的具体形态。置信度：高（配置原文可见）。

`FacialRefine.FacialRefinePart` 共 41 段（如 `SkullEnhance`），每段含 `ParamList`（5 值）、`FactorList`（27 点轮廓权重）、`ControlContent`（`ControlIndex` + `DefaultDegree`）→ 27 点轮廓用于生成 offset 图，无同名 uniform。

## 7. FaceRetouch（磨皮 / 质感 / 去瑕疵）

5 条子链，均以 `u_degree` 或 `u_*_degree` 为总强度：

| 子链 | shader | 关键 uniform | 对应字段 |
|---|---|---|---|
| 高低频（去瑕疵+磨皮） | `RetouchHLFreq/RetouchHLFreqProcess*.frag` | `u_spotless_degree`、`u_retouch_degree`、`u_spotless_acne_threshold`、`u_spotless_high_freq_factor`、`u_spotless_low_freq_alpha`、`u_retouch_high_freq_factor`、`u_diff_min_range`、`u_diff_max_range`；`s_gauss_texture`/`s_median_texture`/`s_skinmask_texture`/`s_adjust_lut_texture` | 磨皮/去瑕疵滑杆；`FaceAcne` 走 `EffectCallback`（E2E 模型） |
| 质感（锐化+导向滤波） | `RetouchTexture/RetouchTextureProcess*.frag` | `u_degree`、`u_sharpen_degree`、`u_sharpen_coord_offset`、`u_diff_factor`、`u_diff_maxthreshold`、`u_diff_minthreshold`；`s_guideblur_texture`/`s_meanblur_texture` | `SkinTexture.effect.json` 的 `SharpnessSkin.Radius/Threshold/Count/ScaleOpt.FixedSize` |
| 磨皮主链（ROI 基线层） | `FacialSmooth/FacialSmoothProcessV2.frag` | `u_legal_alpha`、`u_dark_circle_alpha`、`u_diff_factor`/`u_diff_factor2`、`u_color_thresh_factor`、`u_mix_alpha`、`u_high_freq_min/maxthreshold`；`s_roi_mask_texture`（r=黑眼圈、b=法令纹）、`s_roi_skinmask_texture`、`s_roi_baselayer_texture`、`s_roi_new_baselayer_texture` | 磨皮/黑眼圈/法令纹三通道共用一张 mask |
| 水润 | `RetouchMoisturizing/RetouchMoisturizing*.frag` | `u_degree`、`s_weight_texture`、`s_beauty_map_texture`、`s_skin_map_texture`、`s_hardlight_map_texture` | 高光/肤色/权重三图 |
| 高光增强 | `SkinTexture` → `FaceHighLightEnhance` | `Brightness`/`Contrast`/`DetectWeight`/`BlurRadius`/`RoiSize`/`FaceMaskType`/`EnableIsolateFaceParsing` | 配置直传，走通用 HSL/亮化 shader |

`FacialSmoothProcessV2.frag:63` 的透明度合成是静态可读的关键公式：
`alpha = max(u_dark_circle_alpha*mask.r, u_legal_alpha*mask.b) * skinmask.r`。

## 8. 跨效果字段：`ParamFlag`

- 全部 111 个配置里 `ParamFlag` 出现 **1356** 次、**209** 个不同值（`exports/effect-decrypted/config/**`）。
- 高频值：`90033`(353)、`300`(92)、`107`(79)、`101`(34)、`90032`(22)、`111`(22)。
- 取值形态：低区 `100–125`（逐控件）、`8xxx`（如 `8011–8017` 眼部、`8031/8068/8070/8072` 皮肤）、`9xxxx`（效果级）。
- 结论：`ParamFlag` 是 **UI 控件到引擎参数的稳定 ID**，不是位掩码；同一 `ControlContent` 里 `ParamFlag` 与 `ControlIndex` 成对出现（`EyeRefine` 的 8011–8017 各自独立）。置信度：高（结构直接可读），但 ID 与 UI 文案的对照表未建立。

## 9. 液化记录 `.bin` 容器（经验结构）

样本：`...\thumbnail_cache\thumbnail_*\opt_record\liquify\<md5>.bin`（同目录另有 `preset/*`、`personType/*`、`palette/*`）。容器边界沿用 [capture-checklist.md](../artifacts/05-p3/capture-checklist.md#液化数据文件格式opt_recordliquifybin)：FlatBuffers 根 0..83、载荷起点 **124**、`0x54` 载荷长、`0x58` 累计计数、`500` 常量。本次新增 `exports/p3-liquify-scan.json`（样本 `ae37a68e…`(C) 与 `164ebfe97…`）。

- **载荷含坐标类数值**：按 4 B 一个 `int16 (x, y)` 扫描（剔除 `(-1,-1)` 哨兵），连续段步长平滑；两样本共 151 段 ≥25 点（25–135 点）。C：`start=2012` 112 点 `(1011,1)→(1011,9)`、`start=3864` 113 点 `(1009,13)→(1012,1)`、`start=6776` 49 点 `(1647,694)→(1203,862)`；`164ebfe97…`：`start=2292` 72 点 `(3081,196)→(3036,201)`。
- **两套坐标量级**：C 中出现 `~1000–1024`（如 `(1011,1)`、`(1012,1)`，与 1024 网格吻合）与 `~200–4000`（如 `(1647,694)`、`(201,3022)`）两类序列；后者超出 1024，说明除网格索引外还有图像/局部坐标。
- **哨兵与尾**：载荷中可见成片 `FF FF FF FF`（C 有 1303 处、`164ebfe9…` 有 54 处）；文件末 16 B 为 `FF×N + 8 B 页脚 + 00000000`，页脚随文件变化（如 `9d5000170cc1`、`d75000f40300`），疑为记录 ID/校验。
- 置信度：载荷是**明文**且含坐标序列 **高**；4 B 点序列与既有 16 B 定长记录假设尚不能统一，字段划分 **低**（未取得 `PixCook::LiquifyOptTools` 序列化代码）。

## 10. 未完成项

1. RenderDoc 抓帧（P3-1）未执行，`u_DstCtrlPoints[]` 实际数值未采；§5.1/§5.2 已按 shader 源码逐行核对（不是推断），其余换算关系仍为静态推断。
2. `ContourFactor[24]` / `FactorList` 的语义已定（§5.1–5.4），只剩 `ContourFactor → u_DstCtrlPoints` 的**方向与比例尺**需一次运行期 uniform 取样；CPU 侧代码仍被 Virbox 虚拟化，放弃静态还原。液化 `.bin` 仅完成经验结构（第 9 节）。
3. MNN 模型输入输出张量未提取（P3-5）。
4. 效果重放与 SSIM 验证（P3-6）未做。
5. `ParamFlag` 数值 → UI 文案的对照表未建立（需客户端预设界面截屏或 MCP `execute_python` 读取控件树）。
