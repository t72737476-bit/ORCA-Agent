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

> **Status saat ini: v1.1.0 — versi kompleks + MCP & skill bawaan.** Mesin agent,
> `orca-setup` web localhost, tool bawaan, keamanan berlapis,
> paste multi-baris, dan installer satu perintah sudah jadi.

## Cara install

Di Termux, satu perintah:

```bash
curl -fsSL https://raw.githubusercontent.com/t72737476-bit/ORCA-Agent/main/orca.sh | bash
```

Lalu setup sekali dan jalankan:

```bash
orca-setup
orca
```

Cara lain dari clone:

```bash
pkg update && pkg install git python -y
git clone https://github.com/t72737476-bit/ORCA-Agent.git
cd ORCA-Agent
bash orca.sh
```

Alurnya: **install → `orca-setup` → `orca`**. Setup hanya sekali;
setelah terinstall dan ter-setup, seterusnya cukup jalankan
`orca`. Install/setup ulang hanya kalau mau update atau ganti
API key/model.

Update ke versi terbaru: jalankan lagi perintah curl install di
atas (atau `git pull && bash orca.sh` dari clone). Konfigurasi
API key tidak hilang.

### Setup API key

`orca-setup` membuka halaman web localhost di browser HP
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
- **Paste dan hapus teks di blok pesan** — paste multi-baris
  tidak langsung terkirim, blok pesan membesar mengikuti isi.
  Hapus dengan Backspace/Delete, `Ctrl+W` hapus kata, `Ctrl+U`
  hapus sampai awal, `Ctrl+K` hapus sampai akhir, `Alt+Enter`
  baris baru, Enter kirim. Scroll layar (swipe/panah/PgUp/PgDn)
  menggeser chat, bukan memanggil command lama; history pesan
  dengan `Ctrl+P`/`Ctrl+N`.
- **Code berwarna terpisah dari teks** — blok code berbingkai
  dengan label bahasa dan syntax highlighting (keyword, string,
  komentar, angka, fungsi), inline `code`, **bold**, dan heading
  ikut berwarna, seperti Claude Code.
- **MCP bawaan, dipanggil dengan `@`** — Orca yang menyediakan
  servernya, pengguna tidak menambah server sendiri. Paket ringan
  aktif bawaan: `@fetch` (baca URL), `@search` (cari internet),
  `@memory` (ingat antar sesi), `@time`. Paket lengkap opsional:
  `@docs`, `@sqlite` (read-only), `@thinking`, `@github`.
  Kelola lewat `/mcp`.
- **GitHub dengan izin per tindakan** — hubungkan lewat `/mcp
  github connect`: tombol buat token klasik dengan izin `repo`,
  `workflow`, `delete_repo` sudah tercentang, pengguna hanya
  pencet Generate lalu tempel token. Setiap AI mau memakai
  GitHub, muncul niatnya dan tombol **[ Izinkan ] / [ Tolak ]**;
  hapus repo wajib ketik ulang nama repo. Token hanya di HP.
- **Skill bawaan, dipanggil dengan `@`** — prompt pengetahuan
  tertanam di CLI: `@craft-anything`, `@coding` (selalu aktif),
  `@debugging`, `@android`, `@web`, `@ui`, `@git`, `@testing`,
  `@security`, `@termux`. Hanya dimuat saat dipanggil, hemat
  token. Kelola lewat `/skills`. Contoh:
  `@github @craft-anything pelajari repo ini lalu buat versi kita`.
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
| `/mcp` | MCP bawaan: daftar, on/off, hubungkan GitHub |
| `/skills` | skill bawaan: daftar, on/off |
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
- [x] Paste multi-baris + hapus teks di blok pesan
- [x] `orca-setup` web localhost (API key, base URL, detect model,
      tes koneksi + tool calling)
- [x] Mesin agent: tool calling OpenAI-compatible, streaming
- [x] Tool bawaan: read/list/grep/write/edit/run/git
- [x] Kompresi output ala RTK + repo map
- [x] Checkpoint/undo, `/test` loop perbaikan
- [x] Installer satu perintah `curl ... | bash`
- [ ] Isi prompt keamanan pemilik di `prompts/security.md`
- [x] MCP bawaan (ringan aktif, lengkap opsional) + skill bawaan,
      dipanggil dengan `@`, GitHub izin per tindakan
- [ ] Plugin (ditunda)

## Lisensi

Belum ditentukan.

## Prompt keamanan

Pemilik Orca menulis prompt keamanannya di
[`prompts/security.md`](prompts/security.md). Saat install, isinya
ditanam ke dalam CLI dan dibaca AI di awal setiap chat — bukan
diisi lewat `orca-setup`. Di atasnya ada aturan keras di kode
(`orca_agent/security.py`): sandbox folder proyek, daftar
perintah terlarang, izin untuk tindakan berisiko, dan sensor
rahasia sebelum dikirim ke model.

## Struktur repo

```text
ORCA-Agent/
├── orca.sh               installer (curl | bash / bash orca.sh)
├── orca.py               perintah orca
├── orca_setup.py         perintah orca-setup
├── prompts/security.md   prompt keamanan pemilik
├── orca_agent/           mesin, UI, tool, keamanan, setup web
└── tests/                tes unit + mock provider
```
