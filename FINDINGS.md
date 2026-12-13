# Sid Meier's Pirates! (2004) — research notes

Game: `C:\Games\Sid Meier's Pirates` (GOG build, `Pirates!.exe` PE timestamp 2007-02-16 = v1.02 code base).
Work copy of the exe: `orig\Pirates.exe` (never edit the installed one in place).

## Workspace

| Path | What |
|---|---|
| `orig\Pirates.exe` | untouched copy of the game exe |
| `decomp\all.c` | Ghidra 12.2 decompile of all 8181 functions (`ghidra\run_all.bat`, project `D:\Claude\ghidra_proj\pirates2004`) |
| `exe_strings.txt` | ASCII strings of the exe with file offsets (VA = offset + 0x400000) |
| `fpklist.txt` | every file in `Assets\*.FPK` (pak, name, size) |
| `extracted_text\` | all txt/ini/csv/xml from the paks (text.ini, piratenames, shipnames, opedia...) |
| `assets_villains\` | villain textures/portraits/flags as dds + png, contact sheets |
| `unref_assets.txt` | assets whose name never appears in the exe or any nif/kfm/kf/text (candidate unused list, noisy) |
| `patched\Pirates!.exe` | exe with the Jesuit Mail Runner patch |
| `tools\` | `fpk.py` (list/extract FPK), `strs.py`, `xref.py` (imm32 xrefs), `disasm.py` (capstone), `fn.py` (print decompiled function containing a VA), `unref.py`, `patch_jesuit_mailrunner.py`, `crashcatch.py` |

### FPK format
`u32 version(2), u32 count`, then per entry: `u32 namelen`, name bytes each **+1** (padded to 4), `u64 filetime, u32 size, u32 offset`. Data is stored raw.

## Core enums / tables

* Nation (owner) index, everywhere: 0 Spain, 1 England, 2 France, 3 Holland, 4 Pirate, 5 Indian, 6 Jesuit, 7 "Settlement".
  * `text.ini [NATIONALITY]` has all 8; `[NATION]` only has 5 (Spain..Pirate) — no country names for Indian/Jesuit/Settlement.
  * Town-model/flag suffix table `0x725694`: spa eng fre dut pir ind mis set (8 entries).
  * Flags: `flag_spanish/english/french/dutch/flag/flag_indian/flag_mission` (7, no settlement flag).
  * No other nations exist anywhere (no Portuguese/Danish/etc. strings, tables or assets). The extra custom flags in `custom\` (denmark, venice, ottoman...) are user-added, not game data.
* City table `0x860B68`, stride 0x20, 128 slots; 0..0x2B (44) are the major towns, the rest settlements. `+0x0C` owner (char), `+0x08` flags, `+0x14` population.
* Ship table `0x8142F8`, stride 0x45C: `+0` type (short), `+4` owner, `+0x3E` home city, `+0x40` destination city.
* Ship stats `0x723B08`, stride 0x44, **exactly 27 types** (0 War Canoe … 26 Treasure Galleon, order = `text.ini [SHIPTYPE]`). No hidden ship types in the table.
* Player per-nation arrays (8 slots each, i.e. sized for Indian/Jesuit/Settlement too):
  * `0x869A78 short[8]` attitude/favor (negative = price on head, -N = N,000 gold)
  * `0x869A88 {byte rank, byte}[8]`
  * `0x869A98 short[8]` a city index per nation (used by the promotion code; meaning not confirmed)

## 1. Jesuit major town → War Canoes (SOLVED, patch made)

`FUN_00413710` (city ship spawn) zero-fills the new ship record, then
`switch(owner)` (jump table `0x414BD4`, cases 0..3 only) chooses the type:

| owner | to another major town | to a settlement |
|---|---|---|
| Spain | Trade Galleon / Royal Galleon(rich) | Barque |
| England | Merchantman / Large Merchantman | Sloop |
| France | Barque / Merchantman | Coastal Barque |
| Holland | Large Fluyt / West Indiaman | Fluyt |
| **Pirate, Indian, Jesuit** | **nothing assigned → type 0 = War Canoe** | same |

So any non-European owner of a major town spawns War Canoes (Pirate-owned major towns too).

**Patch** (`tools\patch_jesuit_mailrunner.py`): the `ja 0x413B39` (owner > 3) at `0x413A47` now jumps to a 19-byte cave at `0x6891E0` (post-`ret` int3 padding, unreferenced):
```
cmp eax,6 ; jne 0x413B39 (original path) ; mov eax,0x12 (Mail Runner) ; jmp 0x413B36 (store type)
```
Only Jesuit-owned spawns from this function change. Pirate/Indian still get canoes. Every other spawn path (war fleets, quest ships, Indian village canoes) is untouched. Output: `patched\Pirates!.exe`. **Tested 2026-11-23:** slot1 with Port Royale owner 6. The town launches a "Jesuit Mail Runner 'Santa Gertruyda'", and no faults were logged. Side observations: an Indian-owned major town shows as "Wealthy Indian Trading Post"; an Indian smuggler there was a Sloop, because smugglers come from the special-ship code (`FUN_0044EB10`), which sets its own types.

Side note: in vanilla, type 0x12 Mail Runner is never assigned by this spawner or the per-nation warship table at `0x7252D1`.

## 2. Indian major town crash (SOLVED, patch made)

Reproduced 2026-11-23 with `saves\` slot1 (Port Royale set to owner 5 via `tools\set_town_owner.py <save> 26 5`; city table sits right after the 0x45C00 ship block, no checksum). Logged with `tools\crashcatch.py` (must use `Wow64GetThreadContext` from 64-bit Python). The crash was an AV reading 0xFFFFFFFF, reported EIP `0x468134`.

Cause: `FUN_004600D0` (town-event tick, called every 600 ticks from `FUN_00467F90`) counts major towns per owner into a stack array `int count[5]` at `[esp+10h]`. The return address sits at `[esp+24h]` = `count[5]`. Each Indian-owned major town does `count[5]++`, so the function returns to `0x468130`, one byte into `mov eax,51EB851Fh`, and runs garbage. A Jesuit town does `count[6]++`, which corrupts a caller stack slot instead (no visible crash, but still a bug). A second out-of-bounds read, `count[owner] > 2`, then calls `FUN_0044EA50`. That function loops until it finds a nation the owner is at war with, so an owner at war with nobody would hang the game.

Patch (`tools\patch_indian_town_crash.py`):
* The 4 unrolled count steps (`0x4600F7/0x46010C/0x460122/0x460138`): `cmp cl,0FFh; je` → `cmp cl,4; ja`. Owners -1 and 5–7 are no longer counted.
* `0x46020B` → cave `0x6892A0`: owner > 4 skips the invasion-fleet branch; otherwise the original `count > 2` test runs.

Build: `patch_jesuit_mailrunner.py orig\Pirates.exe patched\Pirates!.exe`, then `patch_indian_town_crash.py patched\Pirates!.exe patched\Pirates!.exe` (66 bytes total). **Tested 2026-11-23:** installed (original kept as `Pirates!.exe.orig` in the game folder), slot1 played from 9 Jan to 2 Feb 1660 near Indian Port Royale. No faults (unpatched: crash about 22 s after load), and the quit save still has Port Royale owner 5.

What was checked before the repro (all fine):
* Ship spawning is the same as for Jesuits (War Canoe, see above). Ship naming clamps owner > 4 to 0.
* Warship table `0x7252D0` is indexed with owner clamped to 0..4.
* Town screens: Indian/Jesuit owners get the village/mission screens (`FUN_00410bf0`, `FUN_00486990`). Both are handled the same way.
* World-map town flag `flag_<sfx><size>.dds`: only `flag_ind3` exists, and no `flag_mis*` at all, yet Jesuit doesn't crash, so a missing texture is tolerated.
* Arrival handlers, rank and favor arrays are sized for 8 nations.


## 3. Evil Spaniards

Final code: exactly **three** villain slots, ids `0x28..0x2A`.
* `piratenames_enu.txt #EVILNAME` = Colonel Mendoza, Baron Raymondo, Marquis Montalban. The loader at `FUN_00403470` reserves exactly 3 entries (`0x8CB178`, 12 bytes each). `@EVILNAME` = entry (id-0x28).
* Quest/log ids: 0x28 = Raymondo (relative info), 0x29 = Mendoza (kidnapping), 0x2A = Montalban.
  * Raymondo: `FUN_0044c280`. If a Raymondo quest already exists it is reused, otherwise the Baron is spawned again on a Fast Galleon (ship from `FUN_00415290(0x10)`). The same Baron comes back for **every** relative (up to 4).
  * Mendoza: `FUN_0044bfe0`, Montalban: `FUN_0044c4a0`.
  * Dialogue uses literal names ("The Evil Spaniard: Baron Raymondo, has information..."), not `@EVILNAME`.
* Duel skins (`FUN_0041a300`): villain 0x28 → `evil_foreigner_s04`, 0x29 → `s03`, 0x2A → `uber_villain`.

Evidence that the villains were once a generic, possibly randomized "Evil Foreigner" pool:
* Four evil-foreigner skins `evil_foreigner_s01..s04` (nif + kfm for deck01-03/tavern/fountain/ramparts/surrender). Only s03/s04 are used in normal play.
* The debug duel menu ("Select Bad Guy ... Chatterly, Farthingsworth, Connery, Shawshank, Faulkes, **Evil Foreigner**, Mendoza, Raymondo, Montalban" + "Select Nationality") picks the evil-foreigner skin **by nationality**: Spanish→s04, English→s02, French→s03, Dutch→s01. So these were evil English, French and Dutch counterparts, not just Spaniards.
* Portraits `evilForeigner01/02_128/_icon` and the generic `evilForeigner_128` are never loaded. Only 03/04 (+ generic icon) are.
* `flag_evil_spaniard_01..03.dds`: three distinct villain flags, never referenced by the exe (only the user's custom folder uses copies).
* Older textures `french_evil_foreigner.dds` (+feather) and the `evil_spaniard.nif/dds` portrait are unreferenced.
* "Montalban" and "Mendoza" are also ordinary names in `#SPANISH_PIRATES`, which suggests villain names were once drawn from the per-nation name pools.
* `@EVILNAME` bartender rumour lines are written generically, like the `@TOP10` and `@NPCNAME` ones.

Verdict: the rumour fits the data. The final ships a fixed 3-villain cast with Raymondo recycled for every relative. The assets and debug code point to a pool of interchangeable evil foreigners (at least 4 skins, 3 flags, nationality variants) that was cut down to 2 + Montalban.

## 4. Indians / Jesuits / reputation

* Rank/promotion UI and logic only loop over nations 0..3 (status screen `< 0x869A8F`, letter-of-marque loop `< 4`, governor-install picker `< 4`).
* Indian/Jesuit/Settlement slots exist in the favor and rank arrays (8 each) but are never shown or promoted.
* Attacking an Indian or Jesuit ship lowers `favor[5/6]` through the generic code (`case 2` in the ship-defeat handler, `FUN_00404ff0`). Nothing reads it back except the major-town entry check (`FUN_00410d30`: `favor[owner] + x < turn-4` → refused entry). So an Indian/Jesuit-owned *major* town would refuse entry if you sank enough of its ships. Settlements skip this check (index ≥ 0x2C).
* Village/mission interactions (war canoe raids, refugees) are flag-based (`city.flags |= 0x10000`), with no reputation.
* Ship-defeat code special-cases Indian ships (owner 5): no specialist recruitment and no volunteers.

## 5. Unused content (so far)

* **Countries:** none beyond the 8 nationality values. "Settlement" (7) is a full nationality value with a town-model suffix (`set`) but no flag and no NATION name.
* **Ships:** the stats table holds exactly the 27 known types. The 9 hull models are tartane (= canoe/pinnace/mail runner class), sloop1, brigantine, barque, fluyt, merman, frigate, fastgalleon, treasure_galleon; all are used. `ship_pinnace*.dds` (4 textures) are not referenced: an unused older Pinnace skin.
* **Villains:** see §3 (evil_foreigner s01/s02, portraits 01/02, evil_spaniard flags ×3, french_evil_foreigner, evil_spaniard portrait).
* **Other candidates** in `unref_assets.txt` (needs checking; some are built with format strings): `sp/en/fr/du_town_tiny/small/scatter.nif` (world-map town LODs), `governor room.nif`, `tm_e/f/s_menu.nif`, `nav_d/e_large.nif`, `mapchesticon01-04.nif`, `ts_d_1sh_test.nif`, `ground_old.nif`, `old_water.nif`, `skydome_duel_sunset.nif`, `round_dueling_deck*.nif`, `eventflag_*`/`flag_war_*`/`flag_treaty_*` dds, `crewcount_*`, `daug_*` variants, `whatsnew.txt` (2/2/04 dev notes), `ispy.log` (July 2004 internal playtest log).

## 6. Owner 7 "Settlement" as a power (tested 2026-11-23)

`+0x18` in the city record is the town TYPE, not an owner copy. For normal towns it equals the owner (capture sets both), and 7 = a founded Settlement (`my_s/e/f/d_settlement.dds`, ~10 `== 7` checks). The per-nation letter table at `0x6F5FE4` is only `sefd`.

Test: Port Royale owner 7 with type 1 (`set_town_owner.py <save> 26 7 1`), patched exe:
* Label "Wealthy Settlement Trading Post". The world-map town shows only the fort, with no buildings (no `set` town textures). The hill flag is English (taken from the type, 1).
* Launches "Settlement War Canoe" ships (owner > 3 falls to the canoe default; the cave only remaps 6). Names come from the Spanish list (clamp to 0).
* Town screen works and the tavern works, with no art loaded. (The tavern mentioning an English Letter of Marque is just the player's own letter from the game start.) Talking to the governor does nothing. The **shipwright does not work**. The market shows the player model **magenta**, a missing texture (the per-nation character/scene variants exist only for s/e/f/d and pirate; e.g. `shipw_e/p/pc.nif`).
* No crash from owner 7 itself. The game does crash on **Alt+Tab** (known vanilla bug, also noted in the trainer readme), and the logger caught nothing. It looks like a D3D device-lost exit, not an access violation.

So owner 7 already behaves like a working, mostly asset-less major power. It's a candidate slot for adding an entirely new nation: it needs a name/[NATION] entry, flag, town art letter, ship-type case, governor/rank support, and widening of the arrays sized for 5.

## 7. Borderless window + 4:3 pillarbox (DONE, tested 2026-11-23)

* `Config.ini [User Settings] FullScreen` is a hidden vanilla key (default 1). With `FullScreen = 0` the game makes a windowed D3D device (flag `0x7263A4`, passed to window creation `FUN_004F48A0` and renderer init `FUN_004D2950`). The same reader also takes hidden `DebugKeys`, `HeapCheck`, `WatchDog`, `GameSpy` and `AudioSystem` keys (not explored).
* Windowed mode fixes the vanilla Alt+Tab crash.
* `tools\patch_borderless.py`: the window style is always `WS_POPUP|WS_VISIBLE`, at (0,0) instead of (w/8, h/8).
* `tools\patch_pillarbox.py`: the game keeps rendering 4:3 (1440x1080). The `CreateWindowExA`/`MoveWindow` calls are hooked to centre the window. A black, non-activating full-screen backdrop window ("PirBackdrop") is created behind it and owns it. Code is in the `.text` zero slack at `0x6BFC90`, with VirtualSize raised to 0x2BF000.
* A Hor+ attempt (`tools\patch_widescreen.py`, frustum reference `0x8CAC20` = min(W, H*4/3)) was rejected and is not in the build. The 640x480 UI layer and the town 3D scenes are composed for 4:3 (merchant off-screen, ghost silhouettes). Why it cut off: frustum l/r = ±(W/REF)k, t/b = ±(H/REF)k with REF = W, so it is Vert- at 16:9.
* Config used: `FullScreen = 0`, `WindowWidth = 1440`, `WindowHeight = 1080` (backup `Config.ini.bak`).

Build order: `patch_jesuit_mailrunner` → `patch_indian_town_crash` → `patch_borderless` → `patch_pillarbox` (orig\Pirates.exe → patched\Pirates!.exe).

## 8. Sailing-map town models + NIF viewer (2026-11-23)

Loader `FUN_0046BAA0` → table `0x860980 + nation*0x10` = {small, set, scat, puerto} for s/e/f/d only, plus `fort_corner1` (`0x860978`) and the flag billboard (`0x86097C`). Draw code (~line 50360 of all.c): `switch(type)` 0..3 → model indexed by **owner** (`small` if city flag bit 2 is set, else `puerto`), with `set` drawn around it. Owner ≥4 with a European type reads past the table, so only the fort is drawn (seen with owner 7).

Unused map models (all render fine in game, confirmed with preview A = `tools\preview_map_models.py A`):
* **Large towns**: `nav_s_lrg`, `nav_e_large`, `nav_f_lrg`, `nav_d_large`. Same style and textures as `small`, about 1.5x bigger, with more houses and longer docks.
* **Old generation** (12): `sp/en/fr/du_town_small`, `_tiny`, `_scatter`. Earlier versions of the small/set/scat layouts, each modelled on its own island/cliff chunk, with their own textures (`navtown_*`, `navscatter_*`, `sp_town_reduced`). en/du reuse the Dutch governor textures, fr reuses Spanish walls.
* `nav_mission` / `nav_pir_hav` are just the source models inside the used `mission.nif` / `pirate_hideout_iconic.nif`.

Viewer: `tools
if.py` (NIF 10.1.0.0 reader; every block is preceded by a zero dword; 19 block types; each parse ends exactly at EOF) + `tools
ifview.py <outdir> <model.nif|pak name>...` → `.glb` with embedded textures (Windows 3D Viewer) + oblique preview `.png`. Renders and sheets are in `viewer_out\`.

## 9. Per-nation assets, scenes, ship leftovers, Venice plan (2026-11-23)

**Asset loading**: at startup the game mounts every `Assets\*.FPK` it finds by directory scan, and also indexes loose files. New content can ship as an extra pak (e.g. `Pak9.FPK`).

**Two per-nation lookup tables**
* Suffix table `0x725694` [8]: `spa eng fre dut pir ind mis set`. Used for `flag_<sfx><0-3>` town flags, `ship_playercolor_/ship_sail_emblem_lrg_/_sml_/ship_crewman_<sfx>` ship liveries (texture-name swap `FUN_004BF9C0`), `pennant_<sfx>`, `flag_<sfx>_<war|treaty>_<side>` diplomacy flags, and the pirate info screen. Indexed by **owner**, except one site: the European-town flag billboard (`0x4640xx`, all.c ~50405) indexes by town **type**.
* Letter table `0x6F5FE4` `sefd` (index ≥4 → 0). Used for `Tm_%c_townback_%s`, `Tm_%c_settlement`, `tav_%c_duel_out/outside`, `daug_%s_%c%d`, `mayo_%c%d`, `merch_cap_%c%d_surrender`, `my_%c_settlement`. Other scenes pick letters with their own switches (e.g. duel skins default to Spanish).
* Per-nation scene families exist only for s/e/f/d (some also p): tavern `tav_<c>_*`, town menu `tm_<c>_*`, sneak town `ts_<c>_*`, governor `gov_<c>*`, captains `merch_cap/milit_cpt/cpt_grd_<c>`, daughters `daug_*_<c>`, mayor `mayo_<c>`, settlement `my_<c>_settlement`, map `nav_<c>_*`. For owner 7 this is why the tavern art is missing, the player is magenta, and the governor and shipwright do nothing.

**Map drawing by town type** (all.c ~50360–50670): type 0–3 → owner's `small` (or `puerto`) + `set` ring, flag by type; type 4/5/6 → haven/native/mission fixed models; **type 7 (founded settlement) → owner's `set` model** + flag by owner. The model table at `0x860980` is laid out [8 nations][4]. Slots for owners 4–7 (`0x8609C0–0x8609FF`) exist and are unreferenced, so a Venice slot fits without relocation.

**Ship leftovers** (no unused hulls; all 9 hull models are used): old **Pinnace** hull atlas `ship_pinnace*` (4 variants), alternate `ship_tartane_001` skin, ornate **war hulls** `ship_frigate_war`/`ship_frigate-war`, `ship_fast_galleon_transparent_war`, a **lateen sail** `ship_sail_lateen`, `ship_sail_main_plain`, `all sails*` (4 sheets), `ship_playercolor_pir-green`, placeholder `ship_sail_emblem_*_001` (all the same red cross pattée), furled-sail models `*_furled.nif` for every hull, hull damage sheets `ship_hull_damage000-100`. Jesuit (`mis`) and Indian (`ind`) liveries exist and are used by owner suffix. Sheet: `viewer_out\sheet_ship_textures.png`.

**Venice = owner 7** (user decision): flag `venice\flag_venice.dds` (256², DXT1). Map: towns `nav_s_lrg` (also as `puerto`), settlements `sp_town_tiny`. Native ship: Ocean Barque (0x15).

## 10. Early ship models, governor skins, Venice decisions (2026-11-23)

* **Tartane** = the internal name of the small hull model (`tartane.nif`, `ship_tartane.dds`). It is used by the War Canoe, Pinnace and Mail Runner (a tartane is a small Mediterranean lateen coaster).
* **Early ship models** are in the test scene `cannonball splash 02.nif` (older NIF **10.0.1.0**, 1951 blocks, now supported by `tools\nif.py`). It holds an early **Pinnace** (`pinnace_LODhigh`, `s_mizzen_lateen`, textures `4SHOW_ship_pinnace_*` → shipped `ship_pinnace*.dds`) and an early **Spanish Treasure Galleon** (`ship_treasure_galleon_FORSHOW`, `ship_spanish_treasure_galleon_001` textures never shipped; rendered with final treasure-galleon stand-ins, so UVs may not match), plus particle emitters and lights. Exports: `viewer_out\ships\early_pinnace.glb/.png`, `early_treasure_galleon.glb/.png`. **User idea**: adapt the early galleon as a Venetian **Carrack** (new ship type).
* No other unused hulls. `frigate_unanimated.nif` is a static copy of the frigate.
* **French governor**: one model `gov_f_govm.nif`, skins `gov_f_1` (blue), `gov_f_2` (blue with gold cross), `gov_f_3` (purple). `governor_french512.dds` duplicates `gov_f_1`.
* **Venice decisions**: Spanish scenes (letter 's'), but the **French governor model** with a red coat: `venice\gov_ven_red.png` = bearded `gov_f_2` with the blue recoloured to the emblem's shield red (182,34,44); eye, beard, wig and trim untouched. Sail emblems = the user's full coat of arms (keys, eagle, side shields), soft-alpha cut-out, Lanczos fit with margin: `venice\ship_sail_emblem_lrg_ven.png` (512², DXT3 target) / `ship_sail_emblem_sml_ven.png` (512x256). Sources: `venice\flag_venice.dds`, `venice\coat_of_arms_source.webp`.
* Viewer additions: 10.0.1.0 support (no user version, no keep/compress flags or texture transforms, property flags, 'Has Points' absent), NiCollisionData, lights, particles, integer/boolean extra data. Old files set AV flag bit 0 everywhere, so the viewer ignores it for them. Ship models (`tartane.nif` etc.) still need NiSkinInstance/NiSkinData support.

## 11. Venice phase 1 build (2026-11-23)

Build: `python tools\build_exe.py --install` (chain: jesuit_mailrunner → indian_town_crash → borderless → pillarbox → **venice** → **venice_tables**; stops on first error). Assets: `tools\build_venice_assets.py . venice_build` → `Assets\Pak9.FPK` (auto-mounted). Music: `tools\build_venice_music.py . venice_build\music --install`.

**Confirmed in game**: Venetian names (Txtv.INI), map flag, `nav_s_lrg` town and `sp_town_tiny` settlement, Ocean Barques, ship livery (flag, pennant, crest), crimson uniform, Venice music track switching.

`patch_venice.py` (text-section caves): `Text.INI`→`Txtv.INI`; suffix[7] `set`→`ven`; letter tables `0x6F5FE4[7]='s'`, `0x6F5FFC[7]='s'` (shipwright/bartender/barmaid), `0x70D594[7]='V'` (player uniform `PC_<rank>_V.dds`); ship-livery whitelist exit at `0x4BC887` removed (FUN_004BC7E0 only accepted pir/eng/fre/dut/spa/ind/mis); town flag billboard by owner; ship spawn owner 7 → Ocean Barque; governor owner 7 → French model + `gov_ven.dds`; map model slot 7.

`patch_venice_tables.py`: new section `.pmod` (VA 0x8F1000, RWX, 128 KB; Authenticode certificate stripped). **Owner 7 gets its own entries** (0..6 keep the exact bytes vanilla read):
* town-scene fog `0x725FFC`, light level `0x726010`, ambient `0x726828` (owner 7 used to read pointers/garbage);
* switch jump tables extended to 8 (bound → 7): governor study `0x483AFC`, tavern `0x483B0C`, ballroom `0x418CE0` (Venice → Spanish rooms for now, `VENICE_SCENES`);
* governor camera room-style byte table;
* **town characters** `FUN_00482A00` clamped the owner to 0..3 (Venice became Dutch). Owner 7 now passes through, so governor/bartender/shipwright/mayor use their Venice slots;
* music: Venice variants 15 (town) / 16 (settlement) / 17 (poor) for all five town screens.
* owner gates: governor `FUN_0040C730` exits for owner > 3 (`0x40C7C5 cmp al,4 / jge`) and shipwright `FUN_00410180` skips owner > 4 (`0x410212`); both now let owner 7 through. Tested in game: tavern OK and music OK (settlement quieter); governor/shipwright gates added after that test. Governor screen then shown (red governor, Spanish study) but **froze** after the greeting:
* governor mission code picks a target nation with `do r = rand()%5 while (war[owner + r*8] != 1)`; the war table `0x85A168` (8x8 int, 1 = war, saved as 0x100 bytes) only gives the 4 Europeans the standing 'at war with Pirates (4) and Indians (5)' (new-game init, loop ending at `0x40431F`). Venice had no enemies, so the loop never ended. Fix (user decision: Pirates/Indians unchanged): the cave at `0x40431F` starts Venice at war with `VENICE_ENEMY` (Spain) in new games; `tools\set_venice_relations.py <save> [enemy]` does the same for existing saves (slot1 war table at 0x5319E). The vanilla diplomacy loops only cover nations 0-3, so this war doesn't change by itself. A proper diplomacy entry for Venice is a later step.
* Tested: governor works (war report, Letter of Marque, nearest enemy map), shipwright works. No Venetian promotion after sinking Spanish ships, because favor (`0x869A78`, short x8) was only awarded to nations 0-3: ship-defeat loops in `FUN_0045E700` (0x45F39D, 0x45F578: `n < 4`) and the unrolled `FUN_00404FF0`. Hooks now apply the same rule to Venice (`war[victim + 7*8]`). Promotion itself (governor, `0x869A88` rank per owner) is already generic. The status screen still lists only 4 nations.

**Town music**: per nation one piece arranged per screen (Main/Tavern/Merchant/GovMansion/Shipwright, same length → cross-fades), settlement = sparser/quieter (+7), poor = same melody slower (0.71–0.82x) and subtly discordant (+11). Variant count = files numbered from -000 until a gap; the four sub-screens lacked 005/006, so their count was 5 and the engine played `index % 5` (vanilla bug: settlements/poor towns used other nations' screen music). The gaps are filled with copies of each screen's 000. Venetian family from the user's track (`venice\music_src`, YouTube 7UxBOnlpb0Q, downloaded with permission) via ffmpeg (`imageio_ffmpeg`): per-screen filters, settlement quieter/softer, poor 0.77x + quiet ~25-cent detuned layer; IMA ADPCM 22050 stereo, align 1024; equal sample counts per index; every render is decoded and checked (rubberband occasionally produces a corrupt file).

## 12. Land battle + governor installation (2026-11-23)

* Promotion for Venice confirmed in game (the player switched to Venetian service).
* Save editing: `tools\edit_save.py <save> favor <nation> <value> | soldiers <city> <count> | show <city>`. Player block (`0x869A70`, 0xD8) = city table - 0x45C00 - 0xD8: +8 favor short[8], +0x18 rank, +0x44 gold. Garrison = city byte +0x0E x 20. Slot 3 test: Venice favor -10, Port Royale garrison 40 (original in `saves\slot3_original`).
* Land-battle town model (`0x4347B3`): owner 1/2/3 → en/fr/du, else Spanish (Venice gets the Spanish town).
* Governor installation after a conquest (`0x405A04`): the vanilla menu offered the 4 Europeans and accepted index < 4, writing the owner and the town type. Now: 8 options in nation order (Spanish Viceroy, English Lord, French Nobleman, Dutch Burgher, Pirate Captain, Indian Chief, Jesuit Abbot, Venetian Patrician, No thanks), bound 7. Pirate/Indian/Jesuit set type 4/5/6 (haven/village/mission, as the game represents them); Venice keeps the town's European type (or settlement 7).
* **Tested 2026-11-23**: governor menu with all 8 options works (installing the Indian Chief turned Port Royale into an Indian village); land battle against Venetian Port Royale works (100 soldiers, Venetian banners on the defenders, Spanish-style walled town). The user's verdict: Venice is fully functional.

**Remaining Venice gaps**: status screen lists only 4 nation ranks; small UI flag icons (fixed 7 sprite slots); Venice not part of the war/peace diplomacy loops (static war with Spain); optional Venice-specific scene art (currently the Spanish rooms via `VENICE_SCENES`); Carrack from the early galleon model.

## TODO (requested)
* New power in slot 7 ("Settlement"), see section 6.
* Indians/Jesuits as full major powers (user request 2026-11-23). Known gaps to fill: ship types per owner in `FUN_00413710` (and warship table `0x7252D0` clamps to 0..4); `count[5]` and other per-nation arrays sized 5; `[NATION]` names in text.ini; governor, rank and letter-of-marque loops `< 4`; town screens switch to village/mission UI for owners 5/6; war-table handling (`FUN_0044EA50` needs a war partner).

### 12b. Status screen: ranks for all 8 owners (2026-11-23)
Rank loop at 0x440753 (rank bytes 0x869A88, favor at -0x10). Patched in patch_venice_tables.py (status_ranks cave):
row step 58 -> 33 (0x44074F), first row y0+0x66 -> y0+0x4A (0x440758), bound 0x869A8E -> 0x869A96 (0x44090A);
reward text (0x4408D6) drawn on the icon line right of the icons; bounty skulls capped 14 -> 6 (0x440817);
rank-2+ badges at row y instead of y+12 (0x440F2C), their bounty text (0x440EC3) right of the badges.
Badge ids 199-10*nation-rank: hover check 0xA0 -> 0x78 (0x441B71) + nation = (199-id)/10 with the name drawn right
of the badges (0x441B98 cave); click-to-relive ids 0x278..0x2C7 (0x442235), nation calc at 0x442257.

### 12c. Diplomacy for Venice, Indians, Jesuits (2026-11-23, patch_venice_tables.py `diplomacy` cave)
* Random events (FUN_00460480 tail, hook 0x460DC3): pair = 2x rand()%12 -> {0..3 weight 2, Venice 2, Indians 1, Jesuits 1};
  1/3 chance; war counts over 0-3,5-7 (Pirates excluded). Vanilla rules kept: peace & both counts < 4 total -> war (0x10),
  else treaty (0x12); treaty -> cancelled (0x13); war & both counts >= 2 -> peace (0x11).
  User rule: the Jesuits only declare war on the Indians (declarer = first pick = low nibble); anyone may declare war on the Jesuits.
* Governor ultimatum/peace missions (0x40F9A4): target = Spain 1/3, else rand%7 over Spain..Holland, Indians, Jesuits, Venice.
* Rand-until-war loops (governor mission escort 0x40F9CC, new-governor ship 0x40AFC0, FUN_0044EA50) bounded:
  vanilla schedule first, then any of the 8, fallback Pirates (prevents the freeze when an owner has no war).
* Governor "at War with" list (0x40C976.., switch table relocated, names for 5/6/7: savage Indians, meddling Jesuits, scheming Venetians) and treaty list (0x40CAF4/0x40CBED) cover all owners.

### 12d. Settlement leaders + raid targets (2026-11-23, `settlements` cave)
Leader dispatcher (~0x40C7xx): type 4 haven -> FUN_0040A670 (pirate raid), type 7 -> FUN_0040AE10 (settlement mayor),
owner 6 -> FUN_0040B340 (Jesuit: refugees/medicine/amnesty), owner 5 -> FUN_0040BA80 (Indian war canoe); owners 4/7 with other
types fall to the governor path. Mission ships: FUN_0044EB10(city, target, shiptype, enemy, mission) - mission 1 ultimatum,
2 peace, 3 immigrants, 4 medicine, 5 governor, 6 pirate raid, 7 capture fleet, 8 seedlings, 9 Indian raid, 10 troops, 0xB amnesty.
Raids are only created by these leader dialogs. FUN_0045FCB0(x,y,ownermask,maxdist,flagmask) = nearest major town (first 0x2C
cities; all 128 only for mask 0x10). New: Indian/Jesuit "nothing new" replies (0x40BD4E / 0x40B37A) first try a diplomatic
mission (dipm); raid target lists (gmask) = 0-3 + Venice minus the owner, farthest dropped when 5.

### 12e. Pirates in diplomacy, favor 4-7, leader governors (2026-11-23)
* Random events: rand()%13 (12 -> Pirates). Governor mission targets rand&7 (Pirates via mask 0x10 reach havens too).
  War list names: 4 "the bloodthirsty Pirates", 5 "the savage Indians". Pirate havens send diplomatic missions too
  (0x40A6EB 'men set out to sea' -> dipm_prep, haven's own menu UI, escort applied at 0x40A84D; ship type 1).
* Favor hooks (0x45F39D/0x45F578/0x404FF8) now give favor to all of owners 4..7 at war with the victim.
* Large (city < 0x2C) Pirate/Indian/Jesuit towns: lgov at leader-visit start (Indian 0x40BAAD, Jesuit 0x40B366,
  haven 0x40A6D6): Letter of Marque at favor >= 1, promotions by the vanilla formula, shown via the leader's own UI.
* Lost city map object = oldtemple.nif (+ temple.nif); native_town.nif = Indian village map model; nav_puerto_<sefd>.nif
  referenced. Indian port mockups: design_indian_port\ (tools\compose_preview.py spec json -> png/glb).

### 12f. Large Indian port map model (2026-11-23)
`tools/nif_build.py <spec.json> <out.nif>` writes Gamebryo 10.1.0.0 NIFs: meshes baked to world space (NiTriShape +
NiTriShapeData, strips -> triangles), property/texture/controller blocks copied byte-for-byte with refs remapped
(nif.py now records each block's raw bytes and ref offsets). Spec = compose_preview format (`flatten`, `raise`,
`pick` = one k-means piece of a combined mesh, e.g. a single hut). `nav_ind_lrg.nif` = design_indian_port/a4.json
(nav_s_lrg base+trees, back flattened/raised, nav_mission base as back lobe, oldtemple ruins at z 100, native_town huts
+ 4 single huts); shipped in Pak9 (build_venice_assets.py). Map: owner-5 model slot 0x8609D0..DC loaded by a wrapper
around venice_models (0x46C37A); draw switch 0x463F81 treats type 5 with city < 0x2C as a European town (case 0).
Test save: slot3 Port Royale (26) owner 5 type 5, Indian favor 20 (backup saves/slot3_before_indian_port_test).

### 12g. Fixes after the Indian port test (2026-11-23)
* Status-screen crash: the status cave (code9) had grown past its 160-byte allocation and the diplomacy cave
  overwrote its tail (hovering a rank badge ran into it). code9 -> 384 bytes; `wr()` now asserts every .pmod write
  stays inside its own allocation (also caught the shipwright gate, code5 -> 80).
* Town flags: vanilla flag_ind3.dds is a placeholder (4 European flags) and flag_ind0-2 / flag_mis0-3 do not exist.
  Pak9 now carries flag_ind0-3 / flag_mis0-3 built from flag_ind.dds / flag_mis.dds (whether Pak9 overrides the vanilla
  flag_ind3 depends on the game's duplicate-name order - check in game).
* Shipwrights in major Indian/Jesuit towns: menu ' Consult with the Shipwright' as option 2 (0x4117CA / 0x4117B3), type-5/6
  option remap 0x411925 (1->2, 2->3, k>=3 -> k+2) for city < 0x2C, gate code5 allows owners 5/6 for major towns,
  shipwright letter 0x6F5FFC[5]/[6] = 's'.
* Large Indian towns part 2 (`ind_town2`): menu Talk to the Chief / Visit the Tavern / Trade with the Merchant / Consult
  with the Shipwright (governor order, trailing k>=4 -> k+1); tavern scene table [5] = pirate tavern (letter 0x6F5FFC[5] = 'p': pirate bartender/barmaid/shipwright), tavern exterior
  letter 0x6F5FE4[5] = 's' (other users of that table clamp owner to 3/4 or are settlement-only); merchant 0x41106E:
  owner 4/5/6 major towns use the town economy stock instead of the haven/village barter goods; town flag billboard
  uses a suffix-table copy with [5] = 'inp' (flag_inp0-3 in Pak9) because the vanilla placeholder flag_ind3 wins
  over a same-named Pak9 file (game keeps the first pak's copy).
* Town labels: `@CITYTYPE` for major towns comes from a size class (FUN_00428950, table 0x723B00 -> CITYTYPE 0..7);
  class 6 'Village' = small major town with a weak garrison (any owner). Real villages/missions/havens use type+4
  (9/10/8). Renaming CITYTYPE[6] ('Harbor') was tried and reverted: tested in game, a rich/populous/fortified
  Indian Port Royale reads 'Indian Capital' (size classes work for every owner; no rename needed).
* Tavern in large Indian towns rendered as pure fog: fog 0x725FFC / light 0x726010 have only 5 real entries (s/e/f/d/p);
  owners 5/6 read the next table's ints (fog ~0). Relocated tables now copy the pirate entry into slots 5 and 6.

### 13. World map render (2026-11-23)
`tools/render_worldmap.py <out.png> [px_per_unit]` renders every [TerrainN] of landscape.ini (58 tiles incl. Bermuda and the
northern Gulf/Florida coast): <name>_H.bmp heights (water level 127), <name>_T.bmp terrain ids (landscapehills.ini),
hill shading; (XPos, YPos) = tile north-west corner, tile pixel = XYScale units, y = north. Output worldmap/world_render.png
(2 px/unit, 100-unit grid). caribbeanmap*.tga/bmp are only the parchment map backgrounds; waterheights.txt is not a world grid.
International Relations panel = Captain's Log FUN_0043CDE0 (~all.c 29120): pairs i<j<4 only, 6 rows of 480/8 px,
flags flag_<war|treaty>_<sfx>_<left|right>.dds exist for spa/eng/fre/dut only. Waiting for a screenshot to redesign.
* Relations panel rewritten (`relations` cave): all 8 owners, up to 28 pairs in 2 columns x 14 rows (27px, half-size
  flags/icons, size 27.5 / offset scale 0.1375); flags + war_icon/treaty textures reloaded into .pmod globals at
  0x43CFF9 each log visit; drawing replaces the pair loop at 0x43DD57 (-> 0x43E0C6); hover ids 0x400+k (0x43E182).
  New flag art: tools/make_relation_flags.py (templates = the 4 vanilla nations' same variant; pole by colour, cloth =
  where the templates differ, u/v from the fitted pole line, smoothed shading) -> Pak9 flag_<war|treaty>_<pir|ind|mis|ven>_*.
* Town wealth must stay <= 199: the map label 'ECONOMY' index = wealth/50 is not clamped (200 -> index 4 -> crash at 0x489304 via 0x465159).
* Playable area (FUN_00460F50, "You have strayed too far from the action"): ship pos /1000/250 = world units
  (city table coords x4 = world). Sailing out of bounds: x > 1804.8; x > 1749.2 & y < 138.7 (SE corner);
  x > 860 & y > 1080 (NE corner: Bermuda, Atlantic coast north of Florida). No west/south/north sea limit (land closes
  those sides). Walking (land expeditions): 60..1749.2 x 60..1120. Render: render_worldmap.py ... --bounds
  -> worldmap/world_playable.png.
* patch_bounds.py (in the build chain after patch_venice_tables): sailing NE cut y 270000 -> 287500 (world 1150, Bermuda
  inside), walking x 437300 -> 447500 (world 1790, Barbados) and y 280000 -> 287500. Barbados was already sailable.
  Map edge margins: nav grid + northern coast tiles end at y 1172 (22 units left), Venezuela coast tile at x 1807 (17).

### 14. Towns: data layout for adding a Bermuda town (2026-11-23)
* cityloc.dta (Pak0, 2048 bytes) = 128 x {x, y, angle, ?} in ship-position/1000 units, loaded to 0x85B170 by FUN_00402880.
  Entries 0..43 = the 44 major towns (citynames_enu.txt order), 44..46 = 'Florida Chan.' / 'Europe' x2 (hidden, flag
  0x80000000, no model), 47..127 = minor-settlement slots. Hidden positions (city cells, x4 = world): 44 Florida Chan.
  (140,40) = world (560,160), open water SW of Central America (no use found); 45 Europe (256,256) = world (1024,1024),
  Atlantic NE of St. Augustine = treasure-fleet exit (route table 0x722A10 ends at 0x2D); 46 Europe (444,50) = world
  (1776,200), east of Trinidad = treasure-fleet spawn (FUN_004154f0 ship type 0x1A around DAT_00861128).
  `tools\plot_towns.py <save> <out.png>` plots every town on the world render (worldmap/towns_slot1.png).
* City grid: town x,y = nav cell = position/1000/1000 ... (cell = 4 world units); piratemap.dta is the 462 x 293 cell
  nav grid (water/land/coast), so Bermuda (world ~1556,1130) is cell ~(389, 282).
* New game (FUN_0046C8D0 ~all.c 54700): minor towns are placed at RANDOM coast cells from slot 0x2F upward; their
  type/owner comes from the nearest major town (switch on its type). No fixed minor sites.
* Consequence: there is no free major slot (0..43 used, 44..46 special); a fixed Bermuda town has to be a reserved
  minor slot (e.g. 127) forced to Bermuda after generation, with the major-town special cases extended to it.
* New-game settlement changes (`settle2` cave): first minor slot (0x2F) forced onto Bermuda nav cell (389, 282) and made a
  European settlement (type 7); Venice joins the random-nation branch of settlement owners (rand%7: 6 = Venice); Venetian
  settlement names = own 20-name table (FUN_0046C870 group 7); notorious pirates (ship flag 0x4000) are never a hostile
  act when defeated (0x45EE47 / 0x45F2C4 -> FUN_00404FF0 with ebx = 0: no favor loss with Pirates or their allies).
  Vanilla settlement owner rules (nearest major town TYPE): Spa 2/3 pirate haven, 1/3 mission; Eng 3/4 settlement 1/4
  haven; Fre 3/4 settlement 1/4 mission; Dut 4/5 settlement 1/5 haven; type-7 owner = nearest major's nation 2/3 else
  random Eng/Fre/Dut (never Spain).
* Venetian minimum (2026-11-23): Save1 had 2 Venetian settlements (89, 113; both on the Venezuelan coast) from the 1-in-7
  random branch. `st_init` (0x46CF20 loop start) resets the Bermuda/Venice/name counters per new game (fixes Bermuda
  being skipped on a 2nd new game in one session); `ven_min` (0x46DA84, owner store for type-7 settlements) makes the
  first 3 type-7 settlements after Bermuda Venetian unless 3 already rolled. Names are picked after this, so they use the
  Venetian name table.
* Bermuda owner (2026-11-23): rand%4 -> Eng/Fre/Dut/Venice (25% Venetian, counts toward the minimum of 3).
* Slot 44 'Florida Chan.' as a real major town (scoping): not in the treasure route (0x722A10: 6,3,28,5,30,35,4,27,14,14,45);
  no direct use found. Major bound sites in the exe (capstone skipdata sweep): 43 `cmp ..., 0x2c`, 12 city-table loop ends
  (0x8610E8..), 6 per-city-data loop ends, 3 cityloc loop ends, plus 13 `cmp ..., 0x2d..0x2f` and the `city < 0x2C`
  checks in our own caves. Each needs review (0x2C can also be an unrelated constant).

### 14b. Bermuda = major Pirate town in slot 44 (2026-11-23, `bermuda` section of patch_venice_tables.py)
* Slot 44 'Florida Chan.' was NOT unused: the Montalban hideout land battle (0x45DEC1, `mov eax,0x2C; call 0x438E30`)
  uses it as its stage (garrison byte 0x8610F6 = (difficulty+1)*5; FUN_00433CF0 hideout mode = `city == 0x2C`).
  Moved to slot 46 (second 'Europe', treasure-fleet spawn only): 0x45DE7C -> 0x861136, 0x45DEBC/0x433D85 -> 0x2E.
* New-game town data = static template 0x7242D0 (128 x 0x20, in .data raw) copied by FUN_0046C8D0; the 44 majors then
  get x/y from cityloc, minors are placed later, type := owner for all towns (loop ending 0x861141). Names are saved in
  the save file (FUN_00402950 reads citynames only for new games).
* Template slot 44: cell (389,282), owner 4, pop 30 (6000), garrison 20 (400), +0x10 20, wealth 120, type 4, era
  0x11111111. Name edited in place to 'Bermuda' after the new-game name load (hook on `call 0x402950` @0x404366).
* Bound raised 0x2C -> 0x2D: town visit 0x410D46/0x411221/0x411660/0x411EA0, ship spawn 0x413A54/AA8/AD8/B08/F75,
  fleet capture 0x44E61D, map labels 0x464B54/C2B/FFF/0x46511B, 0x46B9CA, nearest-major count 0x45FCC8 (add ebx).
  Loop ends +1 town: 0x4011C6, 0x40439D, 0x406408, 0x40AED4, 0x40CD45, 0x414F66, 0x428A9F, 0x428D3F, 0x44E974,
  0x45725A, 0x460D3F, 0x46CDF0/CE09/CE87/CEF6, cityloc 0x447228; 0x4ED4F3 minor-list start 44 -> 45.
  Own caves: 0x580 -> 0x5A0 (map/shipwright/merchant), code5/lgov 0x2C -> 0x2D.
  Left alone: 0x4139DE/0x4140CB/0x41426F/0x428950/0x46A26E/0x46B113 (`> 0x2C`, already treat 44 as major),
  unrolled 4-step loops (0x4062A3/0x4066FA/0x4546EE/0x46A25E), 0x428E4A/0x428F5E (per-city jump table),
  captain's-log UI 0x43F6xx/0x440165/0x440290, % 0x2C random picks, settlement owner rule 0x46DA53, 0x405EAE.
* Pirate-owned major towns launch Brigantines (0x413A47 chain; vanilla had no case -> War Canoe).
* The forced Bermuda settlement (bm_slot/bm_type) is removed; slot 0x2F is a normal random settlement again.
* Old saves keep slot 44 as the Pacific dummy (now treated as a major town, unreachable).
* Fix after the first Bermuda test (invisible town, label drifting): the sailing-map draw places the model and label
  at cityloc (0x85B170 + city*16, ship-position/1000 units, saved with the game), not at the city table cell. Entry 44
  was 0 (vanilla cityloc.dta has no position for 44-46). Hook on `call 0x402880` @0x46CCE0 writes (389500, 282500)
  after the new-game cityloc load; the angle (+8) is computed by the new-game init (0x404480 path, FUN_004131d0) =
  0xF0000000 for Bermuda. Saves quit/slot1 patched by hand (backups saves/*_before_bermuda_cityloc).
* Crash entering Bermuda (0x489304, 2nd test): `@UNIQUES` = text.ini [UNIQUES] __VAR list with exactly 44 entries
  (one per original major), index unchecked. 0x411660 keeps 0x2C (not bumped); FUN_00444830 (world-map town info,
  reachable for 44 through 0x447228) gets `city < 0x2C` guards on both calls (0x444895, 0x4449AE). No other text.ini
  list has 44 entries.
* Bermuda captain "stall" (3rd test): FUN_0040A670 only opens the captain's window when it found raid targets
  (nearest town of each European nation, within 0x9A half-weighted cells, flag 2); Bermuda is farther than that from
  every town, so nothing showed (promotion texts had shown before). 0x40A8F4: Bermuda (ebp 0x580) uses 260.
* Bermuda faces south: cityloc[44] = (389500, 281600) visual, angle 0x70000000 (dir 4); the logical cell stays
  (389,282) and the exit/dir word stays north (open water). New games: angle set after the angle pass (hook on
  `call 0x428a30` @0x404512). Saves slot1/quit/arrival/battle patched (backups saves/*_before_bermuda_south).
* Bermuda ship exit south (user: open sea there): per-city word +0x82 (0x85BFF6 + city*0x94; in saves at city
  table + 0x1000 + 0x86 + city*0x94) = 4, set with the angle after the new-game angle pass; saves patched (backups
  saves/*_before_bermuda_exit). Exit cells of vanilla towns are not always water (values 1-9 seen), so the shallow
  cell (389,281) is fine.
  (first version of the 0x40A8F4 hook replaced 11 bytes and clobbered the test at 0x40A8FB -> AV at 0x40A8FF; now 7.)
* Softlock after loading a game in port at Bermuda: FUN_0045C070 places the ship by rings from the town cell along
  the exit direction (1 cell first, only land rejected) -> shallows (389,281) inside the model. Hook 0x45C09F:
  Bermuda starts at the 2-cell ring. Normal departure (0x45E... cityloc + dir*2000) was already fine.
* Saves made with the ship parked at the old north approach load it there again; slot1/arrival ship moved to the south departure spot (389.5, 279.6, heading 5) (backups saves/*_before_ship_move).

### 14c. Side missions for all 8 owners (2026-11-23, `missions` section)
* Town-event tick FUN_004600D0 (every 600 ticks): random major within 0x9A of the player (flag 2, not 0xC0001000):
  invasion (7) if garrison*5 < rand(wealth), owner has > 2 majors, enemy = FUN_0044EA50(owner) <= 3 with a major
  holding > 2x the garrison (ship: owner 0 ? 0x10 : 6); then rand%5: 0 troops (10, ship 7/0x14), 1 immigrants (3,
  8/5), 2 Indian visit (9, from nearest Indian village, canoe), 3 new governor (5, 0xC/2), 4 pirate attack (6, from
  nearest haven, 1/2). Source = FUN_0045FEE0(nearest town of owner mask with TYPE 7), fallback slot 46 'Europe'.
  The tavern (FUN_0044C700) launches the same ships for rumours 3/5/10 (and sets the ship nationality itself).
* Changes: counts for owners 0-7 incl. Bermuda in a global int[8] (0x4600EF; replaces the old skip of owners 5-7);
  0x46020B invasion gate: Europeans > 2 majors, owners 4-7 always; 0x46021F enemy 7 (Venice) may invade;
  0x45FEE0 entry: type 7 + single-owner mask 0x10/0x20/0x40 -> type 4/5/6 (haven/village/mission);
  ship hook 0x46043C (tick) + 0x44CA2C/0x44CB13/0x44CC07 (tavern): missions 3/5/10 to owner 4 Brigantine, 5 War
  Canoe, 6 Mail Runner; ship nationality = target owner; tick only: mission 6 to owner 4 / mission 9 to owner 5 skipped.
* Test save slot1: Vera Cruz (42) Indian, Santa Catalina (32) Jesuit, Barbados (1) Venetian type 1
  (backup saves/slot1_before_mission_test).
* Revision (user): Venice keeps the > 2 majors rule like the Europeans; any owner 0-7 may invade, war table checked
  (war[target*8 + enemy] == 1; FUN_0044EA50 falls back to 4 without an enemy); invasion ship by invader (0x460270):
  Spa War Galleon 0x10, Eng/Fre/Dut Frigate 6, Pirates Frigate 6, Indians Ocean Barque 0x15, Jesuits Fast Galleon 7,
  Venice War Galleon 0x10. Invaders need a major town of their own (FUN_0045FCB0 source, garrison > 2x target).

### 15. Adding a ship type (Carrack) - feasibility (2026-11-23)
* 27 types = 9 hull classes x 3 grades: class = type % 9 (0 tartane: War Canoe/Pinnace/Mail Runner, 1 sloop,
  2 brig, 3 barque, 4 fluyt, 5 merchantman, 6 frigate, 7 fast galleon, 8 treasure galleon), grade = type / 9.
  ~30 `% 9` sites pick the model/actor (e.g. 0x8D0998/0x8CBA18 + class*0x30 model slots, FUN_0045B770, switch
  (type % 9) at all.c 38078/61484) and several `/ 9` sites use the grade (all.c 46039, 46206, 64107).
* Stats table 0x723B08 (27 x 0x44: speed, ..., warship flag +8, guns +0x10, cargo +0x14, ...): 222 code refs (base +
  field 0..0x30) -> relocatable like the Venice tables. Per-class table 0x724238 (class*0x10, all.c 60836).
  73 `cmp reg, 0x1A/0x1B` sites to review (loops over types, random picks, validity checks).
* Name: text.ini [SHIPTYPE] __VAR (27 values) - text.ini cannot be overridden from Pak9 (first pak wins); the
  __VAR loader (all.c ~147650, FUN_004F80B0 append) builds an in-memory list, so a 28th value can be appended after
  load. Unchecked index (same crash class as ECONOMY/UNIQUES) -> must exist before any type 27 ship.
* Model: a hull class is a full Gamebryo actor: <hull>.kfm + skinned .nif + ~20 .kf clips (sails, furl, guns,
  dismasted), -lowend and -battle variants, _furled.nif, fx_ship_sidefroth_<hull>.nif, button_<hull>.nif, <hull>.dds.
  The early show galleon (cannonball splash 02.nif, 10.0.1.0) is a static, unrigged mesh. Options:
  A) Carrack = type 27 on an existing galleon hull (own name/stats, Venetian livery) - code only;
  B) A + own hull texture through the texture-name swap (FUN_004BF9C0) - code + texture;
  C) true new hull: rig the early galleon mesh to an existing galleon skeleton and build all actor files - needs
     NiSkinInstance/NiSkinData support in tools/nif.py + nif_build.py; large.
* Ship stats sheet: `tools\ship_stats.py` -> ship_stats.md (fields: +0 size, +4 handling, +8 role, +0xC crew, +0x10 guns,
  +0x14 cargo, +0x1C.. model extents/anchor; speed = per-hull wind table 0x724238, 16 x 22.5 deg).
* Carrack plan (user chose a new rigged hull): galleon actors = skinned sails/rigging/flags (treasure_galleon.nif: 38
  NiTriShape + NiSkinInstance/NiSkinData/NiSkinPartition on 72 NiNodes, 5 NiBillboardNode) + rigid hull NiTriStrips;
  -battle and -lowend versions are rigid only; _furled.nif has a keyframe controller. KF clips address nodes by name
  (dummy_treasure_galleon_*; the brigantine battle model reuses fast-galleon clips), so the Carrack keeps the treasure
  galleon's node names/skeleton and gets the early hull (rigid) + early sails/rigging bound to the same bones.
  The early galleon is the `pinnace_LODhigh` node (406 flat static strips: hull, decks, masts fore/main/mizzen/bowsprit,
  rigging, lanterns, flags) in cannonball splash 02.nif. tools/nif.py still lacks NiSkinInstance/NiSkinData/
  NiSkinPartition/NiBillboardNode/NiTextKeyExtraData (needed first).

### 15b. Carrack model built (2026-11-23, `tools\build_carrack.py`, shipped in Pak9 by build_venice_assets.py)
* tools/nif.py: + NiSkinInstance/NiSkinData/NiSkinPartition, NiBillboardNode, NiTextKeyExtraData, NiControllerSequence
  (10.1.0.0 = NiSequence fields), NiMaterialColorController, NiPosData; XYZ rotation 'order' float (<= 10.1);
  NiKeyframeData keeps translation keys + byte offsets. All 50 ship actor NIFs and all treasure galleon KFs parse.
* Skin convention (verified on saill_mainsail_front): bone xf = inv(bone bind world) @ mesh world; overall xf =
  inv(mesh world); Bone_CNTR_* bind pose differs from the NIF rest pose, so binds are taken from the template skin
  data. One partition per mesh, 4 weights/vertex, <= 6 bones (ropes are packed into <= 6-bone groups).
* KF clips key mast nodes too (base_fs sets mast_* translations), so the template skeleton is kept unchanged and the
  early model is fitted to it: uniform least squares -> scale 0.7834, dy -0.8, dz +40.7 (yards/mast feet/tops within
  ~30 units). Hull width at the gun ports matches the galleon within 5-15 units, so the treasure galleon battle overlay
  (treasure_galleon-battle.kfm: gunports, cannons with absolute translation keys, deck crew) fits as is.
* Output: carrack.nif (49 shapes: 21 rigid groups per node/material + 23 skinned; galleon has 72), carrack.kfm and
  carrack-lowend.kfm (same model, treasure galleon clips), ship_carrack.dds (= ship_treasure_galleon.dds, the hull
  decal; base stays ship_playercolor_<nation>). Reused for the Carrack class: battle overlay, _furled.nif, side froth,
  shipyard button. Previews: carrack_build/preview_carrack_*.png.
* Test exe `Pirates!_carracktest.exe` (game folder): treasure_galleon.kfm / -lowend.kfm strings -> carrack, so every
  Trade/Royal/Treasure Galleon shows the Carrack. Installed exe unchanged.
* Carrack stats (user design, extents computed): size 6, handling 4, merchant, crew 140, guns 32, cargo 125,
  extents 450/1493/1818, anchor 0,29,678; own speed row (top 8, 45 deg upwind) -> needs a 10th hull class.
* Carrack v2 (user: "single main mast + triangular one aft", reference = early_treasure_galleon.png): foremast group
  dropped (mast_fore_* pieces, fore crowrails, fore yards, s_foresail, s_fore_topsail, fore shrouds/braces and every
  rope touching the fore mast axis); mast_fore node moved so Dummy_pennant (game pennant point) sits above the main
  truck (clips only rotate mast_fore). Sail weights/uv1 now matched in normalised sail coordinates (2 PCA axes of
  the template sail, each set scaled to [0,1]) - in-game test showed sails hanging off the yards with nearest-3D
  matching. Hull unchanged (battle overlay still fits). carrack_furled.nif built (fore sails cut, galleon
  figurehead hidden), but no *_furled.nif name exists in the exe: those models are unused.
* Music: Venetian settlement at sea (type-7 branch 0x4658DE, owner+7 = 14) -> 16; poor Venetian town at sea
  (owner+11) -> 17; town screens map 14 -> 16, 18 -> 17 (patch_venice.py music_town / music_sail_ecx).
* Sea music bound: the sailing view plays town music only for variants <= 14 (0x463B12 `cmp edi,0xE`), so Venetian
  15/16/17 were silent at sea (also towns) -> bound 17. Carrack sails got back faces (duplicated vertices with
  negated normals, reversed triangles) - early sails are single-sided (galleon uses separate _front/_back meshes).
* Carrack v3 (user: no mast/sails at the bow tip): also dropped the sprit topmast (mast_bowsprit_middle/top), its
  crow's nest, both sprit yards and the spritsail + sprit topsail, and ropes reaching y < -1300 above z 480.
  Result: bowsprit + beakhead, single main mast (course + topsail), lateen mizzen. 23 shapes.

### 16. Ship type 27 / hull class 9 - code map (2026-11-23, in progress)
* Model loader FUN_00429800.. (unrolled): main actors 0x8CBA18 + class*0xC0 (kfm + '-lowend.kfm' alternate via
  FUN_004BDD90), battle overlays 0x8CEE98 + class*0xC0, side froth 0x8D0998 + class*0xC0 (9 each). The slot after
  the main set (0x8CC0D8) is unreferenced; the ones after battle/froth are used by other code -> class 9 objects
  go to .pmod.
* 63 idiv-by-9 / magic 0x38E38E39 sites: 20 read the ship type from the ship record (0x8142F8, stride 0x45C),
  ~15 more take it as a parameter (FUN_00476630 model draw, FUN_00477450 speed polar, FUN_00477500 / FUN_00467F90
  handling via stats row (type % 9), switch(type % 9) in FUN_0044EB10 / FUN_00478690 / FUN_004E0390, ship screen
  FUN_0047A040, FUN_0045B770); the rest are UI layout / engine math. Lists: div9_sites.txt (decompile), div9_asm.txt.
* Tables: stats 0x723B08 (27 x 0x44; only base-row refs, 222) and speed polar 0x724238 (2 refs, 0x477482/0x47749E)
  are the only data tables; both relocate cleanly.
* IMPLEMENTED (2026-11-23, `carrack` section of patch_venice_tables.py): stats table -> .pmod 28 rows (219 refs
  re-pointed by a .text operand scan, 0 left), speed polar -> .pmod 10 rows (row 9 = [-1,-1,2,4,6,7,8,8,8,8,8,7,6,4,
  2,-1]); 30 `mov reg,9 / idiv reg` sites -> helpers (C9 x8: main actor/speed 0x44A90F 0x4504C1 0x461927 0x467893
  0x477472 0x47A903 0x4DDA2A 0x42F882; K9 0x45B78A inside FUN_0045B770; C8 x19 shared galleon things; ROW 0x46891C
  0x47783B handling from row 27); 7 grade multiply sites -> grade 1 (0x45BA5C 0x45BED5 0x46197E 0x46760C 0x4E0695
  0x4D922D 0x450920/esi); FUN_0045B770's third caller (0x47BD02, ship screen) passes the raw type -> converted to a
  class first; carrack.kfm/-lowend loaded into unused constructed slot 9 of the 46-object model array (0x8CC0D8;
  hook 0x429B0D). Txtv.INI [SHIPTYPE] value 27 = Carrack. Venice town ships (patch_venice ship_type) 0x15 -> 27.
  Only one type-limit check exists (0x415598 == 26, treasure galleon). Test save: slot2 = slot1 with the player's
  ship (type 0) -> 27 (old slot2 in saves/slot2_before_carrack_test).
* Fix after the first in-game test (player Carrack drawn as treasure galleon): 0x45AA11 must be C9 (its remainder,
  ebx, indexes the main actor array at 0x45AB8A) and 0x4D620A (type from a record -> main actor array) was missed;
  both C9 now. Every index into 0x8CBA18 is now fed by a C9/K9 helper; 0x8CEE98 / 0x8D0998 only by C8 ones.
* Player Carrack hull magenta: player ships with copper plating swap the hull decal to <decal>_copper.dds (all.c ~104300; '_war' is stripped first) -> ship_carrack_copper.dds (= ship_treasure_galleon_copper.dds) added to Pak9. Venetian Carracks spawn and run missions (user test).
* Venetian ship names: FUN_00413080 builds @SHIPNAME from shipnames_enu.txt groups [3*nation + role][index]
  (0x8D8918, 15 groups x 64, no spare room) and clamps nation > 4 to Spain (0x4130D5). Hook 0x4130CE: nation 7 ->
  three .pmod groups of 30 (merchant devotional/civic names, warships = 17th-c. Venetian ships of the line such as
  Leon Coronato, Costanza Guerriera, Giove Fulminante, corsair names); index picked/stored like vanilla (+0x2E),
  existing indices (Spanish 0..63) wrapped into 0..29.
* Venetian names +'La Volpe bagnata' (corsairs 31; per-group counts, role read before the index pick).
* Nation label colours (sailing view): switch on town owner 0..6 at 0x465069 (Spa ffffe132, Eng ffc21a1a, Fre
  ff13a1ff, Dut ffff7618, Pir white, Ind ff80ff80, Jes ff404040); owner 7 fell through with a stale edi (black) ->
  hook: Venice ffdc1e64 (pinkish crimson). No other copy of these colours in the exe.
* Piratepedia: opedia_enu.txt (lang0, UTF-16): '%Title', '#model.kfm,vx,vy,ox,oy,scale,xrot,yrot,zrot,anim', text with
  <L:target>links</L>; nations under '%%Nations'. Exe string 0x70DAE0 'opedia' -> 'opediv' (Pak9 opediv_enu.txt = copy +
  '%Venice' before '%Jesuits', user text grammar-checked) with gov_ven_govm.kfm/.nif (French governor, gov_f_1.dds ->
  gov_ven.dds).
* Jesuit leader 'stall' (major Santa Catalina): FUN_0040B340 returns without a window when the town's mission slot
  is busy (0x40B5A0) or the refugee job finds no destinations (0x40B8DD); both now jump to a cave that formats an
  Abbot line and continues in the game's own message path (0x40B37F, like 'Back so soon?').
* Parked unattackable Mail Runner: side-mission source search for P/I/J (type 4/5/6) found the target major town
  itself (majors of those owners have the same type) -> ship spawned on its own target. fee0 now runs its own
  nearest search over settlements only (towns 45..127, same distance rule; -1 -> vanilla fallback slot 46).
* Carrack yards (early 'Y:' meshes, masts texture u 0.82-0.99 with see-through parts) drawn as grey bars: own
  'yard' property set = mast material + the rope NiAlphaProperty.
* Carrack sail 'bars' were the s_*:1 rope strips (8 verts, ship_ropes_dark tiled -1.6..2.6 x -9..11 -> grey hatched
  band right at the yard below each topsail), not the yards -> dropped. Hull decal ship_carrack.dds now a Venetian
  repaint of the treasure galleon decal (build_carrack.venetian_hull): hull sides + stern transom dark walnut, green
  bands black lacquer, gold kept, nation-colour (transparent) areas unchanged.
* Parked Mail Runner removed from slot4/arrival/battle (ship 20 type -> -1, flags/mission link cleared; mission slot 6 at town table + 0xCA64 + 6*0x20 -> -1 = free). Backups saves/*_before_mailrunner_removal.

### 17. Randomised evil foreigner (2026-11-23, `evil_pool` section of patch_venice_tables.py)
- Villain ids: 0x28 Mendoza (s03), 0x29 Raymondo (s04, the one who "has information" about each missing relative; spawned by FUN_0044C280), 0x2A Montalban. Only 0x29 is randomised; Mendoza and Montalban stay as they are.
- @EVILNAME is at 0x8CB178 (12-byte entries, string object at +8; entry 1 is assigned with `mov eax,0x8CB18C; mov ebx,char*; call 0x412F10`).
- Pool: Baron Raymondo (Spaniard, s04, Spain), Count Ortega (Spaniard, s04, Spain), Lord Blackmoore (Englishman, s02, England), Vicomte de Sabran (Frenchman, s03, France), Admiral van Hoorn (Dutchman, s01, Holland).
- Index = (word [0x869B1C], relatives found + town 48 x [0x861168] + y [0x86116C]) % 5. The result differs per relative and per game, and is stable across save/load because town 48's position is saved. Town 48 is the first random settlement.
- `ev_ref` runs on two hooks: the FUN_0044C280 entry (`call`, which keeps the `cmp` flags) and the FUN_00460480 entry (periodic). It acts only when the index changes (cache at `ecache`, starts at −1). It copies a 0x190-byte block (+0 duel skin prefix, +0x20 scene kfm, +0x40 128px portrait, +0x60 intro line, +0x100/+0x140 capture log lines, +0x180 nation) into `elive` and re-assigns EVILNAME entry 1.
- Re-pointed sites:
  - skin prefix: 0x41A5D0, 0x41A7DF
  - kfm: 0x44A566
  - portrait (six dword reads): 0x42F4A5..0x42F4CE
  - intro: 0x44C3AC
  - captures: 0x43C7D3, 0x43B68C
- His ship's nationality: wrapper `ev_ship` on `call 0x415290` at 0x44C305. That function is eax-arg plus a caller-cleaned stack arg and returns the ship index or −1. The wrapper writes the pool nation to ship+0x8142FC.
- Labels: "Evil Spaniard" (0x444D6D, 0x44A484) and "Evil Spaniard!" (0x44D09E, 0x4621E3) → "Evil Foreigner"/"Evil Foreigner!". His log icon 0x42B36C → generic 0x6FD494.
- "Raymondo" at 0x6FCF2B/0x6FCFAB belongs to the debug "Select Bad Guy" menu only; left unchanged.

### 18. Parrot (2026-11-23, research only)
- Assets (all in the shipped paks):
  - parrot.kfm: model parrot.nif, root Dummy01, clips fly_forward and fly_glide.
  - parrot.nif: NIF 10.0.1.0, skinned, about 40 bones; tools/nif.py fails on its NiTriShapeData.
  - parrotmip.dds: 128×128 scarlet macaw.
  - Nothing else exists: no shoulder bone or attachment, no pet text, no flag.
- The only text is the bartender joke "'Where's your parrot?' he asks." (0x6FA864, used at 0x4074BD), shown in Pirate towns and towns with more than 3 …
- In code, the parrot is the "Gullz" ambient flock on the sailing map. Class vtable 0x70AB38, ctor 0x497430 (loads parrot.kfm at 0x497485 into a shared actor 0x8CAB60, refcount 0x8CAB5C), update FUN_004975A0.
  - Flocking: boids-style separation from other parrots (+0x28 == 1) plus a pull toward the player's ship and a random jitter every 1/50 ticks.
  - When the ship is more than 2 cells from land (1/20 chance per tick), each bird picks the nearest town (FUN_0045FCB0) and flies off to it at speed 20.
- Dolphins are the sibling class: vtable 0x70AB28, ctor 0x496650, dolphin.kfm plus dolphin_splash.nif, many jump clips.
- Spawner FUN_00496410 (sailing tick). Grid 0x72CD80 (0x1CE×0x125) holds the distance to land in cells: 0 land … 5 open sea.
  - Dolphin spawns when count 0x8CAB54 < MaxDolphinz and distance > DolphinzStartAt, chance 1/DolphinzFreq.
  - Parrot spawns when count 0x8CAB5C < MaxGullz and distance ≤ GullzStartAt, chance 1/GullzFreq.
- Settings come from Config.ini [User Settings] (reader 0x4D1FF9): MaxDolphinz 0x8CAB34, DolphinzFreq 0x8CAB38, DolphinzStartAt 0x8CAB3C, MaxGullz 0x8CAB40, GullzFreq 0x8CAB44, GullzStartAt 0x8CAB48.
  - The variables are BSS (default 0) and the keys are not written to Config.ini nor documented in the readme. So both flocks are effectively disabled in the shipped game.

### 17b. Evil foreigner fixes (2026-11-23b)
- **Correction to 17:** two id systems.
  - Raymondo: quest id 0x28 (spawner FUN_0044C280), look id 0x29 → skin **s03** (the blue coat). Look-id sites: kfm switch 0x44A4E0 (0x44A56D), duel switch `ebp-0x28` (0x41A5C9, 0x41A7D8), portrait id 0x38 (0x42F4E4..), icon 0x42B344.
  - Mendoza: quest 0x29, look 0x28 → s04.
  - The first version re-pointed Mendoza's s04 sites; those are reverted and the s03 sites patched.
- **Pool now:**

  | Villain | Skin | Nation | Ship |
  |---|---|---|---|
  | Raymondo | s03 | Spain | War Galleon (16) |
  | Ortega | s01 | Spain | War Galleon (16) |
  | Blackmoore | s02 | England | Large Frigate (15) |
  | Sabran | s06 (new, royal blue) | France | Brig of War (20) |
  | van Hoorn | s05 (new, orange) | Holland | Large Frigate (15) |

  - s05/s06 = s01 nif with its texture renamed plus every s01 kfm with MODEL swapped (build_venice_assets.py).
  - Ship type = stack arg of `call 0x415290` (0x44C305, wrapper `ev_ship`).
  - Hideout town of his own nation: 0x44C2DF `ev_home` compares the owner with the pool nation (vanilla: owner 0).
  - Travel line "…on the <ship type>…" at 0x44C415. 0x44C1DD ("fast galleon") is Mendoza's and is unchanged.
- Not traced: where a villain picks his next town after leaving. The ship's nation comes from the hideout town (0x415290), so it is now right.
- A villain spawned before this build keeps his old ship and town.

### 19. Misc fixes (2026-11-23b, `fixes_b` section)
- **Uniform rank in Venetian towns:** all scene callers of FUN_004BCD90(rank, nation, head) read the rank only for town owners 0–3 and otherwise pass (0, [0x869AA8]). A hook at the entry turns that pair into (rank[7], 7) when the current town [0x72C774] is Venetian.
- **Promotion flair:** hats and feathers are nif nodes switched by rank (PC hat duke / admiral, feathers); epaulets are in PC_<rank>_<n>.dds.
- **Shipwright header** "@SHIPTYPE (@NUM tons)": was type % 27 → % 28 at 0x4D6893. 0x46D2C9 (% 27) is map code and is unrelated.
- **Map town info:** click ids are 0x20B + town, accepted below 0x237 (0x448C6E) → 0x238, so Bermuda (44) is included. Hover ids are 0xB + town (< 0x80).
- **Ambient flocks** (section 18): defaults written before the Config.ini reads (hook 0x4D1FF9):
  - Dolphinz: Max 2, Freq 12000, StartAt 4.
  - Gullz (parrots): Max 3, Freq 9000, StartAt 1.
  - Config.ini keys still override.
- **Daughters:**
  - Body texture letter (0x482D3A, owner clamped 0–3) and icon letter (0x457122, table 0x6F5FE4 whose [7] = 's' is shared with shipwright/bar sets): owner 7 → 'v'.
  - daug_<plain|attr|beau>_v<1|2>(_icon).dds come from the French sets:
    - crimson cloth;
    - Titian red-gold hair;
    - paler skin;
    - hazel eyes;
    - blush;
    - a beauty mark (beautiful set only).
- **Pillarbox:** the backdrop got its own WndProc (WM_MOUSEACTIVATE → MA_NOACTIVATEANDEAT), so a click on a side bar no longer takes focus. Pillarbox code now starts at BASE+0x31; patch_venice.py needs 0x6BFE10+ empty.
- **Carrack hull:** the carved vine strip (yellow on black = "hazard stripes") is repainted as a crimson moulding with gold edges. It follows a cubic fitted to the strip centre along the sheer (build_carrack.py `venetian_hull`).

### 17c. Villain rotates per map piece (2026-11-23c)
- Relative map pieces: the map exists when [0x85A3B8] > 0 and [0x85A4C8] bit 31 is clear. Piece i is missing while bit 0x100<<i of [0x85A4C8] is set. The status screen shows (pieces + relatives×4)/16.
- **New villain:** index = (relatives×4 + pieces held + town 48 x + y) % 5. Consecutive pieces (and the step to the next relative) always give a different villain; the 4 pieces of one relative get 4 different ones.
- **Spawn store:** hook 0x44C317 (`ev_store`, after FUN_0044D140 created the quest entry) writes idx+1 into quest field +8 (0x85A978 + q×0x20). That field is unused for type 0x28; only criminals (0x1E) use it, for their city.
- **ev_ref:** scans the quest table (type 0x28, villain 0x28).
  - Alive with +8 in 1..5 → that villain.
  - Alive with +8 = 0 (spawned before this build) → old formula (relatives + x + y) % 5, so he keeps his identity.
  - None alive → the new formula.
- Quest entries are in the save, at their own offset rather than at a fixed distance from the city table (e.g. arrival save 0x53471: 40, −1, 0, ship 30, time, 40, 0, link 1).
- **Name lists:** piratenames_enu.txt #EVILNAME = Mendoza, Raymondo, Montalban only. Chatterly, Farthingsworth, Connery, Shawshank and Faulkes are bounty criminals (debug duel menu). Ortega, Blackmoore, Sabran and van Hoorn are our additions.
- **Flocks** retuned: parrots 1/2500, dolphins 1/1500.
- **Config.ini:** the live file is Documents\My Games\Sid Meier's Pirates\Config.ini (no "!"). The "!" folder holds a 2021 leftover.

### 17d. Bigger villain pool + kidnapper pool (2026-11-23d)
- **Information villain pool:** 13 entries (EVIL_POOL). The first five are unchanged, because the fallback for villains spawned before 11-23c is now explicitly % 5. Added:
  - Alcazar (s07, Flag Galleon)
  - Villafranca (s08, War Galleon)
  - Ashcombe (s09, Ship of the Line)
  - Harrow (s10, Large Frigate)
  - Montrevel (s11, Large Frigate)
  - Rocheblanc (s12, Brig of War)
  - Vos (s13, Large Frigate)
  - van der Meulen (s14, Brig of War)
- **Kidnapper pool** (MZ_POOL, `mz_pool` section), 8 entries:

  | Kidnapper | Skin | Nation | Ship |
  |---|---|---|---|
  | Colonel Mendoza | s04 | Spain | Fast Galleon |
  | Coronel Ruiz de Castro | s15 | Spain | Fast Galleon |
  | Major Thaddeus Crane | s16 | England | Frigate |
  | Colonel Edmund Grimsby | s17 | England | Brig |
  | Capitaine Lucien Marchand | s18 | France | Frigate |
  | Colonel de Ravignac | s19 | France | Brig |
  | Kapitein Joost Brandt | s20 | Holland | Frigate |
  | Kolonel Maarten Dekker | s21 | Holland | Brig |

- **Several kidnappers at once** was already vanilla: one per kidnap town. The reuse check compared only the first kidnapper; now it compares all (0x44C09E).
- **Identity per kidnapper:** picked at spawn (0x44C00A, random, not one already sailing) and stored in quest +8 (0x44C05A). Hideout town of his nation: 0x44C023. Ship type: the call at 0x44C049 overrides the stack arg.
- **Focus:** the global "Mendoza" strings/files (mlive, @EVILNAME entry 0 at 0x8CB180) follow the instance in focus:
  - in the kidnap dialog (0x44C135), that instance;
  - otherwise, on the periodic tick (0x460480 → mz_tick → ev_tick), the kidnapper nearest the player's ship (ship 0 position).
  - Two kidnappers visible at once share one label.
- **Mendoza sites re-pointed:**
  - duel: 0x41A5D0, 0x41A7DF
  - kfm: 0x44A566
  - portrait: 0x42F4A5..
  - icon 0x42B36C → generic
  - kidnap line: 0x44C174
  - travel line: 0x44C1DD
  - capture: 0x43C7F4, 0x43B6A3
  - daughter's rescue line: 0x40F537, now generic ("that vile kidnapper")
- **Skins:** s05–s14 are s01 recolours; s15–s21 are s04 recolours with boosted saturation, because s04's purple is dull. build_venice_assets.py VILLAIN_SKINS. Two-digit numbers make the texture name one char longer, so the length-prefixed nif string is rewritten (10.0.1.0 has no block-size table). The nifs parse.

### 20. Land battle: cut artillery and other unused units (2026-11-23, research)
- **Unit types** (help switch FUN_0043A0C0, stats table 0x725418, 7 bytes per type):

  | Id | Unit | Stats |
  |---|---|---|
  | 0 | Pirates | |
  | 1 | Buccaneers | |
  | 2 | Infantry | [2,2,2,3,3,5,8] |
  | 3 | Cavalry | |
  | 4 | **Artillery** | [1,0,1,3,8,10,10]: 1 move, no melee, range 8 vs 3 |
  | 5 | Indian Archers | |
  | 6 | ? | [2,1,2,5,2,3,8]: no help text, no model |
  | 7 | Indian Scouts | |
  | 8 | Guards | |
  | 9 | Ship's Officers (player) | |

  - Artillery help text: "ARTILLERY: Long range firepower. Vulnerable to close attack."
- **Models:** table 0x86C390 + type×0x14, filled in FUN_00433CF0.
  - Crews 1/2/3/4/6/7 for types 0/1, musk_s (2), cav_s (3), **art_s.kfm (4, loaded at 0x434341 into 0x86C3E0)**, indian_archer (5), indian_scout (7), land_battle_cpt_grd_s (8), land_battle_pc (9).
  - Slot 0x86C408 (type 6) is never filled.
- **Combat code** handles type 4 specially (stance/cover checks around 0x4364xx: `type != 4`).
- **Defender army** (FUN_00433CF0 tail, FUN_00431C80(side, type, men, x, y, facing)):
  - Europeans: type 2, or 3 (one in three after the first rows, difficulty > 0); the first unit becomes 8; the last two sometimes 5/7.
  - Indians: 5/7.
  - **Type 4 is never created.** Pirate side: crews plus officers.
- **Assets, all shipped and unused:**
  - art_s/e/f/d (nif, kfm, attack/death/fidget/idle/victory/walk), artillery_cannon_[s/e/f/d].dds, art_s128 portrait, artillery button nif/kf/dds;
  - per-nation cav_e/f/d, musk_e/f/d, land_battle_cpt_grd_e/f/d (the exe only loads the _s models, so every defender wears the Spanish uniform);
  - land_battle_crew_5 (crews 1–4 and 6–7 are loaded).

### 20b. Land battles restored (2026-11-23e, `land_armies` section)
- **Per-nation armies:** the musk/cav/art/land_battle_cpt_grd kfm names are .pmod buffers (load sites 0x43427B, 0x4342DE, 0x434341, 0x43446A).
  - Entry hook 0x433CF0 sets the letter from the town owner: s e f d, Pirates/Indians s, Jesuits j, Venice v.
  - Each model uses `<L>_army_master.dds` (+ artillery_cannon_<l> / land_battle_cpt_grd_<l>.dds).
  - The v set is French with blue → crimson; the j set is Spanish with red → sky blue. The Jesuit captain keeps his black.
- **Artillery:** exit hook 0x435120 (non-native defenders): 1 infantry unit (from unit 1, the centre rows) → type 4 with 4+ defender units, 2 with 8+. Moves +0x1C = 1.
- **Native allies:** favor with the Indians [0x869A82] ≥ 1 → 50% one unit; ≥ 5 → one plus 50% a second.
  - Archers (5) or axemen (7), 6–8 men.
  - Placed beside the officers (unit 0) on a free cell where the terrain grid 0x871978[x×16+y] ≠ 2.
- **Unit slot layout:** 32 × 0x14C from 0x86E9E8; +0 type, +2 men, +0x10 x, +0x12 y, +0x1C moves.
- **Piratepedia:** "%Artillery Units" added before Axemen, using the shipped but unused pedia_landbattle_artillery.dds (a battery under a Spanish flag).

### 21. Shrunken Head / Golden Cross (2026-11-23, research)
- **Items:** byte[17] at 0x869B20 (0 none, 1 = PROP1 item, 2 = PROP2 upgrade). Item 10 = Shrunken Head / Carved Shaman Stick ("impress the native indian leaders"). Item 11 = Golden Cross / Sacred Relic ("improve relations with the Jesuit missionaries").
- **Only use:** the monthly tick FUN_00460480 at 0x460D50, the town loop over 128 towns.
  - Town flag 0x10000 (city +8) = "this leader has made his offer".
  - It is cleared with chance 1/N, where N = 12/(item+1) + difficulty for the item's town type (12 → 6 → 4), else 6 + difficulty. A second 1/(difficulty+4) roll applies to every town.
  - So the items only make the leader's offer come back sooner.
- **Offers gated by the flag:**
  - Jesuit mission (FUN_0040B340): escort European refugees, or the bribe-for-pardon talk.
  - Indian chief (FUN_0040BA80): war canoe raid on a weak colony.
  - Settlement (FUN_0040AE10): new-governor escort, sugar cane.
  - Pirate haven (FUN_0040A670): the raid.
  - The map label "Friendly … village/mission" shows while it is clear (type 5/6).
- **Vanilla bug:** the town-type test is `dec eax; je shrunken` (type == 1, English), not 5 (Indian village; town +0x18 types: 0–3 nations, 4 pirate, 5 Indian, 6 Jesuit, 7 settlement). So the Shrunken Head and Shaman Stick do nothing for Indians. The Golden Cross works (type 6).
  - Fix: same 8 bytes at 0x460D53: `sub eax,5; je 0x460D6F; dec eax; je 0x460D66` (83 E8 05 74 17 48 74 0B).
- Seen in slot4: one owner-7 town still has type 1 (an English town handed to Venice by a save edit, not by capture).
- 2026-11-23f fix (`items_favor` section):
  - 0x460D53 → `sub eax,5; je 0x460D6F; dec eax; je 0x460D66`. The Shrunken Head / Shaman Stick now refresh Indian village offers; the Golden Cross / Relic still refresh missions.
  - Acquiring item 10 or 11 (stores 0x409B3F criminal's bribe gift, 0x40A135 traveller, 0x40C2E5 daughter) adds +2 favor with both the Indians [0x869A82] and the Jesuits [0x869A84], also on the upgrade.

### 22. Unused events (2026-11-23, research)
- **Event log:** FUN_0043A970(code, town, a, b) records; FUN_0043B8E0 describes (log); FUN_0043AA10 gives the tavern-rumour wording.
- Scanned all 64 calls (code pushed within 60 bytes of the call, register-coded sites resolved). Codes **never created**:
  - 0x41 "Silver train in @CITYNAME." (rumour "the Silver train is in @CITYNAME")
  - 0x0C "Gold discovered in @CITYNAME."
  - 0x0E "Price on your head in @CITYNAME."
  - 0x32 "Took command of a Pirate ship."
  - 0x43 "@TOP10 sails out of @CITYNAME near @CITYNAME."
  - The Silver train has no assets, no ship/caravan type and no other code: only the two strings, next to the live Treasure fleet (0x40, bartender rumour case 3, FUN_00406F60 ~0x4088F4).
- **Plague is live:** world events table 0x85A8B0 (12 bytes: type, town, ship/-1, …), resolved monthly in FUN_00460480 (one in five each month), unless a delivery ship is linked:
  - 3 immigrants: +10 pop
  - 4 plague: "Malaria strikes", pop −⅓
  - 5 new governor
  - 6 pirates attack: wealth −½
  - 8 sugar: wealth −⅓
  - Plague rumour: FUN_0044C700 case 4, "mysterious illness … the indians are quite familiar with these local diseases". Delivering the Indian medicine man (0x44DA5F) averts it; losing him (0x44DAA8) logs Malaria.

### 22b. World events restored (2026-11-24, `world_events` section)
- **Why the plague never appeared:** the world-event table 0x85A8B0 (16 × 12 bytes: +0 type, +2 town, +4 ship/−1) has no writer in the exe.
  - It is only reset (0x40104A), saved/loaded (0x4017C9), read by rumours (FUN_0044C700, entries 1..15; entry 0 = "none") and by the monthly resolver (0x460A9A), and cleared on ship deletion (0x414C84).
  - So none of plague 4, immigrants 3, governor 5, pirate raid 6 or sugar 8 could start.
  - Mission 4 (Indian medicine man, resolution in FUN_0044D2E0) was never sent either: the random mission generator (rand%5) only makes 10/3/9/5/6.
- **Now** (monthly hook 0x460A9A):
  - **Plague:** a new type-4 event 1 in 6 months, one at a time, in a European/Venetian major town (+0xD people ≥ 4). The rumour case 4 (0x44C964 → pl_rumour) sends the medicine man (FUN_0044EB10(village, town, 0, −1, 4)) from the nearest Indian village (FUN_0045FEE0 mask 0x20) and links his ship. Unlinked events resolve 1 in 5 a month (0x460ABB je → jne; vanilla 4 in 5).
  - **Silver train:** state in table entry 0 (+0 0x41, +2 town or −1, +4 0x7FFF, +6 months left). Idle: 1 in 5 months it arrives in Spanish-held Nombre de Dios (22), Panama (23) or Puerto Bello (27) for 2–4 months and logs 0x41 (news/gossip "the Silver train is in"). It ends early if the town changes hands. Sacking the town meanwhile (0x405946, after the ransom text; town = (ebp − 0x8DBD08)/12) adds 15,000–30,000 gold to ebx (the ransom credited at 0x405997) and an extra line.
  - **Gold discovered:** 1 in 36 months in Campeche (2), Vera Cruz (42), Villa Hermosa (43), Gran Granada (11) or Santa Marta (35), if not Pirate/Indian: wealth +50 (max 199), people +3 (+600), event 0x0C (news/gossip "gold's been discovered in").
- **Piratepedia:** %Bermuda (user text, edited; no picture) before %Campeche.

### 23. Unused pirate captain (2026-11-24, research)
- pirate_captain.nif/.kfm/.dds (Bip01 rig, 512 skin: scarred face, headscarf, bandolier). The exe never references it.
- Clips: stand idle/walk/turn, threatened listen/talk, hostile listen/talk, plus transitions. Looks like a dialogue NPC who can turn threatened or hostile.
- pirate_capt_enc.nif ("cam_myster", candle, gold table) is used: it is the pirate haven leader room (0x4530C0) with the pirate_haven_<famous pirate>.kfm actors (clips pir_hav_idle / pir_hav_talk).
- Reuse idea: a pirate_haven_captain.kfm mapping events 0/1 to stand_idle / hostile_talk would let him lead a haven (e.g. Bermuda).
- 2026-11-24 (`haven_captain` section): 0x453252 (actor load) → in a major Pirate town (current town [0x72C774] < 0x2D, owner 4) the first-mate slot (ebp 9 = no famous pirate in residence) loads pirate_haven_captain.kfm (Pak9: pirate_captain.nif; clips since replaced, see the haven-room entry below). Famous pirates still take precedence. Untested: his placement and scale in the room (rig root Bip01 vs the haven actors' Dummy02).
- **2026-11-24b:**
  - Gold can also be discovered in the listed towns when the Indians own them (only Pirate-owned towns are skipped).
  - **Chief escort (`medicine_man` section):** Indian chief visit hook 0x40BAAD (keeps the `cmp ecx,edi` flags for the original jne).
    - Condition: an unlinked plague within 160 map units and no mission running in the village (slot 0x85BF84 + town×0x94).
    - The chief offers "Will you protect his canoe?" (dialogue calls copied from the war-canoe offer: FUN_004879F0(0x30), FUN_004A2080(eax 0xE), FUN_004A21C0, FUN_00430190 with speaker 0x6F).
    - Accept: FUN_0044EB10(village, town, 0, −1, 4), village slot = quest, quest+4 = town, plague event ship = canoe, canoe flags |= 0x400000 (escort, as the Jesuit refugee escort), then a farewell line and exit at 0x40BDD0.
    - Arrival (0x44DA84): when escorted, +2 favor with the Indians and with the town owner.
- **2026-11-24c:**
  - FUN_0044EB10's 4th argument is the hunter nation: when it is not −1, ships of that nation (from the nearest town of theirs to the destination) are sent after the mission ship, as for the governor/treaty missions.
  - The medicine-man canoe now uses 4 (Pirates), both rumour-sent and chief-sent; if it is sunk, the plague strikes (vanilla mission 4 failure).
  - Declining the chief still sends the canoe (unescorted) with "Then he must travel alone…" and ends the visit.
- **2026-11-24d, mission hunters** (FUN_0044EB10 tail):
  - When the 4th argument ≠ −1 and mission ≠ 2, the game *always* sends difficulty/2 + 1 hunters (1/1/2/2/3).
  - Each comes from the hunter nation's town nearest the destination (FUN_0045FEE0); none if no such town or no free ship slot.
  - Hunter type by the target's hull: canoe/tartane → Sloop of War, galleon class → Fast Galleon/Royal Galleon, etc. Behaviour 2 = hunt the mission ship.
  - Hunter nation by mission:
    - new governor (5): a random nation at war with the governor's (war table 0x85A168)
    - Jesuit refugees: FUN_0044EA50(owner) = a random enemy of the destination owner
    - treaty/ultimatum: a random nation at war with the sender
    - war canoe raid (9), 0xB, medicine man: Pirates (4)
    - rumour/random-generator missions: −1 (none)
  - So there is no dice roll to skip the attack. A mission ship escapes only if the hunters don't reach it first (distance, speed) or none can be spawned.
- Chief's "travel alone" line changed to "…protect him from the dangers at sea."

### 24. More unused content (2026-11-24, research)
- **Trade goods:** in use are Gold, Food, Luxuries, Goods, Spice, Sugar, Cannon ([ITEM], TRADE_ICON_*, *icon.dds).
  - Cut: **Tobacco**. Its Piratepedia entry is commented out (`;%Tobacco` with `;#pedia_tobacco.dds`, history text), and the picture pedia_tobacco.dds is shipped.
  - Nothing in the exe, no trade icon. The goods arrays/UI are fixed at six goods.
- **Waterfall:** waterfall.nif (10.0.1.0: animated planes with NiKeyframeController plus a NiBillboardNode spray), dg_waterfall.dds, a_dg_waterfall.dds, treasuremap_icon_waterfall.nif and treasure_map_icon_waterfall.dds.
  - The exe has no reference.
  - Live land objects come from the map-object switch around 0x46BB00 (lm_skull_rock, lm_deserted_cabin, lm_stonehead, rock_arch, reefs, geyser, temple, oldtemple, tall_palmtree, totem, ship_wreck_1, lm_deadtrees, lm_skel_hng, monolith, hostage/treasure locale, projected). Their treasure-map icons are listed at 0x70A7F4.
  - A cut treasure-map landmark with a map-object model.
- **Chief and lost-city hints:** no chief text about lost cities exists.
  - Lost-city map pieces come from the beautiful governor's daughter ("a recent visitor told wondrous tales…", FUN_0040BE00 → FUN_00493440(2, town x, town y, …), condition [0x869B1E] < 4 and the lost-city map incomplete) and from rescued captives ("While held captive I managed to obtain…").
  - The village menu "Talk to the Chief / Trade with the Chief" is live.
- **Settlement takeover: live.**
  - A warship besieging a town (ship +2 behaviour 3, at war, < 2000 units, ≥ 50 men) takes it after its siege timer.
  - Wealth −10%, garrison −25%, and for town type 7 (settlement) the owner becomes the attacker's nation with log 0x15 "@NATION captures settlement of @CITYNAME" (0x46A961 / 0x46B16A).
  - Major towns change hands through invasion missions (log 7).
- **Boarding Platform upgrade:** cut. Only the art is shipped: upgrade_boardingplatform.dds (32px shipwright icon: a raised deck with posts) and ship_upgrade_boarding_platform.dds (512×256: planks, rails, carved panel, a ship-texture overlay like ship_upgrade_copper_<hull>).
  - No name in [UPGRADE] (8 entries), no icon string in the exe (8 at 0x6FD288..), no Piratepedia text.
  - The upgrade bits are ship +0x2C (short, 8 used).

### 24b. Chief lost-city markings, settlement sieges, famous pirate raids (2026-11-24e)
- **Fix:** the medicine-man hook (0x40BAAD) had replaced the leader-governor Indian hook hg_ind, so large Indian towns lost promotions and Letters of Marque. mm_no now jumps to hg_ind.
- **Chief lost-city markings:** in lgov lg_promo, an Indian (owner 5) promotion to Baron (rank 6; rank names 0x7272B4: 1 Grunt … 6 Baron … 9 Duke) or higher queues a lost-city piece. Conditions: [0x869B1E] < 4, and [0x85A610] & 0xF00 or [0x85A500] == 0.
  - The chief adds "Our elders still speak of the lost city of the @LOSTCITY…".
  - Chief-visit exit 0x40BDD0 (call 0x487850 → chief_lostcity) gives it like the daughter: FUN_00493440(2, x, y, −1, 0) if a map exists, then (2, x, y, 1, 0).
- **Settlement sieges** (`raids` section, chained from world events we_tail):
  - The siege code is live (FUN_00467F90: a behaviour-3 ship within 2000 of the nearest town at war, timer +0x354; at the end wealth −10%, garrison −25%, settlement type 7 → owner = attacker, log 0x15). But raiders were only random spawns heading for their own home port (FUN_0045B5D0 = nearest own town) after time 3000, so it practically never happened.
  - Now 1 in 12 months a random European/Venetian settlement (45..127) is targeted by a nation at war with its owner: a Frigate (Pirates: Brig) from its nearest major port via FUN_00414FC0(port, type), set up like the haven raid (0x40DA9A).
- **Famous pirate raid:** every 10th month (counter in world events entry 0 +8), if no raid is running.
  - A random famous pirate ship (flag 0x4000, TOP10 index +0x330) targets the richest European/Venetian major town at war with the Pirates (war[owner + 4×8]) at least 120 map units away, in siege mode (behaviour 3, flags 0x8000, bit 0x80 cleared).
  - Logged 0x43 ("@TOP10 sails out of…").
  - On the siege's end (0x46A93F hook) a famous pirate takes another third of the wealth (×50 added to his TOP10 plunder 0x861FF8 + idx×0x1C) and log 6 "Pirates attack".
  - Note: sieges fire on the nearest enemy town within 2000, so a raider can hit a town on its way.

### 24c. Boarding Platform restored (`boarding_platform` section)
- Upgrade 8, bit 0x100.
- Town offer `% 9` instead of `& 7` at 0x40642F / 0x410200 / 0x410F99 / 0x4449D5.
- Icons moved into a 9-slot .pmod array: vtable 0x6FD14C set at 0x42B507, 8 loads redirected, 9th load at 0x42B645, 5 draw loops re-pointed (start/end).
- Effect only in ship boardings (duel calls 0x4799A6 / 0x47FCAB), flagship (ship 0) bit 0x100:
  - the enemy crew argument (4th) loses 5% (≥ 1);
  - the duel's pistol step shift (0x41E725: [0x72CCF0] / [0x72CD3C] −= p, screen offsets 30/−70 − p×[0x723874]) gets p + 1.
- Txtv.INI [UPGRADE]/[UPGRADED] value 8. Piratepedia "%Boarding Platform" plus a bullet in Ship Enhancements.

### 24d. Waterfall landmark (`waterfall` section)
- Land landmarks are procedural, in the per-cell draw FUN_00465DB0, only while walking ashore (0x85A164 bit 0x80) and on difficulty > 0.
  - Rule: cell value 0x7B10A0 > 5 (0..9, 9 = deep inland) and (y×3 + x×2) % 5 == 0 → type (y×5 + x×7) % 9 + 0x13; below 9, geyser 0x16 → palms 0x17/0x19.
  - Models for generic types come from 0x8DC980 + type×0xC0: 0x13 oldtemple, 0x14/0x15 cabin, 0x18 rock arch, 0x1A stone head, 0x1B totem. 0x10 skull rock (treasure), 0x12 temple, 0x16 geyser, 0x17 dead trees + hanged skeleton.
- **Waterfall:** an extra decorative landmark on cells the rule never uses (value 9, (y×3 + x×2) % 5 == 2, (x×7 + y×11) % 13 == 0), drawn from the switch-dispatch hook 0x4665C5 for type 0 like the temple (FUN_004BBC10 callee-clean, 9 args, anim time [0x8C8494]).
  - Model: .pmod object loaded after projected.nif (0x46BD1E).
  - Not a treasure-map landmark: the 16 treasure-map icon textures are a fixed set loaded at 0x492500..0x492CF3, mapping not traced.
  - Untested: look, placement, animation.

### 24e. Follow-ups (2026-11-24f)
- **Settlement sieges:** attackers can now be Pirates (Brig) and Indians (War Canoe, ship type 0) too, sent from any of their towns, including havens and villages (origin < 0x80 instead of < 0x2D). Jesuits still never attack.
- **Large Indian towns:** the menu adds "Divide the Plunder" (governor-menu order 0..4; the old k ≥ 4 → k+1 remap is removed).
- **Pirate captain in the haven room:** the haven leaders SIT behind the desk (pir_hav_idle/talk/fidget02), while the captain only has standing clips, so he stood inside the table.
  - No other pirate room exists: pirate_capt_enc.nif is the only one; lost_rel_room = relative rescue; myster_stran = tavern stranger actor; capt_morgan.nif = a tiny billboard/portrait.
  - Installed 2026-11-24 (final): he SITS at the desk like the famous pirates.
    - Clips: the first mate's seated pir_hav_idle/talk/fidget02, retargeted (same events 0/1/3; their text keys keep the sounds in sync).
    - Same Bip01 bone names. The NonAccum track is baked with the first mate's Dummy02 rotation: q' = (0.707,0.707,0,0)·q, t' = (x,−z,y).
    - Bones the captain lacks (face, ponytail, dagger) are dropped from the sequence.
  - Standing variant, tried and replaced (the notes below are kept for reference):
    - It worked, but felt odd, and the standing fidget's sound didn't match it.
    - Last placement: behind the desk, in front of the chair; the desk hid him below the hips.
  - Room layout (pirate_capt_enc.nif): actor frame = room frame. The table dagger node of the haven actors lands on the tabletop. Actor origin = chair; pce_table y −38.7..12.1.
  - Camera cam_myster: at (−29.5, −166.5, 44); view = column 0 of its rotation (≈+Y), up = column 1, right = column 2; frustum ±0.414 × ±0.311 (4:3).
  - Projecting through it matches screenshots within ~30 px (skull candle, chair, actor).
  - His forward is −Y at NonAccum heading −88.5° (from stand_walk's Bip01 motion); he faces the camera.
  - Clips (calmest by upper-body motion): idle stand_idle, talk threatened_talk, fidget threatened_listen_fidget_01. On each, the 'Bip01 NonAccum' track is pinned to x,y = (−4, −4) (z bob kept) and turned to heading −88.5°.
  - Spots tried:
    - (−4, −52) and (−8, −46), in front of the table: about 120 units from the camera, closer than the player, so he looks too big. Every spot in front of the desk is within ~125.
    - (−44, −18), at the left end of the table: too far left, and he looked like he was floating over the treasure.
  - Why: the earlier hostile_listen_fidget_01 walked ~30 units sideways and spun a full turn, so he left his spot and clipped into the wall. The fidget still sways ±18°.
  - nif.py now parses NiCamera and NiPointLight/NiSpotLight.
- Correction: merchant_pirate.nif IS used (merchant_p.kfm via the merchant_%c.kfm format). nav_pir_hav.nif has no reference (havens use pirate_hideout_iconic.nif). Governor rooms: s/e/f/d_gov_study, _gov_ballroom(+lights), ts_<n>_gov are all loaded; no unused room. Governor actors: gov_<s|e|d><1-3>_govm by town % 3, France gov_f_govm + gov_f_<1-3>.dds; gov_s_govm / gov_d_govm (unnumbered, earlier versions of s1/d1 with fewer maps) are unused.

### 24f. Captain's knife, Bermuda upgrade, tavern rumour, Carrack cotton sails (2026-11-24)
- **Captain's knife:** the seated clips animate the first mate's knife: `dagger_hand` (under Bip01 R Hand) and `dagger_table` (under Dummy02).
  - `tools/captain_dagger.py` builds pirate_haven_captain.nif = pirate_captain.nif (NIF 10.0.1.0) plus the knife blocks appended from pirate_haven_first_mate.nif (10.1.0.0): Dummy02 (only dagger_table kept), both knife nodes and meshes, the knife_01 textures, and the material and vertex-colour properties.
  - Refs are remapped through the loader's ref offsets. The format conversions are listed in the script docstring.
  - The kfm MODEL is now pirate_haven_captain.nif, and the dagger tracks stay in the retargeted clips.
- nif.py version fixes for 10.0.1.0:
  - NiTriShapeData has no 'has triangles' flag.
  - NiSkinPartition has no 'has vmap/weights/faces' flags ('has bone indices' exists in every version).
  - NiCamera and NiPointLight/NiSpotLight are now parsed.
- **Per-town array** (0x85BF70, 0x94 per town, 0x4A00 bytes) is saved right after the city table (save offset = city table + 0x1000).
  - Field +4 is the **governor's daughter beauty** (0 plain, 1 attractive, 2 beautiful). It must stay 0..3: one site (daug_%s icon) indexes with it unmasked.
  - The shipwright upgrade is (town + beauty) % 9 (vanilla: & 7).
- **Bermuda Boarding Platform, this game only:** quit/arrival/slot1 saves; Bermuda is town 44 there (a pirate haven). Beauty 2 -> 0, so the draw is 44 % 9 = 8. Backups: saves/*_before_bermuda_bp.pirates_savegame. Other games keep the random draw.
- **Tavern upgrade rumour (FUN_00406210):** two more '& 7' copies were missed by the boarding-platform patch, now % 9:
  - 0x4063C2 (ecx, town search loop; new helper code45);
  - 0x40646F (edx, '@UPGRADED' line).
  - Before this, the rumour could name another upgrade than the shipwright offers.
- **Cotton Sails visual:**
  - The ship actor's flag bit 2 is set from (upgrades >> 1) & 1 by FUN_004BC790 (bit 1 = copper plating -> ship_playercolor_* texture swap, FUN_004BC5C0).
  - The draw (FUN_004BB840) applies the whitening to a list at actor +0x8C. FUN_004BF130 fills that list with the geometry whose node name matches **'sail*'** (pattern at 0x70D34C).
  - The Carrack's sails were named s_* -> never whitened. build_carrack.py now prefixes them with 'sail_'.
- **Shipwright offer button:** each upgrade has a 3D button actor, `button_<upgrade>.kfm`, chosen in FUN_004D93F0 by a switch on 1 << upgrade.
  - Values 1..64 go through a jump table (copper .. fine-grain powder). Anything larger falls to the default `button_bronzeCannon.kfm` (0x4D947C). So upgrade 8 showed the bronze cannon, which looks like a spyglass.
  - Fix:
    - The default case now checks cl == 8 and picks `button_boardingplatform.kfm` (patch_venice_tables 'bp_button').
    - Pak9 has `button_boardingplatform.nif`: button_chainshot.nif with its icon atlas renamed to the same-length `shipWrightButtons_IconP.dds`.
    - That atlas copy has the chain-shot cell (col 3, row 1 of the 4×4 grid of 128 px cells) replaced by the cut upgrade_boardingplatform.dds icon: its own alpha, cream glow faded, 84 px.
    - The kfm reuses the chain-shot clips.
  - All upgrade buttons share shipWrightButtons_Icons.dds (one cell each, picked by the icon mesh's UVs).
- **Venetian governor voice:**
  - The governor clips trigger speech by text key (`playsound,Gov_Welcome`). FUN_0049B080 maps the key to a sound id, which plays with variant −1.
  - Speech files are `Sounds/Governor/Speech/<Line>-<n:03d>.wav`, n = 000..003 per nation (Spain, England, France, Holland). Dau* lines use 000..002 (beauty).
  - The audio loader (0x52CA50 -> FUN_0052CF90) has two modes: an index < 0 loads every take; an index >= 0 loads only `-<index>`.
  - Venice (owner 7) had no files, so its governor was silent.
  - Fix, no code change: `tools/venice_voices.py` copies the 24 Spanish lines (Gov*-000.wav) to Gov*-007.wav in the game folder. These are loose files, not in a Pak: include them in a release.
  - Not proven statically: that the index passed is the owner. The −007 copies are harmless if the game loads all takes instead.
- **Large Indian port, walking ashore** (land vanished at some angles, plants flickered):
  - Land vanished because the a4.json `raise` (z > −120 -> 100) had lifted 7 fully transparent and 8 half-transparent `town base.dds` shore-fade vertices from z −46 to the plateau height. Invisible polygons writing depth hid the terrain behind them.
    - compose_preview.py: new part key `keep_alpha`; raise skips vertices whose texture alpha < keep_alpha.
    - a4.json: `keep_alpha` 0.6 on the base.
  - Plants flickered because the oldtemple ruins/plant layer (t z 100) lay within 4 units of the plateau: 13 plant and 124 ruin vertices z-fought with it. That part now sits at t z 106.
  - The mission-base lobe sits fully underground (12..200 units below the base surface), so it is not involved.
  - Second test (pit under the ruins, ruins floating, round plants still flickering):
    - Keeping the fade vertices underground left a sloped pit. The raise now lifts them but gives each one the UV of the nearest opaque base vertex, so they become solid ground.
    - The ruins' front edge lay outside the flatten box (y >= −150), where the base was above 100, so the round ground-plant discs still z-fought. Flatten now starts at y −260; the plants clear the base by >= 9.3.
    - The base under the ruins dipped to z 72 against a ruins bottom of 87.5 (floating). A second raise box over the ruins' footprint (−355..315, −210..445) brings it to >= 84.5.
  - Third test: worse (an opaque plateau slab with stretched cliff walls; the flat plants worse).
    - Reverted: the UV snapping, keep_alpha and the second raise box. The base is back to the first layout; still kept: the temple at t z 106 and flatten from y −260.
    - **Real cause:** the town base and trees share an NiAlphaProperty with blending only (flags 0xED, no alpha test), so fully transparent pixels still wrote depth. The ruin plants tested with threshold 0, which also writes depth for near-transparent texels.
    - Fix: build_venice_assets `_alpha_test` post-processes nav_ind_lrg.nif. Every NiAlphaProperty gets test on, GREATER, threshold >= 128 (flags 0x12ED). This is the setup the native huts already use (threshold 150).
  - Fourth test: the whole town floated on a slab; the men walked under its edge. The plants were flat because the palms had been squashed.
    - **Town height:** the walking view draws town models at a fixed z = 5 (town draw 0x463F81 -> FUN_004BBC10, 4th argument 5). Landmarks instead get the terrain height (FUN_004E7510(float x*1000, float y*1000, flag 1, al = 1), callee-clean ret 0xC, float -> 0x5F0DDC).
    - So the Indian port's plateau at 100 floated about 100 above the walk terrain. a4.json now has plateau 20: flatten (−800..800, −850..900) to 20, raise of the back to 20. Every other part is lowered by 80 (temple t z 26, huts 15/20, mission lobe −35).
    - **Squashed palms:** compose_preview flatten/raise clamped every mesh of the part, trees included, so the palm crowns lay flat on the plateau. Now only the `ground` mesh (default: the first) is reshaped. Other meshes move per connected piece by the ground's height change under them: 241 palm pieces, heights unchanged.
    - **Waterfall:** wf_sw passed the yaw as the height argument. It now calls FUN_004E7510 for the terrain height like the vanilla landmarks (0x46684F): args obj, x, y, height, yaw, 0, 0, −1, anim time. code44 cave is now 384 bytes.
  - **Crash when landing ashore** (first test of the waterfall height fix): FUN_004E7510 reads the terrain object through **edi** (fdiv [edi+0x30]); vanilla loads `edi = [0x72CD78]` before calling it (0x46687D). wf_sw called it with edi = the map cell x, so it faulted on the first waterfall-type cell. Fixed: edi is saved in ebp, set to [0x72CD78] for the call, then restored.
  - Crash fix confirmed: crashcatch logged a full session with 0 faults.
  - Fifth test: still floating on the land side (back, y > 250).
    - The back `raise` had lifted the shore-fade rim (orig z −46) to 20. With alpha test the rim is invisible, so the opaque plaza ended at a hard edge 20 above the terrain.
    - `keep_alpha` 0.6 is back, but only in raise and only on the ground mesh: the rim stays down, and the back slopes from 20 to −46 under the terrain.
    - At plateau 100 the same rule had made a steep pit; at 20 it is a natural shore slope.
  - Sixth test: the temple's stone platform overhung the land-side slope, so its underside was visible.
    - Whole port lowered by another 20: plaza at 0, which the walk view draws at sea level + 5. The huts and mission lobe moved down by the same amount.
    - Temple sunk to t z −15 (15 below the plaza), chosen by scanning offsets: 0 of its flat faces within 4 units of the ground there.
    - The ruins' flat ground-plant layer (lm_templeruinplant) is dropped. Lowered with the temple, it would sit level with the plaza and flicker; it was also the "flat glitchy plants".
  - Seventh test (2026-11-24): confirmed by user, the port no longer floats ashore.
- **Confirmed in game (2026-11-24):**
  - Evil foreigner pool: the bartender named "The Evil Englishman: Lord Harrow", seen in Eleuthera, then Grand Bahama. Large Frigate 'Omniverous' with English flags.
  - Chief lost-city markings: the Indian Baron promotion text was followed by the elders' lost-city line.
- **Lost-city hint display:** the hint line started with a space, and the dialog box turns every line that starts with a space into a menu option. So it showed as a clickable choice. It now starts with a newline: a separate paragraph of the chief's message under the promotion text. Only the display changed; the map piece is still given when the chief visit ends (0x40BDD0).

### 25. Test-build release (2026-11-24, `tools/make_release.py [label]` -> release/Pirates_DirectorsCut_<label>.zip)
- Mod name: **Sid Meier's Pirates: Director's Cut**. Package folder DirectorsCut/, directorscut.ps1, backup Pirates!.exe.directorscut-backup, log directorscut_installed.txt. README credit: Venetian town theme "Uncharted Waters Online".
- **No game exe in the package.** Instead `Pirates.exe.vpatch`: header (orig/new size + MD5s) and 454 records (offset, bytes), 139 KB.
- The installer is `venicemod.ps1` (PowerShell 5, built into Windows), run by Install.bat / Uninstall.bat:
  - accepts only the GOG exe (MD5 f327a6c2…) or an already patched one;
  - backs up to Pirates!.exe.venicemod-backup, patches, and verifies the new MD5 (restores on mismatch);
  - copies the 48 new files and logs them in venicemod_installed.txt. Uninstall restores the exe and deletes exactly those files.
- Files: Assets/Pak9.FPK, 23 town-music wavs (Town*-015..017 Venice, Town*-005/006 index-gap copies), 24 Gov*-007.wav.
- The readme has features, install steps (extract into the game folder), the reuse/replacement list, known issues, and the music credit.
- Tested in a scratch copy of the game folder: install -> exe MD5 identical to the build; reinstall refreshes; uninstall -> original MD5, no leftovers; a modified exe is refused with nothing changed.

### 26. Steam version support (2026-11-24)
- **Steam Pirates!.exe** (MD5 cef050ff333c51a08671a4ee5b06c07c, 1,189,888 bytes, PE timestamp 0x44E1234B):
  - Same FileVersion 1.0.2 (30927) as GOG, packed with PECompact 2 (one .text section 0x4F0000, entry 0x401000 -> stub 0x8F3EC4) inside Steam's 2006 DRM wrapper.
  - The wrapper's runtime code calls SteamStartup after unpacking and resolving imports; the game code itself has no Steam calls.
- **Unpacked by emulation only** (tools/unpack_steam.py, unicorn, fake WinAPI; it stops at SteamStartup). The image is kept locally in orig_steam/ and **never shipped or written as an exe**: an unpacked exe would bypass the DRM.
- **Steam vs GOG image:**
  - Identical layout (sections, .data, IAT slot order, .text caves).
  - Code differs only by 599 GOG→Steam read-only-data address pairs, all 1:1, since the linker ordered COMDAT data differently.
  - Two small functions swapped at 0x4EDAC0/0x4EDB40.
  - The Steam assets (Pak0-8, lang0, Sounds) are byte-identical to GOG's.
- **The mod against Steam:**
  - 3,076 changed .text bytes, 15 .data, 10 .rdata, and the .pmod blob; none of them on a byte that differs between the builds.
  - Of 73 read-only addresses it uses, only the vtable **0x6FD14C → 0x6FD148** moved (4 references). The other 72 are identical over 32 bytes.
  - No references into the swapped functions.
- **Build:**
  - `build_exe.py --steam-layout` adds an empty .pad section (PMOD_PAD 0x3000) so .pmod sits at **0x8F4000**, past Steam's image (0x8F1000-0x8F4000 holds Steam's .rsrc and stub). Output patched/Pirates_steamlayout.exe; the GOG build is unchanged.
  - `make_steam_patch.py` writes patched/DirectorsCut_steam.dcpatch: 'DCSTEAM1', the Steam timestamp, 484 records holding Steam's original bytes and the new bytes, and the .pmod blob. It translates by the move map, asserts every reference, and self-tests against the Steam image.
- **Loader** (tools/steam_loader/version.c, MSVC 2019 x86 via build.bat): a version.dll proxy with 17 forwards to the system DLL.
  - In the Steam exe (by timestamp) it hooks the packed IAT's GetProcAddress slot. That table is already bound (OriginalFirstThunk == FirstThunk), so the slot is found by value, falling back to index 1.
  - It hands the wrapper its own `__set_app_type`: resolved by name, as the emulator confirmed (3 of 360 lookups are by ordinal). Its first call is the first import call of the CRT start-up at 0x5F0A1D, after the Steam check and before any game code.
  - It then verifies every original byte, VirtualAllocs 0x8F4000 at that exact address, copies the blob and records, and flushes the instruction cache. On any mismatch it shows a message box and the game runs unmodified.
- **Installer** (make_release.py):
  - Steam MD5: the exe is not touched; it copies version.dll and the .dcpatch and logs them for uninstall. It refuses if a different version.dll is present.
  - It elevates itself (UAC) when the game folder isn't writable (Program Files).
  - Tested on scratch copies (Steam: exe unchanged, 50 files, clean uninstall, foreign DLL refused; GOG unchanged).
  - **Not yet tested in the real Steam game.**
- **Steam loader address fix (2026-11-24, first external test failed: "Could not reserve memory"):**
  - 0x8F4000 isn't 64 KB aligned. VirtualAlloc reservations round down to 0x8F0000, inside the image (error 487).
  - 0x900000 is already a committed private block at DLL load: the process heap goes right after the image.
  - .pmod for Steam is now at **0x38000000**:
    - reserved in DllMain, committed when patching;
    - the Steam-layout filler `.pad` is 0x3770F000 with no file data (pe_addsection `no_data`);
    - make_steam_patch uses a compact working layout instead of mapping the whole image.
  - The loader logs to %TEMP%\DirectorsCut_loader.log; on failure the message box names what occupies the address.
  - Note: the Steam exe must be started through Steam: launched directly it shows "Failed to find Steam", even without the loader.
  - **Tested on the user's Steam copy via steam://rungameid/3920:** early reserve ok, hook ok, "patch applied: 484 records"; the game ran with no crash event logged. The user confirmed it applied.

### 27. Save1 report: Florida Keys a settlement, Jesuit bounty, Letter of Marque row (2026-11-24g)
- **Florida Keys (major slot 9) had become type 7** (settlement, so a mayor) after a Venetian invasion fleet took it.
  - Cause: the vanilla capture (FUN_0044D2E0 0x44E628) sets a major town's TYPE = the new owner, and the invasions for owners 4-7 are mine (FINDINGS 14c).
  - Fix (`cap_type_lm`): when the new owner is Venice, the town keeps its European type 0-3; a captured haven/village/mission becomes 0.
  - Venetian troop transport ship 33 (mission 15, type 10, target 9) sat at the town undelivered while it was a settlement.
- **Jesuit bounty with no Jesuit fights:**
  - My owner 4-7 favour extension applied the ally penalty (war == -1) to the Jesuits. They are allied only with Spain, so every Spanish fight angered them, while Spain regains favour from fights with its own enemies: Jesuits -24, Spain -12.
  - Revised with the user: owners 4-7 keep losing favour for attacks on their allies, but that ally loss stops at **-5** (5,000 gold bounty at most). Losses from direct attacks are not capped (favor_ship 0x45F39D/0x45F578, favor_fn 0x404FF8). The Europeans 0-3 keep vanilla's uncapped ally rule.
- **Status screen:** rank byte 1 (Letter of Marque) drew only 'Letter of Marque' (vanilla), hiding the bounty of a hostile nation that once gave a letter (Spain here). 0x440E4A now prints 'Letter of Marque, N,000 gold reward' when favour < 0.
- **Save repair (slot1/quit/arrival/battle):** town 9 type 7 -> 0 and Jesuit favour -> -5 (the new floor); backups in saves/*_before_floridakeys_jesuit_fix.
- **Save layout:** quest/mission table (0x85A970, 0x800) = city table + 0x1000 + 0x4A00 + 0x6D60 + 0x200 + 0x100 + 4; war table (0x85A168) = city + 0x1000 + 0x4A00 + 0x6D60 + 0x200.
- **Shipwright scene:** dock and characters are drawn only while the camera pan DAT_008CAC54 is within ±0x33 (FUN_004D9040); selecting another fleet ship pans the view to that ship. In the Indian-town report the user had 3 ships, so its look may be that pan rather than a bug; awaiting the user's description.

## 28. Famous-pirate raids end, tavern news, Venetian uniform, status overlap (2026-11-24h)
- **Stuck raiders (Jean Lafitte):** a raid set beh 3 + flag 0x8000 and nothing ever ended it; the "current raid" ship was an unsaved global, so each load let another raid start. In Save1 five famous ships (Blackbeard, Kidd, Lafitte, Roc, Rackham) sat raiding for years. Vanilla famous ships are beh 2 without 0x8000 (checked against slot3_original).
  - Fix (fp_month, code42): every month all famous ships with 0x8000 + beh 3 age by one (fp_age, per ship index, not saved -> at most 6 more months after a load); at 6 months `fp_end` sends them home (beh 2, clear 0x8000, home = dest = haven from the famous table +0xA). A successful siege (fp_sack) ends the raid at once. A new raid is chosen only when no raid is active (judged from saved ship data).
  - Save repair (slot1/quit/arrival): the five ships reset to beh 2, home/dest = haven; backups saves/*_before_raid_reset.
- **Tavern news (0x407111, code48 `tn`):** the bartender's "latest happenings" used only the newest log entry (skipping one '#' visit), so world events were drowned by the player's own entries. It now tells the newest of the last 12 entries that is world news: codes 3, 4, 6-0xA, 0xC, 0xF, 0x10-0x15 (mask 0x3F97D8) and 0x40-0x43 (treasure fleet, Silver train, smuggler, famous pirate sails out). No match -> vanilla.
- **Venetian uniform in governor scenes:** FUN_00482E60 (0x48373E) and FUN_00483B70 (0x483C78) dressed the player as (rank 0, nation [0x869AA8]) in towns of owners >= 4; un_hook only fixed that when the *current* town was Venetian. The status-screen promotion replay lends the promotion town nation 7 for the scene, so it showed no rank markings. A scene town of nation 7 now passes Venice's rank (byte 0x869A96, max 9) and nation 7.
- **Status screen overlap:** on a ranked row (rank >= 2) with a bounty, the bounty text and the badge hover name were both drawn right after the badges. The bounty text now sits 76 px further right (st_bounty), leaving the hover slot free.

## 29. Warnings before world events, raids resolve on arrival, absent pirates (2026-11-24i)
- **Why raids never landed:** FUN_00467F90 only sacks/captures through its siege timer (+0x5C, needs flags 0x60 and stays near the town) or, on reaching the destination, captures a *settlement* with town-array +8 < 5. A raider reaching a major town just sat there (Lafitte sat at town 37 for two years). Now the monthly raid pass (fp_month, all ships >= 8 with 0x8000 + beh 3) checks arrival itself (within 4 map units of +0x40 dest):
  - target no longer at war -> raid ends;
  - famous pirate: town wealth -1/3 (x50 to his plunder), garrison -25%, log 6, then home (fp_end);
  - other raider at a settlement (type 7): owner = raider nation, flags as vanilla capture, log 0x15, then home (rd_end: beh 2, clear 0x8000, dest = home).
  - Every raider gives up after 8 months (fp_age per ship index; settlement raids reset it at launch).
- **Warnings (new log codes in the unused 0x16-0x18 slots):** hooked before both text switches (logbook FUN_0043B8E0 @0x43B931, gossip FUN_0043AA10 @0x43AA5B); the tavern news mask includes them (0x1FF97D8).
  - 0x16 (town) "Strange fever reported in @CITYNAME." when a plague is created; the plague then has 3-5 months of grace (world event +6, counted down by pl_tick; resolver hook 0x460AC1 skips it) before the usual 1-in-5 monthly strike. Time to fetch the medicine man (chief escort or the rumour).
  - 0x17 (famous id, town) "@TOP10 sails to raid @CITYNAME." at famous raid start (replaces 0x43); targets are >= 120 map units away.
  - 0x18 (town, nation) "@NATIONALITY raiders sail against @CITYNAME." at settlement raid start.
- **Pirate away from home:** the haven visit search (FUN_0040A670 @0x40A6A1) skips a famous pirate whose ship (famous table +0xE, identity checked) is raiding (0x8000) or more than 8 map units from his haven; the haven then has its first mate / captain. Vanilla always showed him.

## 30. Inland towns join the simulation (2026-11-24j)
- Inland towns carry city flag 0x40000000 (0x80000000 = hidden slots): Gran Granada (11), Panama (23), Puerto Principe (29). No ship mission can reach them, so troops, immigrants and governors never arrived; my world events also skipped 0xC0000000 towns.
- **Overland events** (in_month in the raids block, monthly before the sieges): per inland town 1 in 24 a month (about one event per town every two years, far rarer than ship traffic), one of five, applied directly and logged so the tavern tells it:
  - troop column: garrison +5 (+100 soldiers, max 127) - log 0xA "Reinforcements arrive"
  - settlers: people +5 (+1,000, max 255) - log 3 "Immigrants are flocking"
  - governor overland: wealth + (200 − wealth)/4 - new log 0x1B "New Governor arrives overland in @CITYNAME."
  - bandits: wealth −1/5, people −1/10 - new log 0x19 "Bandits raid the road to @CITYNAME."
  - Indian attack: garrison −1/4 - log 9 "Indians attack"
  - Vanilla sea arrivals for comparison (FUN_0044D2E0): troops +10, immigrants +10, governor wealth + half the gap (+0x24 town array +1000).
- New codes 0x19-0x1B go through the same text hooks as 0x16-0x18; tavern news mask now 0xFFF97D8.
- Silver train (Panama) and gold discoveries (Gran Granada) now accept inland towns (they only skip 0x80000000): before, Panama never got the Silver train and Gran Granada never struck gold.
- **2026-11-24k:** the mule train was dropped as its own event (historically the Silver train *is* the mule train). Instead, the Silver train arriving in an inland town (Panama; sv_idle) adds wealth +25 (max 199). Log 0x1A text stays in the switch, unused. Inland events are now 5 kinds (rand % 5).
- **2026-11-24l:** trade caravan for the inland towns the Silver train never reaches (Puerto Principe, Gran Granada; Panama rolls nothing on it): wealth +25 (max 199), log 0x1A "Trade caravan reaches @CITYNAME." / gossip "a trade caravan has reached @CITYNAME". Inland events back to 6 kinds (rand % 6).

## 31. Docked flag kept raiders in place (2026-11-24m)
- Ship flag 0x100 = "docked at destination": FUN_00467F90's arrival test is `within 2 of dest || flags & 0x100`, so a docked ship counts as arrived wherever it is. Only the head-home branch (flag 0x80, > 3 from home) clears it (decomp ~53457).
- Effects: a famous raid started from the docked haven ship "arrived" at once and never left the hideout (the original Lafitte report); after the 2026-11-24h save repair Lafitte, Blackbeard and Rackham kept 0x100 at their old targets and sat there "docked at home" (the 13:55 saves showed them not having moved at all).
- Fix: fp_go clears 0x80|0x100 at raid start; fp_end and rd_end clear 0x8000|0x100 at raid end.
- Save repair (slot1/quit/arrival): 0x100 cleared on famous ships more than 3 units from their destination (ships 9, 11, 16); backups saves/*_before_undock.

## 32. Haven menu agrees with the dialogue; haven raids no longer hunted by their own side (2026-11-24n)
- **Menu vs dialogue:** the haven menu (FUN_00410D30, search 0x4113E8) picks the famous pirate with its own loop and labels him by ship flag 0x200 ("in haven"): set -> "Talk to @TOP10", clear -> "Talk to @TOP10 (at sea)" (which also recalls him: flags |= 0x80, home = FUN_0045B5D0). After the dialogue (0x40A6A1) started hiding absent pirates, Lafitte (stale 0x200) was still offered by name but the generic first-mate raid dialogue opened. Both loops now call one routine, fp_away (raiding, or ship > 8 map units from the haven = away -> "Talk to the Captain"). Raid start/end also clear 0x200.
- **Haven raid hunters:** FUN_0040A670 @0x40AB1F calls FUN_0044EB10(haven, target, 1, haven owner, 6); the 4th argument is the hunter nation, so vanilla sent Pirate hunters after the pirates' own raider. Now the target's owner sends them (0x40AB06 -> code50). (First suspected as the reason the Sydneystown raid vanished - wrong, see section 33.)
- Save repair (slot1/quit): Sydneystown flag 0x10000 (raid under way) cleared so the raid can be ordered again; backups saves/*_before_havenraid_reset.
- Note: Pirates are at war only with the Dutch and Jesuits in Save1 (war row 4), so famous-pirate raids (which need war[owner + 32] == 1) can only target Dutch towns there.

## 33. Ships launched from land-locked ports were deleted at once (2026-11-24o)
- The AI pathfinder FUN_004750C0(ship, dest x, dest y, cur x, cur y) floods from the destination through cells with piratemap (0x7B10A0) == 0 and no 0x74DE48 bit 2 (direction 6 skipped), with a step budget of distance/2 + 20 (30 for mission ships, 40 for 0x400), until it touches the ship's cell. Routes run between exit cells (town + exit direction 0x85BFF6).
- On failure (-1) FUN_00467F90 @0x46B51A teleports famous ships (0x400) to the destination and deletes every other ship (FUN_00414C00).
- Sydneystown (random minor haven, town 65, cell 228,178, exit east) has its exit cell in a one-cell inlet (229,178) walled in by land; open sea starts at (227,180)/(231,181). Every ship it launched failed routing on its first move and was deleted, so the player's haven raid never appeared (arrival 14:03 without raid, quit 14:04 with the haven flag set and the raid quest already gone). Exit-cell check over Save1: only minor towns 65, 87 and 98 are cut off; all major ports connect.
- Fix (code51 @0x46B51A): a non-famous ship whose route fails while not in open water (nav grid 0x72CD80 < 2) moves to the nearest open-water cell (nav >= 2, piratemap 0, no 0x74DE48 bit 2) within 8 cells and routes from there (Sydneystown -> (231,181)). If it is already in open water and the route still fails (destination is such a port), it is put into the port like famous ships when within 12 cells, else deleted as before.

## 34. Crash ordering the Indian war canoe (2026-11-24p)
- Crash dump (CrashDumps\Pirates!.exe.13504.dmp, 14:29): AV writing address 0 at 0x40BCDF in FUN_0040BA80 (chief, "Which city is weak and ripe for destruction?"), right after FUN_0044EB10(town, target, 0, 4, 9): `mov ecx,[esp+0x30]; mov [ecx],eax` stores the quest into the town's slot pointer saved at 0x40BAC5 from eax (= 0x85BF84 + town*0x94).
- Cause: the leader hook hg_ind (0x40BAAD, Indian promotions/Letters of Marque, reached through mm_chief) returned to 0x40BAB7 with eax = lgov's result (0), so the pointer was 0. Every Indian town's war-canoe order crashed since that hook was added, not only the newly Indian Florida Keys.
- Fix: hg_ind saves/restores eax around lgov (flags from `test eax,eax` kept for the UI jump to 0x40BD60, which does not use eax). hg_jes keeps eax already; after hg_pir eax is dead.

## 35. Route band retry, reefs, stale famous ships (2026-11-24q)
- **Pathfinder band:** FUN_004750C0 accepts a cell only if its weighted distance to the ship is <= budget (distance/2 + slack; slack edi = 20, 30 for mission ships, 40 for 0x400), and the budget shrinks to closest-so-far + slack. Routes that must first move away from the ship (around Cuba) fail. In open water (nav >= 2) ships skip the flood and steer straight at the target while the next cell is free, which leads Florida Keys -> Santiago war canoes into the Cuban north-coast shallows (y 183-186, x 200-222); there the flood fails, they bounce in and out and are finally deleted (user report). Offline replica of the flood (tools in %TEMP%\pfsim.py during the session): with slack 30, 44 shallow cells in that area fail; slack 60 fixes all of them with the 1024-entry queue.
- **Reefs:** grid 0x74DE48 bit 2 = reef objects placed on nav-3 cells (FUN_004661xx), saved in the savegame (Save1: 85 reefs, file offset 0xB72D3); the flood treats them as land.
- **Fix:** code51 first retries a failed route once with slack 90 ([pf_slack], applied by code52 at 0x475477), then falls back to relocate / dock / delete (section 33).
- **Famous pirates parked away from home:** flag 0x200 = in port; a famous ship in port only leaves when the player is near (FUN_00405E20 > 15 -> timer += rand % 750). The ships whose raids ended under the old code kept 0x200 at the raid target (Blackbeard at town 18, Rackham) and never moved; Lafitte's ship 11 vanished between the 14:08 and 14:39 saves (cause unknown) while table entry 4 still pointed at it, so the haven showed "(at sea)" forever and the tavern could never send him out again (spawn needs +0xE == 0).
- **fam_heal** (monthly, raids block): famous entries whose ship slot is empty or holds another ship get +0xE = 0 and the "has sailed" bit cleared. Save repair (slot1/quit/arrival): entry 4 cleared; ships 9 and 16 moved home (docked at their havens); backups saves/*_before_famous_home.
- **2026-11-24r:** clearing the stale reference was not enough: a famous pirate with ship index 0 has no ship, and vanilla only creates one from the tavern "sails out" rumour (0x408A01, needs +0xE == 0 and that rumour to fire), so Lafitte stayed invisible. fam_heal now rebuilds the ship at once, like that spawn: FUN_00415290(type) with eax = haven (docked at the haven, 0x200), +0x2E/+0x38 = identity, gold +0x30 = plunder/10 + 50, flags |= 0x4400; only living pirates (plunder != 0, no 0x6C defeat bits). Save repair: Lafitte's original ship record (from saves/slot1_before_havenraid_reset) put back docked at Sydneystown (slot 20 in slot1/quit, 11 in arrival), table entry 4 -> that slot; backups saves/*_before_lafitte_ship.
- **Defeat marker (verified):** all player victories over a famous pirate (sinking/capturing his ship, decomp ~47620 and ~47835; winning the duel, ~62035) set his plunder 0x861FF8[id] = 0, log 0x30 and re-rank (FUN_004538D0 only sorts the TOP10). Plunder 0 is the only vanilla defeat marker, also used by the haven search; fam_heal requires plunder != 0 (plus no 0x6C bits, seen on defeated entries 1/5/6/8 in Save1), so a pirate the player defeated is never rebuilt. A famous ship lost to AI ships keeps its plunder, and that pirate is rebuilt at his haven.

## 36. Famous pirates wiped for lack of enemies (2026-11-24s)
- Lafitte's restored ship left Sydneystown and vanished again; the 15:06 quit save had slot 20 empty while table entry 4 still pointed at it. FUN_00414C00 (normal delete) would have zeroed that index, so the slot was wiped directly: the behaviour-2 hunt search in FUN_00467F90 (decomp ~53450) sets type = -1 at 0x46AE0B when no ship of a nation at war with it is at sea.
- Vanilla Pirates are always at war with the four Europeans (slot3_original: pirate row 1,1,1,1). Since the Pirates joined diplomacy (12e) they can make peace: in Save1 they are at war only with the Dutch (0 ships at sea) and Jesuits (1 ship), at peace with Spain/France and allied (-1) with England/Indians. So famous ships had nothing to hunt and were wiped (ship 11 earlier too).
- Fix (code53 @0x46AE0B): a famous ship (0x4000) with no target heads home (flags |= 0x80, destination = home +0x3E, registers like the head-home branch 0x46ADE4) instead of being wiped. Other hunters are still removed as in vanilla.
- Route fallback order (code51), per the user: retry with band 90; if not in open water, move to the nearest open-water cell within 8 cells (now famous ships too, so Lafitte sails out of the Sydneystown shallows); only then famous ships teleport (0x46B523), others dock within 12 cells of the destination or are deleted.
- Save repair (quit/arrival): Lafitte's ship record put back docked at Sydneystown (slot 20 / 21); backups saves/*_before_lafitte_ship2. slot1 still had it.

## 37. Barmaid tells world news; Indian ship names (2026-11-24t)
- **Tavern topics:** the bartender (FUN_00406F60) never reports log events; only the tavern intro line ("…the latest happenings - including the fact that <gossip>", 0x407111) does, which is easy to miss. The barmaid branch (0x4083A8) picks a special-ship tip 1 in 3, else rolls rand & 7 topics until one applies (case 6 "It's pretty quiet around here, sweetie" fires 1 in 5).
- **Barmaid news (code54 @0x4083A8):** before her own topics she tells the newest world-news entry among the last 12 log entries that she has not told yet: "'Have you heard - <FUN_0043AA10 gossip text>?' the barmaid whispers." Then bm_told = index + 1 (reset if the log is shorter, e.g. after loading) and her "done" flag (0x72C650 |= 2) is set, continuing at 0x408D27. News codes as the intro (mask 0xFFF97D8 + 0x40-0x43): Silver train, treasure fleet, smuggler, famous raids (0x17), fever (0x16), settlement raids (0x18), bandits/governor/caravan (0x19-0x1B), wars/treaties, plague, gold, reinforcements, immigrants, Indian attacks, captures.
- **Indian ship names:** FUN_00413080 clamps nations > 4 to the Spanish name lists (0x4130D5). The Venetian name hook (code30) now also gives nation 5 three groups of its own (groups 3-5 after Venice's 0-2): trading canoes (Xochitl, Citlalli, Ixchel…), war canoes/warships (Huitzilopochtli, Kukulkan, Moctezuma, Pakal…), raiders (Ah Puch, Itzpapalotl, Camazotz…), 30 each. Existing Indian ships keep their stored index (+0x2E) and show the new list's name for it.
- Notes: the user reports the Pirates are still at war in-game, so the war-table reading in section 36 was not why Lafitte first vanished; the cause stays unknown. The no-target fix (code53) stays as a safeguard. The restored Lafitte appeared at sea properly and was defeated by the player. War canoes now route out of the Cuban bay (section 35).
- **2026-11-24u, barmaid = major and land news only** (user: no sea governors, reinforcements, payrolls…). Barmaid mask 0x3FFF12D0 + 0x40/0x41/0x43: malaria 4, pirates attacked 6, city captured 7, Indians attacked 9, gold 0xC, war/peace/treaty/cancel/amnesty/settlement captured 0x10-0x15, fever 0x16, famous raid 0x17, settlement raid 0x18, inland bandits/caravan/governor/troops/settlers 0x19-0x1D, treasure fleet 0x40, Silver train 0x41, famous pirate sails out 0x43. Skipped: immigrants 3, sea governor 5, sugar 8, reinforcements 0xA, price on head 0xE, pirate hunter 0xF, smuggler 0x42.
  - Inland troop columns and settlers now log their own codes 0x1C ("Troop column marches into @CITYNAME." / "a troop column has marched overland into @CITYNAME") and 0x1D ("Settlers arrive overland in @CITYNAME." / "settlers have come overland to @CITYNAME") instead of the sea codes 0xA / 3. Tavern intro mask 0x3FFF97D8.
  - Vanilla gossip for 0x10 / 0x12 said "you delivered an ultimatum / a peace treaty to the @NATIONALITY" although those codes log AI wars and treaties ("@NATION at war with @NATION."); gossip now "@NATION is at war with @NATION" / "@NATION and @NATION have signed a peace treaty" (a = n1 << 4 | n2).
- **2026-11-24v, barmaid priorities:** one barmaid talk per port visit, so she now tells the most urgent untold item among the last 12 log entries instead of the newest (ties -> newest): rank 0 plague/fever (4, 0x16); 1 famous and settlement raids (0x17, 0x18); 2 city/settlement captured, war, peace, treaty, cancel, amnesty (7, 0x10-0x15); 3 Silver train, famous pirate sails out, gold (0x41, 0x43, 0xC); 4 inland news (0x19-0x1D). Dropped: treasure fleet 0x40 (her vanilla case 3 tips it already) and pirate/Indian town attacks 6/9 (too common). Rank table bm_rank[0x50] (0xFF = not news). Told entries are kept in a 1024-bit set (index & 0x3FF), cleared when the log count drops (load/new game), so lower-ranked news still gets told on later visits.
- **Plague rarer:** a new outbreak (with its "Strange fever" warning) 1 in 24 months instead of 1 in 6 (pl_new), still one at a time.

## 38. Raids on all minor towns, nearest first; barmaid without diplomacy (2026-11-24w)
- **Barmaid:** wars/peace/treaties/amnesty/captures (7, 0x10-0x15) dropped - the game announces them itself. Left: plague/fever, raids, Silver train / famous pirate sails out / gold, inland news.
- **Settlement raids reworked (st_month, 1 in 12 months):** up to 40 tries: a random town (any of 128, not hidden/inland, owner 0-7) is the attacker's port; st_find picks the NEAREST minor town (47..127, type 4-7: haven, village, mission, settlement) within 160 map units whose owner its nation is at war with (war[attacker*8 + owner]); pirate havens with a living famous pirate (is_famhaven: table +0xA == town, plunder != 0, no 0x6C bits) are exempt. The raider sails from that port (FUN_00414FC0): Europeans/Venice Frigate (6), Pirates 11, Indians War Canoe (0), Jesuits Fast Galleon (7) - Jesuits now attack too (by the user's diplomacy rule they are only at war with the Indians). Logged 0x18.
- **Conquest:** on arrival (rd_arrive) any minor town of type 4-7 (except famous havens) is taken: owner = attacker and the type follows the attacker - Europeans/Venice -> settlement 7, Pirates -> haven 4, Indians -> village 5, Jesuits -> mission 6. ty_fix (monthly) corrects minor towns whose type does not fit their owner, which also covers vanilla's arrival capture (decomp ~1427, owner only, garrison < 5). Save1 has one such town (82, Indian-owned settlement -> village at the next month).
- **2026-11-24x, one raid a year, with warning, bigger nations first:**
  - Yearly: counter in world events entry 0 +0xA (0x85A8BA, saved; famous raid counter is +8) counts months; at 12 a raid is planned (only one pending at a time).
  - Attacker: towns per owner are counted (sr_cnt[8] + max); a random port town is accepted with chance count[owner] / max, on top of the town pick itself, so the chance grows with the square of a nation's size (twice the towns ~ four times as likely). Target: nearest enemy minor town as before (st_find, famous havens exempt).
  - Warning: the plan goes into a free world event (type 0x18, +2 target, +4 0x7FFF so ship deletion/resolver/rumours ignore it - resolver skips types > 8, rumours > 11, +6 months left 2-3, +8 attacker port) and logs 0x18 "@NATIONALITY raiders gather to strike @CITYNAME." (gossip "...are gathering to strike..."), told by the barmaid with raid priority.
  - Launch (sr_pending, monthly): when the months run out the entry is freed and, if the port still belongs to the attacker, the target is still an enemy minor town at war and not a famous haven, the raider sails (st_launch, no second log).
  - Jesuit diplomacy rule restated (user correction of my summary, code unchanged since 12c): the Jesuits only declare war on the Indians; anyone may declare war on the Jesuits, so Jesuit raids can hit any nation at war with them.
- **2026-11-24y, last town rule (user):** no nation may lose its last town (any town on the map, hidden 0x80000000 slots excluded; own_count in the raids block). Checked at every capture: raid target choice (st_find), raid launch (sr_pending), raid arrival (rd_arrive), vanilla siege capture of settlements (fp_sack tail at 0x46A93F returns "not type 7"), vanilla arrival capture (0x46B142, garrison < 5 -> owner) and major-town invasions (0x44E5C8). A blocked capture simply fails (the town holds; siege losses still apply).
- **Correction (user question):** minor towns store people (+0xD), soldiers (+0xE) and wealth (+0x14) like majors (Save1 settlements: soldiers 1-29, wealth 4-198), but the game never shows them for settlements; the vanilla siege still lowers them. The "garrison < 5" test in the vanilla captures (town array +8, 0x85BF78; 0x46B142 and 0x44E5C8) is NOT the soldier count - it is 0 for every town in Save1, so it never blocks a capture; an arriving raider always takes a minor town unless the last-town rule stops it.
- **2026-11-24z, soldiers decide raids on minor towns (peasant debuff):** raid_win (raids block): defenders = soldier byte (+0xE) x 20 / 2; the raider wins if its crew (+0x26, 0x81431E) is larger. Win: town captured, garrison = crew/40 units (1..127). Loss: no capture, the raid ends, the town loses crew/40 units. Applied at the raid arrival (rd_arrive), the vanilla arrival capture of minor towns (0x46B142 hook, after the last-town check) and the vanilla settlement siege (fp_sack tail; a lost siege can be repeated, wearing the defenders down). Major-town invasions keep their own rules.
- **2026-11-24aa, Indian invasions adapt:** invasion ship type (inv_ty, 0x460270): the Indians send an Ocean Barque (0x15) while they hold at most 3 major towns (0..44, hidden slots excluded) and a Frigate (6) with more than 3. Villages are not counted (they always have many). Raids and other Indian ships unchanged.

## 39. Map expansion research (2026-12-08, no changes made)
Atlantic + southern Europe expansion studied; plan in research/EXPANSION_PLAN.md, details in research/map_width_audit.md, major_town_audit.md, terrain_presentation_audit.md. Key points: widen east only (grids x*293+y; 7 static grids 0x72CD80..0x8142F4 must move, 206 refs), width <= ~900 cells and = 2 mod 4, Europe shifted south (grid top ~33°N), save stays compatible via an extension record, majors via reserved minor slots + is_major() (~70 sites), sea chart = 3 new pages. Bermuda loose ends found: economy loop 0x428F5E / wealth average 0x428DB8 stop at 44, score/retirement land totals ignore it, label table overlap, never picked by the 14 rand%0x2C major picks.

## 40. Bermuda loose ends fixed (2026-12-11, `bermuda_gaps` section)
- Monthly economy loop (FUN_00428A30, 0x428F5E) now runs over 45 towns, so Bermuda gets monthly wealth growth / decay; the 44-town wealth average before it is a fixed reference (sum vs 0x1130 = 44 x 100) and stays.
- Player land totals for score/retirement: the unrolled x4 sums at 0x43FDA2 / 0x454532 / 0x456F71 add town 44's land (town array +0x20, 0x85D900) after the loop; the loop at 0x440290 ends one town later (0x85D994).
- World-map label/tween tables (two blocks at 0x871AA8 / 0x8722FC, each 4 arrays of 3 zoom levels x 44, index zoom*44 + town): Bermuda aliased the next zoom level's town 0. The 8 arrays moved to .pmod with 3 x 45 entries; FUN_00446050 (init) rewritten (same values 0, -10, 40/50/60, 0; block headers unchanged), index sites 0x447772 / 0x44736E x45, 8 base addresses. Scan of the patched exe: no references into the old arrays left.
- The 14 random major-town picks (`mov ecx,0x2c; idiv ecx`, all 14 in the exe) now cover 45; every caller checks owner/size/flags after the pick.
- Release zip Pirates_DirectorsCut_2026-12-11.zip (the 2026-11-24 zip is unchanged). Packing first failed reading tools/steam_loader/version.dll (OS error 22: the user had just uninstalled the Steam copy); the DLL was rebuilt from version.c with build.bat (same size, 80384 bytes).

## 41. Port bombardment / jail lock-picking leftovers (2026-12-11, research; details research/cut_minigames_audit.md)
- No cut minigame for either: no fort-battle mode, mortar ship/upgrade or lock-picking screen (no UI art, models, animations, sounds or text).
- Cut mission found: "Bombard Indian village" (mission type 0x15): label in FUN_0044CE60 (0x44CFC5), complete outcome in FUN_0044D2E0 (stopped: village saved + reward flag; arrives: village destroyed and turned into a settlement of that nation). No FUN_0044EB10 caller passes 0x15. "Transporting holy relic" (0x14) is cut the same way. Restorable like the medicine man (22b).
- Reported live but undocumented, NOT yet verified in game: Space on the sailing map near a town (< 6 units) shells it (FUN_00471E00 case 0x20): one cannonball + Sailing_RampartCannonHit, town alarm +5, wealth -1/40, 1 in 3 favour loss; Space has no sailing binding in the key map.
- Jail: all live; escape is a text event (bribe; Lockpicking Kit 50% / Skeleton Key 100%; window bars after 3-5 months) leading into the sneak mode. Leftovers only old jail textures (jail_shadow map/map2, jail_01_bump, jail_ground(_bump)); the code still jails after a lost town attack with < 2 men, although the readme says that never happens.
- Unused art: mapfortcorner1-4.dds, canon_battery001b.dds. unref_assets.txt wrongly lists pedia_jail.dds and the Lockpicking Kit picture (Piratepedia is UTF-16).

## 42. Village bombardment mission 0x15 restored, both ways (2026-12-11, `village_bombard` section)
- European/Venetian mayor (FUN_0040AE10, first visit): 1 in 2 when an Indian village is within 0x9A half-weighted units, the sugar-seedling offer (0x40B049) is replaced by "bombard their village and settle it ourselves" with up to 4 villages (" Bombard @CITYNAME.", leave option " Leave the Indians in peace."). Accepting spawns FUN_0044EB10(settlement, village, Frigate 6, -1, 0x15) (spawn call 0x40B20E).
- Interceptor (spawned by us, hunter set-up as FUN_0044EB10's tail: behaviour 2, +8 = mission ship, +0x48 = now): nearest Indian major port within 160 units -> Ocean Barque 0x15 (Frigate 6 when the Indians hold > 3 majors); otherwise 1 in 2 a War Canoe (0) from the village itself, else a pirate Sloop (1, the "privateer") from the nearest Pirate town (canoe if none).
- Reverse (chief, FUN_0040BA80, first visit, hook 0x40BB00): when the Indians hold a non-inland major port, 1 in 2 the war-canoe offer is replaced by "drive the settlers out" with up to 4 nearby European/Venetian settlements; the mission ship sails from the Indian major port nearest the target (Ocean Barque / Frigate rule), hunters from the settlement's owner (spawn call 0x40BCD6).
- Outcome (FUN_0044D2E0 case 0x15): stopped -> town saved + reward flag 0x400 (settlers get their own text, 0x44E4AE); arrived -> European or Venetian (7 added): village becomes their settlement (vanilla code); Indians: settlement becomes an Indian village (type 5, owner 5) with "The Indians have burned the settlement...". Last-town rule applies (0x44E4EA). Ship label (0x44CFC4): "Indian war party" for nation 5.
- Release zip Pirates_DirectorsCut_2026-12-11b.zip.

## 43. Corrections found while porting to Pirates64 (2026-12-11)
- fam_heal cleared the top pirate's flag bit 2 (thought "has sailed"); Pirates64's decompile names it TPF_HasVillainQuest - the tavern creates a villain quest for him when it is clear (decomp ~4878), so clearing it could start a duplicate quest. The clear is removed (exe rebuilt). Bits 0x24/0x48 seen on defeated entries are TPF_PirateEnding0/2 + TPF_DeckAt* (set at defeat), so the 0x6C guard stays harmless; plunder 0 remains the defeat marker.
- Vanilla's capture test "town array +8 < 5" is City::romanceProgress < RP_Kidnapped (the governor's daughter not kidnapped), and the invasion capture also needs destination garrison x 2 < the invader's home garrison - our hooks kept both, only the FINDINGS wording ("garrison") was wrong.
- Pirate captains' diplomatic errands (owner 4, `settlements` section) used the Indian elders' lines ("The council of elders has chosen..."); they now have their own (ult4/pea4: "The Brethren of the Coast..."). Exe rebuilt and installed.
- Carrack in ship battles (`carrack_battle`, found by the Pirates64 port): the battle's size/grade sites (0x47BD5D, 0x47BE1E, 0x47C585, 0x47C669, 0x47C956, 0x47CA42, 0x47D107, 0x47DB3B, 0x47DF92) still did type/9, so a Carrack fought at grade 3 (96% size, bigger hit splashes) instead of grade 1. Each now calls a helper giving grade 1 for type 27. The tavern rumour's ship picture (0x408795) now uses class 9 (the Carrack) instead of 8 (treasure galleon). Exe rebuilt and installed.
- Villain pools in tavern duels (`tavern_villain_skins`, found by the Pirates64 port): the tavern duel's skin switch still loaded the vanilla s03 (Raymondo's slot, 0x41A3E8) and s04 (kidnapper, via the case at 0x41A437 shared with the Spanish generic foreigner); both now use the live pool skins (dispatch moved to a cave). The daughter's rescue line (s_resc) got back its trailing newline. Known limit: old capture log entries show the villain currently in focus (the Pirates64 port stores the identity per entry instead).

## 44. Venice's small flag; boarding start past the third deck's stairs (2026-12-12)
- **Small flag icons** (map labels, routes, battle title, log; 32x32 DXT3 models at 0x8D7AD8 + nation*0xC0, loaded at 0x42ACEA..0x42AE09): vanilla has 7 flags and puts the log's fame marker (eventFlag_Fame, crossed swords) in slot 7, so Venice showed swords. New Pak9 texture `flag_venetian.dds` (build_venice_assets `_venice_icon`: Venice flag warped into flag_french's waving silhouette with its cloth shading). Slot 7 loads it; the fame marker moves to the spare mapIcon model 0x8D41D8 (vanilla loads mapIcon.dds twice, the second copy is never drawn) and the log's one fame draw (0x43D91D) points there. Pirates64: `g_dcFameIcon`.
- **Boarding start on deck 3**: pistols shift both fighters' deckPos by -p at the start (0x41E725, platform +1). Deck 3 (location 2) starts raised; the player's push takes the fight down its stairs only from the advance position -2 (0x72CCCC; also -1 with a 2-step push). Two pistols + platform start at -3: past the trigger, so the opponent stood in the air over the stairwell and the stairs never came. Deck 1 (advance -3, starts on the lower deck) is fine at -3. Fix (hook 0x41E791): on deck 3 with deckPos < advance, start below the stairs where that push leaves the fighters (raised 0x20 cleared, deckPos = retreat - 2 = -4, x = 30/-70 + deckPos*step, camera aim/target x 0x85A128/0x85A138 = 0).

## 45. Bartender crash on a planned raid (2026-12-13, GitHub issue #1)
- Reported on Pirates64; the 2004 exe has the same flaw. The delivery-rumour search FUN_0044C700 (entries 1..15, five per unrolled pass) takes any entry with type > 0. A planned minor-town raid (`st_plan`: type 0x18, ship 0x7FFF, months +6, port +8) is outside the switch (types 3..11, `ja 0x44CE00`), so the tail marked ship 0x7FFF as rumoured (0x814350 + 0x7FFF*0x45C, ~37 MB past the ship table) -> access violation when the bartender picks the planned raid as the nearest rumour (2 in 3 talks, any port within range, for the 2-3 months a raid is pending).
- Fix: the five type checks call tf_<k> (skip type 0x18 like an empty entry); the tail (0x44CE00, tf_ship) skips ship 0x7FFF as well as <= 0. Entry 0 (Silver train, also ship 0x7FFF) was never searched.
- Pirates64: DescribeNearbyDeliveryMission skips DC_PlannedRaid and treats DC_NoShip as no ship (both constants now in dc/DcWorld.h).
