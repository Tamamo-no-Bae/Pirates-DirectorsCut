Sid Meier's Pirates: Director's Cut for Pirates64 - TEST BUILD 2026-12-11

The Director's Cut mod rebuilt into Pirates64 (the 64-bit rebuild of Sid Meier's Pirates! from
github.com/Pannoniae/pirates, base cf50b1a). This is separate from the Director's Cut patch for the
original Pirates!.exe; you can have both in the same folder.

Install
  Unpack the whole archive into your Pirates! folder (the one with Pirates!.exe and Assets).
  Run pirates64.exe. Nothing of the original game is replaced: the Assets files below are new files
  (the same ones the Director's Cut patch for the original exe installs).
  Pirates64 needs a graphics driver with Vulkan support (see pirates64_readme.txt).

What it adds (Config.ini, group [DirectorsCut], 1 = on, all on by default)
  ShipRoutes        AI ships rescued from bad routes, docking at unreachable ports
  FamousPirates     famous pirates sail home, raid, hunt; defeating one is never a hostile act
  WorldEvents       plague and the Indian medicine man, the Silver Train, gold strikes, inland town events
  Raids             yearly announced raids on minor towns; every nation keeps at least one town
  TavernNews        bartender and barmaid tell the latest important news
  VillageBombard    the cut "bombard the Indian village" mission, and its reverse
  AllOwners         Pirates, Indians and Jesuits invade, own large towns, grant ranks, send errands
  Venice            Venice as an eighth nation
  BoardingPlatform  the cut ninth ship upgrade
  Waterfalls        the cut waterfall landmark
  LandBattles       each nation's own troops, artillery, Indian allies
  Bermuda           Bermuda as a major pirate town (new careers)
  Carrack           Venice's ship
  VillainPools      rotating evil foreigners and kidnappers

Saves
  Careers started with the original or plain Pirates64 load; Bermuda only appears in new careers.

Changes in 2026-12-20
  - Brought up to date with Pirates64 1.3.1 and the fixes after it (full list: pirates64_changelog.txt). Highlights:
    - Antialiasing, 4x by default, and optional supersampling (Options, Video Settings).
    - Barbados can be landed on; Cartagena, Santa Catalina and St. Eustatius ask whether to enter port or land a party.
    - Fixed the ballroom glitching on the beat, the jerky camera in tavern duels, a hang when switching away as a
      tavern duel starts, and several voice lines and animations that never played.
    - The spyglass works with a controller.
  - Gulls and dolphins stay rare in the Director's Cut, but are drawn larger. Options, Gameplay Fixes turns them off.
  - Updating from an older build: unpack everything, not only the exe (mss64.dll changed too).

Changes in 2026-12-13
  - Crash fixed: asking a bartender for news could crash the game while raiders were gathering against a nearby
    town (the planned raid was taken for a delivery mission; GitHub issue #1).

Changes in 2026-12-12
  - Venice has its own small flag on the map, ship routes, the battle title and the log (it showed crossed swords).
  - Boarding with two pistols and the Boarding Platform on the deck with stairs: the fight now starts below the
    stairs (the enemy captain no longer floats over the stairwell).

Status
  Lightly tested in-game: please report anything odd.

