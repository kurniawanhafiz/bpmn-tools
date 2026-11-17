# BPMN modelling rules (course module + agreed defaults)

Read this when turning a case study ("soal") into a model. Priority when rules conflict:
**user's prompt > the soal text > this file (course module) > skill defaults.** On a real conflict, say so and ask — never
choose silently.

## 1. Reading the soal — extraction checklist
Collect, in this order (write them down before building the spec):
1. **Actors.** An actor that *performs tasks* in the soal becomes a **lane** in the main pool (e.g. Pasien, Kasir, Dokter,
   and also "Sistem …" as its own lane). An actor that only *exchanges messages* and whose inside we do not care about
   becomes a **black-box pool** (e.g. BPJS, Pemasok, Bank). If unclear ("belum tentu tapi bisa jadi iya"), ask.
2. **Start trigger** and **end(s)** of the process.
3. **Steps in order**, one task per verb phrase the soal states. Do not drop steps ("memanggil pasien", "meninjau hasil lab"
   are real tasks); do not invent steps the soal does not imply.
4. **Decisions** → exclusive gateways (name = question, flows labelled). "Satu, sebagian, atau semua" → inclusive.
5. **Simultaneous work** ("pada saat yang sama", "secara bersamaan") → parallel split, and a join that waits.
6. **Waiting / deadlines** ("menunggu 15 menit", "maksimal 10 menit", "lebih dari 30 menit") → timer events.
7. **Exceptions** ("apabila terjadi kesalahan", "dihentikan") → boundary events (error/timer) with their own branch.
8. **Loops** ("kembali memeriksa", "hingga berhasil") → a flow going back to an earlier task via an exclusive gateway/boundary.
9. **Diagram split.** If the soal says the diagram is drawn in parts joined by a named connector → link events (§6).
10. **Message exchange with other parties** → message flows (§5). Not every interaction is a message flow.

## 2. Elements and flow rules (from the module)
- **Sequence flow**: solid arrow, order of execution. *Never* leaves its pool. May cross lanes of the same pool.
- **Message flow**: dashed, open arrowhead. *Must* cross pool boundaries; never inside one pool.
- **Association**: dotted, links annotation/data to a node; does not affect execution.
- Events: start (thin), intermediate (double), end (thick). Gateways: diamond. Tasks: rounded rectangle.
- **White-box pool** = full detail. **Black-box (collapsed) pool** = empty box, only message flows.
- Lanes = roles/departments/systems inside one pool; they make hand-offs visible.

## 3. Task type decision table
Choose by *who performs the step and how*. Always be able to give a one-line reason (it goes in the delivered table).

| Type | Use when the soal says… | Examples |
|---|---|---|
| **Service** | the system does it automatically ("sistem menghitung", "secara otomatis mengirim", "sistem menghentikan") | Menghitung biaya layanan; Mengirim notifikasi (to a party in the same pool) |
| **User** | a person works *through the system* ("melalui sistem", "mencatat ke sistem", "memeriksa data klaim", "mengisi formulir di aplikasi") | Membuat resep melalui sistem; Mencatat transaksi |
| **Manual** | physical / face-to-face, no computer involved (mengukur, memanggil, menyerahkan, menjelaskan, mengambil sampel) | Mengukur tekanan darah; Menyerahkan obat |
| **Send** | its only job is to send a message **out of the pool** to a *different pool* | Mengirim data pelayanan to BPJS |
| **Receive** | waits for a message **from another pool**; the flow stops until it arrives | Menerima konfirmasi pemasok |
| **Script** | only if the soal clearly says the engine runs a script | — |
| **Business Rule** | only if the soal clearly says a rule engine / decision table decides | — |
| **Task (untyped)** | avoid; every task should get one of the above | — |

Notes agreed with the user:
- Notification to someone **inside the same pool** (e.g. to Pasien lane) stays **Service**: Send is for leaving the pool.
- A task named "… secara manual" next to a similar task without it ⇒ the unmarked one is User (through the system).
- If a step could be User *or* Manual (e.g. "melakukan pembayaran": cash at a cashier vs through an app) → ask.

## 4. Gateways
| Type | Split | Join |
|---|---|---|
| Exclusive (X) | exactly one path; name is a yes/no question; label every outgoing flow ("iya/tidak", or the condition) | pass-through, first token continues |
| Parallel (+) | all paths at once, no conditions | **waits for all** incoming paths |
| Inclusive (O) | one, some or all paths by condition | waits only for the paths that are active |
| Event-based | the first event that occurs wins (message / timer catch events or receive tasks after it) | — |

A gateway either splits or joins — use two gateways rather than one that does both.

## 5. Pools and message flows
- Use message flows **only when the case involves exchange with another pool**. Default: no message flow.
- With a black-box pool: the interaction task is **Send** (out) / **Receive** (in), message flow dashed to/from the pool box.
  A reply that the soal does not mention need not be drawn.
- Black-box pools hold no tasks; spec nodes must not reference them.

## 6. Events
- **Timer** (clock): date / duration ("15 menit") / cycle. Put the duration in the event name ("15 menit", "30 menit").
- **Boundary events** attach to a task or sub-process:
  - **Interrupting** (solid double ring): when it fires the task is cancelled and flow continues on the exception branch
    (e.g. "10 menit" verification timeout → Loket Bantuan; error event → handle error).
  - **Non-interrupting** (dashed ring, `interrupting: false`): task continues, a *second* token starts on the new branch
    (reminders, escalations: "notifikasi keterlambatan setelah 30 menit").
  - **Error** boundary is always interrupting.
- **Non-interrupting + rejoin:** the exception branch exists only if the timer fired. Rejoin the main path with an
  **Inclusive (OR) join** (default). A parallel (AND) join would wait forever when the timer never fires. If the user insists on
  AND, warn once, then follow the user.
- **Message** events: catch = wait for a message, throw = send one mid-flow.
- **Link events** come in pairs with the *same name*: *throw* (jump out) and *catch* (jump in). In Bizagi both must be in
  **one process (one pool)** — two separate pools make Bizagi Validate fail. Use them **only when the soal mentions a named
  connector/diagram split**; otherwise draw direct flows. With link events keep one pool with all lanes.

## 7. Structure rules (defaults, switch off only when the user says so)
- **Exactly one Start and one End event per process.** Multiple outcomes merge into the single End
  (an early exit such as "pendaftaran dibatalkan" must also reach that End — directly, or through a link-event pair when
  the soal uses connectors). Disable with `options.single_start_end: false` or the flag `--no-single-start-end`
  only if the user asks.
- No dangling elements: every non-start node has an incoming flow, every non-end node an outgoing flow.
- Arrows must be clear: orthogonal, no arrow through a node, no diagonal, as few crossings as possible. Report remaining
  crossings honestly instead of hiding them.
- Order lanes so that hand-offs are between neighbouring lanes (`lane_order: auto` finds a good order).

## 8. Naming conventions
- Task: **verb + object**, in the language of the soal ("Memeriksa data klaim"). No numbering, no full sentences.
- Gateway: a **question** ending in "?" ("BPJS aktif?", "Perlu lab?").
- Gateway outgoing flows: short answers, consistently cased ("iya"/"tidak", "umum"/"BPJS").
- Events: states or timers ("Pesanan diterima", "15 menit", "Proses selesai"); link events: the connector name from the soal.
- Lanes/pools: actor or system names exactly as in the soal.

## 9. Common patterns
- **Loop / revision:** exclusive gateway with a flow back to an earlier task.
- **Timeout:** interrupting timer boundary → branch; notification: non-interrupting timer boundary → send/service task → OR-join.
- **Parallel work then wait:** parallel split → branches → parallel join.
- **Approval:** user task → exclusive gateway (disetujui / revisi / ditolak).
- **Early cancel:** exclusive gateway branch straight to the single End (or link pair when split in parts).
