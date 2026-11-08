# effect.json 双态判定（P2-4）

证据：`scripts/p2_rcc_probe.py` 运行前的字节统计（本文件记录结果），样本：
`Resources/effect/config/AISkinUnify/effect.json` 等。

## 实测

| 项 | 值 |
|---|---|
| `*.json` 总数 | 831（`Resources/effect` 递归） |
| 明文样本 | `config/none-config.json`（64 B，`{\r\n    "AlgoVersion": {` 开头）、`config/none-toning-config.json`（194 B） |
| 加密样本 | 各效果目录下 `effect.json`：103–170 B，**全部字节 ≥ 0x80**，熵约 5.5–6.5 |
| 公共前缀 | 同一族效果共享前缀，例如 `AISkinUnify`/`AIBgInpaint` 前 27 B 完全相同；`AIReshape`/`BeardProtect`/`BgBalance`/`FaceAcne` 共享另一前缀 |
| 公共后缀 | `...ce 88 cb ad 89 ae d9 85` 在多个文件重复出现 |

样本前缀（hex）：

```
AISkinUnify  97c0a7c2ce88cbad89aed9b8cef7a0c1e596a0c1e5c4d6c6e6c4a4c2ce88cbad89aed9858da0c8e9
AIReshape    97c0a7ebccefe8ad8aa8cebf9fef97ebb7c0a7ebcced8db0e1c78debcced8debce88cbad89aed985
```

## 判定

1. **不是** zlib/gzip（无 `78 xx` / `1f 8b` 头）。
2. **不是** UTF-8/GBK/Big5 文本（三种编码均在首字节报非法）。
3. 按 UTF-16LE 读出的码位落在 Hangul/CJK 区，属于**字节级替换/流加密后的巧合**，非真实 Unicode。
4. **高置信**：属于**固定替换或流式加密**（同一明文子串 → 同一密文子串，跨文件可复用 → 更像固定密钥流或固定 S 盒），密钥/算法在 `pix-worker` 内（壳内 `.text` 熵 6.49，主要逻辑未 VM 化）。

## 运行时验证（2026-11-03，Frida + ReadFile 缓冲抓取）

证据：`exports/capture-v2.jsonl`（751 条事件，其中 134 条含前 160 B 十六进制）。

- 读取由 **`pixcake.exe` 主进程**触发，`pix-worker.exe` 不读配置文件。
- 单个 `effect.json` 读取量：110–145 B；例外 `PoseRefine` 12 230 B、`SubPoseRefine` 1 166 B、`HairColorAdjust` 79 005 B。
- 抓到的文件首字节稳定为：

```
97 c0 a7 eb cc ef e8 ad 8a a8 ce bf 9f ef 97 eb
```

  与静态统计的 `AIReshape` 族前缀 `97c0a7eb...` 完全一致，且**不等于 `7b`（`{`）** → **磁盘上的 `effect.json` 确认是密文**，明文只在内存中出现。
- `pixcook` 以 **4096 B** 固定块读取（`off=0, n=4096` 多次），符合分块加密容器，而非整体加载。

## 内存明文（2026-11-03，Frida 内存扫描）

证据：`exports/memscan-hits.jsonl`，`scripts/p2_memscan.py`。

在 `pixcake.exe` 与两个 `pix-worker.exe` 的可读写区均命中明文，说明**解密在两端都会发生**（主进程负责加载，worker 负责执行）。命中样本（ASCII 单字节，非 UTF-16）：

```
{"Crop":{"type":-1,"flip":[1,1],"direction":0,"rotate":0.0,"isAICorrection":0},
 "Version":"4.6.0","AlgoVersion":{"FaceSurgery":"V2"},
 "Params":{"PT_F":[{"pf":90001,"fe":0.0},{"pf":30014,"fe":0.0},{"pf":8,"fe":0.0}, ...]}}
```

另一处命中与当前界面滑杆值直接对应：

```
{"Params":{"PT_F":[{"pf":30014,"fe":0.25},{"pf":30013,"fe":0.31}]},"Temp":{"Crop":...}}
```

结论：
1. 解密后是**标准 UTF-8 JSON**，字段为 `Crop` / `Version` / `AlgoVersion` / `Params.PT_F[{pf,fe}]` / `Temp`，与明文 `none-config.json` 同构。
2. 磁盘密文首字节 `97 c0 a7 eb...`，内存明文首字节 `7b 22 43 72`（`{"Cr`）→ 可用于**已知明文攻击**：keystream = ciphertext XOR plaintext。
3. 字数：`FaceSurgery/V2/effect.json` 磁盘读取 129 700 B，与内存中该 JSON 规模一致，可作为首个对齐样本。

## 已破解：算法与验证（2026-11-03）

### 取证方式（未修改进程代码）

对 `pixcake.exe` 只 Hook `kernel32!CreateFileW` / `ReadFile`（导入表级，安全），识别 `effect.json` 读取后：
1. 在 `ReadFile` 返回处**同步**拷贝缓冲（密文/已解密快照）；
2. 按 0/5/20/60/150/350/700 ms 轮询同一缓冲，抓住**原地解密**后的明文。

脚本：`scripts/p2_poll_capture.py` → `exports/p2-poll-capture.jsonl`。
说明：此前对 `pixcake.exe` 内部地址（`0xb668a0` 等）下 `Interceptor.attach` 会导致进程立即退出（该 exe 带 VMProtect，`vmp=1`），故放弃内部断点方案。

### 明文形态

`effect.json` 解出后即为普通 UTF-8 JSON（CRLF 换行），例如：

```
{
  "Effects": [
    {
      "EffectName": "ClothesCrease",
      "Type": "ClothesCrease"
    }
  ]
}
```

文件尾部固定为：`...}\r\n` + `NUL` + 11 B 签名 `78 69 78 74 25 28 67 2a 41 24 6c`
（磁盘上以明文常量 `2a 78 69 78 74 25 28 67 2a 41 24 6c` 出现在末尾 12 B 中）。

### 算法

对文件前 `n-12` 字节做 **固定 4 字节周期 XOR**：

```
key = [0xEC, 0xCD, 0xAD, 0xCB]
P[i] = C[i] ^ key[i % 4]             # i < n-12
# 由首组明文 "{\r\n " 反推：0x97^0x7B=EC、0xC0^0x0D=CD、0xA7^0x0A=AD、0xEB^0x20=CB
C[n-12:] = 明文常量 2a 78 69 78 74 25 28 67 2a 41 24 6c
```

实测 17 组 (磁盘密文, 内存明文) 的 `C^P` 全部为 `ec cd ad cb` 循环（除末段）。

- 末段例外：正文最后一个**未满 4 字节的分组**不遵循周期规则（不同文件偏差 1–3 字节），
  解密时直接丢弃该残缺分组，再按括号配平补齐 `]`/`}` 即可还原完整 JSON（831/831 全部通过 `json.loads`）。
- 明文长度 = 密文长度（长度保持，尾部为明文签名常量）。

### 产物

- 解密输出：`exports/effect-decrypted/`（831 个 JSON，按原目录结构存放）
- 批处理脚本：`scripts/p2_decrypt_all.py`
- 验收脚本：`scripts/p2_decrypt_verify.py` → `exports/p2-decrypt-verify.txt`（17/17 与内存明文逐字段一致）
- 报告：`exports/p2-decrypt-all.txt`

### 验收统计

| 项 | 值 |
|---|---|
| 总文件 | 831（`config` 769、`configure-t` 60、`template` 2） |
| 成功解析 | 831 / 831 |
| 顶层键 | `Effects` 759、`TrueSight` 64、`Crop/Rotate/Inpaint/...` 2、其余单例 |
| 最大文件 | `config/HairColorAdjust/effect.json` 75 355 B |

大文件示例（`HairColorAdjust`）解出含中文色名与完整 `Params[{pf,fe,ae}]`；
`FaceShaping3D` 解出 `ModelInfo.Path`（`meanshape_v6_fill.bin` / `up_normal.bin` / `up_side.bin`）等模型引用。


