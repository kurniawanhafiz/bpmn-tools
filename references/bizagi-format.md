# Format `.bpm` Bizagi Modeler: yang sudah diketahui

Dipelajari dari berkas asli yang disimpan Bizagi Modeler 4.x (studi kasus klinik dan contoh permintaan IT dengan sub-process,
event-based gateway, anotasi) serta dari `.bpmn` hasil ekspor Bizagi. `scripts/create/bpmnlib/bpm_io.py` menulis persis bentuk-bentuk ini.
Gunakan berkas ini saat menyunting XML secara manual, men-debug keluhan Bizagi, atau memperluas writer.

## Kontainer
`.bpm` = zip berisi: `<guid>.diag` (**itu sendiri sebuah zip**), `ModelInfo.xml`, `Participants.xml`, `Preferences.bpp`,
`Users/Default/*.xml` (+ folder per pengguna yang dibuat Bizagi, bersifat pribadi, tidak diperlukan generator).
`<guid>.diag` = zip berisi `Diagram.xml` (model, XPDL 2.2), `ExtendedAttributeValues.xml`, `BPSimData.xml`,
`BPSimDataResult.xml`, `Actions.xml`. Berkas memakai akhir baris CRLF dan tanpa deklarasi encoding XML.
`Package/@Id` sama dengan `<guid>` berkas `.diag`; `Users/*/UserPreferences.xml` merujuknya sebagai `DiagramId`.

## Kerangka Diagram.xml
`Package` → `PackageHeader`, `RedefinableHeader`, `ExternalPackages`, `Pools`, [`MessageFlows`], [`Associations`],
[`Artifacts`], `WorkflowProcesses`, `ExtendedAttributes` (urutan berpengaruh).
- Setiap berkas punya pool tersembunyi **"Main Process"** (`BoundaryVisible="false"`, proses kosongnya sendiri). Pembaca melewatinya.
- `Pool` (`Id`, `Name`, `Process` = id `WorkflowProcess`-nya, `BoundaryVisible="true"`) berisi `Lanes` dan
  `NodeGraphicsInfos` (Coordinates = pojok kiri atas pool, Width/Height).
- `Lane` (`ParentPool`): `Coordinates` x-nya selalu `50`, y = sisi atas lane **relatif terhadap pool**; `TextX/TextY` menyimpan
  pojok kiri atas absolut. Sisi kiri absolut lane = `pool.x + 50`. **Keanggotaan lane suatu elemen murni geometris** (pusat
  elemen berada di dalam pita lane); tidak ada id lane pada activity.
- **Black-box pool** adalah `Pool` biasa yang `WorkflowProcess`-nya tidak punya `Activities`. Message flow menuju **Id pool**.
- Node berada di `WorkflowProcess/Activities`, sequence flow di `WorkflowProcess/Transitions`; keduanya merujuk id.
- Isi sub-process berada di `WorkflowProcess/ActivitySets/ActivitySet@Id=<Id activity sub-process>` (punya `Activities`,
  `Transitions` sendiri), koordinat relatif terhadap halaman itu. Activity yang diciutkan punya `<BlockActivity ActivitySetId="…"/>` dan
  `NodeGraphicsInfo Expanded="false" ExpandedWidth/Height`.
- `Transition`: `From`, `To`, `Name` opsional (labelnya). Flow berlabel membawa
  `<Condition Type="CONDITION"><Expression/></Condition>`; yang tanpa label `<Condition/>`. Waypoint = `Coordinates` di dalam
  `ConnectorGraphicsInfo`; atribut `FromPort/ToPort` opsional (Bizagi menggambar ulang dari koordinat), hilangkan saat
  mengubah geometri.
- **Id berupa GUID.** Setiap `Id` (pool, lane, activity, transition, process, activity set) harus GUID; id slug seperti `t_login` atau
  id `.bpmn` biasa membuat Bizagi menolak berkas. Writer memanggil `guidify()` (mengganti tiap id non-GUID di semua tempat ia dirujuk).
  Sub-process mempertahankan `ActivitySet/@Id == Activity/@Id` (terkonfirmasi dari ekspor Bizagi; jangan beri set itu GUID sendiri).
- **`ExtendedAttributeValues.xml`** (terkonfirmasi dari ekspor Bizagi): root `DiagramAttributeValues`, anak
  `<ElementAttributeValues ElementId="<id>"><Values /></ElementAttributeValues>` untuk **pool yang terlihat, setiap activity tingkat atas, dan
  setiap transition tingkat atas** (bukan pool tersembunyi "Main Process", bukan lane, bukan anak sub-process yang diciutkan).
  Nama root/anak lain menghentikan pemuatan dengan `There is an error in XML document (2, 2)` (posisi = elemen root berkas itu).
  `eav_xml()` di kedua writer `bpm_io.py` membangunnya.
- **`BPSimData.xml`** adalah cangkang Bizagi: `<ns1:BPSimData simulationLevel="LevelOne" xmlns:ns1="http://www.bpsim.org/schemas/1.0"><ns1:Scenario id="Scenario_<guid>" name="Scenario" author="..." version="1.0"><ns1:ScenarioParameters /></ns1:Scenario></ns1:BPSimData>`
  (`BPSIM_SHELL`). `<BPSimData><Scenarios/></BPSimData>` tanpa namespace bukan dokumen yang sama.
- Berkas yang ditulis versi lama skill ini memakai bentuk yang salah di atas: perbaiki dengan `python scripts/create/bpm_repair.py in.bpm [out.bpm]`.

## Penyandian elemen (terverifikasi)
Tipe task (di dalam `Implementation/Task`):
`<TaskUser Implementation="Unspecified"/>`, `<TaskManual/>`, `<TaskService/>`, `<TaskSend/>` (juga ditemukan sebagai
`<TaskSend Implementation="Unspecified"/>`, keduanya termuat), `<TaskReceive Instantiate="false"/>`,
`<TaskScript><Script>…</Script></TaskScript>`, `<TaskBusinessRule BusinessRuleTaskImplementation="Unspecified"/>`;
`<Task/>` kosong = task tanpa tipe (Bizagi "None").

Gateway (`Route`): exclusive `<Route MarkerVisible="true" GatewayDirection="Diverging|Converging"/>`;
parallel `GatewayType="Parallel"`; **inclusive `GatewayType="Inclusive"`** (terkonfirmasi: Bizagi mempertahankannya saat disimpan ulang dan menggambar "O");
event-based `<Route ExclusiveType="Event" GatewayDirection="Diverging"/>`.

Event (`Event/…`):
- `<StartEvent Trigger="None"/>`, `<EndEvent Result="None"/>`.
- Timer catch: `<IntermediateEvent Trigger="Timer"><TriggerTimer/></IntermediateEvent>`, **tidak ada properti durasi** yang disimpan;
  tuliskan "15 menit" pada nama event.
- Boundary: `<IntermediateEvent Trigger="Timer" Target="<host id>" IsAttached="true">` (**interrupting**, default) dan
  `<IntermediateEvent Trigger="Timer" Target="<host id>" Interrupting="false" IsAttached="true">` (**non-interrupting**).
  Tidak adanya `Interrupting` = interrupting. Boundary error: `Trigger="Error"` + `<ResultError/>`.
- Message catch: `<IntermediateEvent Trigger="Message"><TriggerResultMessage><Message Id="<guid>"/></TriggerResultMessage>`.
- **Link event:** throw `<TriggerResultLink CatchThrow="THROW" Name="Pelayanan_x0020_Obat…"/>`, catch
  `<TriggerResultLink Name="…"/>`; nama disandikan sebagai XML-name (spasi → `_x0020_`). Pasangan dicocokkan lewat nama itu.
- Anotasi: `Artifacts/Artifact ArtifactType="Annotation" TextAnnotation="…"` + `Associations/Association`.

## Perilaku Bizagi
1. **Link event harus berpasangan di dalam SATU proses (satu pool).** Throw di pool A + catch di pool B menghasilkan galat Validate:
   "There should be a Catch Link event with the name '…' in the process" / "…Throw Link event … in the same process."
   (Artinya: harus ada Catch Link event dengan nama tersebut di dalam proses / Throw Link event di proses yang sama.)
   Perbaikan: letakkan kedua bagian dalam satu pool (gabungkan lane), jangan pertahankan dua pool.
2. Non-interrupting dinyatakan hanya lewat atribut `Interrupting="false"` pada boundary event (cincin tegas vs cincin putus-putus di UI).
3. Warna yang disimpan per elemen (BorderColor/FillColor sebagai int) hanya kosmetik; generator memakai default Bizagi.
4. Nama yang mengandung pemisah baris disimpan sebagai `&#10;`.
5. Bizagi menyimpan ulang berkas dengan menormalkan detail (mis. menambah `MarkerVisible`, menulis ulang versi ModelInfo). Jangan membandingkan berkas secara teks.
6. Satu pool tanpa lane valid (`<Lanes/>`).
7. Data simulasi (`BPSimData.xml`) hanya butuh cangkang skenario (lihat di atas); berkas hasil generator membiarkan skenario kosong.

## BELUM terverifikasi di berkas Bizagi asli (generator menulis berdasarkan analogi dan melaporkan NOTE)
message **throw** intermediate event, start event message/timer, end event message/terminate, signal event, data object dan
data store (generator **melewatinya** di `.bpm` dan meminta pengguna menambahkannya manual atau memakai `.bpmn`), penanda loop/multi-instance,
teks pada pool. Bila pengguna memberi berkas Bizagi yang memuat salah satunya, baca dengan
`python scripts/create/bpm_edit.py list file.bpm` dan `Diagram.xml` mentahnya, lalu perbarui `bpm_io.py` dan daftar ini.

## Resep penyuntingan (menjaga layout)
Gunakan `scripts/create/bpm_edit.py`; ia menyunting Diagram.xml di tempat dan tidak pernah menyentuh koordinat:
```
python scripts/create/bpm_edit.py list in.bpm
python scripts/create/bpm_edit.py in.bpm out.bpm set-type "Memanggil pasien" user
python scripts/create/bpm_edit.py in.bpm out.bpm interrupting "Mengambil sampel" false
python scripts/create/bpm_edit.py in.bpm out.bpm gateway-type "Join lab" inclusive
python scripts/create/bpm_edit.py in.bpm out.bpm label-flow "Perlu lab?" "Membuat permintaan" "iya"
python scripts/create/bpm_edit.py in.bpm out.bpm rename "Task 2" "Menampilkan jumlah tagihan"
```
Untuk perubahan struktural (menambah/menghapus task, memecah/menggabung pool, memindah ke lane lain), sunting XML secara manual dengan lxml mengikuti
bentuk di atas, lalu jalankan `scripts/create/check.py`. Memindahkan elemen antar lane = mengubah y-nya sehingga pusatnya berada di pita
lane tujuan, dan merutekan ulang waypoint yang terhubung (tetap ortogonal).
