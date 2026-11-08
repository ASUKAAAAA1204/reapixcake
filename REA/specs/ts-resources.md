# ts_resources 核查（P2-5）

结论：**安装包与运行期均无 `ts_resources` 目录**，该资源属运行时按需下载，不随客户端分发。

## 检索范围与结果

| 范围 | 结果 |
|---|---|
| `pixcake_2\Resources` 递归（含 `Resources\www`、`translations`） | 无 `ts_resources` |
| 安装根 `pixcake_2` 递归目录名匹配 `ts|resource` | 仅 `Resources`，无 ts_* |
| 运行期 `C:\Users\33671\AppData\Local\PixCake-qt_pro` | 无 |
| 运行期 `C:\Users\33671\AppData\Roaming\PixCake-qt_pro` | 无 |
| 工作区 `.PixCake-qt_pro Workspace\logs` 全文检索 | 无 `ts_resources` 字样 |

证据：`exports/p4-static-endpoints.json`（三处根目录 URL 扫描）、`exports/p4-endpoints.json`（日志域名地图）。

## 对应替代物

运行期下载走向 `download.pixcakeai.com`（日志中出现 25 条路径）：

```
/package/config/invisible_watermark.json
/package/config/client-performance.json
/package/config/cl-client-performance.json
/package/im/customer.js
/package/im/customerView.html
/ui/ailut/NL01.png ...
```

即计划中的 `ts_resources` 实际以 **`/package/*` 增量包**形式下发，客户端按需拉取，不落安装目录。

## Android 对照（P5 补充）

Android 包内确有 `assets/ts_resources/`（1,409 条 / 669 MB），其中 1,381 个数字 ID 与桌面 pixcook 重合，属同一资源 ID 体系的移动端分发形态。详见 `ts-static-usage.md`。
