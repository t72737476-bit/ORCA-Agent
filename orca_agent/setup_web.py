"""orca-setup: halaman web localhost untuk API key/base URL/model.

Server hanya bind 127.0.0.1, mati sendiri setelah Simpan berhasil.
Jalankan lagi untuk mengedit (nilai lama terisi, API key termasker).
"""

import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import DEFAULT_BASE_URL, is_configured, load_config, masked_key, \
    save_config
from .provider import ProviderError, list_models, test_connection

PAGE = """<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Orca Agent — Setup</title>
<style>
body{font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3;
margin:0;padding:24px 16px}
.card{max-width:480px;margin:0 auto;background:#161b22;border:1px solid #30363d;
border-radius:16px;padding:24px}
h1{color:#39c5cf;font-size:22px;margin:0 0 4px}
p.sub{color:#8b949e;margin:0 0 20px;font-size:14px}
label{display:block;font-size:13px;color:#8b949e;margin:14px 0 6px}
input,select{width:100%;box-sizing:border-box;background:#0d1117;color:#e6edf3;
border:1px solid #30363d;border-radius:10px;padding:12px;font-size:15px}
button{width:100%;padding:13px;border:0;border-radius:10px;font-size:15px;
font-weight:600;margin-top:14px;cursor:pointer}
#detect{background:#21262d;color:#e6edf3;border:1px solid #30363d}
#save{background:#238636;color:#fff}
#msg{margin-top:14px;font-size:14px;white-space:pre-wrap}
.ok{color:#3fb950}.err{color:#ff7b72}
.flow{color:#8b949e;font-size:13px;margin-top:18px;text-align:center}
</style></head><body><div class="card">
<h1>🐋 Orca Agent</h1>
<p class="sub">Setup API key — hanya tersimpan di HP ini.</p>
<label>API key</label>
<input id="api_key" type="password" placeholder="__KEY_PLACEHOLDER__"
 autocomplete="off">
<label>Base URL</label>
<input id="base_url" value="__BASE_URL__" autocomplete="off">
<label>ID model</label>
<input id="model" value="__MODEL__" autocomplete="off">
<select id="model_list" style="display:none;margin-top:8px"></select>
<button id="detect">Detect model</button>
<button id="save">Simpan</button>
<div id="msg"></div>
<div class="flow">install → orca-setup → orca<br>
Setelah simpan, kembali ke Termux dan jalankan <b>orca</b>.</div>
</div><script>
const $=id=>document.getElementById(id);
function msg(t,ok){const m=$('msg');m.textContent=t;m.className=ok?'ok':'err';}
function payload(){return{api_key:$('api_key').value.trim(),
base_url:$('base_url').value.trim(),model:$('model').value.trim()};}
$('detect').onclick=async()=>{msg('Mengambil daftar model…',true);
const r=await fetch('/api/models',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(payload())});
const d=await r.json();
if(!r.ok){msg(d.error||'Gagal detect model',false);return;}
const sel=$('model_list');sel.innerHTML='';
d.models.forEach(m=>{const o=document.createElement('option');
o.value=o.textContent=m;sel.appendChild(o);});
sel.style.display='block';
if(d.models.length&&!$('model').value)$('model').value=d.models[0];
sel.onchange=()=>$('model').value=sel.value;
msg(d.models.length+' model ditemukan. Pilih dari daftar.',true);};
$('save').onclick=async()=>{msg('Menyimpan dan mengetes koneksi…',true);
const r=await fetch('/api/save',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(payload())});
const d=await r.json();
if(!r.ok){msg(d.error||'Gagal menyimpan',false);return;}
msg('✅ Tersimpan. '+d.detail+'\\nKembali ke Termux, jalankan: orca',true);};
</script></body></html>"""


def make_handler(server_ref):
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

        def _body(self):
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length) or b"{}")

        def _resolve_key(self, data):
            key = (data.get("api_key") or "").strip()
            if not key:
                key = load_config().get("api_key", "")
            return key

        def do_GET(self):
            if self.path != "/":
                self._json(404, {"error": "tidak ditemukan"})
                return
            cfg = load_config()
            page = (PAGE
                    .replace("__KEY_PLACEHOLDER__",
                             masked_key(cfg) or "sk-...")
                    .replace("__BASE_URL__",
                             cfg.get("base_url", DEFAULT_BASE_URL))
                    .replace("__MODEL__", cfg.get("model", "")))
            body = page.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            try:
                data = self._body()
            except ValueError:
                self._json(400, {"error": "data tidak valid"})
                return
            base_url = (data.get("base_url") or DEFAULT_BASE_URL).strip()
            api_key = self._resolve_key(data)
            if self.path == "/api/models":
                if not api_key:
                    self._json(400, {"error": "Isi API key dulu."})
                    return
                try:
                    models = list_models(base_url, api_key)
                except ProviderError as e:
                    self._json(502, {"error": str(e)})
                    return
                self._json(200, {"models": models})
            elif self.path == "/api/save":
                model = (data.get("model") or "").strip()
                if not api_key or not model:
                    self._json(400, {"error": "API key dan ID model wajib diisi."})
                    return
                test = test_connection(base_url, api_key, model)
                if not test["chat_ok"]:
                    self._json(502, {"error": "Tes koneksi gagal: "
                                     + (test["error"] or "model tidak merespons")})
                    return
                save_config({"api_key": api_key, "base_url": base_url,
                             "model": model})
                detail = "Koneksi dan model OK."
                if not test.get("model_found", True):
                    detail += " (model tidak ada di daftar provider, tapi merespons)"
                self._json(200, {"ok": True, "detail": detail})
                threading.Thread(target=server_ref[0].shutdown,
                                 daemon=True).start()
            else:
                self._json(404, {"error": "tidak ditemukan"})

    return Handler


def open_browser(url: str):
    for cmd in (["termux-open-url", url], ["xdg-open", url],
                ["am", "start", "-a", "android.intent.action.VIEW",
                 "-d", url]):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def run_setup(port: int = 8765) -> int:
    server_ref = [None]
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(server_ref))
    server_ref[0] = server
    url = f"http://127.0.0.1:{port}/"
    cfg = load_config()
    print("Orca Agent — setup")
    if is_configured(cfg):
        print(f"Konfigurasi sekarang: model {cfg.get('model')} "
              f"di {cfg.get('base_url')}")
    print(f"Membuka halaman setup: {url}")
    if not open_browser(url):
        print("Buka alamat itu manual di browser HP.")
    print("Isi API key, base URL, ID model, lalu Simpan. "
          "Ctrl+C untuk batal.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSetup dibatalkan.")
        return 130
    print("Setup selesai. Jalankan: orca")
    return 0
