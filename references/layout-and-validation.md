# Layout engine dan validator

## Cara kerja layout (`bpmnlib/layout.py`)
1. **Layer (kolom):** jalur terpanjang dari start event. Edge loop-back dideteksi (DFS) dan diabaikan dalam penentuan layer.
   Pasangan link event menambah edge *virtual* throw→catch agar bagian kedua diagram berada di sebelah kanan bagian pertama.
2. **Baris (slot) per lane:** node mencoba baris predecessor utamanya (panah lurus); cabang pengecualian dari
   boundary event memilih baris di bawah host-nya; konflik digeser ke baris kosong terdekat; bentangan lurus yang panjang dijaga
   bebas dari node lain. Tinggi lane bertambah sesuai jumlah baris.
3. **Lebar kolom = node terlebar + margin**; event/gateway menghasilkan kolom yang sempit.
4. **Routing:** tiap sequence flow keluar dari *port* (tengah E/S/N sumber, W sebagai pilihan terakhir) dan masuk di port
   target (tengah W/N/S, E terakhir). Stub 20 px dijaga lurus di kedua ujung, lalu kedua ujung stub disambung dengan rute
   ortogonal (lurus, L, Z, atau U dengan jalur di atas/bawah). Hanya rute valid yang dinilai (arah benar di kedua ujung, tidak pernah menembus
   sumber/targetnya sendiri). Biaya = menembus node (500) + memotong panah lain (40; 25 bila kedua panah berbagi node) +
   berjalan di atas panah lain (120; 60 bila berbagi node) + tikungan + panjang + preferensi port. Edge pendek dirutekan lebih dulu,
   sehingga loop-back menyesuaikan diri dengan panah lurus. Bila rute port-tengah terbaik masih memotong atau menimpa sesuatu, bentuk yang lebih kaya dan
   **port bergeser** (sisi task/sub-process menyediakan dua titik tambahan di +-14 px / +-22 px) dicoba, sehingga dua panah dapat masuk ke sisi yang sama
   tanpa berbagi segmen. Kandidat dinilai berurutan menurut biaya statisnya dan pencarian berhenti begitu batas bawah itu
   mencapai biaya penuh terbaik. Label panah yang keluar dari gateway ditaruh di bawah panah horizontal / di kiri panah ke atas (nama gateway
   berada di kanan atas belah ketupat).
5. Message flow: vertikal dari tepi atas/bawah node ke black-box pool (x dipilih agar menghindari persilangan).
   Black-box pool ditumpuk di atas (default) atau di bawah white pool. Artefak ditaruh di sebelah node-nya pada tempat kosong.
6. `.bpm` memakai sub-process yang diciutkan (120×80) dengan isi pada halaman drill-down; `.bpmn` memperluasnya di tempat.

`build.py` melakukan layout pada *salinan* model untuk tiap format, sehingga `.bpm` dan `.bpmn` boleh sedikit berbeda (sub-process).

## Memperbaiki hasil
| gejala | perbaikan |
|---|---|
| banyak persilangan antar lane | default `lane_order: "best"` sudah membandingkan urutanmu dengan urutan hasil optimasi; coba juga ubah sendiri urutan `pools[].lanes` agar lane yang sibuk bertetangga (urutan hasil penyetelan manual sering mengalahkan `auto`) |
| satu task berada terlalu tinggi/rendah di lane-nya | petunjuk node `"slot": n` |
| node berada di kolom yang salah | petunjuk node `"layer": n` (jarang diperlukan) |
| diagram sangat lebar | wajar untuk proses panjang yang linear (satu kolom per langkah); pertimbangkan memecah dengan link event hanya bila soal memintanya |
| persilangan yang tidak dapat dihilangkan (mis. panah keluar dini ke satu End) | biarkan, sebutkan jumlahnya dalam balasan |

## Kode validator (`bpmnlib/validate.py`, dijalankan oleh `build.py`, `check.py`)
ERROR (wajib diperbaiki): `start-count`, `end-count` (aturan satu start/end), `start-flow`, `end-flow`, `boundary-flow`,
`link-flow`, `dangling`, `link-pair` (link throw/catch harus berpasangan dalam satu pool), `eventbased`, `seq-cross-pool`,
`msg-same-pool`, `task-name`, dan galat geometri `overlap`, `lane`, `pool-bounds`, `no-points`, `endpoint`, `through-node`.
WARN (tinjau): `gateway-mixed`, `gateway-useless`, `flow-label` (flow tanpa label keluar dari split X/O),
`gateway-name` (split tanpa nama), `non-interrupting-join` (cabang non-interrupting bergabung kembali lewat parallel join),
`blackbox-unused`, `diagonal`, `overlap-flows` (dua panah mana pun yang berbagi segmen lebih panjang dari 8 px, termasuk panah yang berbagi node).
INFO: `crossing` (persilangan panah, dihitung di ringkasan), `msg-crossings`, `task-name` (bukan kata kerja + objek),
`task-type` (Manual task menyebut sistem), `send-no-msg`, `recv-no-msg`.

Kode keluar: `build.py` 0 ok / 1 masih ada error / 2 spec tidak dapat dimuat; `check.py` 1 bila ada error.

## Keluaran `.bpmn` (`bpmnlib/bpmn_io.py`)
BPMN 2.0 biasa (namespace MODEL `bpmn:`) + shape/edge BPMNDI dengan koordinat absolut, `collaboration` berisi participant
(black box = participant tanpa `processRef`), `laneSet` per proses, `messageFlow` di dalam collaboration, boundary event dengan
`attachedToRef` dan `cancelActivity="false"` untuk non-interrupting, link event sebagai `linkEventDefinition name=…`, sub-process
yang diperluas dengan DI bersarang, anotasi/asosiasi, rujukan data object/store. Tanpa ekstensi vendor. Terbuka di bpmn.io dan
Camunda Modeler (draw.io bukan target). Ekspor `.bpmn` milik Bizagi menambah `extensionElements` dan participant
"Main Process" tersembunyi; pembaca mengabaikan keduanya.
Shape lane dimulai di `pool.x + 30` pada `.bpmn` (lebar header bpmn.io) tetapi di `pool.x + 50` pada `.bpm`.

## Konversi
Tidak lagi dilakukan skill ini lewat jalur ini: konversi `.bpm` ⇄ `.bpmn` biasa (posisi dan panah tidak disentuh, data Bizagi dipertahankan untuk
bolak-balik) adalah alur convert (`scripts/convert/convert.py`, lihat SKILL.md alur C dan `references/convert-format-notes.md`).
`check.py file.bpm --dump-spec spec.json` mengeluarkan spec yang dapat disunting.
