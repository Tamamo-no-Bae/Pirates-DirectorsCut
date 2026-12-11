Title: Vanilla bugs found while porting a mod onto the decompile

While porting a mod (the "Director's Cut", an exe-patch mod for the 2004 game) onto this decompile, I ran into a few bugs in the original game. Fixes are sketched below in the repo's `PIRATES_BUGFIX` / fix-option style. Addresses are for the original exe.

### 1. Stack overflow when a major town is owned by the Indians or the Jesuits

`SpawnDeliveryMissionsNearPlayer` (FUN_004600D0, game/MonthlyUpdate.cpp) counts major towns per owner into `int citiesPerNation[NAT_Pirate + 1]`, so the array has 5 entries. It is indexed by `g_cityStats[i].nation`.

- **Indian town:** writes `[5]`, which in the original exe is the function's return address. Each such town adds 1 to it, so the function returns mid-instruction (to 0x468130) and the game crashes about 20 s after loading.
- **Jesuit town:** writes `[6]`, which silently corrupts a caller's stack slot.
- **Later read:** `citiesPerNation[city.nation] > 2` is also out of bounds for those owners.

The unmodified game never gives the Indians or the Jesuits a major town, so this is latent there. It triggers as soon as an edited save or a mod gives them one. A fix is to size the array by `NATION_SLOTS` (8):

```cpp
#ifdef PIRATES_BUGFIX
    int citiesPerNation[NATION_SLOTS] = { 0 };
#else
    int citiesPerNation[NAT_Pirate + 1] = { 0 };
#endif
```

A related hazard in the same function: `PickNationAtWarWith` loops until it draws a nation at war with the owner. An owner at war with nobody would hang the game. The vanilla owners always have an enemy (the Pirates), so this only matters for new owners. A bounded loop that falls back to `NAT_Pirate` avoids it.

### 2. The Shrunken Head / Carved Shaman Stick does nothing

In `OnNewMonth`'s offer refresh (0x460D50), the Indian artifact's odds are applied to town type 1 (`CT_EnglishCity`) instead of 5 (`CT_IndianVillage`). The Golden Cross / Sacred Relic correctly uses type 6. So the Indian item never brings the chief's offer back sooner, which is its only effect.

This one is already handled by `FIX_ArtifactVillages`; I'm listing it as an independent confirmation from the disassembly.

### 3. A Jesuit abbot with nothing to offer shows no window at all

In `SpeakToAbbot` (FUN_0040B340), two paths end the visit without any message, so the visit looks like it stalled:

- the mission's own errand is still under way (`escortOrAttackMission != 0`, 0x40B5A0);
- the refugee offer finds no colony in reach (`ListNearbyColonies` returns 0, 0x40B8DD).

A fix is to show a line in both cases through the leader box, as the other "nothing new" replies do. For example: "'Peace be with you, my son. The brothers have no tasks for you at the moment, but the Lord's work never ends.'"

### 4. Status screen: a Letter of Marque row never shows a bounty

On the Personal Status page (`ShowCareerScreen`, 0x440E4A), the reward text for rank 1 (Letter of Marque) is fixed. A nation that gave you a letter and is now hostile (favour < 0) shows "Letter of Marque" without its "N,000 gold reward". The other rows do show the bounty. This is cosmetic.

---
These were found while porting; the fixes are in a local branch, not tested in-game yet.
