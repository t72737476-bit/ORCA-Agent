"""Daftar perintah / Orca."""

COMMANDS = [
    ("/plan", "mode rencana (read-only)"),
    ("/build", "mode eksekusi (edit + perintah, dengan izin)"),
    ("/add", "lampirkan file ke konteks  ·  /add <file>"),
    ("/drop", "lepas lampiran dari konteks  ·  /drop <file>"),
    ("/ls", "file yang ada di konteks"),
    ("/map", "repo map proyek"),
    ("/cd", "pindah folder proyek  ·  /cd <folder>"),
    ("/new", "mulai chat baru"),
    ("/history", "ringkasan riwayat chat"),
    ("/compact", "rangkum riwayat, hemat token"),
    ("/save", "simpan percakapan  ·  /save <file.md>"),
    ("/clear", "bersihkan layar"),
    ("/diff", "perubahan sejak checkpoint"),
    ("/undo", "kembali ke checkpoint sebelum edit"),
    ("/commit", "commit perubahan ke git  ·  /commit [pesan]"),
    ("/git", "perintah git  ·  /git <args>"),
    ("/model", "lihat / ganti model  ·  /model [nama]"),
    ("/tokens", "pemakaian token sesi ini"),
    ("/status", "provider, model, mode, folder, token"),
    ("/run", "jalankan perintah shell  ·  /run <perintah>"),
    ("/test", "jalankan test, AI perbaiki kalau gagal"),
    ("/tools", "daftar tool agent"),
    ("/help", "bantuan semua perintah"),
    ("/exit", "keluar"),
]

TOOLS_INFO = [
    "read_file    baca isi file",
    "list_files   daftar file (glob)",
    "grep         cari teks di proyek",
    "write_file   buat / timpa file",
    "edit_file    ubah file (search/replace)",
    "run_command  jalankan perintah shell",
    "git_status   keadaan repo",
    "git_diff     diff repo",
]
