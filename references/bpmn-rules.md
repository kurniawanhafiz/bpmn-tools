# Aturan pemodelan BPMN (modul kuliah + default yang disepakati)

Baca berkas ini saat mengubah studi kasus ("soal") menjadi model. Prioritas bila aturan bertentangan:
**prompt pengguna > teks soal > berkas ini (modul kuliah) > default skill.** Bila ada konflik nyata, sampaikan dan tanyakan,
jangan memilih diam-diam.

## 1. Membaca soal: daftar ekstraksi
Kumpulkan dengan urutan berikut (tuliskan sebelum menyusun spec):
1. **Aktor.** Aktor yang *mengerjakan task* di soal menjadi **lane** di pool utama (mis. Pasien, Kasir, Dokter,
   juga "Sistem …" sebagai lane tersendiri). Aktor yang hanya *bertukar pesan* dan bagian dalamnya tidak dipedulikan
   menjadi **black-box pool** (mis. BPJS, Pemasok, Bank). Bila belum jelas ("belum tentu tapi bisa jadi iya"), tanyakan.
2. **Pemicu awal** dan **akhir** proses.
3. **Langkah berurutan**, satu task untuk tiap frasa kerja yang disebut soal. Jangan menghilangkan langkah ("memanggil pasien",
   "meninjau hasil lab" adalah task sungguhan); jangan mengarang langkah yang tidak tersirat di soal.
4. **Keputusan** → exclusive gateway (nama = pertanyaan, flow diberi label). "Satu, sebagian, atau semua" → inclusive.
5. **Pekerjaan simultan** ("pada saat yang sama", "secara bersamaan") → parallel split, dan join yang menunggu.
6. **Menunggu / tenggat** ("menunggu 15 menit", "maksimal 10 menit", "lebih dari 30 menit") → timer event.
7. **Pengecualian** ("apabila terjadi kesalahan", "dihentikan") → boundary event (error/timer) dengan cabangnya sendiri.
8. **Perulangan** ("kembali memeriksa", "hingga berhasil") → flow kembali ke task sebelumnya lewat exclusive gateway/boundary.
9. **Pemecahan diagram.** Bila soal menyebut diagram digambar dalam beberapa bagian yang disambung konektor bernama → link event (§6).
10. **Pertukaran pesan dengan pihak lain** → message flow (§5). Tidak semua interaksi adalah message flow.

## 2. Elemen dan aturan flow (dari modul)
- **Sequence flow**: panah tegas, urutan eksekusi. *Tidak pernah* keluar dari pool-nya. Boleh melintasi lane dalam pool yang sama.
- **Message flow**: putus-putus, ujung panah terbuka. *Harus* melintasi batas pool; tidak pernah di dalam satu pool.
- **Association**: titik-titik, menghubungkan anotasi/data ke node; tidak memengaruhi eksekusi.
- Event: start (tipis), intermediate (ganda), end (tebal). Gateway: belah ketupat. Task: persegi panjang bersudut membulat.
- **White-box pool** = rincian penuh. **Black-box (collapsed) pool** = kotak kosong, hanya message flow.
- Lane = peran/departemen/sistem di dalam satu pool; membuat serah terima terlihat jelas.

## 3. Tabel penentuan tipe task
Pilih berdasarkan *siapa yang mengerjakan langkah dan bagaimana caranya*. Selalu siapkan alasan satu baris (masuk ke tabel yang diserahkan).

| Tipe | Gunakan bila soal menyebut… | Contoh |
|---|---|---|
| **Service** | sistem mengerjakannya secara otomatis ("sistem menghitung", "secara otomatis mengirim", "sistem menghentikan") | Menghitung biaya layanan; Mengirim notifikasi (ke pihak dalam pool yang sama) |
| **User** | orang bekerja *melalui sistem* ("melalui sistem", "mencatat ke sistem", "memeriksa data klaim", "mengisi formulir di aplikasi") | Membuat resep melalui sistem; Mencatat transaksi |
| **Manual** | fisik / tatap muka, tanpa komputer (mengukur, memanggil, menyerahkan, menjelaskan, mengambil sampel) | Mengukur tekanan darah; Menyerahkan obat |
| **Send** | satu-satunya tugasnya mengirim pesan **keluar dari pool** ke *pool lain* | Mengirim data pelayanan ke BPJS |
| **Receive** | menunggu pesan **dari pool lain**; alur berhenti sampai pesan tiba | Menerima konfirmasi pemasok |
| **Script** | hanya bila soal jelas menyebut engine menjalankan skrip | - |
| **Business Rule** | hanya bila soal jelas menyebut rule engine / tabel keputusan yang memutuskan | - |
| **Task (tanpa tipe)** | hindari; setiap task sebaiknya mendapat salah satu tipe di atas | - |

Catatan yang disepakati dengan pengguna:
- Notifikasi kepada pihak **di dalam pool yang sama** (mis. ke lane Pasien) tetap **Service**: Send hanya untuk keluar dari pool.
- Task bernama "… secara manual" di samping task serupa tanpa keterangan itu ⇒ yang tanpa keterangan adalah User (melalui sistem).
- Bila suatu langkah bisa User *atau* Manual (mis. "melakukan pembayaran": tunai di kasir vs melalui aplikasi) → tanyakan.

## 4. Gateway
| Tipe | Split | Join |
|---|---|---|
| Exclusive (X) | tepat satu jalur; nama berupa pertanyaan ya/tidak; beri label tiap flow keluar ("iya/tidak", atau kondisinya) | diteruskan begitu saja, token pertama yang lanjut |
| Parallel (+) | semua jalur sekaligus, tanpa kondisi | **menunggu semua** jalur masuk |
| Inclusive (O) | satu, sebagian, atau semua jalur menurut kondisi | hanya menunggu jalur yang aktif |
| Event-based | event yang terjadi lebih dulu menang (message / timer catch event atau receive task setelahnya) | - |

Satu gateway hanya melakukan split atau join; gunakan dua gateway, jangan satu yang melakukan keduanya.

## 5. Pool dan message flow
- Gunakan message flow **hanya bila kasus melibatkan pertukaran dengan pool lain**. Default: tanpa message flow.
- Dengan black-box pool: task interaksinya **Send** (keluar) / **Receive** (masuk), message flow putus-putus ke/dari kotak pool.
  Balasan yang tidak disebut soal tidak perlu digambar.
- Black-box pool tidak berisi task; node di spec tidak boleh merujuknya.

## 6. Event
- **Timer** (jam): tanggal / durasi ("15 menit") / siklus. Tuliskan durasi pada nama event ("15 menit", "30 menit").
- **Boundary event** menempel pada task atau sub-process:
  - **Interrupting** (cincin ganda tegas): saat aktif, task dibatalkan dan alur lanjut di cabang pengecualian
    (mis. batas waktu verifikasi "10 menit" → Loket Bantuan; error event → tangani error).
  - **Non-interrupting** (cincin putus-putus, `interrupting: false`): task terus berjalan, token *kedua* dimulai di cabang baru
    (pengingat, eskalasi: "notifikasi keterlambatan setelah 30 menit").
  - Boundary **error** selalu interrupting.
- **Non-interrupting + rejoin:** cabang pengecualian hanya ada bila timer aktif. Gabungkan kembali ke jalur utama dengan
  **Inclusive (OR) join** (default). Parallel (AND) join akan menunggu selamanya bila timer tidak pernah aktif. Bila pengguna
  memaksa AND, beri peringatan sekali, lalu ikuti pengguna.
- **Message** event: catch = menunggu pesan, throw = mengirim pesan di tengah alur.
- **Link event** berpasangan dengan nama yang *sama*: *throw* (lompat keluar) dan *catch* (lompat masuk). Di Bizagi keduanya harus berada
  dalam **satu proses (satu pool)**; dua pool terpisah membuat Validate di Bizagi gagal. Gunakan **hanya bila soal menyebut konektor
  bernama / pemecahan diagram**; selain itu gambar flow langsung. Dengan link event, pertahankan satu pool berisi semua lane.

## 7. Aturan struktur (default, matikan hanya bila pengguna meminta)
- **Tepat satu Start dan satu End event per proses.** Beberapa hasil akhir digabung ke satu End
  (keluar dini seperti "pendaftaran dibatalkan" juga harus sampai ke End itu, langsung, atau lewat pasangan link event bila
  soal memakai konektor). Nonaktifkan dengan `options.single_start_end: false` atau flag `--no-single-start-end`
  hanya bila pengguna meminta.
- Tidak ada elemen menggantung: setiap node selain start punya flow masuk, setiap node selain end punya flow keluar.
- Panah harus jelas: ortogonal, tidak menembus node, tidak diagonal, persilangan sesedikit mungkin. Laporkan sisa
  persilangan apa adanya, jangan disembunyikan.
- Urutkan lane agar serah terima terjadi antar lane bertetangga (`lane_order: auto` mencari urutan yang baik).

## 8. Konvensi penamaan
- Task: **kata kerja + objek**, dalam bahasa soal ("Memeriksa data klaim"). Tanpa nomor, bukan kalimat penuh.
- Gateway: **pertanyaan** yang diakhiri "?" ("BPJS aktif?", "Perlu lab?").
- Flow keluar gateway: jawaban singkat, huruf besar/kecil konsisten ("iya"/"tidak", "umum"/"BPJS").
- Event: keadaan atau timer ("Pesanan diterima", "15 menit", "Proses selesai"); link event: nama konektor dari soal.
- Lane/pool: nama aktor atau sistem persis seperti di soal.

## 9. Pola umum
- **Perulangan / revisi:** exclusive gateway dengan flow kembali ke task sebelumnya.
- **Timeout:** interrupting timer boundary → cabang; notifikasi: non-interrupting timer boundary → send/service task → OR-join.
- **Kerja paralel lalu menunggu:** parallel split → cabang → parallel join.
- **Persetujuan:** user task → exclusive gateway (disetujui / revisi / ditolak).
- **Pembatalan dini:** cabang exclusive gateway langsung ke satu End (atau pasangan link bila dipecah menjadi beberapa bagian).
