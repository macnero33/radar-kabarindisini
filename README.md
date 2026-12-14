# Radar KabarIndiSini

Dashboard pribadi yang mengumpulkan berita terbaru dari ±36 media subkultur global (dan beberapa media lokal) dalam satu halaman, supaya mencari topik postingan jadi cepat.

## Versi online
Repo ini memakai GitHub Actions + GitHub Pages: berita diambil otomatis 4x sehari (07.00, 12.00, 17.00, 21.00 WIB) dan halamannya dipublikasikan ke GitHub Pages.
Untuk update manual: buka tab **Actions** → **Update Radar** → **Run workflow**.
Mengubah `sources.json` di GitHub (klik ikon pensil) juga otomatis memicu update.

## Cara pakai di Mac (lokal)
1. Klik dua kali **Update Radar.command**. Kalau macOS menolak membukanya: klik kanan, pilih **Open**, lalu **Open** lagi (cukup sekali ini saja).
   Atau lewat Terminal: `python3 radar.py`
2. Halaman `radar.html` akan terbuka di browser.

Tidak perlu install apa pun, cukup Python 3 bawaan Mac.

## Fitur
- **Lagi rame**: nama atau topik yang diberitakan oleh beberapa media berbeda dalam 3 hari terakhir. Ini kandidat terkuat untuk dijadikan postingan. Klik untuk menyaring.
- **Filter**: berdasarkan kategori, rentang waktu (24 jam / 3 hari / semua), sumber, dan pencarian kata.
- **☆ Simpan**: tandai berita calon postingan. Daftarnya tetap ada walaupun radar di-update.
- **Salin brief**: menyalin judul, sumber, link, ringkasan, dan baris "Angle KabarIndiSini:" yang tinggal diisi.

## Menambah atau menghapus sumber
Buka `sources.json`, lalu tambahkan baris seperti ini:
```json
{ "name": "Nama Media", "category": "Musik", "url": "https://contoh.com/feed/" }
```
Kebanyakan situs WordPress punya feed di alamat `namasitus.com/feed/`. Kategori bebas, dan otomatis muncul jadi tombol filter.
Setelah update, sumber yang gagal diambil tercatat di bagian bawah halaman.

## Opsi
- `python3 radar.py --days 3`: hanya menampilkan berita 3 hari terakhir (default: 7 hari).

## ✍️ Draft IG (bantuan copywriting)
Klik **✍️ Draft IG** di berita mana pun untuk membuka panel penulisan:
1. **Bahan berita**: judul, ringkasan, dan berita lain yang membahas subjek yang sama (untuk cek silang).
2. **Jenis konten**: Berita, Rilis baru, Tour/Event, Drop/Kolab, Kabar duka, atau Explainer. Terdeteksi otomatis, bisa diganti. Setiap jenis punya template slide sendiri.
3. **Sebut pembaca**: kalian / lo / kamu.
4. **Pilih hook**: beberapa kalimat pembuka siap pakai. Klik satu dan kalimat itu langsung jadi baris pertama caption.
5. **Teks 5 slide**: kerangka dengan [petunjuk] yang tinggal diisi, plus penghitung kata.
6. **Caption**: struktur Hook → Inti → Konteks → Ajakan → Sumber, ada penghitung karakter dan pratinjau teks yang terlihat sebelum "…more".
7. **Hashtag**: klik untuk memasang atau melepas.

Tombol di bawah panel:
- **✨ Salin prompt AI**: menyalin perintah lengkap (bahan berita, aturan fakta, gaya KabarIndiSini, format slide). Tempel di Claude atau ChatGPT dan kamu dapat copy jadi dalam bahasa Indonesia.
- **Salin teks slide**: untuk ditempel ke Canva atau Figma.
- **Salin caption**: caption plus hashtag.

Draft tersimpan otomatis di browser. Tombolnya berubah jadi "✍️ Lanjut draft" untuk berita yang sudah pernah kamu tulis.

## ☀️ Brief pagi (AI)
Setiap hari, update pertama (jam 07.00 WIB) meminta Claude (model `claude-opus-5-5`) memilih **5 topik terbaik hari ini**. Untuk tiap topik ada alasan kenapa layak diangkat, angle KabarIndiSini, 3 hook, teks 5 slide, caption, dan hashtag. Klik **✍️ Buka draft AI** untuk langsung membukanya di panel Draft IG.
Brief dibuat sekali sehari lalu dipakai ulang di update berikutnya, supaya biaya tetap kecil (perkiraan ±US$0,20 per hari).

**Cara mengaktifkan:**
1. Buat API key di https://console.anthropic.com (menu **API Keys**). Akun Console terpisah dari langganan claude.ai, dan perlu saldo/billing.
2. Di repo GitHub: **Settings → Secrets and variables → Actions → New repository secret**. Isi Name `ANTHROPIC_API_KEY` dan tempel key-nya di Secret.
3. Buka **Actions → Update Radar → Run workflow** untuk langsung membuat brief pertama.

Mau membuat ulang brief di hari yang sama? Saat **Run workflow**, centang **"Buat ulang brief AI hari ini"**.

## 📅 Hari ini dalam sejarah
Album terkenal yang dirilis pada tanggal hari ini (dari Wikidata), plus musisi/seniman yang lahir atau wafat hari ini (dari Wikipedia). Setiap entri punya tombol **✍️ Draft IG** dengan template Throwback.

## 🔥 Filter & prioritas
Di `sources.json` bagian `filters`:
- `hide`: berita yang judulnya mengandung kata ini disembunyikan (diskon, deals, gosip pribadi, dll.).
- `boost`: berita yang mengandung kata ini diberi tanda 🔥 dan muncul di kategori **🔥 Prioritas** (misalnya Indonesia, Jakarta, punk, zine).
