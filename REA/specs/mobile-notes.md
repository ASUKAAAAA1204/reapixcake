# Android 端交叉验证笔记（P5）

样本：`D:\programss\REA\像素蛋糕\像素蛋糕.apk`
证据：`exports/p5-apk-scan.json`、`exports/p5-effect-crosscheck.json`、`exports/p5-assets-deep.json`、`exports/p5-ts-probe.json`、`exports/p5-crosscheck.json`
脚本：`scripts/p5_apk_scan.py`、`scripts/p5_effect_crosscheck.py`、`scripts/p5_assets_deep.py`、`scripts/p5_ts_probe.py`、`scripts/p5_crosscheck.py`

## 1. 样本与构成

| 项 | 值 |
|---|---|
| 大小 | 880,075,416 B |
| SHA256 | `61557cd499fad2f84264ad38a9f43c526eccc302cddbdee00f7b395ce53220e5` |
| zip 条目 | 6,724（解压后 1,023,657,409 B） |
| dex | `classes.dex` … `classes8.dex`（8 个，全部可字符串检索） |
| `.so` | 20 个，仅 `arm64-v8a` |
| assets | 2,363 条，其中 `assets/ts_resources` 占 669,281,686 B（74.9% 解压体积） |

最大 native 模块：

| 文件 | 大小 | 判定 |
|---|---|---|
| `lib/arm64-v8a/libPixCookNative.so` | 90,787,280 | 修图引擎（与 Win `pix-worker` 同源，见 §5） |
| `lib/arm64-v8a/libcamerawirelesscontrol.so` | 9,895,408 | 相机无线联机（Sony/Nikon/Canon PTP-IP） |
| `lib/arm64-v8a/libCC0000006AA3B68100031FB3A32FD7B1.so` | — | 加固/风控壳（名称随机化） |
| `lib/arm64-v8a/libmsaoaidsec.so` / `libmsaoaidauth.so` | — | MSA OAID 设备标识 |
| `lib/arm64-v8a/libn.so` | — | 字节跳动广告 SDK |

## 2. 代码面

包名基名 `xiangtian.pixcake`，模块划分：`ui.edit.*`、`ui.export.*`、`ui.camera.*`、`ui.schema.*`、`ui.web.*`、`service.*`、`router.*`、`push.*`、`abtest`、`common.*`。
`assets/router-catalog.json`（956 KB）为路由表，`assets/EffectUIConfig/` 与 `assets/effect/` 为效果配置。

## 3. 域名矩阵（dev/pre/test/prod 四套）

证据：`exports/p5-apk-scan.json` 的 `hosts` 字段（全部命中 `classes5/6/7.dex`）。

| 业务 | 主机系列 |
|---|---|
| 主 API | `api.pixcakeai.com` / `api-{dev,pre,test}.pixcakeai.com` |
| 用户 | `pixuser-api[-env].pixcakeai.com` |
| 短链 | `link-api[-env].pixcakeai.com` |
| 素材/回传 | `ingest-api[-env].pixcakeai.com` |
| 支付 | `pay[-env].pixcakeai.com` |
| 活动/通知 | `activity-api[-env]`、`notification-api[-env]` |
| 下载 | `download[-test].pixcakeai.com`、`res[-test].pixcakeai.com` |
| Web/PC 联动 | `www[-test].pixcakeai.com`、`app.pixcakeai.com`、`pc-test.pixcakeai.com` |
| 风控/实验/监控 | `unleash.pixcakeai.com`、`sentry-m-o566200.pixcakeai.com` |

与桌面端（`exports/endpoints.md`）共用 `api`/`pixuser-api`/`link-api`/`res` 命名，移动端额外有 `pay`、`activity-api`、`ingest-api`、`notification-api`。

## 4. JNI 入口（P5-5）

`libPixCookNative.so` **没有 `Java_*` 导出符号**，`JNI_OnLoad` 存在 → 采用 `RegisterNatives` 动态注册。静态可恢复：

| 指标 | 值 |
|---|---|
| `com/xiangtian/...` 类路径字符串 | 133 |
| `nativeXxx` 方法名 | 437 |
| dynsym 符号 | 569（以 libc/GLES/EGL 导入为主） |

核心 JNI 类（节选）：

```
com/xiangtian/effect/jni/EngineService
com/xiangtian/effect/jni/NativePhotoCraftService
com/xiangtian/effect/jni/NativeRefineService
com/xiangtian/effect/jni/NativeExportService
com/xiangtian/effect/jni/NativeLiquifyTool / NativeMobileLiquifyTool
com/xiangtian/effect/jni/NativeInpaintTool / NativeAIEraserTool
com/xiangtian/effect/jni/NativeBeautyPresetModel / NativePalettePresetModel
com/xiangtian/core/model/jni/ImageUtils / NativeEffectDefaultsParser
com/xiangtian/camerax/jni/NativeCameraEngine / NativeCameraPreview
```

方法名（节选）：`nativeCreate`、`nativeAddEffect`、`nativeApplyTransform`、`nativeCalcPreviewRoi`、`nativeCreateModelFromJson`、`nativeBeginSession`、`nativeConcatJson`、`nativeApplyResultAndSaveForAIGC`。

`libcamerawirelesscontrol.so` 有 36 个 `Java_com_truesight_camerawirelesscontrol_*` 导出（`NativeCameraControl_cameraConnect/getImage/getPropertyValueString/...`、`NativeDiscoverer_*StartDiscover`），为真机联机能力。

## 5. 双端同源证据（P5-6）

| 维度 | 桌面 | Android | 结论 |
|---|---|---|---|
| 效果配置目录 | 112（`exports/effect-decrypted`） | 101（`assets/effect/config`） | 交集 **98**，桌面独有 14（`BgReplace`、`Sky`、`FaceSurgery`、`Filters`、`Makeups` 等），Android 独有 3（`AILiquifyRepairPostProcess`、`AILiquifyRepairLatePostProcess`、`Sticker`） |
| shader 源文件 | 907（pixcook `glsl/**`） | `libPixCookNative.so` 内嵌 599 条 `glsl/...` 路径 | **477 个文件名重合**（如 `glsl/Paint/PaintBase.vert`、`glsl/Normal/BlendWithColor.frag`） |
| 引擎符号 | pixcook `PixCookEngine::ReleaseEngine`、`Pix.RefineCPU` | `libPixCookNative.so` 同名工程符号与 `glsl/` 路径 | 同一 PixCook 引擎代码库，Android 为其 arm64 移植 |
| 资源 ID | pixcook 2,087 个数字 ID | `assets/ts_resources` 1,403 个数字 ID | **1,381 重合**（详见 `specs/ts-static-usage.md`） |

## 6. effect.json 双端差异（P5 交叉验证核心）

| 项 | 桌面 | Android |
|---|---|---|
| 文件数 | 831 | 272 |
| 落盘状态 | **加密**（4 字节周期 XOR `EC CD AD CB`，见 `specs/effect-json.md`） | **全部明文**（272/272 直接 `json.loads`） |
| 顶层键 | `Effects` 759 / `TrueSight` 64 / 其他 | `params`（AIEffect 102–105、202）、`Effects`（含 `EffectName` 的相机/皮肤配置） |

结论：**算法与数据结构同源，静态保护策略不同**。Android 把 `effect.json` 以明文放进 assets，说明该文件的加密只是 Windows 端的落盘保护（或 Windows 侧沿用旧格式），不是跨端必需的格式约束；桌面端解密器（`scripts/p2_decrypt_all.py`）可直接作为 Android 明文结构参考。

## 7. 证书与固定（P5-4 现状）

`assets/com.xiangtian.pixcake.cert.pem`（2,004 B）实际为 **MSA OAID SDK 签名证书**：

```
subject: CN=com.bun.miitmdid.sign, OU=OAID_SDK, O=MSA, L=Beijing, C=CN
issuer : 同族自签（MIIFmzCCA4OgAwIBAgIDAaWR...）
有效期 : 2026-10-09 ~ 2027-10-10
```

因此该文件**不是** HTTPS 证书固定证书，计划中“cert.pem 提示证书固定”的判断需修正为“OAID 设备标识 SDK 证书”。2026-11-05 全量 smali（`exports/apk/decode-src`，8 dex）核验结果：

1. `network_security_config.xml` 已导出：`pixcakeai.com` 等 20 余域为 `cleartextTrafficPermitted=true`，**无 `<pin-set>`**。
2. `CertificatePinner` 仅存在于混淆后的 OkHttp 内部（`smali_classes7\wl\e*.smali`），唯一调用点为 `cm\q.smali` 的 `RealConnection.connectTls` 标准校验路径；APP 主包与业务网络层（`PXApi`、`FallbackDns`、`AIToolboxOssClient`、`JiraNetworkService`、`UnleashClient`）无自定义 pin 集。
3. `cert.pem` 仅被 `OaidHelper.smali` 引用并传给 `MdidSdkHelper;->InitCert`，与业务 TLS 无关。
4. `checkServerTrusted` 仅出现在第三方 SDK（华为 HMS/AGC、OkHttp 平台链清理器、七鱼等）。

结论：移动端 **无 APP 代码层 TLS 固定**（静态已证）；抓包与动态分析的障碍是 anti-VM/anti-debug（5 dex + `libturingad.so`）与 Virbox 完整性校验。另有 `FallbackDns` 明文 HTTP 服务发现（`http://34.120.2.65`、`http://47.83.152.224` 的 `/prod|pre|test|dev/res/query`），解析失败时绕过系统 DNS 与系统代理。详见 `exports/apk/manifest.md` §3/§5。

## 8. 覆盖缺口

1. ~~`AndroidManifest.xml` 组件/权限未反编译~~ 已完成：`exports/apk/decode/AndroidManifest.xml`、`exports/apk/manifest.md`（apktool 3.0.3 + jdk21）。
2. ~~APKiD 壳识别未跑~~ 已完成：DexGuard + anti_vm/anti_debug，`libPixCookNative.so`/`libCC*.so` 为 Virbox，见 `exports/apk/apkid.txt`。
3. 真机 Frida 附加与 `libPixCookNative.so` 动态 JNI 表未采集（无 arm64 真机流程）。
4. `assets/ts_resources` 数字载荷的加密/压缩算法未定名（见 `specs/ts-static-usage.md`）。
