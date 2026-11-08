// P4 运行时明文抓取：Hook libssl 的 SSL_write/SSL_read，按 SNI 归属并脱敏 Authorization
// 不依赖系统代理，不触碰 pixcake.exe 内部地址。
'use strict';

const M = 'libssl-1_1-x64.dll';
let installed = false;

function b2s(buf, len) {
    try {
        const arr = new Uint8Array(buf, 0, len);
        let s = '';
        for (let i = 0; i < len; i++) s += String.fromCharCode(arr[i]);
        return s;
    } catch (e) { return '<bin>'; }
}

function redact(t) {
    return t
        .replace(/(Authorization:\s*)([^\r\n]{6,})/gi, (m, a, v) => a + v.slice(0, 24) + '<REDACTED:' + v.length + '>')
        .replace(/(Cookie:\s*)[^\r\n]+/gi, '$1<REDACTED>')
        .replace(/(eyJ[A-Za-z0-9_-]{6,})[A-Za-z0-9_.-]+/g, '$1<JWT>');
}

function sniOf(ssl) {
    try {
        const f = new NativeFunction(EXPORT('SSL_get_servername'), 'pointer', ['pointer', 'int']);
        const p = f(ssl, 0);
        return p.isNull() ? '-' : Memory.readUtf8String(p);
    } catch (e) { return '-'; }
}

let EXPORT = null;
let n = 0;

function hook(mod) {
    EXPORT = (name) => mod.getExportByName(name);
    const w = mod.getExportByName('SSL_write');
    const wex = mod.getExportByName('SSL_write_ex');
    const r = mod.getExportByName('SSL_read');
    const rex = mod.getExportByName('SSL_read_ex');

    Interceptor.attach(w, {
        onEnter(args) {
            const len = args[2].toInt32();
            if (len < 16 || len > 2_000_000) return;
            const txt = redact(b2s(args[1], Math.min(len, 4096)));
            const head = txt.split('\r\n').slice(0, 12).join(' | ');
            console.log(`[REQ ${sniOf(args[0])}] ${head}`);
        }
    });

    if (wex) {
        Interceptor.attach(wex, {
            onEnter(args) {
                const len = args[3].toInt32();
                if (len < 16 || len > 2_000_000) return;
                const txt = redact(b2s(args[1], Math.min(len, 4096)));
                console.log(`[REQ ${sniOf(args[0])}] ` + txt.split('\r\n').slice(0, 12).join(' | '));
            }
        });
    }

    Interceptor.attach(r, {
        onLeave(ret) {
            const len = ret.toInt32();
            if (len < 16 || len > 2_000_000) return;
            const txt = b2s(this.buf, Math.min(len, 4096));
            const line = txt.split('\r\n')[0];
            if (!line.startsWith('HTTP/') && !/^[\x20-\x7e]{8,}/.test(line)) return;
            const head = txt.split('\r\n').slice(0, 10).join(' | ');
            console.log(`[RES ${sniOf(this.ssl)}] ${head.slice(0, 600)}`);
        },
        onEnter(args) { this.ssl = args[0]; this.buf = args[1]; }
    });

    if (rex) {
        Interceptor.attach(rex, {
            onEnter(args) { this.ssl = args[0]; this.buf = args[1]; },
            onLeave(ret) {
                const len = this.lenPtr ? this.lenPtr.toInt32() : 0;
                if (len < 16) return;
                const txt = b2s(this.buf, Math.min(len, 4096));
                console.log(`[RES ${sniOf(this.ssl)}] ` + txt.split('\r\n').slice(0, 10).join(' | ').slice(0, 600));
            }
        });
    }

    installed = true;
    console.log('[p4-ssl] hooks installed on ' + M);
}

function tryInstall() {
    const mod = Process.findModuleByName(M);
    if (!mod) return false;
    try { hook(mod); return true; } catch (e) { console.log('[p4-ssl] error ' + e); return false; }
}

if (!tryInstall()) {
    const iv = setInterval(() => { if (tryInstall()) clearInterval(iv); }, 200);
    setTimeout(() => { clearInterval(iv); if (!installed) console.log('[p4-ssl] libssl not found'); }, 30000);
}
console.log('[p4-ssl] loaded pid=' + Process.id);
