# Bizagi Modeler `.bpm` format — what is known

Learned from real files saved by Bizagi Modeler 4.x (a clinic case study and an IT-request example with sub-process,
event-based gateway, annotation) and from a Bizagi-exported `.bpmn`. `scripts/create/bpmnlib/bpm_io.py` writes exactly these forms.
Use this file when hand-editing XML, debugging a Bizagi complaint, or extending the writer.

## Container
`.bpm` = zip containing: `<guid>.diag` (**a zip itself**), `ModelInfo.xml`, `Participants.xml`, `Preferences.bpp`,
`Users/Default/*.xml` (+ a per-user folder Bizagi creates — personal, not needed by the generator).
`<guid>.diag` = zip containing `Diagram.xml` (the model, XPDL 2.2), `ExtendedAttributeValues.xml`, `BPSimData.xml`,
`BPSimDataResult.xml`, `Actions.xml`. Files use CRLF line endings and no XML encoding declaration.
`Package/@Id` equals the `<guid>` of the `.diag` file; `Users/*/UserPreferences.xml` references it as `DiagramId`.

## Diagram.xml skeleton
`Package` → `PackageHeader`, `RedefinableHeader`, `ExternalPackages`, `Pools`, [`MessageFlows`], [`Associations`],
[`Artifacts`], `WorkflowProcesses`, `ExtendedAttributes` (order matters).
- Every file has a hidden pool **"Main Process"** (`BoundaryVisible="false"`, own empty process). Readers skip it.
- `Pool` (`Id`, `Name`, `Process` = id of its `WorkflowProcess`, `BoundaryVisible="true"`) contains `Lanes` and
  `NodeGraphicsInfos` (Coordinates = pool top-left, Width/Height).
- `Lane` (`ParentPool`): its `Coordinates` x is always `50`, y = lane top **relative to the pool**; `TextX/TextY` hold the
  absolute top-left. Lane absolute left = `pool.x + 50`. **Lane membership of an element is purely geometric** (centre of the
  element inside the lane band) — there is no lane id on activities.
- A **black-box pool** is a normal `Pool` whose `WorkflowProcess` has no `Activities`. Message flows target the **pool Id**.
- Nodes live in `WorkflowProcess/Activities`, sequence flows in `WorkflowProcess/Transitions`; both reference ids.
- Sub-process contents live in `WorkflowProcess/ActivitySets/ActivitySet@Id=<sub-process activity Id>` (own `Activities`,
  `Transitions`), coordinates relative to that page. The collapsed activity has `<BlockActivity ActivitySetId="…"/>` and
  `NodeGraphicsInfo Expanded="false" ExpandedWidth/Height`.
- `Transition`: `From`, `To`, optional `Name` (the label). Labelled flows carry
  `<Condition Type="CONDITION"><Expression/></Condition>`; unlabelled `<Condition/>`. Waypoints = `Coordinates` inside
  `ConnectorGraphicsInfo`; `FromPort/ToPort` attributes are optional (Bizagi redraws from coordinates) — omit them when you
  change geometry.
- **Ids are GUIDs.** Every `Id` (pool, lane, activity, transition, process, activity set) must be a GUID; slug ids such as `t_login` or the
  ids of a plain `.bpmn` make Bizagi refuse the file. The writers call `guidify()` (replaces each non-GUID id everywhere it is referenced).
  A sub-process keeps `ActivitySet/@Id == Activity/@Id` (confirmed in a Bizagi export; do not give the set its own GUID).
- **`ExtendedAttributeValues.xml`** (confirmed in a Bizagi export): root `DiagramAttributeValues`, children
  `<ElementAttributeValues ElementId="<id>"><Values /></ElementAttributeValues>` for the **visible pool, every top-level activity and
  every top-level transition** (not the hidden "Main Process" pool, not lanes, not the children of a collapsed sub-process).
  Any other root/child name stops the load with `There is an error in XML document (2, 2)` (position = root element of that file).
  `eav_xml()` in both `bpm_io.py` writers builds it.
- **`BPSimData.xml`** is Bizagi's shell: `<ns1:BPSimData simulationLevel="LevelOne" xmlns:ns1="http://www.bpsim.org/schemas/1.0"><ns1:Scenario id="Scenario_<guid>" name="Scenario" author="..." version="1.0"><ns1:ScenarioParameters /></ns1:Scenario></ns1:BPSimData>`
  (`BPSIM_SHELL`). A `<BPSimData><Scenarios/></BPSimData>` without the namespace is not the same document.
- Files written by older versions of this skill have the wrong forms above: repair them with `python scripts/create/bpm_repair.py in.bpm [out.bpm]`.

## Element encodings (verified)
Task types (inside `Implementation/Task`):
`<TaskUser Implementation="Unspecified"/>`, `<TaskManual/>`, `<TaskService/>`, `<TaskSend/>` (also seen as
`<TaskSend Implementation="Unspecified"/>` — both load), `<TaskReceive Instantiate="false"/>`,
`<TaskScript><Script>…</Script></TaskScript>`, `<TaskBusinessRule BusinessRuleTaskImplementation="Unspecified"/>`;
an empty `<Task/>` = untyped task (Bizagi "None").

Gateways (`Route`): exclusive `<Route MarkerVisible="true" GatewayDirection="Diverging|Converging"/>`;
parallel `GatewayType="Parallel"`; **inclusive `GatewayType="Inclusive"`** (confirmed: Bizagi keeps it on re-save and draws "O");
event-based `<Route ExclusiveType="Event" GatewayDirection="Diverging"/>`.

Events (`Event/…`):
- `<StartEvent Trigger="None"/>`, `<EndEvent Result="None"/>`.
- Timer catch: `<IntermediateEvent Trigger="Timer"><TriggerTimer/></IntermediateEvent>` — **no duration property** is stored;
  put "15 menit" in the event name.
- Boundary: `<IntermediateEvent Trigger="Timer" Target="<host id>" IsAttached="true">` (**interrupting**, the default) and
  `<IntermediateEvent Trigger="Timer" Target="<host id>" Interrupting="false" IsAttached="true">` (**non-interrupting**).
  Absence of `Interrupting` = interrupting. Error boundary: `Trigger="Error"` + `<ResultError/>`.
- Message catch: `<IntermediateEvent Trigger="Message"><TriggerResultMessage><Message Id="<guid>"/></TriggerResultMessage>`.
- **Link events:** throw `<TriggerResultLink CatchThrow="THROW" Name="Pelayanan_x0020_Obat…"/>`, catch
  `<TriggerResultLink Name="…"/>`; name is XML-name encoded (space → `_x0020_`). The pair is matched by that name.
- Annotation: `Artifacts/Artifact ArtifactType="Annotation" TextAnnotation="…"` + `Associations/Association`.

## Bizagi behaviours worth remembering
1. **Link events must pair inside ONE process (one pool).** Throw in pool A + catch in pool B gives Validate errors:
   "There should be a Catch Link event with the name '…' in the process" / "…Throw Link event … in the same process."
   Fix: put both halves in a single pool (merge lanes) — do not keep two pools.
2. Non-interrupting is expressed only by the attribute `Interrupting="false"` on the boundary event (solid ring vs dashed ring in the UI).
3. Colours stored per element (BorderColor/FillColor as ints) are cosmetic; the generator uses Bizagi's defaults.
4. Names containing line breaks are stored as `&#10;`.
5. Bizagi re-saves files normalising details (e.g. adds `MarkerVisible`, rewrites the ModelInfo version). Do not diff files by text.
6. A single pool without lanes is valid (`<Lanes/>`).
7. Simulation data (`BPSimData.xml`) only needs the scenario shell (see above); generated files leave the scenario empty.

## NOT verified in any real Bizagi file (generator writes by analogy and reports a NOTE)
message **throw** intermediate event, message/timer start events, message/terminate end events, signal events, data objects and
data stores (the generator **skips** these in `.bpm` and tells the user to add them by hand or use `.bpmn`), loop/multi-instance
markers, text on pools. If the user supplies a Bizagi file containing one of these, read it with
`python scripts/create/bpm_edit.py list file.bpm` and the raw `Diagram.xml`, then update `bpm_io.py` and this list.

## Editing recipes (layout-preserving)
Use `scripts/create/bpm_edit.py` — it edits Diagram.xml in place and never touches coordinates:
```
python scripts/create/bpm_edit.py list in.bpm
python scripts/create/bpm_edit.py in.bpm out.bpm set-type "Memanggil pasien" user
python scripts/create/bpm_edit.py in.bpm out.bpm interrupting "Mengambil sampel" false
python scripts/create/bpm_edit.py in.bpm out.bpm gateway-type "Join lab" inclusive
python scripts/create/bpm_edit.py in.bpm out.bpm label-flow "Perlu lab?" "Membuat permintaan" "iya"
python scripts/create/bpm_edit.py in.bpm out.bpm rename "Task 2" "Menampilkan jumlah tagihan"
```
For structural changes (add/remove tasks, split/merge pools, move to another lane) edit the XML by hand with lxml following the
shapes above, then run `scripts/create/check.py`. Moving an element between lanes = changing its y so its centre lies in the target
lane band, and re-routing the connected waypoints (keep them orthogonal).
