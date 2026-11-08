// P4-2：仅在外部 OpenSSL DLL 上关闭证书校验（不触碰 pixcake.exe 内部地址，避免 VMProtect 完整性检测）
// 用法：frida -p <pixcake pid> -s p4_unpin.js --runtime=v8
'use strict';

const SSL = ['libssl-1_1-x64.dll', 'libssl-3-x64.dll', 'libssl-1_1.dll'];
const CRYPTO = ['libcrypto-1_1-x64.dll', 'libcrypto-3-x64.dll'];

function log(s) { console.log('[p4-unpin] ' + s); }

function hookExport(mods, name, impl) {
    for (const m of mods) {
        const addr = Module.findExportByName(m, name);
        if (!addr) continue;
        try {
            Interceptor.replace(addr, impl(addr));
            log('hooked ' + m + '!' + name);
            return true;
        } catch (e) {
            log('hook fail ' + m + '!' + name + ' ' + e);
        }
    }
    return false;
}

function install() {
    let done = 0;

    // 1) 链校验直接返回成功
    done += hookExport(SSL, 'X509_verify_cert', (addr) => new NativeCallback(function (ctx) {
        return 1;
    }, 'int', ['pointer'])) ? 1 : 0);

    // 2) 握手模式强制 SSL_VERIFY_NONE / 保留原回调
    const setVerify = Module.findExportByName(null, 'SSL_CTX_set_verify');
    if (setVerify) {
        const orig = new NativeFunction(setVerify, 'void', ['pointer', 'int', 'pointer']);
        Interceptor.replace(setVerify, new NativeCallback(function (ctx, mode, cb) {
            orig(ctx, 0, cb);
        }, 'void', ['pointer', 'int', 'pointer']));
        log('hooked SSL_CTX_set_verify -> VERIFY_NONE');
        done++;
    }

    // 3) 结果与错误码恒为 0
    const gvr = Module.findExportByName(null, 'SSL_get_verify_result');
    if (gvr) {
        Interceptor.replace(gvr, new NativeCallback(function (ssl) { return 0; }, 'long', ['pointer']));
        log('hooked SSL_get_verify_result -> 0');
        done++;
    }
    const gec = Module.findExportByName(null, 'X509_STORE_CTX_get_error');
    if (gec) {
        Interceptor.replace(gec, new NativeCallback(function (ctx) { return 0; }, 'int', ['pointer']));
        log('hooked X509_STORE_CTX_get_error -> 0');
        done++;
    }

    // 4) Qt/libcurl 侧的自校验入口
    const qn = Module.findExportByName(null, '_ZN10QSslSocket16defaultCaCertificatesEv');
    if (qn) log('found QSslSocket::defaultCaCertificates');
    log('install done, hooks=' + done);
    return done;
}

if (!install()) {
    const iv = setInterval(function () {
        if (install()) clearInterval(iv);
    }, 200);
    setTimeout(function () { clearInterval(iv); log('give up waiting ssl module'); }, 20000);
}
log('loaded ' + Process.arch + ' pid=' + Process.id);
