# pixcook 容器结构（P2-5）

`Resources\pixcook`，2,060,072,972 B。**不是标准 tar**，而是 tar 风格的自定义打包容器。

## 判定依据

- 文件内含 3123 个 GNU-tar 风格头块（`ustar  \0` 位于头块内 +257），**全部 512 B 对齐**。
- 头块按标准 tar 算法校验**不通过**（stored checksum ≠ 计算值），且 size 字段与物理区间不一致（总 size 9.6 GB > 文件 2.06 GB）。
- 因此标准 `tar`/7z 无法直接解包；按“相邻头块间隔”切分 payload 可得到自洽条目。

## 条目构成

| 类别 | 数量 | 说明 |
|---|---|---|
| 文件条目 | 3012 | 其中 2087 个为 10 位数字 ID 命名的载荷 |
| 目录条目 | 111 | `Configure/`、`glsl/`、`InnerMaterial/` 等 |
| GLSL 着色器 | 907 | `.frag` 508 + `.vert` 399，**明文** |
| 配置 | 7 | `Configure/<效果>/effect.json`，明文 |
| 其他 | — | `InnerMaterial/*.png`、`pro_stand_list.txt`（数字 ID 清单） |

## 头部与加密

- 文件首 100 B 用 `EC CD AD CB` 周期 XOR 可解出 ASCII `"1000357247"`（其后 90 B 全 0），与 `effect.json` 同一密钥族，属容器 ID/签名位。
- 2087 个数字 ID 条目的 payload 为高熵二进制（压缩或加密），**算法未定名**；需结合 `pix-worker` 解包路径确认。
- 文本条目共 820 个 / 1,569,137 B，已导出到 `exports/pixcook-text/`。

## 产物与脚本

- 清单：`exports/pixcook-manifest.json`（条目、头块偏移、类型、文本大小）
- 头块偏移：`exports/pixcook-tar-headers.json`
- 文本导出：`exports/pixcook-text/**`
- 脚本：`scripts/p2_pixcook_scan.py`

## 局限

1. 数字 ID 载荷未解压/解密，无法直接读取模型内容。
2. size/checksum 字段语义与标准 tar 不同，切分依赖头块间隔（相邻头块间数据即 payload）。
3. 单个条目的 payload 精确长度尚未与任何索引表对齐，属下一步逆向 `pix-worker` 的入口。
