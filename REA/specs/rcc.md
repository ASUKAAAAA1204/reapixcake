# Qt RCC 与资源分类（P2-1 / P2-6）

证据：`scripts/p2_rcc_probe.py`、`exports/pixcook-probe.json`、安装目录 / 工作区目录实测

## 1. RCC 头部与解包（已完全解出）

两个资源包均为 **Qt qres version 3**，大端序，字段顺序 `magic(4) version(4) treeOff(4) dataOff(4) namesOff(4) [flags(4)]`：

| 包 | 大小 (B) | tree_off | data_off | name_off | flags | 节点 | 目录 | 文件 | 压缩条目 |
|---|---|---|---|---|---|---|---|---|---|
| `PixCakeMaterial.rcc` | 13,772,398 | 13,755,876 | 24 | 13,730,378 | 0 | 751 | 83 | 667 | 0 |
| `PixCakeSequenceFrame.rcc` | 107,373,628 | 107,286,992 | 24 | 107,163,762 | 1 | 3938 | 47 | 3890 | 9 |

节点布局按 Qt 5.15 `src/tools/rcc/rcc.cpp` 实测（version≥2 为 **22 B**，含 8 B 时间戳）：

```
dir : nameOff(4) flags(2) childCount(4) childOff(4) [lastmod(8)]
file: nameOff(4) flags(2) country(2) language(2) dataOff(4) [lastmod(8)]
names: len(2) + hash(4) + UTF-16BE*len
data : storedSize(4) + payload；压缩时 payload = qCompress(内层 4B 原始长度 + zlib)
flags: 0x01 Compressed / 0x02 Directory
```

校验：data 区 `[24, name_off)` 恰好等于所有条目 `4 + storedSize` 之和（Material 13,730,354 B 完全吻合）；667/667 与 3890/3890 条目全部解出，PNG/JPEG 签名正确，9 个压缩条目 zlib 解压成功。

产物：`exports/rcc-manifest-*.json`、`exports/p2-rcc-summary.json`（脚本 `scripts/p2_rcc_extract.py`，加 `--extract` 可全量落盘）。

内容构成：Material = 469 PNG + 198 JPG（`resources/material/*` 化妆/眼神光素材）；SequenceFrame = 3770 JPG + 120 PNG（`resources/icons/Guidance/*` 引导页帧序列）。二者均为**纯图片资源**，不含配置/代码。

## 1b. pixcook 容器（结构探测）

`Resources/pixcook` 2,060,072,972 B。**不是标准 tar**：内含 3123 个 GNU-tar 风格 512 B 头块（`ustar  \0` 位于头块内 +257，全部 512 B 对齐），但 size/checksum 字段与 GNU tar 不一致（标准算法校验不通过），因此按“相邻头块间隔”切分 payload。

- 条目：3012 文件 + 111 目录。
- 命名两类：**2087 个 10 位数字 ID**（模型/数据块，payload 高熵，压缩或加密）与 **1036 条可读路径**。
- 可读路径包含：`Configure/<效果>/effect.json`（7 个）、`Configure/LensBlur/Kernel/*.png`、`glsl/**/*.frag|.vert`（907 个着色器源）、`InnerMaterial/*.png`、`pro_stand_list.txt`（数字 ID 清单）、`glsl/**` 源码为明文。
- 文本条目 820 个 / 1,569,137 B 已导出到 `exports/pixcook-text/`，清单 `exports/pixcook-manifest.json`，头块偏移 `exports/pixcook-tar-headers.json`（脚本 `scripts/p2_pixcook_scan.py`）。
- 数字 ID 名称同为资源主键（`pro_stand_list.txt` 内即 ID 列表），可与 `comfy_resource` 的 sceneId/resourceId 对齐。
- 文件首 100 B 经 `EC CD AD CB` 周期 XOR 解出 `"1000357247"`，其后 90 B 为 0；该值与 effect.json 使用同一 XOR key，属容器签名/ID 位。

## 2. 安装期资源分类

| 目录 | 规模 | 用途判定 |
|---|---|---|
| `Resources/effect/config` | 111 个效果目录 | 效果参数；`effect.json` 为**加密态**（见 `effect-json.md`），`none-config.json` 等为明文基线 |
| `Resources/effect/configure-t` | 2 个目录 | 模板化效果配置（同构，加密） |
| `Resources/effect/template` | 2 个目录 | 模板参数 |
| `Resources/Filter` | 1 个文件 | 滤镜库（单文件聚合） |
| `Resources/materials` | 1 子目录 / 31 文件 | 内置素材（替换背景等） |
| `Resources/UIResources` | 38 文件 | UI 皮肤/图标 |
| `Resources/www` | 27 文件 / 10,217,055 B | `agent` 前端与 QWebChannel 桥（见 `qwebchannel-rpc.md`） |
| `Resources/PixCakeMaterial.rcc` / `PixCakeSequenceFrame.rcc` / `pixcook` | 13.7 MB / 107.4 MB / 2.06 GB | 图片素材 / 引导帧序列 / 模型与着色器容器（见 §1、§1b） |
| `translations`（安装根） | 29 个 `.qm` / 6,030,151 B | Qt 多语言翻译资源 |

**`Resources/ts_resources` 不存在**：安装目录递归、运行期工作区 `material/` 与 `logs/` 全文检索均无该目录名，确认为计划中的运行时下载资源，未随安装包分发。

## 3. 运行期下载资源（工作区 `material/`）

| 子目录 | 文件数 | 体积 | 判定 |
|---|---|---|---|
| `comfy_resource` | 781 | 156,718,894 B | **AI 场景资源**：`<sceneId>/<resourceId>/cover/*.jpg` + `motion_frame/` + `author_avatar.png`；sceneId 见 1/2/3/4/6/19/117/118/119/181/184 |
| `acm` | 50 | 2,303,931 B | 色彩/相机映射数据 |
| `colormatch` | 1 | 1,893,595 B | 色彩匹配模型/表 |
| `aiscene` | 0 | — | 未触发下载 |
| `effect` | 0 | — | 未触发下载 |

结论：**AI 场景能力通过 `comfy_resource` 的 `sceneId/resourceId` 双层编号下发**，每个资源包含封面、动态帧与作者头像；这组 ID 是后续 P2-6 素材索引与 P5 服务端接口对齐的主键。

## 4. 待办

1. ~~校准 qres 树布局并产出全量清单~~（已完成：见 §1 与 `exports/rcc-manifest-*.json`）。
2. 以 `comfy_resource` 的 sceneId/resourceId 生成 `exports/material-index.csv`，与 `agent.pixcakeai.com` 的列表接口对照。
3. pixcook 数字 ID 载荷（2087 个高熵条目）的压缩/加密算法尚未定名，需结合 `pix-worker` 的解包路径确认。
