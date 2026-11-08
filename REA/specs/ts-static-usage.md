# ts_resources 静态形态与使用方式（P5 / P2-5 补充）

证据：`exports/p5-assets-deep.json`、`exports/p5-ts-probe.json`、`exports/p5-crosscheck.json`、`exports/pixcook-manifest.json`
脚本：`scripts/p5_assets_deep.py`、`scripts/p5_ts_probe.py`、`scripts/p5_crosscheck.py`

## 1. 结论

1. **Windows 端没有 `ts_resources` 目录**（安装目录、Local/Roaming、日志全文均无），其资源以 `Resources/pixcook`（2.06 GB 容器）+ `/package/*` 增量包两种形态存在，见 `specs/ts-resources.md`。
2. **Android 端有 `assets/ts_resources`**：1,409 个条目 / 669,281,686 B，占 APK 解压体积 74.9%。
3. Android 的 ts_resources 与桌面 pixcook **共享同一套数字资源 ID**：Android 1,403 个数字 ID 中 **1,381 个**能在 pixcook 的 2,087 个数字 ID 中找到（98.4%）。
4. 因此可判定：`ts_resources` 是 **PixCook 资源（模型/内核/LUT/配置）在移动端的按 ID 分发目录**；桌面端把这些 ID 打包进单一 `pixcook` 容器，移动端拆成「assets 预置 + `effect_bundle` 可下载」两级。

## 2. 目录构成（Android assets）

| 类别 | 数量 | 示例 | 状态 |
|---|---|---|---|
| 数字 ID 文件（无扩展名） | 1,403 | `assets/ts_resources/4101772452`（10.7 MB，与 `assets/camera_resources/CameraPreview/model/4101772452` **字节完全相同**） | 二进制，高熵 |
| `Configure/<效果>/effect.json` | 6 | `Configure/LensBlur/effect.json` | **明文 UTF-8 JSON** |
| `Configure/<效果>/` 贴图 | 8 | `Kernel/Disk.png`、`zp.png`、`color_img.jpg` | 真实 PNG/JPEG |
| `InnerMaterial/*` | 3 | `material_gray_lut.png`（真 PNG）、`mouth_close.png`/`mouth_open.png` | 后两者**不是 PNG**，扩展名误导 |

最大条目：`287443258`(29.2 MB)、`2420747801`(28.6 MB)、`3491099636`(24.3 MB)、`2102828093`(23.0 MB)、`3716895183`(18.6 MB)。

## 3. 数字载荷的格式判定

对 `1004204747`、`1006831172`、`1028154738`、`1033828648` 等样本实测：

| 判据 | 结果 |
|---|---|
| pixcook 魔数 `DD FD 9D FB` | 无 |
| 标准 tar（`ustar` @+257） | 无 |
| zip / zlib / gzip / zstd / xz 魔数 | 无 |
| 桌面端 4 字节周期 XOR key `EC CD AD CB` | 解密后仍为乱码（**不复用**） |
| 熵（前 1 KB） | 7.0–7.8（接近随机） |
| 与同 ID pixcook 载荷字节比对 | 共同前缀 0，长度差 627–967 B（**非同一密文**） |
| 单字节/短周期 XOR（1–64） | 最高可打印率 0.45，无收敛 → 不是简单定长 XOR |

结论：数字载荷为**独立的压缩或加密容器**（每文件带自身头部），与 pixcook 的 `ID + NUL + 密文` 布局不同；算法未定名，需在 arm64 真机对 `libPixCookNative.so` 的 `AAsset_read` 与解密路径下断点。

## 4. 读取链证据

| 证据 | 内容 |
|---|---|
| `classes5.dex` / `classes6.dex` 字符串 | `effect_bundle/ts_resources`、`effect_bundle/effect/config` → 运行期在私有目录按 `effect_bundle/` 组织，assets 为预置副本 |
| `libPixCookNative.so` 字符串 | `ts_resources`（与 `nativeUpdateParams`、`AI processor net cache` 同区）、`AAssetManager_open`/`AAsset_read` 导出 |
| `libPixCookNative.so` 引擎符号 | `PixCookEngine::ReleaseEngine`、`Pix.RefineCPU`、`glsl/Paint/PaintBase.vert` → 与桌面 pixcook 同源 |

推断流程：`Java` 层把 `assets/ts_resources/<id>` 或 `effect_bundle/ts_resources/<id>` 路径交给 native → native 用 `AAssetManager_open`（assets）或 `fopen`（bundle）读取 → 解包为模型/内核/LUT → 注册到 `PixCookEngine` 的 net cache。

## 5. 与桌面 pixcook 的对应关系

| 维度 | 桌面 `Resources/pixcook` | Android `assets/ts_resources` |
|---|---|---|
| 形态 | 单一 2.06 GB 容器，3,123 个 512 B 头块 | 1,409 个独立文件 |
| 数字 ID | 2,087 | 1,403（1,381 与桌面重合） |
| 明文配置 | `Configure/*/effect.json` 7 个（XOR 加密） | 6 个（明文） |
| 着色器 | 907 个 `glsl/**` 明文源 | 编译进 `libPixCookNative.so` 字符串 |
| 访问方式 | 4096 B 固定块读取（见 `specs/pixcook.md`） | `AAsset_read` / bundle 文件读取 |

## 6. 待办

1. 在 arm64 真机上 Hook `AAsset_read`，记录 `<id> → 解包后文件` 的映射与首次解密点。
2. 取一个已解密样本后按已知明文攻击判定算法（AES-GCM/ChaCha/自研），与 pixcook 数字载荷对比是否同族。
3. 用这 1,381 个重合 ID 生成 `pixcook ↔ ts_resources` 资源对照表，补充 `exports/material-index.csv` 的移动端来源列。
