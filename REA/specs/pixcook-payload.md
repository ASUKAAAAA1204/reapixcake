# pixcook / ts_resources 数字载荷：结构与算法定位

范围：桌面临装 `Resources/pixcook` 中 2087 个数字 ID 条目，与 Android `assets/ts_resources` 的 1391 个同 ID 条目。
只读分析，全部结论附证据脚本与产物。

## 1. 结论摘要

| 问题 | 结论 | 置信度 |
|---|---|---|
| 载荷是否跨端同一 | 是。抽查 10 条逐字节完全一致；1 条（`1025294881`）不一致，属该条目双端版本不同 | 高 |
| 桌面容器差异 | 桌面把每个载荷**零填充到 512 B 边界**，Android 不做填充 | 高 |
| 是否压缩 | 不是 zstd / brotli / lz4 / zlib / gzip，五类直接解压全部失败 | 高 |
| 是否分组密码 | 否。载荷长度可出现奇数（6941、5539），排除 AES-CBC/ECB、XXTEA、TEA、SM4 分组模式 | 高 |
| 加密形态 | keystream 为 MT19937-64（seed = FNV-1a 64(key)），按 512 B 逐字 XOR；**之后还有一层块级调度**（随机块长 64–512 B，对两块做 XOR 或整体交换） | 中高 |
| 引擎接口名 | `PixMemoryEncryptInplace` / `PixMemoryDecryptInplace` / `PixMemoryEncryptOrDecrypt`（带 originSize 校验） | 高 |
| 桌面实现 | 被 Virbox 虚拟化，入口即 `jmp 0xd3eb419` 共享分发器，静态不可读 | 高 |
| 具体 key / seed | **模型载荷无 key 可还原**（§4.9）：不走 PixMemory/PIXF，加载链无解密调用，10 种 key 形式试解 0 命中；其余条目的 key 仍未定 | 高（否证）/ — |
| 明文内容类型 | 少数条目是明文 PNG(11)/JSON(4)/JPEG(1)，其余 1375 条为高熵数据（7.4–8.0） | 高 |
| 模型实体 | 190/2087 条载荷的 md5 命中原生模型清单（见 §4.7）；这批载荷静息字节近均匀、无 FlatBuffers 根表，且**不经 PixMemory 解密**（§4.9）⇒ 引擎按原样字节消费 | 高 |

## 2. 载荷与容器的关系

桌面 `pixcook` 由 512 B 对齐的块头 + 块体组成（见 `specs/pixcook.md`）。数字条目：

- 块体起始 = 块头偏移 + 512。
- 块体长度恒为 512 的整数倍（因为下一个块头必然 512 对齐）。
- 块体末尾是**零填充**：`exports/pixcook-payload-probe.json` 中 400 个采样，399 个尾部 16 B 全零。
- 去掉零填充后的长度 = Android 同 ID 文件长度。

验证（`scripts/p6_fixed_keystream_test.py`）：逐字节比对 `pixcook[off+512 : off+512+len]` 与 `assets/ts_resources/<id>`，
前 10 条完全一致，`1025294881` 不一致（12231 B）。

## 3. 格式普查（Android 1391 条）

产物：`exports/p6-ts-format-census.json`、明文样本 `exports/p6-ts-plaintext/`。

- 总大小 669 MB，单条 662 B – 数 MB。
- 明文 16 条：11 PNG、4 有效 JSON、1 JPEG。
- 另有 3 条首字节恰为 `{` 但其余为高熵（`2841761652`、`345705548`、`3963408432`），按随机分布预期约 5 条，判为巧合，非明文。
- 其余 1375 条熵 7.4–8.0，无任何已知文档魔数。

明文 JSON 内容为**人脸解析/AI 配置**（`ShelterOptions`、`EnvLight`、`FaceBlurConf`、`ChildAgeThreshold` 等），
说明 `ts_resources` 主要是 AI 模型与配置资源，不是 PIXF 图像缓存。

## 4. 加密形态判定

### 4.1 排除的算法

| 测试 | 结果 | 产物 |
|---|---|---|
| brotli / zlib / raw-deflate / gzip | 12 个载荷全部真实解码失败（0/12） | `exports/p6-decompress-trial2.json` |
| zstd（裸流 / 补 `28 b5 2f fd`） / lz4 block（带/不带尺寸） / lz4 frame（补 `04 22 4d 18`） | **按各库正确 API 复测，0/12 全部失败**（上一版脚本的 lz4 参数与 zstd magicless 实现均有误，已用 `p6_decompress_trial2.py` 重做） | `exports/p6-decompress-trial2.json` |
| 分组密码 | 载荷长度可为奇数，无 4/8/16 对齐 | `p6-ts-format-census.json` 的 `mod16` 分布 |

### 4.2 支持流式 XOR 的证据

在 300 条样本上按字节位置统计（`exports/p6-ts-header-structure.json`）：

- 位置 0–40：每个位置只有 **58–86 个不同取值**（300 样本均匀分布应约 176 个），众数占比 6–8%（均匀约 0.4%）。
- 位置 512 之后：不同取值升到 156–168，接近均匀。
- 尾部 32 字节同样接近均匀。

⇒ 头部字母表受限。注意这条证据同时约束加密形态：若每个文件用各自的 MT keystream，同一位置在 300 个文件上的并集应接近均匀（约 176 个取值）；实测只有 58–86 个，
说明**要么没有加密，要么 keystream 在所有文件上是同一份**（全局固定 keystream），而不是按 ID 逐文件派生。

同长度同类载荷两两 XOR（`scripts/p6_fixed_keystream_test.py`）：

| 长度 | 对 | XOR 熵(前 2 KB) | 零字节率 |
|---|---|---|---|
| 83536 | `1006831172` vs `1019990406` | 4.25 | 9.2% |
| 145790 | `1012311352` vs `1036271616` | 6.53 | 3.9% |
| 145794 | `1027764201` vs `1029287893` | 6.39 | 3.4% |

远低于随机（8.0 / 0.4%）⇒ 同长度同类资源的明文高度相似，且**加密层未打乱字节统计**。

### 4.3 未定：key 来源

用 6 种 key 形式（ID、`ts_resources/<id>`、`assets/ts_resources/<id>`、`<id>.pixf`、`PixCook<id>`、`pixcook<id>`）
做 FNV-1a 64 → MT19937-64 → 逐 64 位字 XOR，均未解出 `PIXF`/`PNG` 魔数（`scripts/p6_mt19937_test.py`）。

但 §5.2 已证明真实变换在 XOR **之后**还有一层块级调度，只做 XOR 必然失败，因此这次试解**不能用来否定 key 候选**，只能说明流程不完整。

同时，§4.2 的跨文件字母表统计给出另一条独立约束：若 keystream 逐文件派生，300 个文件在同一位置取值的并集应接近均匀（约 176 种）；实测仅 58–86 种，
更支持"**所有文件共用同一份 keystream，或载荷本身并未加密**"。

两条约束可以并存：PIXF 分支的 seed 确实是 `FNV-1a 64(key)`（§5.2 第 8 条），但资源载荷是否走 PIXF 分支尚未证实。

### 4.4 完整流程回归：不支持“逐文件加密”假设

把 §5.2 还原的完整流程实现成可执行版本（`scripts/p6_pixcipher_test.py`），对 12 个 20–400 KB 载荷 × 6 种 key 形式做回归：

| 指标 | 结果 |
|---|---|
| 命中（PNG/JPEG/DDS/PIXF/TFL3/RIFF/JSON/gzip/zip） | **0 / 72** |
| 解后熵 | 一律 8.00 |
| 原始熵 | 5.92–7.51 |

关键推论：MT19937-64 keystream 是均匀的，任何真正的 keystream XOR 都会把熵推到 ≈8.0，而原始载荷只有 5.9–7.5。
**所以这 2087 个数字载荷不是“逐文件 MT keystream 加密”的密文**；结合 16 条明文样本、头部低熵（§4.2）与跨文件字母表统计，最可能是**明文二进制 + 尚未识别的格式**。

也就是说，Q3 的正确表述是"**载荷格式未定名**"，而不是"加密算法未定名"。`PixMemory*` 那套算法服务的是 PIXF 内存缓存与 `effect.json` 一类容器，不适用于这批数字载荷。

### 4.5 块级纹理与压缩候选的收尾排除（ASTC/ETC2）

产物：`exports/p6-ts-format-probe2.json`（`scripts/p6_ts_format_probe2.py`）。

| 测试 | 结果 | 判定 |
|---|---|---|
| 单字节 XOR（256 候选 × 12 文件 = 3072 次） | 命中 1 次（`1019990406` xor=35 → `{"` ），随机期望 ≈0.3 次 | 巧合，不成立 |
| 裸 inflate 从偏移 0–64（780 次） | 0 命中 | 排除“Zlib 流被剥前缀” |
| ASTC 块模式（低 11 bit） | 1864 种 / 9120 块，`reserved-like` 占 25% | 无合法编码器的模式约束 → 不是 ASTC |
| 16 B / 8 B 块逐位置统计 | 位置 ≡3 (mod 4) 的取值数仅 42–110，其余 229–256 | 结构周期是 4/96 B，不是 16/8 B 块 |
| 自相关（lag 4–1024） | 峰值 lag=96（0.502），lag=192/288/384/576 同样高 | 存在 **96 B 准周期** |

进一步结构（`1056821692`，145808 B）：

- 96 B 视为一条记录，共 1518 条 + 80 B 余量；记录内 24 个 u32。
- 其中 **8 个槽位在全部记录中取值恒定**（share = 1.00，值分别为 `0x0e/0x0c/0x0b/0x0b/0x59/0x0b/0x5a/0x5b`）；
- 另 32 个槽位常见值占 0.57、24 个占 0.36、24 个占 0.10。
- u32 记号高度重复：36452 个 u32 中仅 20355 个不同值，top-64 值覆盖 36.5%（小载荷仅 3.7%–4.6%）。
- 该结构只出现在 83–146 KB 的载荷；5.5–6.9 KB 的小载荷峰值重合率仅 0.02–0.04，无此结构。

**跨文件 keystream 否证**：把 A 文件按 96 周期取众数当 key，套到另外 5 个载荷，解后零率 0.2%–0.8%（随机水平）；A 自身“解后”零率 0.43% 只是列常量本身，不是解密效果。⇒ 不存在跨文件共享的周期 keystream。

**字段表**（`exports/p6-ts-record-layout.json`，`scripts/p6_ts_record_layout.py`）：

- 24 个 u32 槽位按 `槽位号 % 3` 分成三类：A 类（≡0）众数占比 0.34–0.46，B 类（≡1）0.569，C 类（≡2）0.078–0.10。
- 第 4 字节恒定的槽位是 `0,3,6,…,21`（即每 12 B 出现一次），但 8 个槽位的常量各不相同（`0x0e/0x0c/0x0b/0x0b/0x59/0x0b/0x5a/0x5b`）⇒ **周期仍是 96 B，不是 12 B**；可分为“8 个 12 B 子记录”。
- 校验和假设不成立：`sum(b0,b1,b2)==b3` 命中率 0.003、`xor` 0.006，均为随机水平。
- 结构相同的两份载荷（`1012311352` / `1036271616`，同为 145790 B）的槽位众数占比向量**完全一致**，说明同尺寸同类资源共用同一模板。

结论：大载荷是**明文的自研定长记录表**（每 96 B 一条，字段由固定记号 + 少量变动值），小载荷是另一种明文结构（该结论仅适用于非模型条目；模型条目的静息字节近均匀，见 §4.7）。Q3 的表述应落在“格式未定名”，而不是“加密未定名”。

### 4.6 数字名与加载路径（2026-11-05 补测，定名仍未闭合）

| 测试 | 结果 | 参考 |
|---|---|---|
| ID 取值分布（桌面 2087 / APK 1391） | 均匀覆盖 u32，最小 `0x1a46d2`、最大 `0xfffaa080` | 本轮统计 |
| 6 个抽样 ID 落在 `0x3c`–`0x3d` 段 | 抽样按“同尺寸”挑选，属选择偏差，不代表 ID 带宽窄 | 同上 |
| Java/smali 是否引用这些 ID | 全量 `decode-src` 搜索 0 命中 | `Grep` |
| 配置是否引用这些 ID | 桌面安装 + `.PixCake-qt_pro Workspace` 的 json/txt/ini/xml/cfg 0 命中；pixcook 内 `effect.json` 只出现浮点字面量 | 本轮搜索 |
| `pro_stand_list.txt`（pixcook 顶层，12300 B） | 556 个唯一 ID；555 个在桌面 pixcook 中存在，**0 个**在 APK `ts_resources` 中；6 个抽样 ID 均不在表内 ⇒ 是“桌面端预置标准资源白名单”，与语义命名无关 | `pixcook-manifest.json` |
| 单字节 / 96 周期 XOR 后是否成文本 | 原始可打印率 0.428（随机约 0.37）；256 个单字节 key 最好 0.423；自 96 周期 XOR 只把首记录清零 ⇒ 排除“文本被逐字节替换” | 本轮 |
| float32 解释 | 众数 `0x0ee53730` 的指数域为 15 ⇒ 1.9e-34，非合理量纲 ⇒ 不是 f32 数组 | 本轮 |

加载路径（`scripts/p6_so_ts_ref.py` → `exports/p6-so-ts-ref.json`）：

- `libPixCookNative.so` `.rodata` `0x12a31ca` 为 `"ts_resources"`；exec 段仅 **1 处** ADRP+ADD 引用：`.text 0x1c63e64`。
- 该处把 `"ts_resources"` 与 `0x130ab94` 的 `"effect/config"` 写入同一 `0x30` 字节结构，并在 `[x0,#0x20]` 存 `0x64`（`mov w9,#0x64`）；结合调用 `#0x506abe8`（`std::string` 赋值）与后续 `AAssetManager` 相关分支，判断这是**装载器配置结构**（两个根目录 + 一个 100 的短字段），即引擎按**目录根枚举**，数字文件名是运行时目录项。
- 因此**静态侧拿不到“ID → 语义名”的映射表**：名字由云端下发，端内只有该目录的拷贝。

结论：96 B 记录表只能确定“自研定长记录表”这一层；**语义定名无法靠静态分析闭合**，需云端索引接口或运行期枚举 `ts_resources` 时的调用方参数。

### 4.7 模型实体识别：md5 清单命中（2026-11-05，离线）

先前 §4.4 的“明文二进制”判定只覆盖被抽样到的低熵/文本类条目。本轮改用原生二进制内嵌的 md5 清单做反向查找：

| 步骤 | 结果 | 产物 |
|---|---|---|
| 载荷真实长度 | 清单的 `off` 指向容器自身的 512 B 块头（块头 name 字段即数字 ID），块体从 `off+512` 开始；块头 `size` 字段含 0-7 数字时按八进制读（如 `00000010124`=4180 B），否则按十进制；尾部按 512 B 零填充。此前把块头误读为“嵌套 mini-tar”，已纠正 | `scripts/p3_model_scan.py` |
| 全量签名 | 2087 条载荷：PNG 10 条、FlatBuffers 根表 **0 条**、`TFL3`/`onnx`/ncnn **0 条**；`MNN` 字面量命中 6 条，均在均匀字节流中，属随机巧合 | `exports/p3-model-scan.json` |
| 熵与可打印率 | 熵中位 7.53、最高 8.00，≥7.9 的 562 条；可打印率中位 0.38 | 同上 |
| md5 匹配 | 逐条计算载荷 md5，与 `libPixCookNative.so`、`pix-worker.exe`、`pixcake.exe` 内嵌 32-hex 比对：**190 条命中**，全部落入 so 的 `.rodata` `0x115c11e–0x13fedd4`（中位 `0x12c6737`）；该区间含 210 个唯一 md5、527 个数字串，邻接 `nativeSetExternalAIModelFolder` / `modelEntriesToArrayList` / `nativeGetModelInfoList` / `ModelInfo(md5, fileId, size, packageType)` 字符串 | `scripts/p3_model_locate.py`、`exports/p3-model-locate.json` |
| 外置模型缓存 | `ModelInfo` 的 packageType 为 CORE(0)/PRELOAD(1)/LAZY(2)；应用数据目录与 `PixDownloader` 中**无数字命名的模型文件**，当前安装只用到 builtin（容器内）模型 | `exports/p3-model-locate.json` |
| 加载路径 | `pix-worker.exe` / so 字符串：`[AIModel] LookupModelPath: external model file not exists, hashId=%u, path=%s`、`... MD5 mapping not found, hashId=%u, check PackageModelMap config`、`loadModelFromFile failed`、`MakeupRemovalV1 loadmodelFromBuffer requires 7 models` → 模型按 hashId（即数字 ID）+ md5 登记，MNN 运行时从文件/内存 buffer 加载 | 本轮字符串扫描 |

结论（置信度中高）：

- 数字载荷中至少 **190 条是登记在原生模型清单里的 AI 模型/资源实体**（md5 一致），其中 190/210 已随桌面安装包内置，其余 20 个清单项未在本机容器中出现（可能是 Android-only、LAZY 下载或版本差）。
- 但这 190 条的静息字节近均匀（熵 8.0）且**无 FlatBuffers 根表**，不能直接按 MNN `.mnn` 解析。要么是加密/混淆模型块（md5 校验在密文上），要么是“纯量化权重 + 结构表在别处”；两者离线无法区分，需运行期在 MNN 加载点取**解密后的 buffer**（`loadModelFromFile` / `loadmodelFromBuffer`）才能定论、再用 Netron 解析。
- 因此 §4.4 “格式未定名”的定性对模型条目成立，但“明文”一词不成立；Q3/Q4 应表述为“模型块格式未定名，其余资源为明文自研记录表”。

### 4.8 模型块的静息结构与运行时归属（2026-11-05 补测）

| 测试 | 结果 | 产物 |
|---|---|---|
| 载荷结构剖析（8 条 md5 命中样本，2.7–11.2 MB） | 全长熵 **8.00**；字节位置 mod 4 的取值分布均为 256 种、众数占比 0.005（随机期望 1/256≈0.004）⇒ **不存在 float32 指数位约束**，不是原始权重数组 | `scripts/p3_model_payload_structure.py`、`exports/p3-model-payload-structure.json` |
| 按 float32 解释 | NaN 占 0.31%–0.41%、`|v|≤1` 占 0.50–0.52、量级达 ±3.4e38 —— 与随机字节一致，非可读张量 | 同上 |
| 96 B 记录表结构 | 2000 条记录内**无任何常量槽位**，与 §4.5 的非模型大载荷不同类 | 同上 |
| 长度对齐 | 8 条样本长度全部 ≡1 (mod 4)（如 11165305、4042709）；APK 内同 ID 条目长度一致 | 同上一节 + `zipfile` 校验 |
| 运行时 lookup | 5 个 `pix-worker.exe` 实例（含 spawn 后 150 ms 内挂载、覆盖启动期）hook `LookupModelPath(0x3538a0)`/`appendModel(0xf5a7f0)`/`CreateFileW`：应用预设、质感磨皮 50、祛痘 0→100 全程 **0 次命中**（`exports/p3-models/model-hook-*.jsonl`） | `scripts/p3_model_hook.py --watch` |
| 注册表归属 | 190 条 md5 在 `libPixCookNative.so` 命中 190/190；在 `pix-worker.exe`(228 MB)、`pixcake.exe`(250 MB) 命中 **0/190** | 本轮复算 |
| 主进程侧 | `pixcake.exe` 含 `LookupModelPath`(4)/`preload ai gpu model`(1)/`loadmodelFromBuffer requires`(3) 字面量，但其 `.text`/可执行段内 **0 处** RIP 相对引用（VMProtect 虚拟化），无法静态定位或安全挂钩 | `exports/p3-model-main-xref.json` |

结论（置信度中高）：

- 模型载荷在静息态是**近均匀不可读块**（无 float32 结构、无记录表、无头），只能是加密/压缩/量化后不可直读的封装；离线无法定名格式。
- md5 注册表只存在于 **Android** `libPixCookNative.so`，桌面两个主二进制都没有这份表；桌面 `pix-worker.exe` 虽保留 `[AIModel]` 日志字符串，但启动期与人像效果（磨皮/祛痘/背景脏迹）全程未调用该注册路径 ⇒ 这批 190 个模型实体在桌面端当前安装中**未被使用**，属于跨端共享资源或 Android/LAZY 下载侧资产。
- 因此 Q3 的“模型块”与 Q4 的“桌面 AI 管线”应分开表述：桌面人像效果走 PixCook 效果链（`AIReshape_PixCook`、`smoothFace` 纹理、`RemoveBlueVeins`、`AIBgDirtyTrace`），模型注册/加载属于 Android 端路径，桌面运行期未见消费。

### 4.9 离线还原 key：否证（2026-11-05）

用户选定“先用离线还原 key”路线，对 Android `libPixCookNative.so` 做只读静态分析，结论是**不存在可还原的模型解密 key**：

| 检查 | 结果 | 证据 |
|---|---|---|
| 模型清单入口 | `nativeGetModelInfoList`（`0x1ceb660`）只读静态 registry `0x1cfc078` 的 0x40 B 元数据（md5/fileId/size/packageType），**不触碰载荷字节** | `exports/p3-model-decrypt-probe.json` |
| Java 部署侧 | `AIModelDeployService` 把 `assets/ts_resources/<fileId>` **原样拷贝**到 `<extFolder>/<md5>/<fileId>`，只校验长度，不调 native、不改字节 | 同上 |
| 模型加载链 | `LookupModelPath`(`0x378df98`)、`pipeline`(`0x378d5f0`)、`appendModelExternal`(`0x4ef1c94`)、assets-memory loader(`0x4ed2858`) 内**无任何 `PixMemory*` 调用点** | 同上 |
| PixMemory 调用面 | 三入口（`0x297853c`/`0x29782c8`/`0x29796e8`）共 30 个调用点，全部落在 TSCodec/图像编解码与配置预设模块，模型模块内 0 | 同上 |
| 试解 | 10 种 key 形式（`{id}`、`{md5}`、`{md5}/{id}`、`ts_resources/{id}[.pixf]`、`PixCook{id}`、`pixcook{id}`、`ts_resources`、`effect/config`、`core`）× 6 条载荷：**0 命中**，解后熵仍 7.95–8.00 | 同上 |
| 长度与尾标 | 190 条中 **186 条长度 ≡1 (mod 4)**、**180 条末字节 = `0x78`** ⇒ 4 字节对齐体 + 1 字节尾标 | 同上 |
| 公共头 | 每条前 **177 B** 为同尺寸模型共享头（同尺寸两两完全相同） | 同上 |
| 近重复对 | 存在一对 878501 B 载荷 **99.99% 相同、仅 92 处单字节差** ⇒ 若为逐文件 keystream 加密，非重复区不会在相同偏移逐字节对齐，故**排除逐文件 key 加密** | 同上 |
| 均匀性 | 直方图 max/expected ≈1.05、mod4/mod8 各 lane 256 种取值、float32 NaN ≈0.39%、无 FlatBuffers/TFLite 根表 | 同上 |

结论（置信度高，限“无 key”这一否定命题）：

- 模型载荷由引擎**直接消费原样字节**，链路里没有解密步骤，因此没有可还原的 key；`PixMemory*`（MT19937-64 + 块级调度那一套，§4.1/§5.2）服务的是 PIXF 图像缓存与预设参数，与模型块无关。
- 但“原样字节”的**内部编码**仍无法仅凭静态字节定性：整体均匀性既可能是“高度随机化的权重/量化编码”，也可能是“全局固定 keystream 混淆”。区分二者需要引擎侧格式解析器（`loadModelFromFile` 之后的 tensor 布局），不属离线可达范围。
- 产物：`scripts/p3_so_model_decrypt.py`、`exports/p3-model-decrypt-probe.json`。

## 5. 引擎侧实现

### 5.1 桌面 `pix-worker.exe`（`scripts/p6_find_decrypt2.py`、`p6_disasm.py`）

- 字符串 `PixMemoryDecryptInplace failed` / `failed to PixMemoryDecryptInplace: %s` / `PixMemoryEncryptInplace failed` 均存在。
- 三条字符串在 `.text` 中做 RIP 相对 xref（`scripts/p6_desktop_xref.py` → `exports/p6-desktop-xref.json`）只命中 **1 处**：
  `0x8c6b779` 引用 `PixMemoryDecryptInplace failed`，落在加载函数 `0x8c6ae80`；另两条无 RIP 相对引用（可能只存在于虚拟化代码的字面量池）。
- 加载函数关键调用：
  - `0x8c6b75a call 0x100d200` —— 校验 PIXF 头（magic `0x50495846`、version 1）
  - `0x8c6b784 call 0x306af80` —— 取 key 字符串（返回 MSVC `std::string*`）
  - `0x8c6b7e0 call 0x100e5b0(data, &size, keyStr)` —— 加解密
  - 失败即打印上面的日志
- `0x100d200 / 0x100d2a0 / 0x100d450` 是**明文可读**的 PIXF 头解析器：40 B 头（`magic:u32, version:u16, kind:u16, u64@8, u64@0x10`）+ `0x18` 起的 section 表。
- `0x100e5b0`（以及 key getter `0x306af80`）入口即 `jmp 0xd3eb419`，属 Virbox 虚拟化代码，静态无法还原。
- 导出表只有 3 个符号且**不含 `PixMemory*`**，所以运行期挂钩只能按 RVA（基址 + 0x100e5b0），不能按符号名取址。

### 5.2 Android `libPixCookNative.so`（未混淆，`scripts/p6_so_xref.py`、`p6_so_disasm.py`）

样本提取：`artifacts/android/libPixCookNative.so`（90.8 MB，从 APK `lib/arm64-v8a/` 解出）。

`0x297864c`（PIXF 分支）与 `0x29789d0`（非 PIXF 分支）反汇编还原出：

1. **字符串摘要**：FNV-1a 64，basis `0xcbf29ce484222325`、prime `0x100000001b3`
   （`0x2978740–0x297878c`，对 key 字符串逐字节 `xor` 后 `mul`）。
2. **PRNG 初始化**：`mt[0]=seed`，`mt[i] = 0x5851F42D4C957F2D * (mt[i-1] ^ (mt[i-1]>>62)) + i`，312 字（`0x2978a4c–0x2978a70`）。
3. **MT19937-64 旋转**：`mag01 = 0xB5026F5AA96619E9`，`UM=0xFFFFFFFF80000000`、`LM=0x7FFFFFFF`，偏移 156（`0x2978ad0–0x2978b64`）。
4. **MT19937-64 修匀**：`(y>>29)&0x5555555555555555`、`(y<<17)&0x71D67FFFEDA60000`、`(y<<37)&0xFFF7EEE000000000`、`y>>43`（`0x2978b74–0x2978b94`）。
5. **keystream 应用**：`0x2978fbc` 按 **512 B 一块**（`0x200`）生成 64 个 u64 逐字 XOR，块尾残余按字节 XOR（`0x2978fbc` 尾段）。
6. **密钥绑定**：PIXF 头 `[+0x70]` 存 FNV-1a 64(key)，加载时 `cmp` 校验，不等即失败（`0x297879c–0x29787a4`）。
7. **加密侧随机种子**：非 PIXF 分支构造字面量 `/dev/urandom`（`0x138224e`）再派生种子，符合“加密写盘 + 解密读盘”不对称设计。
8. **seed 即 FNV 摘要**：`0x297879c` 用头部 `[+0x70]` 与计算出的 FNV-1a 64(key) 比对；比对通过后 `x20`（FNV 结果）原样作为 seed 传入
   `0x2978fbc`（`0x297885c mov x1, x20`）。即 `seed = FNV1a64(key)`，不是另取随机数。
9. **块级调度表（`0x2978a34–0x2978ac0` + `0x2979aac`）**：keystream XOR 之外还有一层块对操作，条数
   `N = min(size>>8, X)`，其中 `X = (size>>12 < 224) ? size>>12 : size>>8`；`size < 0x80` 跳过。
   每条操作从 MT 输出取 3 个 qword：
   - `blk = q0 % 449 + 0x40` → 块长 64–512 B；
   - `slots = (size - blk) / blk`，`A = q1 % slots`，`B = q2 % slots`，若 `A == B` 则 `B = (B+1) % slots`；
   - 方向 `flag = ((q2 & 3) == 0)`：真 → `buf[A] ^= buf[B]`（逐字节，8 B 展开）；假 → `buf[A] ↔ buf[B]`（整块交换）。
   每个操作都是对合，但复合顺序决定结果，所以"只做 XOR 逆变换"不成立（这解释了 §4.3 的试解失败）。
10. **两个分支互为逆序**：PIXF 分支先调度后 keystream（`0x2978844` → `0x2978860`）；非 PIXF 分支先 keystream 后调度（`0x2978cf4` → `0x2978d10`）。
    即一为解密、一为加密，与 `PixMemoryEncryptOrDecrypt` 的命名一致。
11. **非 PIXF 分支 seed 带随机项**：`0x2978a1c` 两次取 u32 拼成 u64 后 `eor x27, x8, x20`，配合 `/dev/urandom`，属内存缓存加密写盘路径（因此每次运行密文不同）。
12. **PIXF 分支的头部字段（推断）**：局部变量 `[sp+0x68]` 原始 size、`[sp+0x70]` FNV(key)、`[sp+0x78]` / `[sp+0x80]` 两个调度参数，
    由 `0x29795bc` 用于构建调度链表——即调度表来自文件头，而非仅由 MT 现场生成。

与 `PixMemoryEncryptOrDecrypt` 日志中的 “copy size mismatch (originSize: …)” 对应：分块 XOR 会把长度向上取整到块边界，与原始 size 不一致时告警。

### 5.3 运行期与调用链否证（B1，2026-11-04 04:57–05:02）

运行期部分：

- `scripts/b1_pixmem_hook.py` 轮询 attach 全部 3 个 `pix-worker.exe`（PID 54680/41792/10312），按 RVA 挂钩 `base+0x100e5b0`（实现）、`base+0x306af80`（key getter）、`base+0x8c6b7e0`（调用点），三个 worker 均返回 `hooked/ready/attached`。
- 5 分钟窗口内 `exports/b1-worker/pixmem-calls.jsonl` 为 **0 行**：未获得真实业务触发样本（期间客户端无新增 sentry 事件、无 hang，进程全程存活）。因此运行期只能证明“挂钩就绪”，不能单独作为否证。

静态调用链部分（`scripts/b1_loader_static.py` → `exports/b1-loader-static.json`）：

- 全 `.text` 扫描指向加载函数 `0x8c6ae80` 的引用，只有 **1 处直接 call**，唯一调用方为 `0x8bfe580`。
- 该调用方反汇编内的字符串为 `Setting up CameraLook base params for: %s, res: %d` 与 `TSPresetManager` —— 即 **CameraLook/预设参数内存块**路径，不是资源容器加载。
- 关键词 xref 统计：`pixcook` 89 处、`resource` 24 处、`PixMemory` 1 处、`ts_resources` 0 处；**引用这些资源关键词的函数与 `0x8c6ae80` 调用方集合交集为 0**。

结论：`PixMemory*` 服务 preset / CameraLook 参数缓存，不处理 `pixcook` / `ts_resources` 数字载荷。B1 对“数字载荷走 PixMemory 解密”的假设为**否证**；Q3 定性维持“明文二进制 + 自研记录格式，格式未定名”。

## 6. 复现与产物

| 脚本 | 产物 |
|---|---|
| `scripts/pixcook_payload_probe.py` | `exports/pixcook-payload-probe.json` |
| `scripts/p6_ts_format_census.py` | `exports/p6-ts-format-census.json` |
| `scripts/p6_ts_header_structure.py` | `exports/p6-ts-header-structure.json` |
| `scripts/p6_decompress_trial.py` | `exports/p6-decompress-trial.json` |
| `scripts/p6_mt19937_test.py` | 控制台（MT19937-64 试解） |
| `scripts/p6_fixed_keystream_test.py` | 控制台（跨端一致性 + 同长 XOR） |
| `scripts/p6_ts_plaintext.py` | `exports/p6-ts-plaintext/` |
| `scripts/p6_find_decrypt2.py` / `p6_disasm.py` | `exports/p6-crypto-locate2.json` |
| `scripts/p6_desktop_xref.py` | `exports/p6-desktop-xref.json` |
| `scripts/b1_pixmem_hook.py` | `exports/b1-worker/pixmem-calls.jsonl`（运行期，当前 0 命中） |
| `scripts/b1_loader_static.py` | `exports/b1-loader-static.json`（调用方/关键词交集） |
| `scripts/p6_so_xref.py` / `p6_so_disasm.py` | `exports/p6-so-xref.json` |
| `scripts/p3_model_hook.py` | `exports/p3-models/`（每实例一个 `model-hook-*.jsonl`，当前 8 个全部 0 命中） |
| `scripts/p3_model_payload_structure.py` | `exports/p3-model-payload-structure.json` |
| `scripts/p3_so_model_decrypt.py` | `exports/p3-model-decrypt-probe.json`（离线还原 key 的否证记录） |

## 7. 剩余缺口与可行的下一步

1. **载荷格式识别（ASTC/ETC2 已排除，转向“自研定长记录”）**：
   - MNN flatbuffer：首 u32 应是范围内的 root offset（通常 0x08–0x30），实测首发 u32 为 1.8e9，不是合法偏移；
   - 裸 deflate（`zlib.decompressobj(-15)`）：8/8 全部 `invalid`；
   - float32 权重：指数域 `0x3C000000–0x40FFFFFF` 仅占 0–3%，而真实 float 权重应集中在此区间；
   - **ASTC(16 B/块) / ETC2(8 B/块) 纹理**：见 §4.5，块内无模式约束、且存在与块尺寸无关的 96 B 准周期，故排除；
   - 此前已排除 PNG/JPEG/DDS/PIXF 与 brotli/zlib/raw-deflate/gzip；zstd/lz4 见 §4.1 的“未有效验证”。
   现有证据指向：**明文 + 自研定长记录结构**（大载荷 96 B 准周期、u32 记号高度重复），而非加密、压缩或通用纹理/模型格式。
   例外：§4.7 的 190 条模型块不走这一层（熵 8.00、无记录表、无解密步骤，见 §4.8/§4.9），其内部编码仍需引擎侧解析器定性。
2. **PixMemory 的适用面已定位、key 仍缺**：B1 已否证数字载荷走 `PixMemory*`（§5.3），该路径服务 CameraLook/预设参数；若要复现 PIXF 缓存，仍需运行期在 `基址+0x100e5b0` 取 `(key, 明文)`（本次窗口 0 命中，需真实参数操作）。
3. **调度表的头部来源**：§5.2 第 12 条为推断，需用 `0x100d200` 的清晰代码把 `[+0x68]/[+0x70]/[+0x78]/[+0x80]` 对应到 PIXF 头字段偏移。
4. **`1025294881` 双端不一致**：已归因为版本线不同（Android 2.1.0 / 桌面 10.1.0-271，见 `exports/apk/manifest.md`），不再追踪。
5. **算法回归已具备**：`scripts/p6_pixcipher_test.py` 实现了完整流程（调度逆序撤销 + 512 B keystream XOR），0/72 命中；
   一旦拿到运行期 `(key, 明文)` 可直接用它做一次正向验证，无需重写。
