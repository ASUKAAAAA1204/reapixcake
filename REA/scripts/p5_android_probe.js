// P5 运行期探针（只读）：模块/符号普查 + TLS 信任链观测 + 模型加载符号追踪。
// 用法：frida -U -f com.xiangtian.pixcake -s p5_android_probe.js --runtime=v8
// 或由 p5_android_run.py 驱动，结果走 send() 落 jsonl。
'use strict';

function emit(type, data) {
    send(Object.assign({ type: type, ts: Date.now() }, data || {}));
}

function safe(fn, where) {
    try { return fn(); } catch (e) { emit('error', { where: where, msg: String(e) }); return null; }
}

const KEY_RE = /PixMemory|ModelInfo|LookupModel|Decrypt|LoadModel|AppendModel/i;

function census() {
    const mods = Process.enumerateModules().filter(function (m) {
        return /pixcook|pixcake|xiangtian/i.test(m.name);
    });
    emit('modules', {
        list: mods.map(function (m) {
            return { name: m.name, base: m.base.toString(), size: m.size, path: m.path };
        })
    });

    const m = Process.findModuleByName('libPixCookNative.so');
    if (!m) { emit('native', { error: 'libPixCookNative.so not loaded' }); return; }

    const exps = safe(function () { return m.enumerateExports(); }, 'enumerateExports') || [];
    const syms = safe(function () { return m.enumerateSymbols(); }, 'enumerateSymbols') || [];
    emit('native', {
        base: m.base.toString(),
        size: m.size,
        exports_total: exps.length,
        symbols_total: syms.length,
        exports_key: exps.filter(function (e) { return KEY_RE.test(e.name); })
            .map(function (e) { return { name: e.name, type: e.type, addr: e.address.toString() }; }),
        symbols_key: syms.filter(function (s) { return KEY_RE.test(s.name); })
            .slice(0, 40)
            .map(function (s) { return { name: s.name, addr: s.address.toString() }; })
    });

    // 命中关键符号则挂调用点，判断模型路径是否真的被调用（对应 §4.8 那批 190 条）
    const targets = (syms.length ? syms : exps).filter(function (s) {
        return /LookupModel|LoadModel|AppendModel|ModelInfoList/i.test(s.name);
    }).slice(0, 6);
    targets.forEach(function (s) {
        try {
            Interceptor.attach(s.address, {
                onEnter: function (args) {
                    emit('model-call', { fn: s.name, a0: args[0].toString(), a1: args[1].toString() });
                }
            });
            emit('hooked', { fn: s.name, addr: s.address.toString() });
        } catch (e) {
            emit('error', { where: 'hook:' + s.name, msg: String(e) });
        }
    });
}

function hookTls() {
    if (!Java.available) { emit('java', { available: false }); return; }
    Java.perform(function () {
        emit('java', { available: true, android: Java.androidVersion });

        const SSLContext = safe(function () { return Java.use('javax.net.ssl.SSLContext'); }, 'SSLContext');
        if (SSLContext) {
            try {
                const init = SSLContext.init.overload(
                    'javax.net.ssl.KeyManager[]', 'javax.net.ssl.TrustManager[]', 'java.security.SecureRandom'
                );
                init.implementation = function (km, tm, sr) {
                    const names = tm ? Array.from(tm).map(function (t) {
                        return t ? t.getClass().getName() : 'null';
                    }) : null;
                    emit('ssl-context-init', { trust_managers: names });
                    return init.call(this, km, tm, sr);
                };
                emit('hooked', { fn: 'javax.net.ssl.SSLContext.init' });
            } catch (e) { emit('error', { where: 'SSLContext.init', msg: String(e) }); }
        }

        const pinner = safe(function () { return Java.use('okhttp3.CertificatePinner'); }, 'CertificatePinner');
        if (pinner) {
            try {
                const chk = pinner.check.overload('java.lang.String', 'java.util.List');
                chk.implementation = function (host, pins) {
                    emit('pinner-check', { host: host, pins: String(pins) });
                    return chk.call(this, host, pins);
                };
                emit('hooked', { fn: 'okhttp3.CertificatePinner.check' });
            } catch (e) { emit('error', { where: 'pinner.check', msg: String(e) }); }
        }

        const tmi = safe(function () { return Java.use('com.android.org.conscrypt.TrustManagerImpl'); }, 'TrustManagerImpl');
        if (tmi) {
            try {
                const rec = tmi.checkTrustedRecursive.overload(
                    'java.util.List', 'java.lang.String', 'java.lang.String',
                    'javax.net.ssl.SSLSession', 'boolean', 'byte[]'
                );
                rec.implementation = function (chain, authType, host, sess, clientAuth, ocsp) {
                    emit('trust-check', { host: host, auth: authType, client: clientAuth });
                    return rec.call(this, chain, authType, host, sess, clientAuth, ocsp);
                };
                emit('hooked', { fn: 'TrustManagerImpl.checkTrustedRecursive' });
            } catch (e) { emit('error', { where: 'trustManagerImpl', msg: String(e) }); }
        }
    });
}

setTimeout(function () { census(); hookTls(); }, 0);
