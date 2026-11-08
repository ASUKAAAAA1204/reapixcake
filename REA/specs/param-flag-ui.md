# ParamFlag → 效果/UI 映射（静态 + 运行期实测）

> 日期：2026-11-06 · 数据源：`exports/effect-decrypted/` 831 份解密配置
> 脚本：`scripts/p3_paramflag_map.py` · 明细表：`exports/paramflag-map.csv`

## 1. 清单口径

- 提取到含 `ParamFlag` 的节点 **993 条**，去重后 **209 个 flag**（与既有结论“1356 次 / 209 个值”一致，本表按参数节点去重）。
- 其中带 `Name` 文案的仅 **88 条**，且唯一文案为 `滤镜`（Filter 系列，flag=300）→ **effect.json 不是 UI 文案来源**，面板中文标签在可执行文件/UI 资源里。
- 频次最高：`90033`（173 次，全局回调参数）、`300`（92 次，滤镜）、`107`（79 次）；`80xx` 段为 FaceSurgery 的人脸部位参数（8001–8070 共 65 个槽位，NeckLocalWarp 的 PartType 12/13/…）。

## 2. 运行期实测映射（可信度：高）

方法：改 UI 滑块 → 触发导出/预览参数落盘 → 差分 `export_cache\preset\<md5>` 与 `thumbnail_cache\**\*创意图.json` 的 `Params.PT_F`。

| UI 控件（文案） | ParamFlag | 序列化值 | 证据 |
|---|---|---|---|
| 质感磨皮 | **90001** | `fe=UI值/100`（33 → 0.33） | preset 差分 |
| 美白 | **90005** | 21 → 0.21 | preset 差分 |
| 去瑕疵 | **0**（共用槽位） | 43 → 0.43 | preset 差分 |
| 滤镜 | **300** | `Filters/FT*` 配置内 `ParamFlag:300` | `exports/paramflag-map.csv` |
| 色温（toning） | **3008** | 2000K → `-1.0→0.493711` | toningJson 差分 |
| 色调/联动（toning） | **3022** | 0.5 → 0.825 | toningJson 差分 |

说明：`3008`/`3022` 属独立的 **toning 调色体系**，不出现在 `effect.json`；`0` 是多个效果共用的“主强度”槽位，不能反推单一 UI 控件。

## 3. 静态映射（可信度：中）

`exports/paramflag-map.csv` 字段：`dir, effect_name, name, param_flag, default_degree, part_type`。可据此按效果目录定位 flag 段：

| 效果族 | 目录示例 | flag 段 |
|---|---|---|
| 滤镜 | `config/Filters/FT*` | 300 |
| 磨皮/质感（中性灰） | `config/NeutralGray*` | 90001 |
| 人脸重塑（液化点位） | `config/FaceSurgery/V2` | 8001–8070（PartType 12/13…） |
| 局部回调/扩展参数 | 各效果公共 | 90020/90021/90032/90033 |
| 背景类 | `config/BgEnhance`、`BgClean`、`BgDeMoire` 等 | 100–119 段 |

## 4. 结论与边界

1. **209 个 ParamFlag 全部有归属目录与默认值**，可直接用于第三方复现参数序列化格式（`PT_F[{fe,pf}]`）。
2. **UI 文案映射仅 6 条为实测**；其余需要面板字符串（在 `pixcake.exe` 的 Qt 控件资源里）或 OCR 截图，离线无法可靠对应。UI 文案不在 effect.json、`.qm` 翻译文件（安装目录 `translations/qt_*.qm` 仅 Qt 内置对话框）。
3. 对 95% 口径：参数序列化层已闭环；「每个滑块 ↔ 每个 flag」的全量文案表属于产品文案层，不作为 REA 必达项。

置信度：flag 清单/目录归属＝高；运行期 6 条＝高；全量 UI 文案＝未达（已说明来源）。
