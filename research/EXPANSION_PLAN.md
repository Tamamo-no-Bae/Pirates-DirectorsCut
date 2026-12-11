# Map expansion: Atlantic + southern Europe — feasibility and plan (2026-12-08, research only)

Detailed audits (same folder):
- `map_width_audit.md` — grids, width constants, savegame (Appendix A: every grid reference)
- `major_town_audit.md` — the 44 major-town limit, per-town tables, Bermuda loose ends
- `terrain_presentation_audit.md` — terrain tiles, image formats, map-data rebuild, sea chart, spawns, wind, time

Verdict: **feasible**. The large parts are mechanical (grid relocation and constants, `is_major` sites). The main
cost is new art (terrain tiles, three sea-chart pages) and gameplay work to make an empty ocean interesting.
Save compatibility can be kept for the widening; new towns need a new game or a save edit.

## Constraints found

| Topic | Finding | Consequence |
|---|---|---|
| Grid layout | 7 static grids of 462 x 293 cells at 0x72CD80..0x8142F4 (nav, flags/reefs, landmarks 0x76EF10, piratemap8, piratemap, piratemapz, pathfinder costs 0x877520), indexed x*293 + y, followed directly by live data (ship table 0x8142F8) | Widen **east only** (stride 293 stays). All 7 grids move to a new section: 206 address references in ~33 functions + 6 in our patches |
| Height | Growing y changes the 293 stride at ~570 sites | Keep the height. The grid top (y = 1172 world units) is about 33°N, but Iberia/Italy are 36-45°N, so Europe must be shifted south / compressed (non-geographic, fine for Pirates!) |
| Width limit | Distances use 1,000,000 units per cell and overflow past ~925 cells (position sums past ~4294 world units) | Target <= ~900 cells. Width must be 2 more than a multiple of 4 (clear/copy loops), e.g. 850 or 898. 898 cells = ~3600 world units = ~1.9x today |
| Width constants | ~40 simple swaps (sizes, clears, loop ends, 8 x-bound checks), ~12 logic sites (playable area FUN_00460F50, new-game town placement x = 51..454 at 0x46CF41, treasure/lost-city box 437300 at 0x491A60, landmark loop end 0x39D, saved landmark-name keys y*0x1CE+x), ~8 map-projection sites | One "width" patch. Do not touch the 0x1CE in FUN_00413710 (route-distance rule) |
| Savegame | 4 grids + landmark-name table saved, column-major, so the old blocks are exactly columns 0..461 | Backward-compatible: old blocks unchanged + one extension record after 0x8CA92C; old saves fill the new columns from the .dta files. Keep version dword 100. Landmark-name keys need conversion |
| Terrain | `[TerrainN]` loader FUN_004E7A50/7A90 caps at 100 tiles (58 used), tile arrays allocated at run time; streaming, camera, sky, ocean, fog all camera-relative; open ocean renders without tiles | Only coasts/islands need tiles. Pipeline from public elevation data (ETOPO/GEBCO) to _H (8-bit, water 127), _T, _N, _B/.bhi, canopy maps |
| Map data | FUN_004E7060 rebuilds piratemap/8/z.dta from the heightmaps when piratemap.dta is missing (normally never, files are in Pak4); its debug .txt dump uses a 463-byte buffer | Generate the .dta files offline (or with the dump skipped) and ship them in Pak9 |
| Sea chart | FUN_004461C0 streams CaribbeanMap2/4/6.bmp in 1024 x 646 pages; FUN_00444A90 maps x*800/462000 + 100, y*640/293000 + 5; pan limits; Load/Save map and pirate-info insets have their own constants | Three new parchment pages + constants |
| Major towns | "Major" is mostly decided by town TYPE (0..3 etc.): menus, models, flags, backdrops, @CITYTYPE. The simulation is gated by index: ~30 loops to 44 (8 unrolled, invisible in Ghidra), ~20 index compares, 14 `rand % 0x2C` picks, FUN_0045FCB0 (34 callers, all 128 only for mask 0x10). Per-major tables: [UNIQUES] (44, unchecked), map label tables 0x871AA8/0x8722FC (3 zooms x 44), price specialities 0..0x2B, treasure route 0x722A10 | Strategy (b): reserve a block of minor slots as majors with `is_major()` / `rand_major()` helpers (~70 mostly mechanical sites), move/enlarge the label tables. No new art needed for owners 0-3/4/7. Save format unchanged. Cost: K majors = K fewer random settlements (81 minor slots) |
| Raising 128 town slots | Every per-town array is followed by live data; ~1,600 references | Not recommended |
| Traffic | Ships spawn only from major towns 3-115 cells from the player | Mid-Atlantic would be empty: needs Atlantic island ports (Azores, Madeira, Canaries, Cape Verde) and/or an open-sea encounter spawner |
| Wind / time | One global east wind, no currents; 6000 ticks = 1 month; the game already speeds up when no ship is near, capped at 599 (0x4686AD) | Long crossing in game time (months) without long real time: raise that cap only in open ocean. Westerlies optional (small logic work) |
| Treasure fleet | Exits to hidden "Europe" slots 45/46 | Point it at real Spain |

## Bermuda loose ends found on the way (independent, small)

- The monthly economy loop (0x428F5E) and the wealth average (0x428DB8) stop at 44, so Bermuda gets no monthly wealth change.
- The score and retirement land totals (0x43FDA2, 0x454532, 0x456F71) ignore land in Bermuda.
- Bermuda's world-map label data overlaps town 0's entry for the next zoom level (likely small label glitch).
- The 14 random major-town picks never choose Bermuda.
These are the same `is_major` work as phase 5, so they could be its first step.

## Phases (each testable on its own)

0. **Bermuda fixes** — small; the first users of `is_major()`.
1. **Grid relocation at the current width** — no visible change; move the 7 grids to a new section, rewrite 206 + 6 references, then scan the exe for anything still pointing into the old ranges. Low gameplay risk, high bookkeeping; proves the move.
2. **Widen with empty ocean** — width constants (~40 + ~12 logic), save extension record, playable bounds, temporary sea-chart scaling. Test: sail east, AI routes, save/load of old and new saves, treasure maps.
3. **Terrain** — tiles for the Atlantic islands and a compressed, south-shifted Iberia / Morocco / western Mediterranean / Italy; generate the .dta files offline; landmarks.
4. **Map art** — three sea-chart pages, Load/Save and pirate-info insets.
5. **Major towns** — `is_major`/`rand_major` (~70 sites), label tables, reserve K slots, names/cityloc/[UNIQUES], price specialities, new-game placement; Venice's home port.
6. **Gameplay** — Atlantic traffic (island ports / open-sea spawner), open-ocean time speed-up, treasure fleet to Spain, optional westerlies, pathfinder budget for long east-west routes.

Open decisions for later: final width (850 or 898), how far south Europe is shifted, which cities, K (majors vs random settlements).

## Decisions (user, 2026-12-11) — Europe mod is PAUSED; to be built on Pirates64 only
- The Europe expansion is done exclusively in the Pirates64 source port (town slots raised to 256, new nations there), not in the 2004 exe.
- Saves: old saves are converted on load, but trying to load one first shows a warning popup: loading it converts the save and it will no longer work with the unmodded game.
- New nations: Portugal, Ottoman Empire, Russia, Sweden.
