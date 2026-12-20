# Director's Cut -> Pirates64 port status

Status 2026-12-11: every section ported, builds clean, not tested in-game. Extra: abbot no-window fix + Letter of Marque bounty (PIRATES_BUGFIX), Venice map-label colour.
Source: Pirates64/ (clone of Pannoniae/pirates @ 3f723c5, branch `directors-cut`; published at github.com/Tamamo-no-Bae/pirates). Inland events, fam_heal (RebuildTopPirateShips), ty_fix (FixMinorTownTypes), raid_win (DcRaidWins) are in dc/DcWorld.cpp.
Other patch scripts: patch_indian_town_crash.py superseded by the PIRATES_BUGFIX citiesPerNation fix.
Build: `python build.py --dev` (VS 2022 Build Tools) -> build/msbuild/x64/Release/pirates64.exe; game data copy in Claude_Work/Pirates/Pirates64_data (has Pak9).
Pattern: `#ifdef PIRATES_DC` (defined in pirates.vcxproj next to PIRATES_MODERN) + `IsDcEnabled(DC_xxx)` (src/game/GameGlobals.h), keys in Config.ini [DirectorsCut] (src/platform/WinMain.cpp, all on by default).
Function map: research/p64/patched_functions.tsv (our changed exe ranges -> their C++ symbols, via checks/claims).

| Section (patch_venice_tables.py) | Status | Pirates64 location |
|---|---|---|
| fog | ported - DC_Venice: TownInterior.cpp TAVERN_TABLE_NATION -> DcSceneTableNation (Venice = Spain, 5/6 = pirate entries) | |
| light | ported - same as fog (Pirates64 keeps one tavern table per nation; no separate light table) | |
| ambient | ported - same as fog | |
| gov_study | ported - TownInterior.cpp study switch DcVeniceAsSpain | |
| tavern | ported - TownInterior.cpp tavern switch DcTavernNation (Venice Spanish, large Indian towns pirate tavern) | |
| ballroom | ported - dance/Dance.cpp DcVeniceAsSpain | |
| room_style | ported - TownInterior.cpp study camera DcVeniceAsSpain | |
| char_owner | ported - CrewModels.cpp: Venice skips the clamp, DcNationLetter for every "sefd"/"sefdp"/"SEFD" lookup, DcCreateVenetianGovernor (gov_f + gov_ven.dds) | |
| music | ported - DcTownMusicVariant (15/16/17) in TownSounds.cpp PickTownMusicVariant, MapCells.cpp sailing music, SailingRender.cpp ambience bound 18 | |
| gov_gate | ported - Governor.cpp SpeakToLeader Venice gate; TownMenu.cpp VisitShipwright gate (Venice, large Indian/Jesuit towns) | |
| venice_wars | ported - GameState.cpp InitializeGameData: Venice at war with Spain | |
| favor | ported - DcFavorForOwners (GameState.cpp) called from ApplyAttackDiplomacy (GameState.h) and AdjustFavorAfterAttack; notorious pirates not hostile (CityQueries.cpp, DC_FamousPirates) | |
| gov_install | ported - GameState.cpp ApproachTown: 8-owner governor menu, Venice keeps the crown type | |
| status_ranks | ported - ui/CareerScreen.cpp DrawDcRanks (8 compact rows, regions 120..199, hover right of badges) | |
| diplomacy | ported - DcDiplomacyEvent (MonthlyUpdate.cpp), DcPickEnemy (PickNationAtWarWith, governor/mayor hunters), governor war/treaty lists 8 owners + DcEnemyTitle | |
| settlements | ported - DcLeaderErrand/DcLeaderErrandAnswer (chief/abbot/captain "nothing new" branches); raid target lists with Venice + drop farthest (TownLeaders.cpp ListNearbyColonies). Pirate errand text fixed in both versions | |
| leader_gov | ported - DcLeaderGrants in SpeakToPirateCaptain/SpeakToAbbot/SpeakToIndianChief | |
| ind_port_map | ported - MapCells.cpp DcMapTownType + DcTownFlagCode (flags by owner, "inp") | |
| ind_models | ported - DcLoadTownModels (WorldLocations.cpp LoadLocationModels), g_cityModels[8] | |
| shipwright_ij | ported - TownMenu.cpp large Indian (governor order) / Jesuit (talk, trade, shipwright) menus | |
| ind_town2 | ported - tavern via DcTavernNation, merchant from the town economy (DcIsLargeOwnerTown), flags "inp" | |
| relations | ported - ui/LogScreen.cpp 8-owner panel (28 pairs, 2 x 14 half-size rows, regions 0x400+) | |
| settle2 | ported - WorldLocations.cpp: DcRandomSettlementNation (1 in 7 Venice), DcSettlementNation (min 3), DcTakeVenetianName (20 names) | |
| bermuda | ported - DC_Bermuda: DcSetUpBermuda/DcNameBermuda/DcHasBermuda (DcWorld.cpp), MAJOR_CITIES = DcMajorCityCount() at the 2004 raised sites (63 sites), hideout battle 46 (LandingParty.cpp, LandBattleScene.cpp), ReturnToMapAtCity 2-cell ring, captain reach 260 | |
| carrack | ported (subagent) - DC_Carrack: dc/DcShips.h/.cpp (DcShipKind/DcSharedShipKind/DcShipTier/DcKeepShipKind), g_shipTypes[28], polar row 9, model slot 9; battle sizes use grade 1 (2004 fixed to match) | |
| ven_shipnames | ported - DcShipName (DcVenice.cpp, generated DcShipNames.inc): Venice groups 0-2, Indians 3-5 (Mayan/Aztec) | |
| evil_pool | ported (subagent) - DC_VillainPools: dc/DcVillains.h/.cpp, identity in g_missions[m].issuingCity; labels/log per villain | |
| mz_pool | ported (subagent) - DC_VillainPools (kidnapper variants, focus = nearest / dialog / battle / tavern) | |
| fixes_b | ported - Venetian uniform (DcVenetianDress), daughters "v", flock defaults (WinMain.cpp), Bermuda map click (MAJOR_CITIES); shipwright %28 with the Carrack | |
| land_armies | ported - DC_LandBattles: LandBattleScene.cpp LAND_ARMY_MODEL letters, DcFinishLandArmies (artillery, Indian allies) | |
| items_favor | ported - DcArtifactFavor (Tavern.cpp x2, TownLeaders.cpp daughter); the offer-type bug is Pirates64 FIX_ArtifactVillages | |
| world_events | ported - DC_WorldEvents: DcWorld.cpp (plague+grace, Silver train, gold), MonthlyUpdate.cpp delivery loop, GameState.cpp silver sack bonus, Missions.cpp plague rumour -> DcSendMedicineMan | |
| haven_captain | ported - PirateCaptainEncounter.cpp pirate_haven_captain.kfm in large Pirate towns | |
| medicine_man | ported - DC_WorldEvents: TownLeaders.cpp SpeakToIndianChief escort offer, Missions.cpp escorted arrival favour | |
| chief_lostcity | ported - DcGiveLeaderLostCity (with leader_gov) | |
| raids | ported - DC_Raids/DC_FamousPirates: dc/DcWorld.cpp (MinorTownRaids, Raids, RaidArrives, DcEndRaid), MoveShip.cpp siege/arrival captures, Missions.cpp invasion last-town | |
| last_town | ported - DcTownCount/DcCaptureAllowed (DcWorld.cpp), hooks in MoveShip.cpp + Missions.cpp | |
| bermuda_gaps | ported - economy/land sums/random picks via MAJOR_CITIES; world-map labels: MAP_LABEL reset values past the 44-entry tables (maplabel.dta layout kept) | |
| bp_button | ported - Shipwright.cpp GetUpgradeButtonModel | |
| cap_type_lm | ported - Missions.cpp invasion capture keeps Venice crown type; LoM + bounty in DrawDcRanks | |
| venice_uniform_tavern_news | ported - tavern news DcTavern.cpp; Venetian uniform DcVenetianDress (BeginTownScene, RedressTownScenePlayer) | |
| warnings_haven | ported - log texts EventLog.cpp (0x16-0x1D), plague grace; haven absence DcTopPirateAway in TownLeaders.cpp + TownMenu.cpp | |
| haven_raid_hunters | ported - DC_FamousPirates: TownLeaders.cpp SpeakToPirateCaptain | |
| route_fail_relocate | ported - DC_ShipRoutes: sailing/MoveShip.cpp DcRescueRoute, ShipNavigation.cpp g_dcSearchSlack | |
| famous_no_target_home | ported - DC_FamousPirates: MoveShip.cpp privateer prey branch | |
| barmaid_news | ported - DC_TavernNews: DcBarmaidNews (DcTavern.cpp), Tavern.cpp barmaid | |
| upgrade_mod9_tavern | ported - TownGossip.cpp GossipUpgradeOfferedIn % DcUpgradeKinds() | |
| boarding_platform | ported - DC_BoardingPlatform: icons [9] (GameModels.cpp), offers (TownMenu/MapScreen/TownGossip), duel crew -5% + one step (BattleCannon/ShipBattleCore/Duel.cpp) | |
| waterfall | ported - DC_Waterfalls: FleetAndLandmarks.cpp DrawMapCellFeatures, model loaded in WorldLocations.cpp | |
| missions | ported - DC_AllOwners: MonthlyUpdate.cpp SpawnDeliveryMissionsNearPlayer (invasions by/of all owners, DcInvasionShip incl. Indian frigate rule, own supply ships); citiesPerNation overflow fixed under PIRATES_BUGFIX (also a Pirates64 upstream bug) | |
| village_bombard | ported - DC_VillageBombard: dc/DcMissions.cpp, TownLeaders.cpp mayor/chief offers, Missions.cpp outcome + label | |

Other patch scripts: patch_venice.py (Venice base) ported (DcVenice.cpp: text Txtv.INI, "ven" codes, letters, governor, music, slot-7 models); patch_jesuit_mailrunner.py ported (ShipSpawn.cpp NAT_Jesuit case); patch_indian_town_crash.py superseded (PIRATES_BUGFIX citiesPerNation[8]); patch_bounds.py ported (MonthlyUpdate.cpp bounds constants). Not needed: patch_borderless/pillarbox/widescreen (Pirates64 has its own).

## Regression audit (2026-12-11, after the user's Florida Keys canoe)
- Fixed: large-town supply source searched every town (town chose itself; canoe docked outside its own port) -> DcNearestOwnMinorTown (minor towns only, as the 2004 fee0); spawn guard fromCity != target; monthly EndSelfBoundShips (docked, start == destination) for ships already stuck.
- Fixed: tavern rumour supply ships (Missions.cpp immigrants/troops/governor) got DcOwnerSupply (2004 tavern sites 0x44CA2C/0x44CB13/0x44CC07); monthly supply ships fly the target's flag for every owner (2004 ms_r); a failed medicine-man spawn no longer blocks the village (-1 stored).
- Kept on purpose (user's rules, differ from the 2004 code): famous-pirate havens never captured on raid arrival; errands never sent to the Pirates; plague pick over MAJOR_CITIES.
- Not audited (new features, no 2004 bug history to regress): Venice UI/scenes, Bermuda, Carrack, villain pools, land armies, boarding platform, waterfall.

## Upstream merge 1.3.1+ (2026-12-20)
- Merged into directors-cut and pushed (20f930a = fa7559c + upstream cf50b1a, 109 commits). Not in a release yet.
- Windows does not rebuild a stale engine: after a change to third_party/gamebryo-1.2.2/port.patch move build/gamebryo away, then build.py --dev. The 1.2.4 engine is kept in build/gamebryo_1.2.4 (needed to rebuild directors-cut).
- mss64.dll changed: an install needs the new DLL with the exe.
- The release packer and both p64 readmes use cf50b1a as the base commit now.
- tools/p64_smoke.py: headless scripted runs (hidden window, own run folder and saves, screenshots). Scripts must start ~12 s in; `cmd` runs console commands, `p` unpauses a loaded game. The console knows no Venice/Indian/Jesuit nation names.
