# Porting the Director's Cut to Pirates64 — feasibility (2026-12-11, research only)

## What Pirates64 is
- Release: github.com/Pannoniae/pirates64 1.0 (2026-12-07), `Pirates64.7z` (26 MB), unpacked next to an existing
  install, runs `pirates64.exe`; the original exe keeps working and saves load in both.
- Source: github.com/Pannoniae/pirates (C++, ~520 MB repo, active: last push 2026-12-10). The game's 2,895 own
  functions decompiled to C++, each tied to its original address by `checks/claims/*.tsv`; rebuilt as native x64 on
  Gamebryo 1.2.2 (built from source) + DXVK (needs Vulkan 1.4). Widescreen, alt-tab, WASD/controllers, bug fixes,
  uncapped frame rate, optional "Challenge Pack" settings, `changelog.txt` lists every difference.
- Same base as ours: the GOG exe v1.0.2 (2007-02-16), so every address in our patch scripts maps to a named function
  through their claims table.

## What our mod consists of
- `patch_venice_tables.py`: 50 sections, 157 patch sites (Venice as 8th power, diplomacy/relations, settlements and
  leaders, Bermuda, Carrack, boarding platform, world events, raids, inland towns, barmaid news, AI routing, ...).
- Other scripts: `patch_venice.py`, `patch_jesuit_mailrunner.py`, `patch_indian_town_crash.py`, `patch_bounds.py`;
  `patch_borderless.py` / `patch_pillarbox.py` / `patch_widescreen.py` are not needed (Pirates64 does widescreen and
  windowing itself).
- Assets: Pak9.FPK + loose Venetian governor voice files. Pirates64's `AssetIndex.cpp` mounts every `*.FPK` in the
  Assets folder, so Pak9 works there unchanged.
- Steam loader (version.dll): not needed; Pirates64 runs from the GOG/Steam/CD data directly.

## How a port would work
- Each patch section becomes a source change in the matching C++ function (found via `checks/claims`), written as
  ordinary code instead of asm caves: e.g. the 44 -> 45 town loops, `is_major()`, the barmaid hook, the raid system
  in the monthly world-event function. Our FINDINGS.md already names the original function and address for each.
- New global state (.pmod tables: Venice ship names, label tables, fp_age, told-bitmap, ...) becomes normal globals.
- Data layout: Pirates64 keeps the original structures (saves are compatible), so our field offsets (+0x2E, +0x58
  flags, town array fields, world-event table) translate to their struct members.
- Best kept as a fork/branch with each feature behind its own switch, in the style of their "Gameplay Fixes" options,
  so it can follow upstream changes (the project changes daily).

## Effort and risks
- Large but mechanical: roughly the size of the original mod work, minus the reverse engineering (already done) and
  minus all asm/cave plumbing. Biggest pieces: Venice (tables, 8-owner diplomacy, UI), raids/world events, town
  limit changes.
- Risks: upstream moving fast (merge conflicts); their gate compares functions with the original - our changes are
  intentional differences and must be marked as such (their changelog/claims conventions); 64-bit pointer sizes where
  our patches relied on 32-bit struct layouts (only where structs hold pointers).
- Build prerequisites here: Visual Studio 2022+ with the C++ desktop workload is NOT installed (only VS 2019 Build
  Tools; the 2022 folder is empty) - needs a ~6-10 GB install; Python 3.11+ (3.14 present), Git, 7-Zip (present),
  Vulkan runtime (present; the GPU driver must offer Vulkan 1.4). Disk: C: 64 GB free, D: full (15 GB) - clone + build
  on C:.
