# Major-town audit: what limits Pirates! (2004) to 44(+Bermuda) major towns

Research only, 2026-12-08. Addresses are VAs in `orig/Pirates.exe` (base 0x400000). "Status" compares with the
current build (`patched/Pirates_steamlayout.exe`) and FINDINGS 14b:
**B** = bound already raised 0x2C->0x2D for Bermuda, **L** = deliberately left at 0x2C in 14b, **N** = newly found here
(not in `sites.txt` / 14b), **P** = patched another way.

Method: (1) streamed grep of `decomp/all.c` for `< 0x2c`, `% 0x2c`, `== 0x2d..0x2f`, and the loop-end addresses of
every per-town array at entry 44/45/46; (2) capstone sweep of `.text` (skipdata) for `cmp ..., 0x2B..0x2F`,
`mov/push 0x2C/0x2D` followed by `idiv` (rand % 44), and any immediate/displacement that points at entry 43..47 or
127/128 of the city table (0x860B68/0x20), town array (0x85BF70/0x94), cityloc (0x85B170/0x10), name records
(0x8DBD08/12) and new-game template (0x7242D0/0x20). Hits in CRT/string code (>= 0x4D0000: '/', '.', '-', '+'
character compares) and UI ids were checked and discarded. Scripts: scratchpad `dscan.py`, `dgrep.py` (not kept).

## 0. The key structural fact

**Major vs minor is decided mostly by the town TYPE (city +0x18), not by the index.** New game sets `type := owner`
for slots 0..46 (loop 0x46CEFE..0x46CF11); minors keep type 4 haven / 5 village / 6 mission / 7 settlement.
Everything visible is type-driven: the town menu (`switch(type)` in FUN_00410D30: 4/5/6/7 special, default = full
European town with governor, merchant, shipwright, tavern), sailing-map model + flag (type 0-3 -> owner's
`small/puerto` + `set` ring, type 4/5/6 fixed models, type 7 settlement), town backdrop (`Tm_%c_settlement` only for
type 7), `@CITYTYPE` (FUN_00428950: index > 0x2C -> type + 4). **The index gates (< 0x2C) are a finite list of
simulation/text features**, listed below. A minor slot with type 0..3 already looks and plays like a major town
in menus and on the map; it is the simulation (ship spawning, economy, nearest-major searches, random picks,
UNIQUES text, score) that ignores it.

## 1. Code sites that treat the first 44/45 towns specially

### 1a. Loops bounded at 44 towns (end address or counter)
| Address | Function | Purpose | Status |
|---|---|---|---|
| 0x4011C6 | FUN_00401000 | periodic pass over majors: town +0xC short halved, +0xE cleared, city flag 0x80000 ("batteries fired") cleared | B |
| 0x40439D | FUN_00404220 (new game) | majors: daughter beauty = rand%3 (+4), +0x14/+0x18 = -1 | B |
| 0x404480 | FUN_00404220 | angle source: index < 44 -> cityloc.dta angle byte; else computed by FUN_004131D0 (coast direction) | L (Bermuda angle by hook 0x404512) |
| 0x4062A3, 0x406408, 0x4066FA | FUN_00406210 (tavern rumours) | daughter-beauty rumour loop (0x85D8E8 end), nearest-town rumour (0x8610F0), shipwright-upgrade rumour (unrolled x4, `< 0x2c`) | 0x406408 B; 0x4062A3, 0x4066FA L |
| 0x40AED4 | FUN_0040AE10 | new-governor passenger: nearest town of the nation | B |
| 0x40CD45 | FUN_0040C730 (tavern/barmaid) | "I understand that recently": nearest at-war town with flag 2 | B |
| 0x414F66 | FUN_00414D00 | trade-ship destination search over majors | B |
| 0x428A9F | FUN_00428A30 (monthly economy) | pop/garrison averages over majors -> 0x861B68/6C/74 | B |
| 0x428D3F | FUN_00428A30 | per-major price/stock update (town +0x2C..) | B |
| **0x428DB8** | FUN_00428A30 | **wealth average (unrolled x4, end 0x86113C) -> 0x861B70** | **N, not bumped: Bermuda excluded from the average** |
| **0x428F5E** | FUN_00428A30 | **main monthly per-major loop (`inc ebx; cmp ebx,0x2c`): wealth growth, garrison/stock decay, per-town switch** | **L - Bermuda gets no monthly wealth growth. Worth fixing now.** |
| 0x43FDA2, 0x43FF08 | FUN_0043FD70 (score) | player land per town (+0x20, unrolled x4) and per-major stats for the score | N |
| 0x440165, 0x440290 | FUN_0043FFC0 (status/log screen) | per-major counts (land, governors) | L |
| 0x447228 | FUN_004461C0 (world map) | towns drawn with label tables (cityloc < entry 44) | B (see 2.7: aliasing) |
| 0x4479D1 | FUN_004461C0 | entries > 46 (minors) drawn only if city flag 0x100 (discovered) or cheat | N - new majors in minor slots need flag 0x100 |
| 0x44E974 | FUN_0044D2E0 (ship arrival) | loop over majors | B |
| 0x454532, 0x4546EE | FUN_004544E0 (retirement score) | land sum (unrolled) + per-major loop | N / L |
| 0x456F71 | FUN_00456DD0 (retirement text) | land sum (unrolled) "acres of land" | N |
| 0x45725A | FUN_00457190 (game start) | find the town with flag 8 | B |
| 0x460150 | FUN_004600D0 (town-event tick) | majors per owner (unrolled) | P (replaced by our int[8] count at 0x4600EF) |
| 0x460D3F | FUN_00460480 (yearly/monthly) | per-major flags 0x800/0x1000, reinforcements | B |
| 0x46A25E | FUN_00467F90 (sailing AI) | unrolled x4 loop over majors | L |
| 0x46CD6A | FUN_0046C8D0 (new game) | majors' x/y from cityloc.dta (end 0x85B434) | N (Bermuda comes from template + hook) |
| 0x46CDF0/CE09/CE87/CEF6 | FUN_0046C8D0 | new-game passes over majors (nav cells, coast marks) | B |
| 0x46CF0C | FUN_0046C8D0 | `type := owner` for 0..46 (jle 0x861140) | - (covers 44..46) |
| 0x4ED4F3 | FUN_004ED490 | point list of **minor** towns (from entry 44 on, radius 500) | B (start 44 -> 45) |

### 1b. Index comparisons
| Address | Function | Purpose | Status |
|---|---|---|---|
| 0x405EAE | FUN_00405E90 (not in decompile; called 0x45EADE/0x45EAEE) | quest target: city > 0x2C -> replaced by nearest major (FUN_0045FCB0 mask 0xC0008000) | N (`jle`, so 44 already counts as major) |
| 0x410D46, 0x411221, 0x411EA0 | FUN_00410D30 (town visit) | price-on-head / batteries fire; flag 0x2000; rank/ship offer | B |
| 0x411660 | FUN_00410D30 | `@UNIQUES` line only for city < 0x2C | kept 0x2C on purpose (44 entries) |
| 0x4131D8, 0x4131E1 | FUN_004131D0 | angle computation skips 0x2D, 0x2E (Europe) | special slots |
| 0x413A54/AA8/AD8/B08/F75 | FUN_00413710 (ship spawn) | home/dest major -> ship type by nation | B |
| 0x4139DE, 0x4140CB, 0x41426F | FUN_00413710 | `> 0x2C` = minor destination -> weaker cargo/escort | L |
| 0x4157DE, 0x415827 | FUN_004157C0 | treasure-fleet route end marker 0x2D | special |
| 0x41577B, 0x415780 | FUN_00415730 | treasure fleet spawns at city 46 x/y (0x861128) | N, special |
| 0x428950 | FUN_00428950 | `@CITYTYPE`: index > 0x2C -> type+4, else computed size class (table 0x723B00) | L |
| 0x433D85, 0x45DE7C, 0x45DEBC | hideout land battle | stage city moved 0x2C -> 0x2E | P |
| 0x464B54/C2B/FFF, 0x46511B | FUN_00463CD0 (sailing map) | labels/models/hover for majors | B |
| 0x46A26E, 0x46B113 | FUN_00467F90 | ship destination `> 0x2C` (minor) handling | L |
| 0x46B9CA | FUN_0046B8D0 | time scale while docked at a major | B |
| 0x46DA53 | FUN_0046C8D0 | settlement owner rule uses nearest major index < 0x2C | L |
| 0x44E61D | FUN_0044D2E0 | fleet capture of a town | B |
| 0x45FCC8 | FUN_0045FCB0 | **nearest-town search: count = 0x2C, or 0x80 only when mask == 0x10 (havens)**; 34 callers | B (`add ebx,0x2d`) |
| 0x448C6E | FUN_004461C0 | world-map click ids 0x20B + town, accepted < 0x237 | P (0x238) |
| our caves | patch_venice_tables.py | `city < 0x2C/0x2D` in code5/lgov/settlements/missions, `cmp ..,0x2d` x5, 0x444895/0x4449AE guards, `mov esi,0x2d` (5426) | ours |

### 1c. Random major picks (`rand() % 0x2C`; Bermuda never picked)
0x4097A9 FUN_00406F60 (mysterious traveller), 0x40C3E7 FUN_0040BE00 (governor/mission target near town),
0x413821, 0x4138E6 FUN_00413710 (random ship source/destination), 0x44C017, 0x44C2D3, 0x44C50B FUN_0044BFE0/C280/C4A0
(tavern quests: escort/transport target, flag 2), 0x460163 FUN_004600D0 (town event near player), 0x460C0B FUN_00460480
(random town near player), 0x469617, 0x46B663 FUN_00467F90 (sailing AI), 0x470704 FUN_0046FE30 and 0x471F53/0x471FA3
FUN_00471E00 (starting town: own nation, pop >= 5, wealth >= 50). All **N** except as noted in 14b ("left").

### 1d. Discarded (look like 44 but are not towns)
0x419A55/0x419AA3, 0x420537..0x423ECE (FUN_0041B1D0: screen-mode ids 0x72CCDC/0x72CD28), 0x42875F/0x428E4A (jump-table
range checks `ja`, default case safe), 0x42C20C/0x42C221 (window proc: VK_SNAPSHOT 0x2C), 0x43F647..0x43F96E,
0x4484F5 (UI widget ids, mouse x, key codes), 0x445115 (FUN_00444E10 layout maths), 0x47498F (text width), 0x47EF35
(UI id), 0x48B6AE (land-battle 48x48 grid), 0x4B1378/0x4B14E2/0x4B1F6C/0x4B5369 (object slot arrays of 0x2B),
0x4D02E7.. and everything >= 0x4F0000 (string parsing / CRT).

## 2. Data sized per major town
| # | Table | Where | Size / entry | Content | Extending |
|---|---|---|---|---|---|
| 2.1 | `[UNIQUES]` | text.ini (pak) | 44 `Value =` lines (__VAR list) | one-line trade note per major; index unchecked (crash at 0x489304 when > count) | append one line per new major (and per language), or keep the `< 0x2C` gate at 0x411660 |
| 2.2 | citynames_<lang>.txt | pak, loaded by FUN_00402950 (new game only) to 0x8DBD08 | 47 lines (44 + 'Florida Chan.' + 2x 'Europe'), name + ", M" | names of slots 0..46; read loop is **unbounded** (more than 128 lines would overwrite 0x8DC30C = mouse x) | add lines in slot order; minors take names from location_names (0x8DB678, 20 per nation group) |
| 2.3 | cityloc.dta | Pak0, FUN_00402880 -> 0x85B170 | 128 x 16 {x, y, angle, ?} (ship pos/1000) | visual position + facing; only entries < 44 are read for majors (x/y 0x46CD6A, angle 0x404480); 44..127 are 0 / computed | add entries for the new slots (or a hook like Bermuda's at 0x46CCE0) |
| 2.4 | new-game template | .data 0x7242D0 | 128 x 0x20 | owner, people, soldiers, wealth, type, era mask (+0x1C) for each slot | fill the new slots (as done for 44) |
| 2.5 | treasure route | .data 0x722A10 | int list: 6,3,28,5,30,35,4,27,14,14,45 (end 0x2D) | towns the treasure fleet calls at | only if new towns should be on the route |
| 2.6 | per-town price/economy switches | code: FUN_00428570 (cases 0..0x2B), FUN_00428A30 jump table 0x428F98 | hard-coded cases | specialities (cheap/expensive goods, stock rules) | others fall to `default` (neutral) - add cases only for flavour |
| 2.7 | world-map label/tween state | .bss 0x871AA8 and 0x8722FC (0x854 apart), init FUN_00446050 | 2 blocks x 4 arrays x 3 zoom levels x 44 dwords | per-major label offset/animation on the world map | **must be relocated/enlarged** for more majors. Bermuda (44) already reads the next zoom level's entry 0 (and level 2 overruns into the next array) - small label glitch, harmless so far |
| 2.8 | Piratepedia | opedia_<lang>.txt (UTF-16) + `pedia_city_<name>.dds` / `_map.dds` (Pak0-7) | 45 town articles (44 + our Bermuda), 44 pictures | linked by name only | data only; optional |

No other text.ini list has 44 entries; no exe table of governors/daughters per town was found.

## 3. Per-town assets: index or nation/type?
All by nation (owner letter `sefd` 0x6F5FE4 / suffix 0x725694), type, wealth or beauty - never a per-town table:
* sailing-map model: owner x type (0x860980 [8][4]), flag by type/owner (FINDINGS 8/9);
* town menu backdrop `Tm_%c_townback_%s` = nation + rich/poor (wealth/50), `Tm_%c_settlement` for type 7;
* governor `gov_%s_%s_props.kfm` = beauty class; daughter `daug_%s_%c%1d` = beauty (+4) + nation + `(town & 1) + 1`;
  mayor `mayo_%c%1d` = nation + `n % 3 + 1`; barmaid `barmaid_%c`;
* music: per scene only (`Town_Main`, `Town_GovMansion`, `Town_Tavern`, `Town_Merchant`, `Town_Shipwright`); no per-town tracks;
* harbour/approach views: none per town (nation scenes `tm_<c>_*`, `ts_<c>_*`).
So new majors cost **no new art** as long as their owner is 0..3 (or the owners we already dressed: 4 Bermuda-style,
7 Venice).

## 4. Savegame
Per-town blocks (all 128 slots): city table 0x860B68 (0x1000), town array 0x85BF70 (0x4A00 = 128 x 0x94),
cityloc 0x85B170 (0x800), ship-spawn timer int[128] 0x859EF8 (0x200, FUN_00413710), and the 128 name records
(len + string + 2 dwords, written by FUN_00401260 right after the header; confirmed 128 in a save). Ships
(+0x3E home, +0x40 destination, shorts), quests 0x85A970 and the player block store town indices as ints/shorts.
**Extra majors in slots 47..127 cost nothing in the save format.** Not saved: world-map label tables (2.7),
averages are recomputed. Existing saves keep minors in those slots, so a new game is needed for the new towns
(or a save converter that overwrites chosen minor slots, like we did for Bermuda).

## 5. Strategies

### (b) "major-like minors" in a reserved block (recommended)
Reserve K slots right after the specials, e.g. 47..47+K-1 (K = 10..20), and treat
`is_major(c) = c < 0x2D || (0x2F <= c < 0x2F+K)` (or a city flag bit such as 0x00000200 - check it is unused first).
Work list:
1. Data: template entries (owner, type 0..3, pop, garrison, wealth, era 0x11111111), names (citynames lines 47..),
   cityloc entries, flag 0x100 (always shown on the world map, 0x4479D1), [UNIQUES] lines (or keep the gate).
2. New game: minor placement starts at 0x2F (FUN_0046C8D0, `settle2` cave area) -> start at 0x2F+K; majors' x/y/angle
   loop (0x46CD6A, 0x404480) extended to the block or done by a hook; 0x46CF0C type := owner extended; 0x4ED4F3
   minor list start.
3. One patch of **FUN_0045FCB0** (loop all 128, skip non-major unless mask == 0x10) fixes all 34 nearest-major callers.
4. One helper `rand_major()` (table of major indices) replaces the 14 `% 0x2C` picks (1c).
5. ~25 loop sites in 1a: either run them to 0x2F+K and skip 45/46 (most already skip 0x80000000/0xC0000000 hidden
   flags, which the Europe slots carry), or add a second pass. Unrolled x4 loops (0x4062A3, 0x4066FA, 0x428DB8,
   0x43FDA2, 0x43FF08, 0x454532, 0x456F71, 0x46A25E) need small rewrites.
6. ~20 index compares (1b) -> `call is_major`. The `> 0x2C` minor tests (0x4139DE, 0x4140CB, 0x41426F, 0x46A26E,
   0x46B113, 0x428950, 0x405EAE) must become `!is_major`.
7. Relocate the world-map label tables (2.7) to 3 x (0x2F+K) entries per array (one init + two index sites).
8. Our own caves: every `cmp ..,0x2c/0x2d` and the 0x580/0x5A0 byte offsets.
Effort: medium (~70 sites, most mechanical; the Bermuda bump already reviewed half of them). Risk: medium-low - town
ids stay below 128, save format unchanged, type-driven content works already. Cost: K fewer random minor
settlements (vanilla fills all 81 minor slots; with K = 20, 61 remain) unless the 128 limit is raised too.

### (a) raise the contiguous major limit (majors 0..N-1, specials and minors after)
Same site list as (b), plus moving the specials 44..46: hideout stage 0x2E, treasure end marker 0x2D (route table +
0x4157DE/0x415827), Europe spawn 0x861128 (0x41577B), FUN_004131D0 skips 0x2D/0x2E, 0x46CF0C, cityloc/template/
citynames reorder, click/hover id ranges (0x20B + town < 0x237 world map, 0xB + town sailing map: check the ids
above are free), the land-battle 0x2C/0x2E constants and every one of our caves that hard-codes 44/46/0x580.
Every save becomes incompatible (all minor indices shift). Effort high, risk higher than (b), no real gain: the code
cares about "is it a major", not about contiguity once the helpers exist.

### Raising the 128-slot total
All five per-town arrays are followed by live data (city table -> economy averages 0x861B68..74; town array ->
map-model pointers 0x860978/0x860980; names -> mouse coords 0x8DC30C; timers -> 0x85A0F8/0x85A0FC; only cityloc
has 0x600 spare bytes). They must be relocated to a new .bss section: about 930 imm32 references into the city
table, 340 into the town array, 240 names, 86 cityloc, 34 timers (raw dword scan, some false positives), plus all
full-range loop ends (~140), the save format (fixed 0x1000/0x4A00/0x800/0x200 sizes and 128 name records ->
new save version), hover ids (0xB + town < 0x80 range), signed-byte town ids if any, and the new-game template.
Effort very high, risk high. Only worth it if 61..71 random settlements are not enough.

## 6. Bugs/loose ends found for the current Bermuda build
* 0x428F5E (monthly per-major economy loop) and 0x428DB8 (wealth average) still stop at 44: Bermuda gets no monthly
  wealth growth / decay and is not in the average.
* Score/retirement land sums (0x43FDA2, 0x454532, 0x456F71, 0x440290) ignore land owned in Bermuda.
* World-map label tables (2.7): Bermuda's entry aliases the next zoom level's town 0 (2 x 4 arrays x 3 x 44).
* Random major picks never choose Bermuda (14 sites).
