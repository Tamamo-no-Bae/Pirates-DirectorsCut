# Cut-minigame audit: port bombarding and jail lock-picking (2026-12-11, research only)

Sources checked: `exe_strings.txt`, `decomp/all.c`, `fpklist.txt` / `unref_assets.txt`, a byte scan of every .nif/.kfm/.ini/.txt/.csv in Pak0-9 for fort/battery/mortar/bomb/jail/lock/prison/key, `extracted_text/` (text.ini, opedia_enu.txt, keymap_enu.ini, audio*.csv, ispy.lst/log, whatsnew.txt), the installed `Support/readme_body_ENG.htm`, the bundled Prima eGuide PDF (`bonus/`), and the user KeyMap.ini. No files were changed.

## Short answer

* **No separate minigame was cut for either idea.** There is no fort-battle mode, no mortar/bomb ship or upgrade, and no lock-picking screen. Neither has UI art, models, animations, sounds or strings.
* **Port bombarding:** three pieces exist.
  1. A **live but undocumented** player feature: pressing Space on the sailing map near a town fires one cannonball at it.
  2. The **live** fort fire at the player ("They're firing on us!").
  3. A **cut NPC ship mission, "Bombard Indian village" (mission type 0x15)**. Its result code is complete, but nothing ever creates the mission. This is the most substantial cut leftover and is new (not in FINDINGS).
* **Jail:** everything jail-related is live. Escaping is a text event: bribe, a lock-pick item roll, or prying the window bars, followed by the sneak-out-of-town mode. Only a few old jail-building textures are unused. The readme confirms one rule change: the manual's "jail after a lost land battle" was dropped, but the code still keeps a narrow version of it.

---

## 1. Port bombarding

### 1a. What the final game does (all live)

| Mechanic | Where | Notes |
|---|---|---|
| Arrival menu "As you approach the town of @CITYNAME the harbor batteries open fire! Do you... Sail away / Sneak into town / Attack the town" | FUN_004054A0 (called from the port-entry code ~0x410E00 when the town is hostile) | Text only, no shooting. Bit 0x80 of `0x85A164` (on-land flag) chooses between the "harbor batteries" (by sea) and "town batteries" (by land) wording. |
| "Attack the town" | same function | Garrison < 5 units: ramparts duel with the Captain of the Guard (FUN_0041B1D0). Otherwise: land battle (FUN_00438E30, "Your goal is to defeat the enemy and reach the city gates"). On a win: sack, ransom, optional new governor. If a lost attack leaves fewer than 2 men: prison (see 2c). |
| **Forts fire at the player on the sailing map** | FUN_00463CD0, text ref 0x465551 "They're firing on us!" | Major town (type < 4), player standing below the threshold, in range (< 0xA6). It spawns a sailing-map cannonball (FUN_0045AC90) from the fort position toward the ship and raises the town's alarm (town +0x16, `0x85BF7E`, +2, max 100). The Prima guide documents this: "Many major ports have external defenses allowing them to fire on passing ships". |
| **Player shells a town from the sailing map (Space)** | FUN_00471E00, sailing key switch, `case 0x20` (cooldown store at 0x472E65) | See 1b. |
| Sailing-map cannonball physics | spawn FUN_0045AC90, update FUN_0045AE30 (table 0x877060, 9 dwords each) | A ball that lands within 500 of a town sets flag 8. That plays 3D cue 0x1F = `Sailing_RampartCannonHit` (audio3dscripts row 31) and shows the impact effect. Balls near ships damage them (cue 0x1B/0x20). |
| NPC sieges | FUN_00467F90 (already in FINDINGS 24/24b) | Besieging warships also fire balls at the town (FUN_0045AC90 at the siege start). At the end: wealth -10%, garrison -25%, settlements change owner. |

### 1b. Player "shelling" on the sailing map: live, undocumented

`FUN_00471E00` reads keys through the KeyMap context "Sail" (0x6FECFC). The lookup string is "%s_%03X", e.g. `Sail_020`. Space is not mapped in [Sail] (shipped `keymap_enu.ini` and the user's `Documents\My Games\Sid Meier's Pirates!\KeyMap.ini`), so the raw code 0x20 reaches `case 0x20`:

* Requires: not paused (`0x85A164 & 4` clear), at sea (bit 0x80 clear), cooldown `0x8CA9BC` == 0 (then set to 15 frames), the nearest town (FUN_0045FCB0) closer than 6 by FUN_00405D90 (ship-to-town distance / 2000), and cannons > 0 (`0x869ACC`).
* Fires one ball from the flagship 5/6 of the way toward the target. A town with garrison < 5 is aimed at `0x85B170/4 + town*16`; a larger town at the town position `0x85BFF8/C + town*0x94`.
* Effects per shot: town alarm +5 (`0x85BF7E`), town wealth -1/40 (`0x860B7C`), and 1 in 3 the town's attitude offset `0x85BF7C` -1. The same offset is added to the nation's favour in the "batteries open fire / hostile" test in FUN_004054A0.
* No garrison loss, no capture, no text and no menu: it slowly makes the town poorer and angrier.
* Neither the manual/Prima guide, the readme nor the keymap mentions it. It looks like the kept core of a sea-bombardment idea.
* **Not confirmed in game.** A 1-minute test: sail next to a town and press Space. Expect a cannonball and the rampart-hit sound, and the town gets angrier.

### 1c. Cut: NPC mission "Bombard Indian village" (type 0x15) - NEW

* **Name:** FUN_0044CE60 (ship-mission label switch), `case 0x15` → "Bombard Indian village" (string 0x7042E8, ref 0x44CFC5). It sits next to the other mission labels (ultimatum, immigrants, sugar, war canoe, invasion...).
* **Resolution code is complete:** FUN_0044D2E0 `case 0x15` (strings 0x703798 / 0x703738, refs 0x44E4AF / 0x44E520):
  * The ship is stopped (result 0 or 3): "The Indians of @CITYNAME have been saved from attack. Your good deed will not go unrewarded." The village gets flag 0x400 (the same "reward due" flag the holy-relic and other good-deed results set).
  * The ship arrives (result 1) and its nation is European (< 4): "The @NATIONALITY have destroyed the village of @CITYNAME and founded a settlement in its place." The town becomes type 7 (settlement), owner = the ship's nation, wealth 100, people 2..9, soldiers 0..19.
* **Never created:** mission records are made only by FUN_0044D140, called directly (types 0x1E, 0x0C-0x0F, 0x28-0x2A) or through FUN_0044EB10 (5th argument = type). A disassembly of every FUN_0044EB10 call (0x40AB1F, 0x40AFED, 0x40B20E, 0x40B6CB, 0x40B9BF, 0x40BCD6, 0x40FA61, 0x44CA2C, 0x44CB13, 0x44CC07, 0x44CCFA, 0x460287, 0x46043C) gives types 3, 5, 6, 7, 8, 9, 0xA, 0xB and -1 (later set to 1/2). **0x15 is never pushed.**
* So: label + resolution text + effect code exist. Missing: a spawner (which nation sends which ship from where to which village), any tavern rumour or chief request text, and a bombardment visual (it would be the existing siege fire).
* The same check shows **0x14 "Transporting holy relic"** is also never spawned, although its resolution texts (relic arrived / lost at sea) exist. That is a cut delivery mission of the same family as the medicine man (type 4, already restored in 22b).
* Restoration would be simple: a monthly roll, like the `world_events` / `raids` sections, calling FUN_0044EB10(port, village, warship type, -1, 0x15). The siege fire is already there, so the ship can "bombard" on arrival.
* This is a world-simulation event, not a player minigame. The player's part is only to intercept the ship.

### 1d. Fort/bombard assets

| Asset | Status | Verdict |
|---|---|---|
| `fort_corner1.nif` (Pak2; node `Dummy_Fort_Pivot`, mesh "Fortress Corner"), texture `fortress2.dds` (walls with red gun carriages) | Used: sailing-map town fort (loader FUN_0046BAA0, ptr 0x860978) | Normal content. |
| `mapfortcorner1-4.dds` (64 px, four rotations of a star-fort corner icon) | Unreferenced anywhere (exe, nifs, text) | Probably an earlier 2D world-map fort sprite or an icon for the map's "Fortification" filter (`button_fortification.kfm` / `mapFrtFilter` is live). Art only. |
| `canon_battery001b.dds` (Pak3, 256 px: cannon barrel on a red wooden truck carriage) | Unreferenced | A "battery" (fort/deck) gun texture. Close to the live deck-gun texture `cannon_truck.dds` but with the barrel on the same sheet, so likely an earlier version of that texture. No model uses it. Weak link to a fort-battery idea; art only. |
| `cannonball splash 02.nif` / `03.nif`, `cannonball splas notes.txt` | Test scenes (02 is the early ship scene in FINDINGS 10) | Not fort related. The note only explains which textures the splash nifs use. |
| `pedia_landbattle_artillery.dds`, art_s/e/f/d | Land-battle artillery, already restored (FINDINGS 20/20b) | Land side, not sea bombardment. |
| Sounds | `Sailing_RampartCannonHit` (live, see 1a); `Sailing_ECannon` / `Carib_ECannon` (enemy cannon) | No fort-battle-only cue. |
| Strings: "mortar", "bombard" (except 1c), "siege", "shell" (only the KeyMap [Shell] = start-menu section), "cannonade", "battery" (only the two arrival texts) | none | - |

Not found anywhere: a 3D ship-vs-fort battle (ship battles have coastal terrain but no fort object), mortar/bomb-ketch ships, a "bombard" ship upgrade (the 8 [UPGRADE] entries plus the restored Boarding Platform are the whole set), or fort damage states.

---

## 2. Jail / lock-picking

### 2a. The final game's prison flow (all live)

Entry points to FUN_004517B0 (prison):

* Losing the tavern fight with the Captain of the Guard when wanted: "You are arrested and locked away in the @CITYNAME prison." (~0x40Fxxx, decomp line 4349).
* Failing the sneak into town: FUN_0048C160 returns 0 (FUN_004054A0 tail).
* Losing a town attack with fewer than 2 men left: "You are captured and locked away..." (FUN_004054A0).
* Losing a boarding against a European ship: you are jailed in that nation's nearest port (FUN_0046xxxx, decomp line 47548).

Inside FUN_004517B0:

1. **Jail scene:** FUN_00450CF0 loads `jail_scene.nif` (cell interior: wood, wall, chains, grate, light beams, misty skull), `jailed_pc.kfm` (fidget), `jailed_cam.kfm` and `jail_rat.kfm` (run in / idle / fidget / run out). FUN_00451270 shows it for a few seconds with `Generic_JailAmb` (2D audio row 64). It is a cut-scene, not interactive (Esc/Space/Enter skip it).
2. **Bribe:** "A greedy guard offers to let you escape in exchange for a bribe of @NUM gold pieces." Price = 1000 × bounty, at least 500. On Easy (difficulty 0) it is capped to your gold in hundreds.
3. **Lock pick (item roll):** if `(rand & 1) < item byte 0x869B2F` → "As soon as the guard falls asleep you pick the lock of your cell with your handy @PROP1/@PROP2." Item slot 0x869B2F: 1 = Lockpicking Kit (50%), 2 = Skeleton Key (100%). Then "Quietly avoiding the town guards, you attempt to sneak out of town!" → FUN_0048C160 sneak mode. If caught, back to the cell.
4. **Otherwise:** 3-5 months pass, "...you manage to pry loose the bars of your prison window" → choose to sneak out ("I'll try it") or stay. Staying (or failing) adds 6-11 more months: "The months pass even more slowly... your sentence is completed." You lose up to half the crew, keeping at least 40. Prison rags head texture `Player_head_%s_rags.dds`.
5. **Sneak-out mode:** FUN_0048C160 with the escape flag (`0x72608C`), using `pc_sneak_rags.kfm` (ref 0x48D45B) and the town-sneak sets `ts_<n>_*`. Every set contains the jail building `jail.nif` (loaded at 0x48C7CD, 0x48CB37, 0x48CEA5, 0x48D213) with ambience `Town_JailSneakAmb`. Endings: "You escape the clutches of your captors...", "You leave town.", or "The guards have been alerted! You are dragged off to prison."

The Ghidra "unreachable block" notes at 0x451BEB and 0x451C75 inside FUN_004517B0 were checked: both are only string-buffer frees, not hidden branches.

### 2b. Items and texts (all used)

* `text.ini` [PROP1]/[PROP2] Lockpicking Kit / Skeleton Key.
* `lock_picking_kit.nif` / `skeleton_key.nif` (~900 bytes, inventory display quads: LockpickingKit.dds / SkeletonKey.dds; loaded in the inventory code, decomp lines 20541/20683).
* Piratepedia `%Lockpicking Kit` / `%Skeleton Key` (pictures `pedia_inventory_LockpickingKit.dds` / `...SkeletonKey.dds`) and `%Prison` (`pedia_jail.dds`).
* `unref_assets.txt` lists `pedia_jail.dds` and `pedia_inventory_lockpickingkit.dds` only because the scan did not read the UTF-16 opedia file. They are used.

### 2c. Leftovers and rule changes

| Item | Status | Verdict |
|---|---|---|
| `jail_shadow map.dds` (Pak0) and `jail_shadow map2.dds` (Pak7), 1024 px | Unreferenced | High-res lightmaps of the town-sneak jail **building**: the same layout as the live 256 px `ts_e_jail_light.dds`. Earlier art, not a minigame. |
| `jail_01_bump.dds` (512 px normal map of a stone building with barred windows), `jail_ground.dds`, `jail_ground_bump.dds` | Unreferenced | Earlier names of `ts_e_jail_NORM` / `ts_e_jail_grnd(_bump)`. Superseded art for the same building. |
| Manual vs readme | readme_body_ENG.htm line ~294 | Readme: "The manual incorrectly states that, after losing a land battle, you can be captured and will be forced to spend six months imprisoned... You will never be placed in jail after an unsuccessful land battle". The Prima guide (p.116) also lists jail as a land-battle loss. The shipped code still jails you if a lost town attack leaves fewer than 2 men (FUN_004054A0, `if (iVar6 < 2)`). So the rule was cut down to a corner case, not removed. |
| Prima guide wording | p.~120 "ESCAPING JAIL" | Describes a monthly chance to escape, with lock-pick items raising the odds in the first month. The shipped code has one bribe offer, one item roll and one window-bars chance after 3-5 months. This is a simplification, not a lost minigame. |

Searched and not found: lock/tumbler/keyhole UI textures, a cell-door model or animation (`jail_scene.nif` has a grate but no door controller), pick/unlock/escape-attempt sounds, a guard-in-cell model, "bribe the guard" with items, prisoner-rescue (freeing crew from a jail). The only rescue content is relatives held in shacks and the governor's daughter.

---

## Conclusions for the user

1. **Bombarding:**
   * The live, undocumented Space-to-shell feature (1b) is the in-game remnant.
   * The cut "Bombard Indian village" NPC mission (1c) is fully written apart from its spawner. It could be restored like the medicine man.
   * Art leftovers are minor: `mapfortcorner1-4.dds`, `canon_battery001b.dds`.
   * There is no evidence of a fort-battle minigame like the 1987 game's.
2. **Lock-picking:**
   * There was never an interactive lock-pick screen in this build. The lock-pick items feed a dice roll in a text event, and the "minigame" part of escaping is the sneak-out-of-town mode, which is live.
   * Only the old jail-building textures and the scaled-back land-battle-jail rule are leftovers.
