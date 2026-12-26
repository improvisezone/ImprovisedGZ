# `.graphc` — GraphLib script graphs

- **Status:** Verified reader + structural ADF writer + node graph editor; decoded readable listing and JSON replica
- **Date:** 2026-12-22
- **Game build ID:** `17040772` (Steam)
- **Tool/version:** DECA b616 (ADF reader + text dump), `gz_scripts.py`, `gz_pack.py`, `gz_graph.py`, `gz_graph_editor.py`, ImprovisedGZ Studio 0.9.0
- **Confidence:** [C] confirmed on all 157 shipped `.graphc` files

## What it is

Generation Zero has no text scripting language and no script files in a text form. Its scripts are
**GraphLib 0.31.0.5 node graphs** stored as ADF (file magic ` FDA`, ADF header version 4). All 157
shipped graphs live under `graphs/` in the VFS (`graphs/<name>.graphc`). The ADF comment identifies
the schema as `graph.adf in GraphLib 0.31.0.5`; each file has one instance of type `Graph`.

The graph is event-driven data: typed nodes (`ONEVENT`, `SENDEVENT`, `ISBOOL`, `SETBOOL`,
`CHECKTRIGGER`, `WAITFORINTERACT`, `EXPRESSION`, `VARIABLEBOOL`, ...), typed values, and pin
connections. `EXPRESSION` nodes carry both an original expression string (for example
`x==true && y==false && z == true`) and a compiled `BYTECODE` string. There is no virtual machine
or compiler for a new text script language.

## Typedefs (from the ADF type table)

| Type | Fields |
|---|---|
| `Graph` | `Nodes` `A[Node]` |
| `Node` | `Values` `A[Value]`, `Connections` `A[Connection]`, `ClassHash` StringHash, `EditorId` uint32, `IsVariable` sint8 |
| `Value` | `NameHash` StringHash, `TypeHash` StringHash, `DataInt` sint32, `DataFloat` float, `DataString` string, `DataStringHash` StringHash, `DataVector3f` `IA[float]` (length 3) |
| `Connection` | `StartPinHash` StringHash, `EndPinHash` StringHash, `EndNodeId` uint16 |

`EditorId` is the node id printed in listings (`[node 16] ONEVENT`). `EndNodeId` is a **0-based
index into the `Node` array in file order**, not an `EditorId` (corrected 2026-12-22; the earlier
note was wrong). Example: in `host_only_oncreate.graphc` the `START` node (EditorId 15, array
slot 2) has a connection with `EndNodeId = 1`; array slot 1 is EditorId 16 (`ISHOST`), not
EditorId 1. `gz_graph.py` resolves links to EditorIds in memory and writes the current array
index for every connection at compile time, so adding or removing nodes keeps every link
correct. `gz_scripts.py` resolves the index to the target class/EditorId in listings and JSON
(`to_node_index`, `to_node_editor_id`). `StartPinHash` is a pin on the source node; `EndPinHash`
is a pin on the destination node.

### ADF v4 pointer layout used by the structural writer

- Instance payload is at `0x60` (comment `graph.adf in GraphLib 0.31.0.5` padded to `0x60`); the
  instance record is 24 bytes `<IIIIQ>` (`name_hash` 0x2d3d2802, `type_hash` 0x6379b4d2, offset,
  size, name index 0).
- `Graph` is a 16-byte struct at payload offset 0: array descriptor for `Nodes` (16 bytes:
  `data_offset u32`, `next_delta u32`, `count u32`, pad). `Node` is 48 bytes (`Values` descriptor,
  `Connections` descriptor, `ClassHash`, `EditorId`, `IsVariable` s8), `Value` is 40 bytes,
  `Connection` is 12 bytes (`StartPinHash`, `EndPinHash`, `EndNodeId` u16, 2 pad). Arrays are
  8-byte aligned in the payload; data order is node array, then per node values then connections,
  then string bytes (8-byte aligned, NUL terminated).
- **Pointer relocation chain:** every pointer slot is 8 bytes `(payload_offset u32,
  next_delta u32)` where `next_delta` is the byte distance from this slot to the next pointer
  slot (0 for the last slot). Pointer slots are the `Graph.Nodes` descriptor (offset 0), each
  node's `Values` descriptor (+0) and `Connections` descriptor (+16), and every value's
  `DataString` pointer slot (+16), even when unused. Slots are ordered by payload offset. The u32
  placed directly after the payload is the start word (`first_slot + 4`, always 4 here); the
  instance record size excludes the start word. Saving without this chain breaks the file.
- After the instance record: 9 typedefs (872 bytes, fixed schema), string-hash table (entries
  `name\0` + `<II` hash, 0, sorted by hash ascending), name table (25 fixed names).
- String values live in a payload pool; `DataString` stores `(offset, chain_delta)`; the offset 0
  means empty. `DataStringHash` is `0xdeadbeef` for non-hash types; for `ENUM` and `HASHSTRING` it
  holds the Jenkins lookup3 hash (`deca.hashes.hash32_func`) of the member name, which is also
  listed in the string-hash table. `VECTOR3F` uses the inline 3-float array layout (offset filled
  per element by the engine at load; writer stores 0 in the struct field and does not chain it).
- Typedef constants: `Graph` 0x6379b4d2, `A[Node]` 0x870d89ae, `Node` 0xe3408bec, `A[Value]`
  0x9f220774, `Value` 0x288a448a, `StringHash_48c5294d_4` 0xc03f64bf (flags 0x18001, et
  0x48c5294d), `IA[float]` 0xe8541f6e (mt 4, size 12, et f32 0x7515a207, element_length 3, flags
  0x8007), `A[Connection]` 0xaf94bb3e, `Connection` 0x03ce6e38 (flags 0x8001). `Node.IsVariable`
  member type is s8 0x580d0a62.

### Value type discriminator (`TypeHash`)

| Type name | Stored in | Display |
|---|---|---|
| `BOOL` | `DataInt` | `true` / `false` |
| `INT`, `UINT` | `DataInt` | decimal |
| `ENUM` | `DataInt` (+ optional `DataString` member) | member string or decimal |
| `FLOAT` | `DataFloat` | decimal |
| `STRING` | `DataString` | quoted string |
| `STRINGHASH` | `DataStringHash` | `"DB:name"` or `None` or hex hash |
| `VECTOR3F` / `FLOAT3` | `DataVector3f` | `[x, y, z]` |
| `BYTECODE` / `BYTE`/`BYTES`/`RAW` | `DataString` bytes | `bytes[N] <hex>` |

Other `Data*` fields of a `Value` are zero/default for the active type.

## Readable forms

For every `.graphc` the decoder writes three files under `decoded/scripts/graphs/`:

| File | Content |
|---|---|
| `<name>.graphc.txt` | readable listing: header, node types, event names, variable names, node blocks in file order (editor id shown), values and pin connections |
| `<name>.graphc.json` | exact structured replica: `format`, `graphlib_version`, `source`, `node_count`, `connection_count`, and every node with `id`, `class`, `class_hash`, `is_variable`, all values (`name`, hashes, type, raw number/string/hash/vector/bytecode, display) and all connections (`from_pin`, `from_pin_hash`, `to_node_id`, `to_pin`, `to_pin_hash`, `to_node_class`) |
| `<name>.graphc.adf.txt` | exact DECA ADF text dump — the editable replica |

Listing example (format, not game data):

```text
# Script: graphs/example.graphc
# GraphLib 0.31.0.5 graph: 3 nodes, 2 connections
# Node types: ISHOST x1, SENDEVENT x1, START x1
# Events: "[RECEIVE] Example"
# Readable decode of the game node graph (not original source code).
# Exact editable replica: use the ADF dump (or the .json replica).

[node 2] SENDEVENT
    NAME = "[SEND] Example"
    EXPOSE = true

[node 15] START
    OUT -> node 1.IN

[node 16] ISHOST
    TRUE -> node 0.IN
```

## Editable replica and writer

The exact editable form is the DECA ADF dump (`*.graphc.adf.txt`). In ImprovisedGZ Studio open a
`.graphc` and choose **Exact editable ADF data** in the view drop-down. Value edits compile back
with `DecaText.compile_adf` → `gz_pack.adf_compile`:

- same-length or shorter strings in `DataString` (for example node event names, expression
  strings, bytecode strings); longer strings are rejected with `PackError`;
- numbers, floats, enums, bitfields and string-hash fields (hex);
- values inside existing connections (`StartPinHash`, `EndPinHash`, `EndNodeId`).

The writer is patch-based: the original binary is the base and only changed leaves are written at
their original file offsets. It rejects structure edits: adding/removing nodes, values or
connections, renaming fields, or changing array lengths. The string patch keeps the stored string
offset metadata untouched and only rewrites the bytes in place.

The readable listing and JSON are read-only views; they are not compiled directly. Use the exact
ADF view to edit and compile values in place, or the **Node graph editor** to change structure.

## Structural writer (`gz_graph.py`) and node graph editor (`gz_graph_editor.py`)

`gz_graph.py` parses the binary directly (`parse_binary(raw) -> graph dict`) and builds a complete
new binary from the model (`serialize(graph) -> bytes`) without patching the original. It supports
any node count, any connection count, longer strings, and arbitrary value edits. It validates the
graph first (`validate_graph`: unique EditorIds, connection targets exist, pins present, no NUL in
strings) and raises `ValueError` on invalid input. All schema tables (9 typedefs, 25 name-table
entries) are generated from code constants; every referenced hash name is written to the
string-hash table. `serialize` returns the relocation chain and start word described above.

`resources/graphc_catalog.json` is built by `python gz_graph.py catalog <graphs_dir> <out.json>`
from the 157 shipped graphs: 162 node classes with class hash, use count, value schema
(name/type/hashes + most common default or enum/hash choices), observed output pins and incoming
input pins. It contains only names, hashes and schema metadata, no game asset data.

In ImprovisedGZ Studio the `.graphc` view is **Node graph editor**:

- canvas with nodes, value summaries, input pins (left, green) and output pins (right, blue),
  and edges; click a node or edge to select, drag nodes to move them; **Auto Layout** re-packs;
- zoom controls (- / + / Fit, Ctrl+wheel, Ctrl+plus/minus/0, scale 30%-250%), middle-drag pan,
  wheel/Shift+wheel scroll, **Center Sel.**, and auto-fit after load/layout;
- **Find** box (Ctrl+F): matches node class, `#id`, value text and pin names; Enter / F / Next /
  Prev cycles matches and centers the node; matching nodes get a cyan outline;
- **Nodes...** jump dialog: searchable list of all graph nodes with values/connections preview;
  double-click or Enter selects and centers the node;
- side panel edits all value types (bool, int, float, string, hash/enum with catalog choices,
  vector, hex bytes) and `IsVariable`; **Apply Values** writes edits to the model;
- **Add Node...** dialog searches the catalog by class, value, pin or type, has a scroll bar and
  an optional most-used-first sort, shows the class schema/choices/pins, and adds a node with
  catalog default values and a fresh EditorId; **Delete Selected** removes a node with its
  incoming/outgoing connections or a selected connection;
- click an output pin then an input pin to add a connection (Esc cancels); a connection is stored
  as source pin hash + target pin hash + target EditorId and compiled to the target array index;
- **Compile & Save As...** / **Compile & Overwrite Original** validate, serialize and write;
  overwrite creates a `.bak` copy and re-reads the saved file;
- the view drop-down also keeps **Readable graph** and **Exact editable ADF data** (patch-based
  value edits via `gz_pack.adf_compile`).

## Verification (build 17040772)

- Bulk decode of all 157 graphs: 157 ok, 0 errors; 3 outputs each (471 files) under
  `decoded/scripts/`.
- `graphs/host_only_oncreate.graphc`: same-length string edit (`[SEND] Host trigger` →
  `[SEND] Host triggeX`) compiled (1 op) and re-decoded with the new text present; shorter string
  edit compiled and re-decoded; longer string rejected with `PackError`.
- Existing connection `EndNodeId` edit compiled (1 op).
- Untouched ADF text compiles with 0 ops and returns the original bytes.
- ImprovisedGZ Studio selftest: script listing + JSON replica (177 nodes, 376 connections for
  `graphs/interact_door.graphc`) and script string edit compile/re-decode pass.
- Structural round-trip: all 157 `.graphc` files (including `graphs/strategic_war/`)
  `parse_binary -> serialize -> parse_binary` match semantically (nodes, values, connections), and
  DECA `Adf.deserialize` reads back every serialized file with the correct node count (157/157;
  earlier run on the 156 top-level graphs also 156/156).
- Structural edit test (`host_only_oncreate.graphc`): add a catalog `ONEVENT` node, change a
  string to a longer value, add `SENDEVENT.OUT -> ONEVENT.RECEIVED`; serialize, re-parse and DECA
  decode show 4 nodes / 3 connections with the new node; deleting a middle node and its links
  recompiles to a valid 3-node graph; invalid connections and NUL strings are rejected.
- Typedef block and name table regenerate byte-identically to the shipped files.
- GUI smoke test (Tk withdrawn, `host_only_oncreate.graphc`): load 3 nodes/2 connections, select
  node 2, change `NAME` to a longer string, Add Node `ONEVENT` from catalog, add a connection,
  compile to 2010 bytes and DECA-decode 4 nodes; delete the node and a connection and recompile;
  view switch editor <-> Readable graph <-> Exact editable ADF data works.
- ImprovisedGZ Studio selftest (`python gz_asset_studio.py --selftest`) checks structural round-trip,
  catalog class count and node insertion (see `graph_editor` in the JSON output).
- In-game load test of a modified `.graphc` in `dropzone`: not done (`[?]`).

## Open questions

- Meaning of `BYTECODE` tokens (for example `xt=`, `xy&`) is not documented; expressions are read
  from the original `EXPRESSION` string. [V]
- Whether the game accepts every structural edit (for example a new node class or a connection
  the original graph logic did not expect) is not yet tested in-game. [V]
- The exact pin set of a node class is inferred from catalog usage (observed pins), so a pin that
  no shipped graph uses is not offered in the editor; connection fields can still be edited in the
  Exact editable ADF data view. [V]
- Other GraphLib schema versions are not present in this build; the structural writer uses the
  fixed GraphLib 0.31.0.5 schema constants. [V]
