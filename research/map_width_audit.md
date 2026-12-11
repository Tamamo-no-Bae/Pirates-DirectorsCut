# Map width audit: widening the sailing world eastward (462 -> ~800-900 columns)

Date: 2026-12-08. Read-only research on `orig/Pirates.exe` (GOG) + `decomp/all.c` + our patch scripts.
Method: grep of the decompile; a linear capstone sweep of .text (skipdata) for immediates/displacements; a second
byte-scan with back-verification (`tools/refscan.py`) to catch what the linear sweep misaligned; a scan for
*derived* constants (k*0x1CE+c, 0x1CE*0x125*m+c, (0x1CE+c)*1000 / *1e6, world units, 2W+c...); a float/double
scan of .rdata/.data (no width floats exist: 1804.8 / 1749.2 / 1848 are integer compares in ship-pos/1000 units).
Work files (scratch, regenerable): grid ref list = Appendix A.

Notation: W = width in cells (0x1CE = 462 now), H = 0x125 = 293 (unchanged). Cell index = x*H + y. Because the
layout is x-major, **every old grid is exactly the first 462*293 bytes of the widened grid** (columns 0..461), and
new columns are appended at the end. That makes data conversion and save compatibility easy (see section 3).

---------------------------------------------------------------------------------------------------------------
## 0. Short answer

* 7 static BSS grids depend on W (one byte, one word grid of each type). They are packed back to back
  (0x72CD80 .. 0x8142F4, plus 0x877520 .. 0x8B96AC) with live globals directly after them, so **none can grow in
  place: all 7 must be relocated** to a new zero-filled section (~ W*293*9 bytes = 2.2 MB at W=850).
* Relocation = rewriting **206 absolute disp32/imm32 references** in ~33 functions (list in Appendix A; all are
  plain `[reg + base]`, `push base`, `mov reg, base`, or base +/- 1/0x124/0x125/0x126/0x24A). Mechanical with a
  script, but it must be complete: a missed one silently reads the old (stale/zero) array.
* **~60 width-dependent constant sites** besides the relocation (section 2): ~40 are plain constant swaps, ~12
  need small logic/region changes, ~8 are art/UI-dependent (strategic-map projections).
* Our own caves: 3 places (code51 bounds 461 x2 + 3 grid refs, waterfall 1 grid ref, patch_bounds playable area).
* Save: 4 grids are saved (piratemap, piratemapz, landmark grid 0x76EF10, flags/reef grid) + 1 table with packed
  `y*0x1CE + x` keys. Backward-compatible layout (old blocks unchanged = first 462 columns, extra blocks appended
  after the last block) is feasible; old saves just get the new columns from the data files on load.
* Pick **W = 2 mod 4** (e.g. 798, 850, 862, 898): the clear/copy loops are `rep stosd/movsd` of size/4 dwords
  plus one trailing word store; that only stays in bounds when W*293 = 2 mod 4 (true for 462). W must also stay
  **< ~925** or octile distances in ship units (`dy + 2*dx`, 1e6 per cell) overflow int32.
* The game contains its own **map data generator**: if `piratemap.dta` is missing, a new game samples the 3D
  terrain (FUN_004E7060) for every cell and writes `assets/data/piratemap.dta`, `piratemap8.dta`, `piratemapz.dta`
  (+ a debug `piratemap.txt`). Once the new terrain tiles exist in landscape.ini, this can generate the wider data
  files for us (after the size constants and the txt-dump stack buffer are patched, see 2.3).

---------------------------------------------------------------------------------------------------------------
## 1. Grids whose size depends on W

All are static BSS (inside .data VirtualSize 0x1D7210, raw size 0x11000 -> zero-initialised), x-major, index
x*0x125+y. Sizes below are for W=462. "Next" = what starts right after the end (relocation needed in all cases).

| Grid (our name) | Addr | Elem | Size | Init / clear | Load / save | Next in memory |
|---|---|---|---|---|---|---|
| nav: distance to land 0..5 | 0x72CD80 | u8 | 0x210C6 | rebuilt by FUN_004446C0 (fill 0x05 via `rep stosd` 0x8431 + word; flood FUN_00444620) after new game and after load (0x4024xx: `if !DAT_0073b330 -> FUN_004446C0`) | not saved | 0x74DE48 flags |
| flags (bit0 town cell, bit1 reef/obj drawn, bit2 reef) | 0x74DE48 | u8 | 0x210C6 | zeroed in new game 0x46C94D (0x8431 dwords + word) | **saved** (0x4018A9..) | 0x76EF10 |
| landmark/feature grid (0xFF none, 0x0C town, 0x10 hill feature, 0x11 lost city/treasure, 0x12 flatten, 0x13.. landmark types) | 0x76EF10 | u8 | 0x210C6 | set to 0xFF in new game 0x46C95E (0x8431 + word); placement in FUN_0046C8D0 and FUN_00491940 (malloc copy) | **saved** (0x401849..) | 0x78FFD8 |
| piratemap8 (raw 9-bit land samples) | 0x78FFD8 | u8 | 0x210C6 | loaded from piratemap8.dta in new game 0x46CAAB; only used by the generator | not saved | 0x7B10A0 |
| piratemap (land count 0..9) | 0x7B10A0 | u8 | 0x210C6 | piratemap.dta 0x46CA05 at new game; town cells forced to 9/1; malloc backup copy 0x46CE11 | **saved** (0x401A70..) | 0x7D2168 |
| piratemapz (terrain height cache, s16, -1 = unknown; updated at runtime by FUN_004E7060/FUN_00465DB0) | 0x7D2168 | s16 | 0x4218C | filled 0xFFFFFFFF 0x46C93F (0x10863 dwords), then piratemapz.dta 0x46CA58 | **saved** (0x401819..) | **0x8142F8 ship table** |
| pathfinder cost (u16) | 0x877520 | u16 | 0x4218C | cleared per route in FUN_004750C0 0x4753F0 (0x10863 dwords) | not saved | 0x8B96AC (nVisible counter), 0x8B96B0/B4 player cell y/x |

Heap / dynamic objects that scale with W (constant swap only):
* `malloc(0x210C6)` scratch copies of piratemap (0x46CE11, new game) and of the landmark grid (0x491947, FUN_00491940).
* Generic A* object (FUN_00502CD0, called once from FUN_00445410 with w=0x1CE in EAX @0x44549B, h=0x125 pushed):
  allocates w pointers + w*h*0x28 bytes on the heap (5.4 MB now, ~10 MB at W=900). Callbacks LAB_00445370
  (heuristic) and LAB_004453B0 (cost: reads nav and piratemapz, i.e. 2 of the relocation refs). Used for the
  "plot a route to ship/town" feature (FUN_00445410 callers at decomp ~32985/32991/33042).
* Packed cell keys **y*0x1CE + x** in the landmark-name table 0x862110 (256 x {type, key, name}, 0xC00 bytes,
  saved): writer FUN_004887D0 (only called from the new-game landmark loop 0x46D295 / 0x46DC41), reader FUN_00493440
  @0x494320 (`imul ecx, ecx, 0x1ce`). Not a grid but width-dependent and saved (see 2.6 / 3).

Not width dependent (checked): wind is a single global (DAT_007253BC, "Wind: @NUM"), no current/wind tables; the 3D
terrain is data-driven by landscape.ini tiles (no world-size constant in FUN_004E7060/FUN_004E7510); city tables,
ship table, route table 0x722A10 are position-based (cityloc.dta data). pm8 is only touched by the generator.

---------------------------------------------------------------------------------------------------------------
## 2. Code sites that depend on W (besides the 206 base references of Appendix A)

Legend: **S** = simple constant swap; **L** = needs logic/region decision; **A** = art/UI dependent; **D** = derived.

### 2.1 Grid sizes / clear counts / end pointers (all S unless noted)
| VA | Function | Instruction | What |
|---|---|---|---|
| 0x401819 / 0x401836 | FUN_004014A0 save/load | push/cmp 0x4218C | piratemapz block (see 3) |
| 0x401849 / 0x401866 | " | push/cmp 0x210C6 | landmark grid block |
| 0x4018A9 / 0x4018C6 | " | push/cmp 0x210C6 | flags block |
| 0x401A70 / 0x401A8D | " | push/cmp 0x210C6 | piratemap block |
| 0x4446C5 | FUN_004446C0 nav rebuild | mov ecx,0x8431 (+word store) | fill nav with 5 |
| 0x444757 | FUN_004446C0 | cmp eax,0x20FA1 (**D** = size-0x125) | x loop end (x = 1..W-2) |
| 0x46C93F | FUN_0046C8D0 new game | mov ecx,0x10863 | clear piratemapz (dwords) |
| 0x46C94D / 0x46C95E | " | mov ecx,0x8431 | clear flags / landmark grid |
| 0x46CA05+0x46CA11 | " | mov eax/push 0x210C6 | read piratemap.dta |
| 0x46CA58+0x46CA64 | " | mov eax/push 0x4218C | read piratemapz.dta |
| 0x46CAAB+0x46CAC3 | " | mov eax/push 0x210C6 | read piratemap8.dta |
| 0x46CB82 | " generator | cmp ebp,0x8142F4 (end of piratemapz) | x loop end of the sampler (y < 0x47888 stays) |
| 0x46CBAA / 0x46CBDD / 0x46CC0A | " generator | push 0x210C6/0x210C6/0x4218C | _write of the 3 .dta files |
| 0x46CE11 | " | push 0x210C6 | malloc piratemap backup |
| 0x46CE1E / 0x46CE94 | " | mov ecx,0x8431 | copy piratemap to/from backup |
| 0x4753F0 | FUN_004750C0 pathfinder | mov ecx,0x10863 | clear cost grid per route |
| 0x4918BC | FUN_004917A0 | cmp ecx,0x210C6 | loop end (re-mark town cells 0x0C) |
| 0x491947 | FUN_00491940 | push 0x210C6 | malloc landmark backup |
| 0x49195C / 0x491CB8 | " | mov ecx,0x8431 | copy landmark grid to/from backup |
| 0x491C1D | " | cmp ebp,0x210C6 | loop end (nearest free landmark search) |
| 0x4E8D3B | FUN_004E8B60 terrain init | cmp ebx,0x78FFD6 (end of landmark grid) | x loop end (landmark terrain flattening objects) |
| 0x4ED6CC | FUN_004ED490 terrain init | cmp ebx,0x78FFD6 | same, type 0x12 |

Note the end-pointer compares (0x46CB82, 0x4E8D3B, 0x4ED6CC) are relocation refs *and* size dependent: new value =
new base + new size. Trailing word stores after each `rep stosd/movsd` require W = 2 mod 4 (or patch them).

### 2.2 x bounds checks (S)
| VA | Function | Instruction | What |
|---|---|---|---|
| 0x444678 | FUN_00444620 nav flood | cmp eax,0x1CE | neighbour x < W |
| 0x463D97 | FUN_00463CD0 cell streaming around player (calls FUN_00465DB0 per cell; also debug cell text with 0x85A164&0x20) | cmp eax,0x1CE | |
| 0x46AB14 | FUN_00467F90 AI ship tick | cmp esi,0x1CE (decomp `0x1cd < x`) | off-grid ship -> deleted / famous ship teleported to a port |
| 0x474FAF | FUN_00474F10 route backtrack | cmp eax,0x1CE | |
| 0x47539A / 0x475531 / 0x47568A | FUN_004750C0 pathfinder | cmp ecx/eax,0x1CE | 3 neighbour checks |
| 0x4919D3 | FUN_00491940 treasure / lost-city site pick | mov ecx,0x1CE (rand % W) | random x over the whole map (then filtered) |

### 2.3 New-game generation (L)
| VA | What | Change |
|---|---|---|
| 0x46CF41 (`mov ecx,0x194`) + 0x46CF4A (`add esi,0x33`) | random minor-town cell x = rand%404 + 51 -> x 51..454; y = rand%0x107+0x14 (0x46CF54/0x46CF62); region test 0x46CFA8 `3y+2x > 0x207`, y in (0x20,0xF6) | L: widen the x range (0x194 -> W-58) and decide whether the new east gets towns; the 10000-try loop and 0x80 slots stay |
| 0x46D144 `lea ecx,[esi+0x1CE]`, 0x46D153 `lea eax,[edx+ecx-0x1C9]`, 0x46DC5D `add ecx,0x1CE` | landmark pass: key = y*0x1CE + x for FUN_004887D0; the hash start is derived from the same register (-0x1C9 = -(0x1CE-5)) | S+D: change 0x1CE and 0x1C9 together, or keep 0x1CE if the key format is changed elsewhere consistently (see 2.6) |
| 0x46DC8D `cmp eax,0x39D` | landmark pass x loop end (counter = 2x+5, stops at x = 460) **D** = 2W+1 | S |
| 0x46DC63 `cmp ebp,0x124` | y loop end | unchanged |
| 0x46CC73 `cmp eax,0x1CE`, 0x46CC80 `push 0x1CF`, memset 0x73 dwords | piratemap.txt debug dump in the generator branch: writes one row of W+1 chars into a **0x1CF-byte stack buffer** (acStack_1e0) | L: skip the txt dump (jmp over 0x46CC1A..0x46CCB0 region) or the stack overflows at W > 462 |

### 2.4 Treasure / lost-city placement (FUN_00491940), land expeditions (L)
* 0x4919D3 rand % 0x1CE (S, above), 0x491A60 `cmp ecx,0x6AC34` (x*1000 <= 437300 = world 1749.2, the vanilla
  walking limit): L - should follow the new walking limit (FUN_00460F50), otherwise no treasure ever lands in the
  east. y limits 15000/280000 unchanged.
* Walking bounds in FUN_00460F50 (below).

### 2.5 Playable area FUN_00460F50 (L, rewrite the rules) - also edited by our patch_bounds.py
Units: x,y = ship pos / 1000 (cell*1000; world = /250).
| VA | Vanilla | Our patch | Meaning |
|---|---|---|---|
| 0x460F77 | cmp edi,0x41EB0 (y 270000) | 287500-1 | NE corner rule (x > 215000 & y > limit) |
| 0x460F83 | cmp esi,0x347D8 (x 215000) | - | NE corner x |
| 0x460FA1 / 0x460FD7 | 0x1017DF80 / 0xCD0A3C0 (270e6 / 215e6) | 0x460FA1.. -> 287500000 | NE push-back y / x |
| 0x460FFF/0x46100F | 270000000 | 287500000 | NE push-back y |
| 0x46101E | cmp esi,0x6E280 (x 451200, world 1804.8) | - | **east edge, sailing** |
| 0x46103A / 0x461054 | cmp/mov 0x1AE4C400 (451.2e6) | - | east push-back x |
| 0x46106F | cmp edi,0x8778 (y 34680) | - | SE corner y (with x > 437300 at 0x461063) |
| 0x461063 / 0x461089 / 0x4610B5 / 0x4610C1 | 0x6AC34 / 0x1A10AB20 (437.3e6) | - | SE corner x + push-back |
| 0x46117D | cmp 0x445C0 (y 280000) | 287500-1 | walking y |
| 0x461185 | cmp esi,0x6AC34 (x 437300) | 447500-1 | **walking east edge** |
| 0x4611BA / 0x4611C2 | 0x1A10AB20 | 447500000 | walking clamp x |
| 0x4611E3 / 0x4611EB | 0x10B07600 | 287500000 | walking clamp y |
Logic change: the sailing east edge must move to ~W-10 cells, the SE/NE corner rules re-thought for the new coast.

### 2.6 Packed keys (L, saved data)
* Landmark-name table 0x862110: key = y*0x1CE + x. Writer FUN_004887D0 (args from 0x46D295/0x46DC41, keys built at
  0x46D144/0x46DC5D), reader FUN_00493440 @0x494320 `imul ecx,ecx,0x1CE` then `+x`. With x >= 462 keys collide
  (key(y,x) = key(y+1,x-462)). Fix: new multiplier at all 3 sites (+0x46D153 derived), and convert keys of old
  saves on load (k -> (k/462)*Wn + k%462). Alternatively keep 0x1CE and accept rare wrong landmark names on
  treasure maps (it is only a name lookup with exact match; low impact).

### 2.7 Strategic-map / map-art projections (A)
FUN_0044A670(eax=value, edx=origin, [range, scale, offset]) = (value-origin)/range*scale+offset.
| VA | Function | Args | Use |
|---|---|---|---|
| 0x444A9A | FUN_00444A90 | x: range 0x70CB0 (462000), 800 px, +100 | main Caribbean map: town/ship positions on the parchment |
| 0x444AB8/0x444ABD | " | y: 0x47888 (293000), 640 px, +5 | (height, unchanged unless art aspect changes) |
| 0x44B2E0 | FUN_0044A710 | x: 0x1CE, 0x118 px, +0x108 | small map marker (status/log screen) |
| 0x44B3D2 | " | x: 0x70CB0, 0x118, +0x108 | 2nd marker on same map |
| 0x4B6607 | FUN_004B6070 | x: 0x1CE, 0x10E px, +0x104 | "You are here." map (decomp 99589) |
| 0x4B74AA | FUN_004B6F60 | x: 0x1CE, 0x10E px, +0x104 | same, second screen (decomp 100148) |
* These need new parchment art covering the wider world; then range (W or W*1000) and pixel scale/offset are
  constant swaps. FUN_00444770 (label overlap avoidance) uses fixed *screen* positions (0x19A, 0x241/0x166,
  0x1CC/0x18C, 0x1A3/0x1AC) tied to the vanilla art - retune or leave.
* Also check scroll/zoom clamps of the map screen once art exists (not found as width constants).

### 2.8 Sentinels / gameplay distances (S, optional)
| VA | Function | Value | Use |
|---|---|---|---|
| 0x44D1DC | FUN_0044D1D0 | mov ebp,462000000 | "infinite" distance start (1e6 units) - raise to W*1e6 |
| 0x462EDC | FUN_004612B0 | mov ebp,0x70CB0 | "infinite" distance (1000 units) |
| 0x4139CB | FUN_00413710 | (same_nation+1)*0x1CE/6 | a max-distance rule (77/154 cells); gameplay, can stay |

### 2.9 Our patch scripts
* `patch_venice_tables.py` code51 (route-failure relocate, ~line 4890): `cmp esi, 461` / `cmp eax, 461` (2 x
  bounds), `imul ..., 293` (fine), grid refs `[eax+0x72cd80]` x2, `[eax+0x7b10a0]`, `[eax+0x74de48]` -> relocate.
* `patch_venice_tables.py` waterfall cave (~line 5180): `[eax+0x7b10a0]` -> relocate.
* `patch_bounds.py`: the whole playable-area table above.
* Bermuda cell constants (389, 282) etc. are positions, unaffected. No cave adds save blocks.
* The relocation script should run last in build_exe.py (after all caves), and rescan the .pmod section too.

### 2.10 Not width-dependent but worth knowing
* Pathfinder FUN_004750C0: 1024-entry queue and budget = distance/2 + slack (FINDINGS 35). Wider ocean = longer
  routes; long east-west routes may need a larger queue/slack (risk, not a constant swap).
* Int overflow: octile distance in ship units (`d = min + 2*max`, 1e6/cell) peaks at 2*W*1e6 + 293e6; fine for
  W <= ~925. Keep W <= 900.
* Europe exits / treasure-fleet spawn are cityloc.dta slots 45/46 (data); move them east if desired.
* 3D terrain: needs new landscape.ini [TerrainN] tiles (+ _H/_T bmp) for the new area; the code is data driven.

---------------------------------------------------------------------------------------------------------------
## 3. Savegame

Header (FUN_00401EE0 save / load ~0x4024E0): name string, player cell x,y, **version dword = 100** (written @0x402239
`mov [esp+0x2c],0x64`; load @0x4024E9 `cmp eax,0x64` -> mode 1, else mode 2 = older layout). Then FUN_004014A0
serialises fixed blocks in this order (sizes for mode 1):
`0x85A158 4, 0x72C774 4, names(var), 0x85A154 4, 0x85A150 4, 0x85A164 4, 0x869A70 0xD8, ships 0x8142F8 0x45C00,
cities 0x860B68 0x1000, 0x85BF70 0x4A00, 0x862D10 28000, 0x859EF8 0x200, 0x85A168 0x100, 0x85A150 4, 0x85A970 0x800,
0x85A8B0 0xC0, 0x85A100 4, **piratemapz 0x7D2168 0x4218C**, **landmarks 0x76EF10 0x210C6**, 0x85A270 0x520,
**flags/reefs 0x74DE48 0x210C6**, **landmark names 0x862110 0xC00 (y*0x1CE+x keys)**, 0x722A08 4, 0x722A0C 4,
0x861FF8 0x118, 0x861B78 0x480, 0x7253B0 4, 0x85A160 4, 0x7253B4 4, cityloc 0x85B170 0x800,
**piratemap 0x7B10A0 0x210C6**, 0x85A790 0x120, 8, 0x8C84B8 4, names(var), 0x8CA92C 4` (end of file).
Every block is `push size; push base; call read/write; cmp eax,size` -> success flag. Grid data = 0xA5352 bytes now.

Width-dependent: the 4 grid blocks + the key format of 0x862110. (Save1 reef grid is at file offset 0xB72D3.)

**Backward-compatible layout (feasible):**
* Keep the 4 grid blocks at their places with the *old* size 0x210C6/0x4218C: because the grids are x-major these
  bytes are exactly columns 0..461 of the wide grids, so only the push size / cmp size (8 sites) change meaning,
  the base pointers are the relocated ones.
* After the last block (0x8CA92C) append one extension record: magic/version + W + the tail columns
  [462*293 .. W*293) of the 4 grids (+ wide-format landmark-name keys if the key format changes). Hook point: the
  end of FUN_004014A0 (after 0x8CA92C), both directions (DAT_0072C770 = direction flag).
* Loading an old save: the read of the extension returns 0 bytes -> fill the tail columns from the data files
  (piratemap/piratemapz from the new .dta, landmark grid 0xFF + run the landmark rule for x >= 462, flags 0) and
  convert landmark-name keys; nav is rebuilt anyway (FUN_004446C0 after load). New east towns would not exist in
  old games (cityloc/city table come from the save) - acceptable or add a migration.
* The vanilla exe ignores trailing data, so it can still load new saves (map east of 462 just missing).
* Optional: bump the version dword to 101 for clarity - but the loader treats any value != 100 as the *old*
  mode-2 layout (0xB8 / 0x1C00 blocks), so 101 needs a patch at 0x4024E9; detecting the extension by its magic
  avoids touching the version at all.

---------------------------------------------------------------------------------------------------------------
## 4. Estimate

| Group | Sites | Kind |
|---|---|---|
| Grid base references to relocate (Appendix A) | 206 (nav 18, flags 15, landmarks 48, pm8 4, piratemap 57, piratemapz 53, cost 11) in ~33 functions, + 6 in our caves | mechanical (script), risky only if incomplete |
| Size/clear/copy/end constants (2.1) | 33 | S |
| x bounds (2.2) | 8 | S |
| Sentinels (2.8) | 2 (+1 optional) | S |
| Generator / town / landmark loops (2.3) | ~8 | 4 S/D, 4 L (town x range, txt dump) |
| Treasure site + playable area (2.4/2.5) | ~16 immediates in 2 functions | L (rules) |
| Packed keys (2.6) | 4 + save conversion | L |
| Map projections (2.7) | 6 (+label table) | A (needs new map art) |
| Save extension (3) | 1 hook + loader fallback | L (new cave) |
| Our caves (2.9) | 2 bounds + 4 grid refs + patch_bounds | S |

Roughly: **~60 constant sites** (about 40 trivial swaps, ~12 small logic changes, ~8 art-dependent) plus the
**206-reference relocation**, plus 2 new caves (save extension, old-save tail fill / key conversion).

**Risky items**
1. Relocation completeness: 206 refs found by two independent scans (linear sweep + byte scan); refs with unusual
   offsets could still hide (e.g. a base+k*0x125 displacement in code that was not disassembled). Mitigation: after
   patching, scan the patched exe for any disp32 in the old ranges 0x72CD80-0x8142F4 / 0x877520-0x8B96AC (except
   ship table 0x8142F8+), and run with the old ranges unused (they are still mapped, so a missed ref fails silently
   -> optionally fill the old area with a canary pattern at startup and check it).
2. `rep stosd` trailing word stores (W = 2 mod 4) and the 0x1CF-byte stack buffer of the piratemap.txt dump.
3. The landmark-name key format (saved) and FUN_00444770 / map-art coordinates.
4. Data: new piratemap*.dta must match the new terrain; generating them with the built-in generator needs the
   terrain tiles loaded at new-game time and the txt dump disabled.
5. Pathfinder queue/budget for long routes; AI ships spawned/routed to new eastern ports.
6. Gameplay rules with hard-coded geography: town placement (3y+2x>0x207, y 0x20..0xF6), playable-area corners,
   treasure x <= 437300, landmark loop.

---------------------------------------------------------------------------------------------------------------
## Appendix A. Grid references (relocation list)

Columns: grid, offset from grid base (decimal; -294/+294 etc. = neighbour cells), instruction VA, containing
function (FUN_004451f0 here = LAB_004453B0, the A* cost callback), instruction text. "[lin]" = found only by the
linear sweep (SIB-scaled forms the byte scanner missed). Grids: nav 0x72CD80, flags 0x74DE48, g76EF10 (landmarks),
pm8 0x78FFD8, pm 0x7B10A0, pmz 0x7D2168 (word grid: +586 = +0x125 cells), cost 0x877520 (word grid).
Offsets +135366/+270732 are end pointers (base+size).

```
pmz         +0 00401823 FUN_004014a0  push 0x7d2168
g76EF10     +0 00401853 FUN_004014a0  push 0x76ef10
flags       +0 004018b3 FUN_004014a0  push 0x74de48
pm          +0 00401a7a FUN_004014a0  push 0x7b10a0
pm          +0 004044fa FUN_00404220  mov byte ptr [ecx + edx + 0x7b10a0], 0
pm          +0 00413236 FUN_004131d0  mov cl, byte ptr [ecx + esi + 0x7b10a0]
pm          +0 00413259 FUN_004131d0  mov cl, byte ptr [ecx + esi + 0x7b10a0]
pm          +0 0041327c FUN_004131d0  mov cl, byte ptr [ecx + esi + 0x7b10a0]
pm          +0 0041329f FUN_004131d0  mov cl, byte ptr [ecx + esi + 0x7b10a0]
pm          +0 004132d8 FUN_004131d0  cmp byte ptr [eax + esi + 0x7b10a0], bl
pm          +0 00413ec0 FUN_00413710  mov dl, byte ptr [ecx + eax + 0x7b10a0]
g76EF10     +0 00439fca FUN_00438e30  cmp byte ptr [ecx + esi + 0x76ef10], 1
nav         +0 00444637 FUN_00444620  movsx ecx, byte ptr [eax + ebp + 0x72cd80]
nav         +0 00444641 FUN_00444620  lea eax, [eax + ebp + 0x72cd80]
pm          +0 0044468f FUN_00444620  cmp byte ptr [edx + ecx + 0x7b10a0], 1
nav         +0 004446cf FUN_004446c0  mov edi, 0x72cd80
pm          +0 004446f2 FUN_004446c0  cmp byte ptr [eax + edi + 0x7b10a0], bl
nav         +0 004446fb FUN_004446c0  mov byte ptr [eax + edi + 0x72cd80], 0
pm          +0 00444728 FUN_004446c0  cmp byte ptr [edx + ecx + 0x7b10a0], bl
nav         +0 004453d9 FUN_004451f0  movsx ecx, byte ptr [esi + 0x72cd80]
pmz         +0 004453e9 FUN_004451f0  movsx eax, word ptr [esi*2 + 0x7d2168]
pm          +0 0044ea9e FUN_0044ea90  cmp byte ptr [eax + edi + 0x7b10a0], 5
pm          +0 0044ead4 FUN_0044ea90  cmp byte ptr [edx + edi + 0x7b10a0], 5
nav         +0 0045a543 FUN_0045a160  cmp byte ptr [eax + ecx + 0x72cd80], 1
pm          +0 00463e12 FUN_00463cd0  movsx edx, byte ptr [edi + ebx + 0x7b10a0]
flags       +0 00463ed8 FUN_00463cd0  mov cl, byte ptr [eax + edx + 0x74de48]
pmz         +0 00464b4a FUN_00463cd0  movsx ebx, word ptr [edx*2 + 0x7d2168]
pm          +1 00464ee0 FUN_00463cd0  cmp byte ptr [edx + ecx + 0x7b10a1], 4
pm          +1 00464fd9 FUN_00463cd0  cmp byte ptr [edx + eax + 0x7b10a1], 4
g76EF10     +0 00465f3c FUN_00465db0  mov dl, byte ptr [ecx + esi + 0x76ef10]
pmz         +0 00465f5c FUN_00465db0  cmp word ptr [ecx*2 + 0x7d2168], -1 [lin]
pmz         +0 00465f5d FUN_00465db0  cmp dword ptr [ecx*2 + 0x7d2168], -1
pmz         +0 00465fbc FUN_00465db0  mov word ptr [edx*2 + 0x7d2168], ax [lin]
pmz         +0 00465fbd FUN_00465db0  mov dword ptr [edx*2 + 0x7d2168], eax
pmz         +0 0046600c FUN_00465db0  movsx edx, word ptr [edx*2 + 0x7d2168]
pmz         +0 004661d6 FUN_00465db0  movsx eax, word ptr [ecx*2 + 0x7d2168]
g76EF10     +0 0046624f FUN_00465db0  movsx eax, byte ptr [edi + 0x76ef10]
pm          +0 00466266 FUN_00465db0  cmp byte ptr [edi + 0x7b10a0], 5 [lin]
pm          +0 00466267 FUN_00465db0  mov edi, 0x7b10a0
pm          +0 004662f8 FUN_00465db0  mov al, byte ptr [edi + 0x7b10a0]
flags       +0 00466328 FUN_00465db0  and byte ptr [edi + 0x74de48], 0xfd
nav         +0 0046633c FUN_00465db0  cmp byte ptr [edx + eax + 0x72cd80], 3
flags       +0 0046650c FUN_00465db0  lea eax, [eax + ecx + 0x74de48]
pm          +0 004665f4 FUN_00465db0  movsx edx, byte ptr [edx + edi + 0x7b10a0]
pm          +0 00466616 FUN_00465db0  movsx edx, byte ptr [edx + edi + 0x7b10a0]
pm          +0 00466638 FUN_00465db0  movsx edx, byte ptr [edx + edi + 0x7b10a0]
pm          +0 0046665a FUN_00465db0  movsx edx, byte ptr [edx + edi + 0x7b10a0]
pmz         +0 00466864 FUN_00465db0  cmp word ptr [ecx*2 + 0x7d2168], -1 [lin]
pmz         +0 00466865 FUN_00465db0  cmp dword ptr [ecx*2 + 0x7d2168], -1
pmz         +0 004668c4 FUN_00465db0  mov word ptr [edx*2 + 0x7d2168], ax [lin]
pmz         +0 004668c5 FUN_00465db0  mov dword ptr [edx*2 + 0x7d2168], eax
g76EF10     +0 004668dc FUN_00465db0  movsx edx, byte ptr [edi + 0x76ef10]
g76EF10     +0 004668e3 FUN_00465db0  mov al, byte ptr [edi + 0x76ef10]
pmz         +0 00466937 FUN_00465db0  movsx eax, word ptr [edi*2 + 0x7d2168]
pmz         +0 00466972 FUN_00465db0  cmp word ptr [edx*2 + 0x7d2168], -1 [lin]
pmz         +0 00466973 FUN_00465db0  cmp dword ptr [edx*2 + 0x7d2168], -1
pmz         +0 004669d2 FUN_00465db0  mov word ptr [ecx*2 + 0x7d2168], ax [lin]
pmz         +0 004669d3 FUN_00465db0  mov dword ptr [ecx*2 + 0x7d2168], eax
pmz         +0 00466a01 FUN_00465db0  movsx edi, word ptr [edi*2 + 0x7d2168]
pmz         +0 00466a52 FUN_00465db0  movsx edi, word ptr [edi*2 + 0x7d2168]
pmz         +0 00466aa8 FUN_00465db0  movsx esi, word ptr [esi*2 + 0x7d2168]
pmz         +0 00466aeb FUN_00465db0  cmp word ptr [edx*2 + 0x7d2168], -1 [lin]
pmz         +0 00466aec FUN_00465db0  cmp dword ptr [edx*2 + 0x7d2168], -1
pmz         +0 00466b4b FUN_00465db0  mov word ptr [ecx*2 + 0x7d2168], ax [lin]
pmz         +0 00466b4c FUN_00465db0  mov dword ptr [ecx*2 + 0x7d2168], eax
pmz         +0 00466b98 FUN_00465db0  movsx edi, word ptr [edi*2 + 0x7d2168]
pmz         +0 00466bd6 FUN_00465db0  movsx esi, word ptr [esi*2 + 0x7d2168]
pmz         +0 00466c23 FUN_00465db0  movsx ecx, word ptr [ecx*2 + 0x7d2168]
pmz         +0 00466c54 FUN_00465db0  cmp word ptr [edx*2 + 0x7d2168], -1 [lin]
pmz         +0 00466c55 FUN_00465db0  cmp dword ptr [edx*2 + 0x7d2168], -1
pmz         +0 00466cb4 FUN_00465db0  mov word ptr [ecx*2 + 0x7d2168], ax [lin]
pmz         +0 00466cb5 FUN_00465db0  mov dword ptr [ecx*2 + 0x7d2168], eax
pmz         +0 00466ced FUN_00465db0  movsx eax, word ptr [eax*2 + 0x7d2168]
pmz         +0 00466da2 FUN_00465db0  movsx edx, word ptr [ecx*2 + 0x7d2168]
pmz         +0 00466de6 FUN_00465db0  cmp word ptr [ecx*2 + 0x7d2168], -1 [lin]
pmz         +0 00466de7 FUN_00465db0  cmp dword ptr [ecx*2 + 0x7d2168], -1
pmz         +0 00466e46 FUN_00465db0  mov word ptr [edx*2 + 0x7d2168], ax [lin]
pmz         +0 00466e47 FUN_00465db0  mov dword ptr [edx*2 + 0x7d2168], eax
pmz         +0 00466e6c FUN_00465db0  movsx edi, word ptr [esi*2 + 0x7d2168]
g76EF10     +0 00466e85 FUN_00465db0  movsx eax, byte ptr [esi + 0x76ef10]
g76EF10     +0 00466eab FUN_00465db0  lea eax, [ecx + edx + 0x76ef10]
nav         +0 004684df FUN_00467f90  movsx eax, byte ptr [edx + eax + 0x72cd80]
nav         +0 0046a314 FUN_00467f90  cmp byte ptr [eax + ecx + 0x72cd80], 1
pm          +0 0046b001 FUN_00467f90  cmp byte ptr [esi + edx + 0x7b10a0], 3
nav         +0 0046b9ec FUN_0046b8d0  mov al, byte ptr [edx + eax + 0x72cd80]
pmz         +0 0046c944 FUN_0046c8d0  mov edi, 0x7d2168
flags       +0 0046c952 FUN_0046c8d0  mov edi, 0x74de48
g76EF10     +0 0046c963 FUN_0046c8d0  mov edi, 0x76ef10
pm          +0 0046ca00 FUN_0046c8d0  push 0x7b10a0
pm          +0 0046ca16 FUN_0046c8d0  push 0x7b10a0
pmz         +0 0046ca53 FUN_0046c8d0  push 0x7d2168
pmz         +0 0046ca69 FUN_0046c8d0  push 0x7d2168
pm8         +0 0046caa6 FUN_0046c8d0  push 0x78ffd8
pm8         +0 0046cac8 FUN_0046c8d0  push 0x78ffd8
pmz         +0 0046caea FUN_0046c8d0  mov ebp, 0x7d2168
pm8         +0 0046cb17 FUN_0046c8d0  mov byte ptr [esi + 0x78ffd8], al
pm          +0 0046cb1d FUN_0046c8d0  mov byte ptr [esi + 0x7b10a0], 0
pm          +0 0046cb31 FUN_0046c8d0  inc byte ptr [esi + 0x7b10a0]
pmz      +270732 0046cb82 FUN_0046c8d0  cmp ebp, 0x8142f4
pm          +0 0046cbaf FUN_0046c8d0  push 0x7b10a0
pm8         +0 0046cbe2 FUN_0046c8d0  push 0x78ffd8
pmz         +0 0046cc0f FUN_0046c8d0  push 0x7d2168
pm          +0 0046cc55 FUN_0046c8d0  lea ecx, [ebp + 0x7b10a0]
pm          +0 0046cddf FUN_0046c8d0  mov dl, byte ptr [eax + 0x7b10a0]
pm          +0 0046cde9 FUN_0046c8d0  mov byte ptr [eax + 0x7b10a0], 1
flags       +0 0046cdf8 FUN_0046c8d0  mov byte ptr [eax + 0x74de48], 1
g76EF10     +0 0046cdff FUN_0046c8d0  mov byte ptr [eax + 0x76ef10], 0xc
pm          +0 0046ce23 FUN_0046c8d0  mov esi, 0x7b10a0
pm          +0 0046ce52 FUN_0046c8d0  mov byte ptr [eax + edx + 0x7b10a0], 9
pm          +0 0046ce7a FUN_0046c8d0  mov byte ptr [edi + edx + 0x7b10a0], 9
pm          +0 0046ce9b FUN_0046c8d0  mov edi, 0x7b10a0
pm          +0 0046ced6 FUN_0046c8d0  mov bl, byte ptr [ecx + edi + 0x7b10a0]
nav         +0 0046cee4 FUN_0046c8d0  mov byte ptr [ecx + 0x72cd80], 1
pm          +0 0046cfbb FUN_0046c8d0  cmp byte ptr [ecx + 0x7b10a0], 5 [lin]
pm          +0 0046cfbc FUN_0046c8d0  mov ecx, 0x7b10a0
pmz         +0 0046cfc8 FUN_0046c8d0  cmp word ptr [ecx*2 + 0x7d2168], 0 [lin]
pmz         +0 0046cfc9 FUN_0046c8d0  cmp dword ptr [ecx*2 + 0x7d2168], 0
pm          +0 0046d027 FUN_0046c8d0  cmp byte ptr [edx + ebx + 0x7b10a0], 0
g76EF10     +0 0046d1d6 FUN_0046c8d0  cmp byte ptr [edx + ebp + 0x76ef10], 0
pm        +293 0046d1f2 FUN_0046c8d0  mov al, byte ptr [ebx + ebp + 0x7b11c5]
pmz       +586 0046d229 FUN_0046c8d0  cmp dword ptr [edx*2 + 0x7d23b2], 0
g76EF10   +293 0046d274 FUN_0046c8d0  mov byte ptr [ebx + ebp + 0x76f035], 0x10
pm        +293 0046d29e FUN_0046c8d0  cmp byte ptr [ebx + ebp + 0x7b11c5], 9
pm        +292 0046d2ac FUN_0046c8d0  cmp byte ptr [ebx + ebp + 0x7b11c4], 5
pm        +294 0046d2b6 FUN_0046c8d0  cmp byte ptr [ebx + ebp + 0x7b11c6], 5
pmz       +586 0046d2e1 FUN_0046c8d0  movsx eax, word ptr [edx*2 + 0x7d23b2]
g76EF10   +293 0046d2ef FUN_0046c8d0  mov byte ptr [ebx + ebp + 0x76f035], 0x12
flags       +0 0046dbff FUN_0046c8d0  mov cl, byte ptr [eax + ebx + 0x74de48]
flags       +0 0046dc0b FUN_0046c8d0  mov byte ptr [eax + 0x74de48], cl
g76EF10     +0 0046dc11 FUN_0046c8d0  mov byte ptr [eax + 0x76ef10], 0xc
cost        +0 00474f6a FUN_00474f10  movzx ecx, word ptr [eax*2 + 0x877520]
cost        +0 00474fcc FUN_00474f10  movzx edx, word ptr [edx*2 + 0x877520]
nav         +0 0047513f FUN_004750c0  mov bl, byte ptr [eax + ecx + 0x72cd80]
pm          +0 00475325 FUN_004750c0  cmp byte ptr [eax + 0x7b10a0], 0 [lin]
pm          +0 00475326 FUN_004750c0  mov eax, 0x7b10a0
flags       +0 0047532e FUN_004750c0  test byte ptr [eax + 0x74de48], 2
pm          +0 004753b6 FUN_004750c0  mov cl, byte ptr [eax + 0x7b10a0]
flags       +0 004753c0 FUN_004750c0  test byte ptr [eax + 0x74de48], 2
cost        +0 004753f5 FUN_004750c0  mov edi, 0x877520
cost        +0 00475413 FUN_004750c0  mov word ptr [ecx*2 + 0x877520], ax [lin]
cost        +0 00475414 FUN_004750c0  mov dword ptr [ecx*2 + 0x877520], eax
cost        +0 004754ca FUN_004750c0  movzx ebp, word ptr [ecx*2 + 0x877520]
pm          +0 0047555c FUN_004750c0  mov dl, byte ptr [eax + 0x7b10a0]
flags       +0 0047556a FUN_004750c0  test byte ptr [eax + 0x74de48], 2
nav         +0 004755c7 FUN_004750c0  cmp byte ptr [eax + 0x72cd80], 2 [lin]
nav         +0 004755c8 FUN_004750c0  mov eax, 0x72cd80
cost        +0 004755ce FUN_004750c0  movzx edi, word ptr [eax*2 + 0x877520]
cost        +0 004755e9 FUN_004750c0  mov word ptr [eax*2 + 0x877520], dx [lin]
cost        +0 004755ea FUN_004750c0  mov dword ptr [eax*2 + 0x877520], edx
cost        +0 00475651 FUN_004750c0  movzx ebp, word ptr [ecx*2 + 0x877520]
cost        +0 004756a7 FUN_004750c0  movzx edx, word ptr [edx*2 + 0x877520]
g76EF10     +0 00475c50 FUN_00475bd0  mov al, byte ptr [eax + edi + 0x76ef10]
g76EF10     +0 00475ce5 FUN_00475bd0  movsx eax, byte ptr [eax + edx + 0x76ef10]
g76EF10     +0 00475e0e FUN_00475db0  mov al, byte ptr [eax + edi + 0x76ef10]
g76EF10     +0 00475eaf FUN_00475db0  mov al, byte ptr [edx + ecx + 0x76ef10]
flags       +0 00477bb2 FUN_00477500  test byte ptr [edx + eax + 0x74de48], 2
g76EF10     +0 004917ca FUN_004917a0  lea eax, [eax + ecx + 0x76ef10]
flags       +0 00491814 FUN_004917a0  test byte ptr [eax + 0x74de48], 1
flags       +0 00491892 FUN_004917a0  test byte ptr [ecx + eax + 0x74de48], 1
g76EF10     +0 0049189c FUN_004917a0  cmp byte ptr [ecx + eax + 0x76ef10], 0xc
g76EF10     +0 004918a6 FUN_004917a0  mov byte ptr [ecx + eax + 0x76ef10], 0xc
g76EF10     +0 004918d4 FUN_004917a0  mov byte ptr [eax + 0x76ef10], 0xc
g76EF10     +0 00491961 FUN_00491940  mov esi, 0x76ef10
pm          +0 004919f1 FUN_00491940  cmp byte ptr [eax + esi + 0x7b10a0], 9
pm        +294 00491a02 FUN_00491940  cmp byte ptr [eax + esi + 0x7b11c6], 5
pm        -294 00491a0e FUN_00491940  cmp byte ptr [eax + esi + 0x7b0f7a], 5
pm        +292 00491a1a FUN_00491940  cmp byte ptr [eax + esi + 0x7b11c4], 5
pm        -292 00491a26 FUN_00491940  cmp byte ptr [eax + esi + 0x7b0f7c], 5
g76EF10     +0 00491ad3 FUN_00491940  mov al, byte ptr [edx + esi + 0x76ef10]
g76EF10     +0 00491b26 FUN_00491940  cmp byte ptr [ebx + esi + 0x76ef10], 0
g76EF10     +0 00491b63 FUN_00491940  mov byte ptr [eax + esi + 0x76ef10], 0xff
g76EF10     +0 00491bb0 FUN_00491940  mov al, byte ptr [edi + ebp + 0x76ef10]
flags       +0 00491bc3 FUN_00491940  test byte ptr [edi + ebp + 0x74de48], 1
g76EF10     +0 00491c7b FUN_00491940  mov byte ptr [eax + esi + 0x76ef10], 0xff
g76EF10     +0 00491cbd FUN_00491940  mov edi, 0x76ef10
g76EF10     +0 00491e5d FUN_00491940  mov cl, byte ptr [eax + 0x76ef10]
g76EF10     +1 00491e6d FUN_00491940  mov dl, byte ptr [eax + 0x76ef11]
g76EF10     -1 00491e87 FUN_00491940  mov dl, byte ptr [eax + 0x76ef0f]
g76EF10   +293 00491e95 FUN_00491940  mov dl, byte ptr [eax + 0x76f035]
g76EF10   -293 00491ea3 FUN_00491940  mov dl, byte ptr [eax + 0x76edeb]
pm          +0 00491ec3 FUN_00491940  cmp byte ptr [eax + 0x7b10a0], 4 [lin]
pm          +0 00491ec4 FUN_00491940  mov eax, 0x7b10a0
g76EF10     +0 00491ef2 FUN_00491940  lea esi, [eax + ebx + 0x76ef10]
g76EF10     +0 00491f5f FUN_00491940  mov byte ptr [edx + eax + 0x76ef10], 0x11
g76EF10     +0 00492034 FUN_00491fd0  mov byte ptr [eax + ecx + 0x76ef10], 0
g76EF10     +0 00492076 FUN_00491fd0  mov byte ptr [ebx + edi + 0x76ef10], al
g76EF10     +0 004920cc FUN_004920a0  mov bl, byte ptr [edx + ecx + 0x76ef10]
g76EF10     +0 004937a1 FUN_00493440  lea eax, [eax + ecx + 0x76ef10]
g76EF10     +0 004937f8 FUN_00493440  cmp byte ptr [eax + ecx + 0x76ef10], 0x11
pm          +0 00493bcd FUN_00493440  add eax, 0x7b10a0
g76EF10     +0 004942d9 FUN_00493440  cmp byte ptr [ecx + ebp + 0x76ef10], 0x11
g76EF10     +0 004942fa FUN_00493440  cmp byte ptr [edx + ebp + 0x76ef10], 0x11
g76EF10     +0 00494341 FUN_00493440  movsx ebx, byte ptr [eax + 0x76ef10]
pm          +0 0049434c FUN_00493440  mov cl, byte ptr [eax + 0x7b10a0]
nav         +0 00496524 FUN_00496410  movsx ecx, byte ptr [ecx + edx + 0x72cd80]
nav         +0 004965a9 FUN_00496410  movsx eax, byte ptr [eax + edx + 0x72cd80]
nav         +0 004969cc FUN_00496820  cmp byte ptr [eax + ecx + 0x72cd80], 3
nav         +0 0049789b FUN_004975a0  cmp byte ptr [ecx + edx + 0x72cd80], 2
pmz         +0 004e7495 FUN_004e7060  movsx edx, word ptr [esi*2 + 0x7d2168]
pmz         +0 004e749d FUN_004e7060  lea esi, [esi*2 + 0x7d2168]
pmz         +0 004e8bed FUN_004e8b60  mov ebp, 0x7d2168
g76EF10     +0 004e8bf2 FUN_004e8b60  mov eax, 0x76ef10
g76EF10  +135366 004e8d3b FUN_004e8b60  cmp ebx, 0x78ffd6
pmz         +0 004ed5a7 FUN_004ed490  mov ebp, 0x7d2168
g76EF10     +0 004ed5ac FUN_004ed490  mov eax, 0x76ef10
g76EF10  +135366 004ed6cc FUN_004ed490  cmp ebx, 0x78ffd6
```
