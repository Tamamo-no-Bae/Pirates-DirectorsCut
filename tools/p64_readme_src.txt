Sid Meier's Pirates: Director's Cut - Pirates64 source (2026-12-11)

The Director's Cut mod ported onto the Pirates64 decompile (github.com/Pannoniae/pirates), base commit cf50b1a.
Lightly tested in-game.

Contents
  pirates64/                  the source tree with the Director's Cut changes (everything under #ifdef PIRATES_DC;
                              new code in src/dc/). Left out: third_party/ and dist/ (1.8 GB of SDKs and prebuilt
                              binaries, identical to upstream) and the IDA database.
  DirectorsCut.patch          the same changes as one patch against cf50b1a (git apply).

Build
  Either clone Pannoniae/pirates, check out cf50b1a and `git apply DirectorsCut.patch`, or copy third_party/ from
  such a checkout into pirates64/. Then copy pirates.user.props.example to pirates.user.props, point it at your game
  data, and run `python build.py --dev` (Visual Studio 2022 / Build Tools).

Game data
  Needs your own copy of the game plus the Director's Cut Pak9.FPK and town music/voice files (from the
  Director's Cut release zip) in the Assets folder.

Switches
  Config.ini [DirectorsCut], all on by default: ShipRoutes, FamousPirates, WorldEvents, Raids, TavernNews,
  VillageBombard, AllOwners, Venice, BoardingPlatform, Waterfalls, LandBattles, Bermuda, Carrack, VillainPools.
