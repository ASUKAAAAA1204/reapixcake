# AIGC 任务创建链路与请求模型（a6）

> 日期：2026-11-06 · 对象：`pixcake.exe` 10.1.0-271 + 运行期 `pixcake-aigc.txt`
> 关联：`exports/p3-cloud-aigc.md`、`exports/p3-aigc-endpoint-ctx.txt`、`exports/p3-aigc-formula.txt`

## 1. 端点清单（静态字符串，file offset）

| 端点 | 偏移 | 用途 |
|---|---|---|
| `/aigc/task/free_generate` | `0x9d0811d` | 免费试用创建任务（静态存在，但本轮免费试用实际未走此端点，见 §4） |
| `/aigc/task/generate` | `0x9d08191` | 计费/常规创建任务 |
| `/aigc/task/batch_generate` | `0x9d08042` | 批量创建 |
| `/aigc/task/status` | `0x9c505f9` | 任务状态轮询 |
| `/aigc/task/free_status` | `0x9c50596` | 免费次数状态 |
| `/aigc/obj/put` | `0x9c2bb60` | 输入对象上传（OSS 直传凭据） |
| `/aigc/task/clean` | Android `v1/api/aigc/task/clean` | 任务清理（双端同源） |

对应业务主机路径前缀为 `/v1/api`（`exports/p4-endpoints.json` 已记录 `generate`×2、`status`×3、`obj/put`×2）。

## 2. 创建链路的客户端侧构造函数（静态）

| 类 / 方法 | 作用 |
|---|---|
| `AIGCGenImageInitCreateWorkflowStep::SetParamInit` | 图像类生成的参数初始化 |
| `GenerativeFillInitCreateWorkflowStep` | 生成式填充（智能消除） |
| `Craft-Workflow-BackgroundOutpaint-SetOssPathAndReqGenerate` | 背景扩图：先落 OSS 路径，再请求生成 |
| `Craft-Workflow-SkyReplace-SetOssPathAndReqGenerate` | 换天空 |
| `AILoseFatProcessor::GetAIGCReqSeed` / `AIFaceRedrawProcessor` / `AISceneSetProcessor` | 人像/场景类种子参数生成 |
| `RelightingSetOssPathAndReqGenerateWorkflowStep::SetRelightingParamInit` | 光影类 |
| `Craft-Workflow-AIRephoto-RequestGenerate` / `buildOldPhotoRestoreParamInit` | 老照片修复 |
| `FormulaWorkflowServerResponseParam::fromJson` / `FormulaWorkflowStepGetter::DoInit` | 配方（formula）工作流响应与步骤装配 |

共同模式：**本地先算参数 → 上传输入对象到 OSS（`ossPath`）→ 携带 `formulaModel` + `ossPath` 请求生成 → 轮询 `status` → 下载结果 `.fbs`**。`ossPath` 为空会在各 Node 阶段直接报错（`CraftBackgroundOutpaintNode-step2 error: ossPath is empty` 等 7 处），可视为请求必填项。

## 3. 请求字段（静态 + 日志）

| 字段 | 来源 | 说明 |
|---|---|---|
| `imageUUID` / `apiParams` | 运行期日志 | 每次任务的输入图标识（32 位 hex） |
| `cakeHash` | 运行期日志 | 16 位 hex，推测为工程/图像内容哈希 |
| `bFreeTrial` | 运行期日志 | 免费试用标记；本轮 `true` 时实际仍请求 `/task/generate` 并附 `is_show_free: true` 头（不再假定必走 `free_generate`） |
| `contentType` | 运行期日志 + 静态 | 工具类型枚举（见表 2） |
| `comfyToolId` | 运行期日志 | 本机 4 次任务均为空串 |
| `formulaModel` | 静态校验字符串 | 配方式工作流的模型/步骤描述 |
| `ossPath` | 静态校验字符串 | 输入对象在 OSS 的键；生成前置条件 |

### 表 2：已观测 contentType

| contentType | 工具 | 平均耗时（`applyAlgorithmAvgDuration`） | 结果文件后缀 |
|---|---|---|---|
| `8` | 智能消除（`common_inpaint`） | 6 s | `..._common_inpaint_1_res.fbs` |
| `1048576` | AI 背景扩图 | 42 s | `..._bg_outpaint_1_res.fbs` |
| `131072` | AI 老照片修复 | 18 s | `..._oldphoto_restore_1_res.fbs` |

## 4. 运行期证据（4 次任务，零导出）

来源：`logs/26_11_06-14_31_42-10.1.0-271/pixcake-aigc.txt`

| 时间 | contentType | taskId | 免费额度 | 结果大小 |
|---|---|---|---|---|
| 16:43:35 | 8 | `fceb3598-…` | 3 用 2 → 余 1 | 1,247,880 B |
| 16:45:31 | 8 | `e044fa79-…` | 3 用 3 → 余 0 | 1,503,656 B |
| 16:59:27 | 1048576 | `eb05d5f8-…` | 3 用 1 → 余 2 | 15,504 B |
| 17:03:24 | 131072 | `de5809d9-…` | 3 用 1 → 余 2 | 1,393,368 B |
| 19:03:04 | 131072 | `9e39501a-7853-4e7d-a175-79d8e45e72dd` | 3 用 2 → 余 1 | 1,470,216 B |

状态响应体（明文 JSON，键名稳定）：

```json
{"err_code":0,"remaining_free_times":N,"status":2,"task_id":"…","trial_updated_at":<ms>}
```

结果 URL 模板（预签名直链，签名已省略）：

```
https://fast.pixcakeai.com/<账号段>/<工程段>/<imageUUID>/<taskId>_<toolSuffix>_res.fbs?Expires=…&OSSAccessKeyId=…&Signature=…
```

`toolSuffix` 与 contentType 一一对应（`common_inpaint` / `bg_outpaint` / `oldphoto_restore`），可作为任务类型的旁路判定。

### 4.1 运行期 HTTP 请求实测（2026-11-06 19:03，attach pid 37412）

复用 `scripts/p4_cert_aigc_probe.py` 的 `SSL_write` 钩子，在 TLS 加密前取得明文 HTTP。触发路径：创意 → 修复 → AI 老照片修复 → 加速生成（输入 `IMG_1852.CR3`）。面板截图：`exports/p3-ui/tabs2.png`。

**请求行与头部（原文，凭证已脱敏）：**

```
POST /v1/api/aigc/task/generate HTTP/1.1
Host: api.pixcakeai.com
Cake-Hash: dc20ba2cbd0947dab4b661d90e6d1d7f
Image-Uuid: 9daff6ee523d31ae1b161c67d0ccf0a5
Req-Version: ars_q19-10.1.0-271
is_show_free: true
Authorization: <JWT>
X-Request-Id: 1793962984336-2b1a5247bc3a48b48df34f2681f948fb-37412
Cake-Version: 10.1.0-271
App-Version: 10.1.0-271
If-Range-Mode: 0
Ts-AppId: 1
Ts-Version: 10.1.0-271
Device-Id: <已脱敏>
X-Request-Timestamp: 1793962981422
track-point: %7B%22app%22%3A%22pixcake%22...%7D
Content-Type: multipart/form-data; boundary=boundary_.oOo._9597f9450e4724e0cff67ac2ea163ca0
MIME-Version: 1.0
Cookie: acw_tc=<已脱敏>
Content-Length: 485896
Connection: Keep-Alive
Accept-Encoding: gzip, deflate
Accept-Language: zh-CN,en,*
User-Agent: Mozilla/5.0
```

**关键结论：**

1. 免费试用（`bFreeTrial=true`）**仍走 `/v1/api/aigc/task/generate`**，通过 `is_show_free: true` 头区分；`/aigc/task/free_generate` 本轮未出现。
2. 报文体为 `multipart/form-data`，`Content-Length=485896`（输入图 + 参数字段），boundary 为随机 `.oOo._<32hex>`。
3. 请求字段的取值与日志侧一一对应：`Image-Uuid` = `apiParams.imageUUID`，`Cake-Hash` = `cakeHash`。
4. 生成完成后客户端立即调用 `POST /v1/api/aigc/task/clean`（`Content-Type: application/json`，`Content-Length: 70`），并下载结果：
   `https://fast.pixcakeai.com/<账号段>/<工程段>/<imageUUID>/<taskId>_oldphoto_restore_1_res.fbs?Expires=..&OSSAccessKeyId=..&Signature=..`，`contentSize=1470216`，下载耗时约 1 s；任务从提交到结果通知约 18.8 s。
5. 同一会话还观测到：`GET /v1/api/app/user/aigc_points`、`POST /v1/api/comfy/aigc/workflows`（空体）、`POST /v1/api/aigc/task/clean`。

原始事件：`exports/p4-flows/cert-aigc-attach.jsonl`（已脱敏）；本轮日志：`logs/26_11_06-18_52_52-10.1.0-271/pixcake-aigc.txt` 第 2–16 行。

## 5. 未闭合项

1. **multipart 字段级请求体未抓取。** 已取得请求行、全部头部（含 `Content-Length` 与 boundary）与日志侧参数，但 485896 B 的多部分正文由多次 `SSL_write` 分片发送，分片文本不命中探针的 `MARKERS`/`/aigc/` 过滤，未落盘。正文为 TLS 前明文，可抓取；复现方式：放宽 `SSL_write` 过滤（保留 `form-data` / `name=` / 可打印分片，跳过二进制大块），再触发一次生成即可。
2. 既有 TLS 层钩子在生成期间 0 命中的问题已定位并解决：改用 `libssl!SSL_write` 并匹配 `/aigc/` 后，成功取得 7 条明文请求（含生成与清理）；`QNetworkAccessManager::post/put` 钩子仍未触发，说明业务请求不经过该封装层。
3. 抓取成本：本轮已消耗 1 次免费试用（老照片修复 3 用 2 → 余 1；背景扩图 2/3、智能消除 0/3）。若需补齐正文，建议用背景扩图（尚余 2 次）再触发 1 次，避免耗尽老照片修复额度。
4. 本轮 attach 会话因同时运行了两个探针，`GET aigc_points` 与 `POST comfy/aigc/workflows` 各有 2 条重复记录，其余请求唯一；不影响字段结论。

置信度：端点/类名/字段名＝高（静态）；contentType 与额度/结果映射＝高（运行期日志）；HTTP 请求行/头部＝高（运行期实测）；multipart 正文字段＝未取得（仅静态推断）。
