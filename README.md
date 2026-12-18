# ORCA-Agent

AI agent at your terminal — **Orca Agent**, AI coding agent yang
dibuat khusus untuk berjalan native di **Termux** (Android),
sekelas Claude Code dan Aider, memakai API key sendiri yang
kompatibel dengan OpenAI.

```
                             .:
                             #@%+
                             =@@@%.
                             .@@@@@.
                              %@@@@@.
                              %@@@@@#
                              @@@@@@@*
                             :@@@@@@@@*.
                             *@@@@@@@@@@%#####**++=-:.
                        .-+#@@@@@@@@@@@@@@@@@@@@@@@@@@@#+-.
                    .-*%@@@@@@@@@@@@@@@@@@@@@@%.    .-*@@@@*:
                 :+#@@@@@@@@@@@@@@@@@@@@@@@@@@@+-:....=@@@@@@+.
              .=%@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@*
            :*@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@*
          :#@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@%*=-:.    :=*:
        .*@@@@@@@@@%#*+=====+**#%@@@@@@@@@%%#+=:.       .-=-:
       -@@@@@@@#+:.                               .:--=--.
      +@@@@@@#=-------------------:::....::::------::.
    -#@@@@%*-..                 ...:::::::::...
   +@@@@+:
  =@@@+
  %@%.
  @*
  .
```

> **Status saat ini: UI prototype v0.3-ui.** Tampilan terminalnya
> sudah jadi dan bisa dicoba (logo ASCII/blok berwarna, menu
> perintah `/`, mode plan/build, prompt izin edit, token
> real-time, layout responsif). Mesin AI dan `orca-setup` sedang
> dibangun — jawaban di versi ini masih simulasi.

## Cara install

Di Termux:

```bash
pkg update && pkg install git python -y
git clone https://github.com/t72737476-bit/ORCA-Agent.git
cd ORCA-Agent
bash orca.sh
orca
```

Alurnya: **install → `orca-setup` → `orca`**. Setup hanya sekali;
setelah terinstall dan ter-setup, seterusnya cukup jalankan
`orca`. Install/setup ulang hanya kalau mau update atau ganti
API key/model.

Update ke versi terbaru:

```bash
cd ORCA-Agent
git pull
bash orca.sh
```

### Setup API key (segera)

`orca-setup` akan membuka halaman web localhost di browser HP
dengan kolom **API key**, **base URL**, dan **ID model**, tombol
**Detect model** untuk mengambil daftar model dari provider, dan
tombol **Simpan**. Setelah simpan, kembali ke Termux dan jalankan
`orca`. Menjalankan `orca-setup` lagi membuka halaman yang sama
untuk mengedit API key, base URL, dan model.

## Fitur

- **Agent seperti Claude Code** — tool calling: membaca file,
  mencari di proyek, mengedit dengan pratinjau diff, menjalankan
  perintah, dan memeriksa git, dalam satu loop agent.
- **Seperti Aider** — repo map proyek, `/add` untuk melampirkan
  file ke konteks, `/drop` untuk melepasnya, checkpoint sebelum
  edit dan `/undo`, integrasi git (`/diff`, `/commit`).
- **Dua mode** — `/plan` read-only untuk menyusun rencana tanpa
  mengubah apa pun, `/build` untuk eksekusi dengan izinmu.
- **API key sendiri, OpenAI-compatible** — OpenRouter, Groq,
  OpenAI, Gemini, Ollama lokal, atau endpoint custom apa pun.
  Tidak terkunci satu provider.
- **Tool bawaan penghemat token seperti RTK** — output perintah
  dikompres sebelum masuk ke model (filter, grouping, truncation,
  deduplikasi), ditambah `/compact` untuk riwayat panjang.
- **Token real-time** — pemakaian token in/out/total tampil di
  status bar dan berjalan saat jawaban mengalir.
- **Keamanan berlapis** — prompt keamanan tertanam di CLI dan
  dibaca AI di awal setiap chat, ditambah aturan keras di kode:
  izin sebelum edit/perintah berbahaya, daftar perintah
  terlarang, batas folder proyek, sensor rahasia.
- **UI responsif untuk HP** — logo orca berwarna yang mengecil
  mengikuti layar, layout stabil saat font Termux
  diperbesar/diperkecil atau layar diputar, menu `/` yang bisa
  disaring sambil mengetik.
- **Ringan** — satu file Python standard library, tanpa
  `pip install`, tanpa Node, tanpa rootfs Ubuntu.

## Perintah di dalam chat

Ketik `/` untuk membuka menu perintah.

| Perintah | Fungsi |
|---|---|
| `/plan` | mode rencana (read-only) |
| `/build` | mode eksekusi (edit + perintah, dengan izin) |
| `/add <file>` | lampirkan file ke konteks AI |
| `/drop <file>` | lepas lampiran dari konteks |
| `/ls` | file yang ada di konteks |
| `/map` | repo map proyek |
| `/cd <folder>` | pindah folder proyek |
| `/new` | mulai chat baru |
| `/history` | ringkasan riwayat chat |
| `/compact` | rangkum riwayat, hemat token |
| `/save <file.md>` | simpan percakapan ke markdown |
| `/clear` | bersihkan layar |
| `/diff` | perubahan sejak checkpoint |
| `/undo` | kembali ke checkpoint sebelum edit |
| `/commit [pesan]` | commit perubahan ke git |
| `/git <args>` | perintah git apa pun |
| `/model [nama]` | lihat / ganti model |
| `/tokens` | pemakaian token sesi ini |
| `/status` | provider, model, mode, folder, token |
| `/run <perintah>` | jalankan perintah shell, output masuk konteks |
| `/test [perintah]` | jalankan test, AI perbaiki kalau gagal |
| `/tools` | daftar tool agent |
| `/help` | bantuan semua perintah |
| `/exit` | keluar |

## Keunggulan dibanding AI agent lain

| | Orca Agent | Claude Code | Aider | Freebuff |
|---|---|---|---|---|
| Jalan native di Termux (Android) | ✅ dirancang untuk itu | ❌ desktop/server | ⚠️ bisa, tapi berat | ❌ perlu rootfs Ubuntu/proot |
| Provider AI | bebas, semua OpenAI-compatible | Anthropic saja | banyak provider | akun Freebuff |
| Setup | web localhost, sekali isi | login/API key terminal | edit config/env | login akun + iklan |
| Ukuran & dependensi | 1 file Python stdlib | Node.js + paket besar | Python + banyak dependensi | binary + rootfs |
| Penghemat token bawaan | ✅ kompresi output ala RTK | ❌ | ⚠️ repo map saja | ❌ |
| Mode plan/build | ✅ | ✅ | ⚠️ mode ask/architect | ✅ |
| Token real-time di UI | ✅ | ⚠️ | ⚠️ | ⚠️ |
| UI stabil di layar HP kecil | ✅ responsif | ❌ | ⚠️ teks polos | ❌ TUI desktop |
| Bahasa antarmuka | Indonesia | Inggris | Inggris | Inggris |

Intinya: agent lain dibuat untuk desktop lalu dipaksakan ke HP.
Orca dibuat dari awal untuk Termux — ringan, layar kecil tetap
rapi, provider bebas, dan hemat token.

## Roadmap

- [x] UI terminal: logo berwarna, menu `/`, mode plan/build,
      izin edit + diff, token real-time, layout responsif
- [ ] `orca-setup` web localhost (API key, base URL, detect model)
- [ ] Mesin agent: tool calling OpenAI-compatible
- [ ] Tool bawaan: read/list/grep/write/edit/run/git
- [ ] Kompresi output ala RTK + repo map
- [ ] Checkpoint/undo, loop lint/test
- [ ] MCP, skill, plugin (ditunda)

## Lisensi

Belum ditentukan.
