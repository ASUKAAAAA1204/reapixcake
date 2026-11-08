# AIGC 结果 `.fbs` 容器与解码入口（静态取证）

> 日期：2026-11-06 · 对象：PixCake 10.1.0-271 · 样本：`exports/p3-cloud/` 四个云端生成结果
> 脚本：`scripts/p3_fbs_probe.py`（既有）、`scripts/p3_fbs_xref.py`（字符串引用）、`scripts/p3_fbs_disasm.py`（函数反汇编）
> 证据：`exports/p3-fbs-xref.txt`、`exports/p3-fbs-disasm.txt`

## 1. 解码入口（已定位）

主进程 `pixcake.exe` 与 `pix-worker.exe` 的 `.text` **未整体加密**，所有 AIGC 关键日志字符串都有 1 处 RIP 相对引用，可直接静态定位函数。

| 环节 | 字符串 | 字符串 VA（pixcake.exe） | .text 引用点 |
|---|---|---|---|
| 任务创建 | `AiGenerateTaskPrivate::downloadDataContent begin url=` | `0x149dec025` | `0x2616aba` |
| 下载完成 | `AiGenerateTaskPrivate::downloadFinished and m_finishedResponse` | `0x149d0ca61` | `0x261a70f` |
| **结果解析基类** | `FbsAIGCResponseHandlerBase::handleResponseParse` | `0x149d4ca7f` | `0x491bf9b` |
| 扩图解析子类 | `BackgroundOutpaintResponseHandler::handleResponseParse` | `0x149de2287` | `0x4918277` |
| 阶段埋点 | `stage.fbsParsing` / `stage.fbsDownloading` | `0x149cf4cb3` / `0x149cf71ee` | `0x15b8da3` / `0x15b8d91` |
| 性能指标 | `fbs_unzip_size` / `fbs_zip_size`（仅字面量，无直接引用） | `0x149d00eaa` / `0x149d00eb9` | — |
| 响应缓存 | `fbs_cache` | `0x149d23eab` | `0x15b2d99` |

`FbsAIGCResponseHandlerBase::handleResponseParse` 函数范围（`.pdata`）：`VA 0x14491c382–0x14491d553`（4561 B）。函数体内可见：

- 参数来自响应对象（`[rbp+0xa0]`），先取 `contentType`（`[rbp+0x108]`）并与 `0x800000000` / `0x80000` 比较做分支；
- 真正的载荷解析通过**虚调用** `call qword ptr [rax + 0x68]` 交给具体 ResponseHandler（扩图、消除、老照片各自子类）；
- 之后打印 `appendAsyncParseNodeParams ... contentType: ... statusCode: ... statusMsg: ...`。

因此解析算法不是一个单一函数，而是“基类调度 + 每个工具类型一个子类实现”的形态；`.fbs` 并非全客户端统一的 FlatBuffers 反序列化。

## 2. 载荷结构（四个样本）

| 文件 | 字节数 | 结构观察 |
|---|---|---|
| `inpaint-fceb3598.fbs` | 1,247,880 | 3 个图像段，段尾均为 `00 00 00 00 49 45 4e 44 ae 42 60 82`（PNG `IEND` + 固定 CRC），段间出现标准 JPEG `DHT`（`FF C4`）与 Annex K 亮度/色度 Huffman 表原文 |
| `inpaint-e044fa79.fbs` | 1,503,656 | 同上；另有 `FF C4`/`FF DB`/`FF DA` 标记 |
| `outpaint-eb05d5f8.fbs` | 15,504 | 3 个短段（约 1–1.2 KB/段）+ 一段类 FlatBuffer 表结构（`0a 00 14 00 04 00 0c 00 10 00` 形态、含 64×64 尺寸字段），无标准图像头 |
| `oldphoto-de5809d9.fbs` | 1,393,368 | 同上，末尾 96 B 全零，`FF D9` 后接零填充 |

文件头 24 B 为可打印字符（如 `.8e232ed:8o2'2ud78a292ed`），其后立即进入高熵二进制；四份样本头部同族。

### 标准解码器全部失败

| 尝试 | 结果 |
|---|---|
| zlib / gzip / raw-deflate（0–400 偏移逐一试解） | 全部失败（仅 122 B 的偶然短流，与 IEND 边界无关） |
| lz4 frame / zstd / brotli | 全部失败 |
| PIL 直接打开（任意 `FF D8` 起点、整文件） | 全部失败 |
| FlatBuffer 根表扫描（全偏移、vtable 一致性校验） | 0 个候选 |

结论：容器内确实嵌有**真实 PNG 块尾与 JPEG Huffman 表原文**（不是巧合：7 处 `IEND` 后均紧跟 `AE426082`），但整体比特流不能被任何标准解码器还原；判为**自有封装容器**（图像块 + 元数据同包），`fbs` 只是扩展名沿用。

## 3. 结论与边界

1. 离线可确定：解码入口在 `FbsAIGCResponseHandlerBase::handleResponseParse` → 子类虚方法 `[+0x68]`，下载链路在 `AiGenerateTaskPrivate::downloadFinished`；客户端确有 `fbs_zip_size/fbs_unzip_size/fbs_data_pars_ms` 指标，说明存在一次“解压 + 解析”步骤。
2. 离线不可确定：具体压缩/编码算法与密钥。所有公开编解码器均试过，`.fbs` 头部 24 B 与 PNG/JPEG 片段之间不存在可推导的固定密钥流；算法位于上述子类实现中，未继续做逐指令还原（成本高、收益低）。
3. 下一步（运行期，成本一次云端生成）：在 `handleResponseParse` 入口与 `[+0x68]` 虚调用点下钩，dump 入参缓冲区与返回后的解码结果；或在 `downloadFinished` 后 dump `m_finishedResponse` 的字节字段。此为 95% 口径外的可选深化项，不影响 Q5 云端链路结论。

置信度：入口与容器结构＝高；编码算法＝未解（有边界结论）。

## 4. 运行期新样本（2026-11-06 · 春日樱花）

实机单次生成（task `d7b2c811-c3d9-403d-aba4-1518beaa960c`）同时取得**请求体与响应体**，产物在 `exports/p3-aigc-shot/artifacts/`。

| 样本 | 大小 | 24 B 头 | 观察 |
|---|---|---|---|
| `part_file.bin`（`multipart` 中 `name="file"; filename="req"`） | 414,384 | `)4352bif-4752bkf3435"bcf` | 字节熵 7.95；非明文 JSON；请求容器与响应容器**头不同、同族高熵** |
| `fbs_…1577631.fbs`（`_spring_cherry_blossom_weather_1_res.fbs`） | 1,293,665 | `.8e232ed:8o2'2ud78a292ed` | 22 处字面 `00000000 49454E44 AE426082` 哨兵；`IHDR`=0、PNG 签名=0、`JFIF`=0；字节熵 7.94 |

新增判据：

1. **固定编码/固定密钥流**：两条记录各自尾部前 48 B 密文完全相同（偏移 465,985 与 606,667），说明同一文件内不存在逐记录随机盐；熵接近 8 位是加密特征而非可破解的简单替换。
2. **请求也走同一封装族**：AIGC 的 `multipart` 只有一个 `file` 部件，内容是“24 B 头 + 高熵载荷”，因此协议层看不到 `contentType`/`layerType` 等明文字段；这些字段只在客户端内存/日志侧出现。
3. 已追加否证：RC4（24 B 头为密钥）、头字节重复密钥 XOR、单字节 XOR 均不成立；此前的 zlib/lz4/zstd/brotli/FlatBuffers 否证继续有效。
4. 结论不变：`.fbs` 解码需在 `FbsAIGCResponseHandlerBase` 子类实现内做运行期插桩（VMProtect 遮蔽导入表，静态不可命名）；已挂 `qUncompress`/`QImage::fromData` 外部导出在本样本中零命中，说明解码不经由这些 Qt 公开导出。

## 5. 本地预览容器 `FXIP`（同族判据 · 2026-11-06 复核）

应用后的结果在工程内**只以 `FXIP` 容器落盘**，没有任何明文图像中间产物。样本已复制到 `exports/p3-fxip/`（`fxip_375.bin`、`fxip_3000_2040.bin`、`fxip_3000_2105.bin`）。

### 5.1 头部字段（32 B，两档尺寸一致）

| 偏移 | 长度 | `_3000` | `_375` | 说明 |
|---|---|---|---|---|
| 0x00 | 4 | `FXIP` | `FXIP` | 魔数 |
| 0x04 | 4 | 1 | 1 | 版本 |
| 0x08 | 8 | 813,352 | 31,434 | 与偏移 0x18 满足 `f08 = 2 * f18 − 80`（两档均成立） |
| 0x10 | 8 | `25 23 22 84 e4 9c f2 cb` | 同左 | **跨文件固定**，非每文件盐 |
| 0x18 | 8 | 406,716 | 15,757 | 见上式的另一半 |

载荷（32 B 头之后）长度：`_3000` = 816,120，`_375` = 31,910，**均不被 16 整除** ⇒ 不是「整文件 AES-CBC + 填充」的形态（可能是流式/CTR 类封装）。

### 5.2 同明文不同密文

同一张创意图两次落盘（20:40 与 21:05，字节数完全相同）：

| 文件 | SHA-256 |
|---|---|
| `fxip_3000_2040.bin` | `E89C9DCBB3EE8DAC2754179302080D4CDCF62825ADE60E0DF8647863F5CCF166` |
| `fxip_3000_2105.bin` | `CBEC7193E47224BA77C251EF45C71C2CC5BD7DA4342E53F595852D956F66BCE3` |

⇒ 虽然 0x10 处 8 B 常量固定，密文仍随文件变化，存在每文件 nonce/IV 或明文本身不同（第二次是「保存至精修」后重新渲染）。**不能用固定密钥流假设做已知明文攻击。**

### 5.3 加密原语否证（运行期，零额度）

对 `pixcake.exe`(37412) 挂 `scripts/p3_crypt_probe.py`：`bcrypt!BCryptDecrypt/BCryptEncrypt/BCryptGenerateSymmetricKey/BCryptImportKey`、`libcrypto-1_1-x64!EVP_DecryptInit_ex/EVP_CipherInit_ex/EVP_DecryptUpdate/AES_set_decrypt_key/AES_cbc_encrypt`。在「切模式→保存→重新落盘 FXIP」全过程采集（产物 `exports/p3-crypt/`）：

| 观测 | 结果 |
|---|---|
| `bcrypt` 系命中 | **0** |
| ≥100 KB 的解密输入/输出缓冲 | **0**（全部命中 ≤16 KB） |
| 命中的 `EVP_*` 性质 | 均为 libssl 的 TLS 记录（`len` 4–16 KB，间隔成对出现），与 FXIP 无关 |
| 进程模块 | worker 三个进程均**无** `libcrypto`，只有 `bcrypt`；主进程的 `libcrypto` 仅服务 TLS |

结论：`FXIP`/`.fbs` 的解密**不经过** Windows CNG，也不经过 OpenSSL 公开 API，属于应用自研密码实现，且落在 VMProtect 保护的内部代码里。结合 §3、§4，本轮零额度手段（XOR/流密钥猜测/解压器/CNG/OpenSSL/GL 纹理）全部无法还原明文；要拿到解码算法只能在 `pix-worker` 内部函数做插桩（需先解决 VMProtect），属于工程成本极高、且不影响现有 A- 结论的可选项。

### 5.5 静态结构复核（2026-11-06 二轮，重要修正）

用「魔数立即数」定位成功：`FXIP` 不是字符串引用，而是 **imm32 `0x50495846`**（`46 58 49 50`）。`pix-worker.exe` 中命中 3 处 `.text`，据此还原出整套容器读写函数：

| RVA（pix-worker.exe） | 函数 | 语义（由指令序列确认） |
|---|---|---|
| `0x100d200` | `IsFxip(buf, &size)` | 要求 `size ≥ 0x28`；解析头：magic dword、ver word(@+4)、word(@+6)、u64(@+8)、u64(@+0x10)、u64(@+0x18)、dword(@+0x20)、dword(@+0x28) 后返回 bool |
| `0x100f0d0` | `readU64(buf, &offset, out)` | 定长 8 B 读取，`offset += 8`（不是 varint） |
| `0x100d450` | 取整包字节 | 头校验通过后 `alloc + memcpy` 复制整个缓冲 |
| `0x100e120` | **容器写入器** | 依次 append：magic(u32)、`1/0/0/0`、u64 数据长度、u64 cookie、u64(`数据长度/2 + 40`)、u32 `12·n`、u32 `0`，随后 append n 条 **12 B region**（`{u32,u32,u16,u16}`） |

调用点：`0x100d200` 有 16 处调用；`0x100d450` 3 处（RVA `0x23cbfb7` / `0x23cd1cb` / `0x54567ca`）。

由此得到**修正后的载荷布局**（三个样本全部精确成立，误差 0）：

```
0x00 40B  头部：FXIP(u32) | ver=1(u16)+0(u16) | f08=载荷字节数(u64) | cookie(u64) | f24(u64) | T=12·n(u32) | 0(u32)
0x28       half1 = f08//2 字节
0x28+half1 region 表 = T = 12·n 字节（n 条 12 B，{u32,u32,u16,u16}）
其後        half2 = f08 - half1 字节（f08 为奇数时比 half1 多 1 字节）
总大小 = 0x28 + f08 + 12·n，且 n = (f08 >> 12) + 32
```

> region 表位于**中点**（`f24 = 0x28 + f08//2`），写入器 `0x100e120` 会用 `memmove` 把 half2 后移 `12·n` 字节腾位。工作区 102 个 FXIP 中有 40+ 个 `f08` 为奇数，必须按 `half2 = f08 - half1` 取第二段，否则末字节丢失。

校验：`_375` = `40 + 31434 + 12×39 = 31942`（与文件大小精确一致）；`_3000` = `40 + 813352 + 12×230 = 816152`（精确一致）。两样本 `0x28 + f08/2 = f24` 亦精确成立；`n = (f08>>12)+32` 由 native 函数 `0x100d940` 证实——该函数返回 `0x28 + size + 12·(size>>12 + 32)`，对两样本逐字节吻合。

⚠ 由此**修正 §5.3 的表述**：`0x10` 处的 8 B 不是每文件 salt，而是**密钥/类别 ID**（写容器时由调用方作为参数传入）。实测两种取值：

| 取值 | 原始字节 | 文件数 | 类别 | 解码器 `0x100e5b0` |
|---|---|---|---|---|
| `0xcbf29ce484222325` | `25 23 22 84 e4 9c f2 cb` | 90 | 图像载荷（JPEG） | 接受，全部解出 |
| `0xba106a4cafdb7080` | `80 70 db af 4c 6a 10 ba` | 12 | CameraLook 配置 / `.cube` LUT | 一律返回 false |

该值决定密钥流类别（见 §5.5b）。用 `0xba…` 构造的合成探针会被 `0x100e5b0` 直接拒绝（`ok=0, outLen=0`），只有 `0xcbf2…` 类探针能取到密钥流。

### 5.5b 解码算法（已完全还原 · 2026-11-06 三轮）

关键事实：载荷不是未知压缩码流，而是「**内层明文（JPEG 字节流）→ 分段重排 `q` + 固定密钥流 XOR**」：

```
明文[i] = 载荷[q[i]] ^ K[i]      (0 ≤ i < L, L = f08)
```

- **K 是固定密钥流**：与长度无关；`_375`(L=31434) 与 `_3000`(L=813352) 的 K 前缀逐字节一致，跨进程、跨运行完全确定（开头为 `40 dc cb 40 fd ac c2 fe` 的重复图案）。
- **q 由 region 表完全确定**（2026-11-07 闭合）：region 表就是一组**块交换指令**，逆序执行即可由恒等置换得到 q：

  ```
  q = arange(f08)
  for i = n-1 downto 0:
      (a, b, c, d) = table[i]          # {u32,u32,u16,u16}
      if c == 0: continue
      swap(q[a*c : a*c+c], q[b*c : b*c+c])
  ```

  即交换起点 = 字段 × c，交换长度 = c；字段 `d` 不参与置换。因为交换自逆，等价于「编码器按 entry 升序对明文做块交换，q 是其逆置换」。全部真实表条目均满足 `a*c+c ≤ L`、`b*c+c ≤ L`（375/2040/2105 越界条数 0）。
  - 决定性对照（2026-11-07）：全零 region 表 ⇒ `q = identity`（31434/31434）；仅保留首条 `(62,71,407)` ⇒ 只在 dst 25234..29304 发生变化，且 `62×407=25234`、`71×407=28897`，与上式逐位吻合。
  - 三份样本（375 / 2040 / 2105）均 100% 复现 q，解出合法 JPEG；同长度不同 region 表的 2040 vs 2105 用各自 q 才成立。
  - 已在全部样本上验证 `J[i] == P[q[i]] ^ K[i]` 逐字节成立。
- 解码器 `0x100e5b0` 是 VMProtect 入口（`0x100e5e3: jmp 0xd3eb419`，函数头仍是原生 prologue），签名 `bool f(buf, &len, tag)`，**原地**把 FXIP 变成内层明文并把 `*len` 从 `0x28+f08+12n` 改为 `f08`；调用点在 `0x5989de`（`IsFxip` 判定命中后）。返回 `false` 表示该 FXIP 的类别 ID 不受支持（实测 12 个 `0xba…` 类为 CameraLook 配置/`.cube` LUT 资产）。
- 同族 native 函数 `0x100f9d0`（非 FXIP 分支）做的是「去 12 字节尾标记 `*xit%(*g*1$0` + 固定 XOR `0xcbadcdec` 前 100 字节」，佐证该族解码器都是原地变换。

验证（RVA 直调，spawn 注入 `pix-worker`，零额度、不导出、不上传）：

| 样本 | L | 输出 |
|---|---|---|
| `fxip_375.bin` | 31434 | `ff d8 ff e0 … ff d9`，PIL 解出 **250×375 RGB**（`exports/p3-fxip/decoded_375.png`） |
| `fxip_3000_2040.bin` | 813352 | `ff d8 ff e0 … ff d9`，PIL 解出 **2000×3000 RGB**（`exports/p3-fxip/decoded_3000.png`） |
| `fxip_3000_2105.bin` | 813352（同长、region 表不同） | 需用其**自身** q；解出 **2000×3000 RGB**（`exports/p3-fxip/chk2105_qA.png`） |

且 `J[i] == P[q[i]] ^ K[i]` 对全部字节成立（31434/31434、813352/813352）。⇒ 载荷本质是**被重排并异或的 JPEG**，不是私有图像编码器。

**全量批处理（2026-11-06 四轮）**：`scripts/p1_fxip_batch.py` 在单个 `pix-worker` 内用 `rpc.exports` 顺序直调 `0x100e5b0`，一次会话解出工作区全部图像型 FXIP：

| 结果 | 数量 | 说明 |
|---|---|---|
| 成功 | **90** | 全部为合法 JPEG（`ff d8 … ff d9`），19 种分辨率（3000×2000 / 2000×3000 / 375×250 / 250×375 / 2048×1365 / 1920×1440 / 1280×1920 / 1000×667 / 667×1000 …），产物 `exports/p3-fxip-batch/images/` |
| 返回 false | 12 | 4 个 CameraLook 配置（`.repx`/`config.json`）+ 8 个 `.cube` 3D LUT（f08 393290–970415）⇒ 类别 ID 为 `0xba106a4cafdb7080`，`0x100e5b0` 按设计拒绝 |

### 5.5c 取证与离线解码方法（可复现）

1. **完全离线（推荐，`scripts/fxip_offline.py` + `scripts/fxip_k.bin`）**：无需 PixCake / Frida。`python fxip_offline.py <文件或目录> -o <输出目录>`；密钥流 `fxip_k.bin` 长 2,100,000 B（由 2.1 MB 全零探针取得），覆盖工作区最大 `f08 = 1,987,777`。实测：375 / 2040 / 2105 三份样本与运行期产物**逐字节一致**；工作区 90 个图像型 FXIP 离线解码结果与 `exports/p3-fxip-batch` 运行期产物 **90/90 md5 全等**。
2. `scripts/p1_fxip_batch.py`：spawn `pixcake.exe` → 轮询 attach 首个 `pix-worker.exe` → `rpc.exports.decode(bytes)` **同步直调 `0x100e5b0`**，逐文件返回明文（无需 UI 触发、不触发导出/上传）。用于取参考产物或取新类别密钥流。
3. 单样本直调：`scripts/p1_fxip_call.py`，同法用 `NativeFunction` 调用，配合 `--sample` 可一次投递多个样本。
4. 旧法（需预先取得该文件的 `q`）：`scripts/fxip_decode.py`；探针构造：沿用目标文件的头与 region 表，只替换载荷：全零 ⇒ 得 `K`；`ident_k`（`payload[i] = (i >> 8k) & 0xff`，k=0,1,2）⇒ `q[i] = Σ_k ((ident_k[i] ^ K[i]) << 8k)`。

**边界**：

1. 图像型（类别 ID `0xcbf29ce484222325`）**已完全离线**：q 由 region 表按 §5.5b 的块交换规则算出，K 为固定密钥流，无需 VM。
2. 配置型（类别 ID `0xba106a4cafdb7080`，12 个：`.repx` / `config.json` / `.cube`）密钥流与图像类不同，且 `0x100e5b0` 拒绝该类别探针 ⇒ 目前无离线解；其解密路径不在该函数内。
3. 云端 `.fbs` 本体（1,293,665 B）仍未解（A− 子项，见 §5.2）。

### 5.6 运行期插桩的风险（实测）

- Frida 注入 `pixcake.exe` / `pix-worker.exe` 时出现 `frida-helper: Unable to allocate target memory (gum-error-quark, 0)`，注入线程未返回，**目标进程随即退出**；两次实例均因此丢失（非应用自身崩溃，无 `.dmp`）。
- 结论：对该目标只能用 **spawn 早期注入**（进程刚起、工作集小、未加载 2.4 GB 资源时）。`enable_child_gating` 不存在、`enable_spawn_gating` 在本 OS 不可用，唯一可行流程是 `device.spawn([exe])` + 每 0.25 s `enumerate_processes()` 轮询新出现的 `pix-worker.exe` 后**立即 attach**；attach 已运行的现成实例必失败。
- 已验证：该流程能稳定拿到 3 个 worker 并在其内 `NativeFunction` 直调解码器（见 §5.5c），全程未触发导出/上传。

### 5.7 附带发现

- `c_p_f_e/pre_cover_effect_backup_sub_*.jpg`（1.19/1.24 MB）扩展名是 `.jpg`，内容仍是 `FXIP`，不存在任何明文 JPEG 备份。
- `rawOrignCache/aic`、`ars19/ba_cp` 是另一种容器：头 `ee b6 10 00 00 00` + ASCII hex 串 + `02 28`（如 `ee b6 10 00 00 00 64 30 36 37 37 65 36 31 66 38 28`），熵 7.7–7.9，同样是自有编码。
- GL 路径否证：`opengl32!glTexImage2D/glTexSubImage2D` 只捕获到 512×512 RGB 界面纹理；`nvoglv64.dll` **不导出任何** `glTex*` 名字，`wglGetProcAddress` 在无当前上下文的 Frida 线程返回 NULL ⇒ 驱动级纹理函数指针无法按名字挂钩，画布全图纹理不可由此采集（产物 `exports/p3-aigc-gl2/`）。

### 5.8 函数归属与相邻容器链（补齐）

| RVA（pix-worker） | 性质 | 结论 |
|---|---|---|
| `0x100d200` | native | `IsFxip(buf,&size)` |
| `0x100d450` | native 入口 | `EnsureFxip`：已是 FXIP 则整包复制，否则调 `0x100d550` |
| `0x100d550` | **VM thunk**：`jmp 0xd3a2ee8`（`.iVD0`） | FXIP 编码器被虚拟化 |
| `0x100d9e0` | **VM thunk**：`jmp 0xd3fbc27` | 加密原语（`PixMemoryEncryptInplace`）被虚拟化 |
| `0x100e5b0` | **VM thunk**：`jmp 0xd3eb419` | FXIP 解码器被虚拟化 |
| `0x100d940` | native | 尺寸计算 `0x28 + size + 12·(size>>12 + 32)` |
| `0x100e120` | native | 容器写入器（头 + region 表 + `memmove` 后移 half2） |
| `0x5989de` | native 调用点 | 读盘后 `IsFxip` → `0x100e5b0`（FXIP）/ `0x100f9d0`（非 FXIP 去混淆） |

交叉引用确认内层关系：`0x23cbe70`（“tsq save”，写 `TSQI`/`TSQX`）调用 `EnsureFxip`（`0x23cbfb7`）；`0x23ca430`（“tsq load”，日志 `tsq load: missing qoir payload`）调用 `IsFxip`（`0x23ca848`/`0x23cac4d`）⇒ **TSQ 字节由 FXIP 包装落盘**。

应用自有容器：`CraftCacheUtils::SaveBinaryImageToMemory`（`0x1814ae0`）→ `0x3b4650(…,"tsq")` 编码 → 组 “PIXCAKE” 头（7 B magic + fmt/宽/高 + 4 字段，载荷在 `+0x27`）→ `0x100d9e0`（`PixMemoryEncryptInplace`）。

内嵌开源编解码器：worker `.rdata` 含 `nigeltao/qoir` 全套错误串（`#qoir/lz4: dst is too short`、`#qoir: unsupported metadata size`、`unsupported pixfmt`、`unsupported tile format`、`main: inconsistent qoir_decode_result.owned_memory field`），函数簇聚合在 `0x23c83b0` / `0x23c5810` / `0x23c4aa0` / `0x23c3d40` / `0x23ca430` 一带 ⇒ TSQ 内部承载 QOIR 载荷。
