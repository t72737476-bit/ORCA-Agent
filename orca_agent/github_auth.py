"""Hubungkan GitHub MCP: halaman localhost untuk token klasik.

Tombol "Buat Token Klasik" membuka GitHub dengan izin repo,
workflow, delete_repo sudah tercentang — pengguna hanya memilih
masa berlaku lalu pencet Generate, salin token, tempel di sini.
Token disimpan hanya di HP (secrets.json 0600).
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .mcp import GITHUB_TOKEN_URL, load_secrets, save_secrets, \
    test_github_token
from .setup_web import open_browser

PAGE = """<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Orca Agent — Hubungkan GitHub</title>
<style>
body{font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3;
margin:0;padding:24px 16px}
.card{max-width:480px;margin:0 auto;background:#161b22;border:1px solid #30363d;
border-radius:16px;padding:24px}
h1{color:#39c5cf;font-size:22px;margin:0 0 4px}
p.sub{color:#8b949e;margin:0 0 20px;font-size:14px;line-height:1.5}
label{display:block;font-size:13px;color:#8b949e;margin:14px 0 6px}
input{width:100%;box-sizing:border-box;background:#0d1117;color:#e6edf3;
border:1px solid #30363d;border-radius:10px;padding:12px;font-size:15px}
button,a.btn{display:block;width:100%;box-sizing:border-box;text-align:center;
padding:13px;border:0;border-radius:10px;font-size:15px;font-weight:600;
margin-top:14px;cursor:pointer;text-decoration:none}
#make{background:#21262d;color:#e6edf3;border:1px solid #30363d}
#save{background:#238636;color:#fff}
#msg{margin-top:14px;font-size:14px;white-space:pre-wrap}
.ok{color:#3fb950}.err{color:#ff7b72}
ol{color:#8b949e;font-size:14px;line-height:1.7;padding-left:20px}
</style></head><body><div class="card">
<h1>🐋 Hubungkan GitHub</h1>
<p class="sub">Untuk MCP GitHub bawaan Orca. Token hanya tersimpan
di HP ini, dan setiap tindakan AI di GitHub tetap meminta izinmu.</p>
<ol>
<li>Pencet tombol di bawah — halaman GitHub terbuka dengan izin
<b>repo</b>, <b>workflow</b>, <b>delete_repo</b> sudah tercentang.</li>
<li>Pilih masa berlaku, pencet <b>Generate token</b>.</li>
<li>Salin tokennya, tempel di bawah, pencet <b>Hubungkan</b>.</li>
</ol>
<a class="btn" id="make" href="__TOKEN_URL__" target="_blank">
Buat Token Klasik di GitHub</a>
<label>Token klasik GitHub</label>
<input id="token" type="password" placeholder="ghp_…" autocomplete="off">
<button id="save">Hubungkan</button>
<div id="msg"></div>
</div><script>
const $=id=>document.getElementById(id);
function msg(t,ok){const m=$('msg');m.textContent=t;m.className=ok?'ok':'err';}
$('save').onclick=async()=>{msg('Mengetes token ke GitHub…',true);
const r=await fetch('/api/connect',{method:'POST',
headers:{'Content-Type':'application/json'},
body:JSON.stringify({token:$('token').value.trim()})});
const d=await r.json();
if(!r.ok){msg(d.error||'Gagal menghubungkan',false);return;}
msg('✅ Terhubung sebagai '+d.user+'\\nKembali ke Termux. '+
'GitHub MCP sudah nyala (@github).',true);};
</script></body></html>"""


def run_github_connect(port: int = 8766, on_done=None) -> str:
    """Jalankan halaman hubungkan di thread; kembalikan URL."""
    server_ref = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/":
                self._json(404, {"error": "tidak ditemukan"})
                return
            body = PAGE.replace("__TOKEN_URL__",
                                GITHUB_TOKEN_URL).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/api/connect":
                self._json(404, {"error": "tidak ditemukan"})
                return
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
            token = (data.get("token") or "").strip()
            if not token:
                self._json(400, {"error": "Token kosong."})
                return
            user, scopes, err = test_github_token(token)
            if err:
                self._json(400, {"error": err})
                return
            secrets = load_secrets()
            secrets["github_token"] = token
            secrets["github_user"] = user
            save_secrets(secrets)
            self._json(200, {"user": user, "scopes": scopes})
            if on_done:
                on_done(user)
            threading.Thread(target=server_ref["server"].shutdown,
                             daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server_ref["server"] = server
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    open_browser(url)
    return url
