# Sid Meier's Pirates: Director's Cut

A mod for **Sid Meier's Pirates! (2004)**, GOG and Steam versions (v1.0.2). It restores cut content and turns
the Caribbean into a world of eight powers.

**Download:** [Releases](https://github.com/Tamamo-no-Bae/Pirates-DirectorsCut/releases). Unpack the zip into the
game folder and run `DirectorsCut\Install.bat`. The readme in the zip has the details. No game exe is distributed:
the installer patches your own GOG exe, with a backup, or on Steam loads the mod in memory without touching the exe.

**Pirates64 version:** the same mod ported onto [Pirates64](https://github.com/Pannoniae/pirates), the 64-bit
decompile of the game, lives in the fork [Tamamo-no-Bae/pirates](https://github.com/Tamamo-no-Bae/pirates)
(branch `directors-cut`), with its own releases.

## What it adds

- **Venice** as an eighth nation, with towns, governors, diplomacy, ranks, its own town music and its own ship,
  the Carrack. **Bermuda** becomes a new major town.
- **Indians, Jesuits and Pirates as full powers.** They have large towns with menus and ranks, a new Indian port,
  Jesuit Mail Runners, and side missions for all eight owners.
- **Restored cut content:**
  - land-battle artillery, Indian allies and each nation's own armies;
  - the Boarding Platform ship upgrade;
  - world events: plague with a medicine-man escort, the silver train, gold strikes;
  - settlement sieges and famous-pirate raids;
  - waterfalls and rare flocks.
- **Villains:** a pool of evil foreigners and kidnapper variants.
- **Fixes:**
  - the crash in Indian-owned major towns;
  - the Shrunken Head and Golden Cross;
  - a borderless 4:3 window;
  - many smaller fixes.

## This repository

The tools and research behind the patch. It contains no game files. To use the tools you need your own copy of
the game and the decompiled or extracted data they read, which stays local.

- `tools/patch_*.py`: the exe patches. Most are assembly caves built with Keystone.
  `tools/build_exe.py --install` builds the patched exe.
- `tools/build_*.py`, `nif*.py`, `fpk*.py`: asset builders for the Carrack, Venice and Pak9.FPK.
- `tools/make_release.py`: packs the patch zip. `make_steam_patch.py` and `steam_loader/` make the Steam
  in-memory loader. `make_p64_release.py` packs the Pirates64 zips.
- `FINDINGS.md` and `research/`: reverse-engineering notes, audits and the Pirates64 port status.

Tools: MIT licence. Sid Meier's Pirates! belongs to its rights holders.
The Venetian town theme comes from "Uncharted Waters Online".
