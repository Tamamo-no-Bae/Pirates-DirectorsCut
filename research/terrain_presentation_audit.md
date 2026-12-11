# Eastward world extension: terrain and presentation audit (2026-12-08, research only)

Goal: widen the sailing world east (Atlantic + Iberia / North Africa / Italy), x from ~1848 to ~3500 world units.
Sources: decomp/all.c (line numbers below), orig/Pirates.exe (capstone/numpy scans), Pak files via tools/nifview.py.
Nothing was modified.

Classification: **AUTO** = works automatically, **CONST** = constant change, **ART** = new art needed, **LOGIC** = logic work.

---

## 0. Units and geography (needed for every decision below)

| unit | relation |
|---|---|
| world unit (render_worldmap.py, landscape.ini XPos/YPos) | base unit |
| landscape/engine unit | world x 250 (FLandscape ctor scale 25 x 0.01 x 1000, see 1.3) |
| ship position (0x814304/0x814308) | world x 250 000 |
| cityloc.dta | ship pos / 1000 = world x 250 |
| nav cell (piratemap grid) | 1000 landscape units = **4 world units** |

Fit from cityloc (Havana, Barbados, St. Augustine, Cartagena, Vera Cruz, Trinidad, San Juan): the world is a
near-equirectangular projection at **~43 world units per degree** (lon and lat), so 1 world unit is about 2.4-2.6 km.
- lon = -82.37 + (x - 792) / 43, so x = 0 is about 100.8 W and x = 1848 is about 57.8 W.
- lat = 23.13 + (y - 737) / 42.8, so y = 0 is about 5.9 N and **y = 1172 (grid top) is about 33.3 N**.

At native scale, Cape St Vincent would sit at x ~3950, Italy's heel (18.5 E) at x ~5130 and Venice at x ~4860.
- Gibraltar (36 N) would be at y ~1280 and Venice (45.4 N) at y ~1680, i.e. **north of the current grid**.

Consequences:
- The ocean has to be compressed (for example ~48 degrees of longitude into ~800-900 units).
- Europe needs its own mapping, either a smaller scale or a latitude shift, to fit in y <= 1172.
- Keeping y <= 1172 (293 cells) is **strongly recommended**. Section 3 explains why growing x is cheap and growing y is not.

Integer limits: positions are int32 at world x 250 000, so the hard limit is 8589 world units.
- Code that adds two positions (midpoints, e.g. FUN_00444e10 / FUN_004451f0 sea-chart centring) overflows above **4294**.
- 3500 is safe; do not go past ~4200.

---

## 1. landscape.ini / landscapehills.ini and the 3D terrain engine

### 1.1 Format (Pak1 landscape.ini, 41 306 bytes; worldmap/landscape.ini is a copy)
- **[Global]**
  - WaterLevel = 127, StraddleHeight, ShadowMaps, ShadowResolution, FadingEnabled, SurfEnabled.
  - NumCausticImages = 32, CausticImages = Caust%02d.dds.
  - NAV/LB/LP TextureScaling = 2.0 / 1.0 / 0.5.
- **[Canopy]**: CanopyPoolSize, CanopyModel = canopyFINAL_4x.nif, CanopyDimX/Y 800, CanopyScale 3.
- **[NavLights]**: ambient and directional colours, tilt and rotate. These are global with no position dependence.
- **[TerrainPaging]**: radii in landscape units, i.e. relative to the camera.
  - Recalc_RADIUS 200
  - StreamCell 25000, CreateCell 35000, UnstreamCell 40000
  - StreamMap 45000, UnstreamMap 50000 (= 100..200 world units)
- **[TerrainN]**, N = 0..57 (**58 tiles**). Each has:
  - Image files: Heightmap `<n>_H.bmp`, Terrainmap `<n>_T.bmp`, Normalmap `<n>_N.tga`, Blendmap `<n>_B.tga`, Shadowmap `<n>_L.bmp`, Canopymap `<n>_C.bmp`.
  - Models and data: Surfmodel `<n>_S.nif`, Surflines `<n>_S.dat`, Shoalsmodel `<n>_Shoals.nif`, Treemodel `<n>_Trees.nif`, Causticmodel `<n>_Caustics.nif`.
  - Cells: CellWidth/CellHeight = 64.
  - Placement: XYScale (world units per pixel), ZScale (~2.0), XPos/YPos (**north-west corner**, y = north), ZPos.
  - Texture and fade: TextureOffX/Y, FadeStart 120, FadeEnd 100, TextureScale (2 or 4), LBTextureScale 8, LPTextureScale 16.
- Files that actually exist per tile (fpklist):
  - `_h.bmp`, `_t.bmp`, `_n.tga`, `_b.tga` and `_b.tga.bhi`.
  - `_s.nif`, `_s.dat`, `_trees.nif`, `_caustics.nif`; `_shoals.nif` is optional (Bermuda has none).
  - Canopy maps `_cc.bmp` / `_ch.bmp` / `_cs.bmp` (colour/height/shadow, ~1/6 of the heightmap size).
  - `_L.bmp` and the plain `_C.bmp` do **not** exist. The canopy loader derives the cc/ch/cs names; shadows are off.
- **landscapehills.ini**: [Texture0..11] TextureMap + TextureID.
  - 1-5 ocean1..5.dds
  - 16 grasspatch, 17 grassbeach, 48 sand, 49 sandwet, 64 grasspatch, 32 rock, 33 rockforest
  - The loader allows up to [Texture255]; the ID indexes the 0x8EA110 array.
- Tile scales in use:
  - Coastal1..10 (mainland coasts): 1.128 units/px, TextureScale 4. Largest: Coastal1 301x363 px (340x410 units), Coastal4 164x476.
  - Cuba 1.10, Haiti 1.12.
  - Islands 0.085-0.62 units/px (Bermuda 101x88 px at 0.203).
  - The tile list and stats came from a one-off scratch script; render_worldmap.py repeats the parsing.

### 1.2 Loader and limits
| item | where | note | class |
|---|---|---|---|
| Landscape object created | FUN_00428fd0 (all.c ~17503): `FUN_004e65a0(32000, 25, 1000, 1000, 10, 1, 1)` -> DAT_0072CD78 | scale 0.25: +0x20/+0x24 = 250 (x/y), +0x28 = 2.5 (z), +0x2C = 0.25, +0x30/+0x34 = 1.0. +0x10/+0x14 = 32000 is not traced (probably a quadtree or view extent; it is not the world extent, which would be 462000) | AUTO |
| Landscape.ini load | FUN_004e6ac0 (all.c 136122): `assets\data\Landscape.ini`, [Global]/[Canopy]/[TerrainPaging] (FUN_004e80c0), textures (FUN_004e7db0), LB/LPTexture (FUN_004e7f00/7fe0) | tile arrays are allocated dynamically: count x 0x124 (runtime) + count x 0x2CC (ini record) | AUTO |
| **Tile count** | FUN_004e7a50 (0x4E7A50): counts [Terrain%d] while present, **max 100** | 58 used, so 42 free. Raise the `cmp ...,0x64` if more are needed (arrays are dynamic) | CONST (only past 100) |
| Per-tile keys | FUN_004e7a90 (H/T/N/B/L names, floats at +0x280..+0x2C8; the XY scale is multiplied by 250 and Z by 2.5) | **ZPos from the ini is ignored**: it is recomputed as (127.5 - WaterLevel) x 2.5 - ZScale x 2.5 x 127.5 (all.c ~136270). Height in world units = (h - 127.5) x ZScale / 100 | AUTO |
| Optional models | FUN_004e7c90: Surfmodel/Surflines/Treemodel/Causticmodel/Canopymap are loaded only if the key exists | omit keys for a simple tile | AUTO |
| Cell build | FUN_00511a00 (all.c ~171290): cells of CellWidth-1 px, `%s.BHI` read via FUN_0051a830 | .bhi = u32 "5" then records {u32 index, 5 texture-ID bytes}: the list of texture-ID combinations used by the blend map. It has to be generated with the tile (its derivation is not traced; copy the format) | ART/tool |
| Streaming | FLandscapeStreamController (all.c ~174670-174870) streams maps and cells by camera distance (TerrainPaging radii) | **no world-size constant**; more tiles stream automatically | AUTO |
| Camera clip / sky / ocean | FUN_00428fd0: FUN_00412840(1000, 30000) (near/far, engine units), camera start (10000, 10000, 3000), skydome006.nif (camera-relative), ocean object FUN_004e24b0/FUN_004e2970 (TOceanWater shader, FUN_004d48e0), fog FUN_004add70(1200) | all view-relative; open ocean is rendered where there is no tile (as around Bermuda) | AUTO |

So the 3D side needs **only new tiles (art)**. The open Atlantic needs no tiles at all: the ocean plane is drawn everywhere.
Tiles are needed only for coasts and islands:
- Iberia, Morocco/Algeria/Tunisia, Italy/Sicily/Sardinia/Corsica, the Balearics.
- Atlantic islands: Azores, Madeira, Canaries, Cape Verde (optional).

---

## 2. Heightmap / terrain-map formats and generating tiles from real data

### 2.1 Formats (checked on Bermuda, Cuba, Coastal4, Jamaica)
- **_H.bmp**: 8-bit palettised BMP, any size (47x49 .. 450x180 seen); **index = height**, the palette is irrelevant.
  - Water level 127; land is >= 127.
  - The sea floor is **flat beyond the shelf**: 80 (Cuba) or 93-94 (most tiles).
  - Shelf values are ~96-126; peaks saturate at 250-254 (Haiti 3 km, Jamaica 2.2 km and Cuba 2 km all reach ~251-254).
  - So the vertical mapping is compressed and exaggerated, roughly idx ~ 128 + elev_m / 12..16, clipped at 254. Calibrate it (see 2.2).
- **_T.bmp**: 8-bit palettised, same size, values are TextureIDs. Measured meaning (median height per id):

  | id | meaning (median height) |
  |---|---|
  | 0 | deep / no shelf texture (h 80-96) |
  | 3 | deeper shelf (~87-101) |
  | 2 | mid shelf (~104-117) |
  | 1 | shallowest water (~116-122) |
  | 4 | rare (Coastal8 only) |
  | 5 | unused |
  | 49 | wet sand (~122-126) |
  | 48 | beach (~129-137) |
  | 17 | grass beach (~131-142) |
  | 16 | grass (~138-145) |
  | 64 | grass under canopy / jungle (~144-146) |
  | 33 | rock-forest (~172-178) |
  | 32 | bare rock (~188-221) |

  Note: ocean ids are **not** ascending depth; 1 is the shallowest.
- **_N.tga**: RGB normal map, same size (z-dominant: B 236-255).
- **_B.tga**: RGBA blend weights, same size (up to 4 layer weights), plus the **.bhi** combination index (see 1.2).
- **_cc/_ch/_cs.bmp**: 8-bit L canopy colour/height/shadow at ~1/6 resolution. All 0 in cc means no trees (Bermuda).
- **_S.nif / _S.dat**: surf mesh and surf lines. The .dat is text, `line = x, y, ...` normalised 0..1 coordinates.
- **_Trees.nif, _Caustics.nif, _Shoals.nif**: NIF 10.x meshes (optional).

### 2.2 Generation pipeline (description only, nothing downloaded)
1. **Source**: a public-domain DEM covering land and bathymetry, e.g. NOAA ETOPO 2022 (15" or 30") or GEBCO (public domain, with attribution).
   - SRTM is land only and too fine; ETOPO is enough at ~1-2.5 km per tile pixel.
2. **Projection**: pick a piecewise mapping (lon, lat) -> (x, y) world:
   - The Caribbean keeps x = 792 + (lon + 82.37) x 43.
   - The Atlantic is compressed.
   - Europe uses its own scale and shifts to stay in y <= 1172 (or y is grown; see 3).
   - Resample the DEM to tile pixels at XYScale ~1.13 (the coastal-tile convention; islands finer, e.g. 0.2-0.4).
3. **Height**: idx = 127 + f(elev) for land (calibrate f by regressing existing tiles against ETOPO over Cuba/Hispaniola/Jamaica, ~12-16 m per step, saturating at 254).
   - For sea: idx = clip(126 + depth/k, 93, 126), flattening to 93-94 beyond the ~200 m shelf.
   - **Make sure the coastline crosses 127 exactly where wanted**: piratemap.dta and walkability depend only on h >= 127 (section 3).
4. **_T**:
   - Shelf bands 1/2/3 by depth, 0 beyond.
   - Beach 49/48 in the first pixels around the coast, 17/16 lowland.
   - 64 where forest is wanted, 33/32 by altitude and slope.
   - Optional new Mediterranean textures (dry scrub, olive) as new [TextureN] IDs in landscapehills.ini, e.g. 80/81, with a dds.
5. **_N** from the height gradient (with the ZScale/XYScale ratio). **_B** = blurred one-hot of _T into <= 4 weights per pixel, with the .bhi combo list emitted.
6. **Canopy**: _cc/_ch/_cs at 1/6 resolution from the forest mask (or all zero).
7. **Surf and caustics**: _S.dat polylines along the 127 contour (simple); _S.nif / _Caustics.nif / _Trees.nif can be omitted at first (drop the keys) and built later with the project's NIF tools (tools/nif.py, the carrack builder).
8. Append [Terrain58..] to landscape.ini (ship it in Pak9) and regenerate the nav data (section 3).

Effort: ~10-20 tiles for Iberia + Maghreb + Italy + islands at 1.13 units/px (each <= ~512 px).
- The first 4 files per tile can be scripted fully.
- Surf/trees/caustics are the slow part, but optional.

---

## 3. piratemap.dta rebuild (FUN_0046c8d0, all.c 54515-54590) and the nav grids

### 3.1 What the rebuild does
- `FUN_004f4b20("piratemap.dta")` fails only if the file is not found. The vanilla file lives in **Pak4** (plus piratemap8 in Pak1, piratemapz in Pak4), so **the rebuild never runs in a normal install**.
- When it runs, it loops x = 0..461 000 step 1000 (outer, ends when the mapz pointer reaches **0x8142F4**) and y = 0..0x47888 (293 000) step 1000.
  - `FUN_004e7060(landscape, x, y, 2)` (all.c 136352) samples a **3x3 grid per cell** (offsets 0, 2, 4 world units) against **every** tile whose rectangle contains the point.
  - A sample is land if the nearest heightmap byte is **>= 127** (0x713664 = 127.0); results are ORed across tiles.
  - It returns a bitmask; DAT_0078FFD8 (piratemap8) = mask byte, DAT_007B10A0 (piratemap) = land-sample count 0..9.
  - FUN_004e7510 / the tail of FUN_004e7060 give DAT_007D2168 (piratemapz, short per cell) = terrain height.
  - It then writes `assets/data/piratemap.dta`, `piratemap8.dta`, `piratemapz.dta` and a text dump `piratemap.txt` (0x1CE columns) to disk.
- **Inputs**: only landscape.ini tiles and the _H.bmp heightmaps (the tile maps are streamed in synchronously, with Sleep(10) polling). No other data.
- So **new tiles automatically produce correct land/water cells**, **but only inside the hard-coded 462 x 293 grid**: tiles east of x = 1848 are never sampled and become water.
- Practical route: compute the three .dta files offline with a Python replica of FUN_004e7060 (the same 3x3 sampling, nearest pixel, >= 127, OR over tiles) and ship them in Pak9.
  - The alternative is forcing the in-game rebuild once by renaming the lookup string in a test exe and collecting the files from assets/data.

### 3.2 Grids derived at runtime (AUTO once piratemap is right)
- FUN_004446c0 / FUN_00444620 (0x4446C0): **DAT_0072CD80 = distance to land 0..5**, flood fill from piratemap. Used by:
  - the pathfinder (open water = nav >= 2)
  - the sailing speed cap near land
  - dolphins and parrots (section 5)
- New game (FUN_0046c8d0 after the load):
  - town cells forced to land
  - DAT_0074DE48 bits: town cells, reefs (bit 2, reefs placed on nav-3 cells)
  - DAT_0076EF10: landmark/treasure ids, 0xFF = none
- AI pathfinder FUN_004750C0 floods through piratemap == 0 cells. It uses a work array of 0x10863 dwords (= 2 bytes x 462 x 293).

### 3.3 Hard-coded grid size (the real work for a wider world): **LOGIC + CONST**
- Layout: index = **x x 0x125 + y** (x-major, 293 cells per column). Growing x only appends columns, so the **stride stays 0x125**.
- Growing y (north) would change the stride: 244 `0x125` immediates (103 `imul r,r,0x125`) and 270 `0x124` / 57 `0x126`, partly as **pre-offset displacements** (e.g. DAT_007B0F7C = base - 0x124, DAT_007B11C4/C5/C6, 0x7D23B2). That is hard; **avoid it**.
- The six grids are static and contiguous in .bss (0x72CD80 .. 0x8142F4, ~0.95 MB). Each must be **relocated** to a new section (x up to ~875 cells: 256 375 bytes per byte grid, 512 750 for mapz):

  | grid | contents | x-ref count (dwords within the range +-0x200, approx.) |
  |---|---|---|
  | 0x72CD80 | nav distance | 1115, includes unrelated neighbours |
  | 0x74DE48 | object bits | 165 |
  | 0x76EF10 | landmarks | 119 |
  | 0x78FFD8 | piratemap8 | 111 |
  | 0x7B10A0 | piratemap | 266 |
  | 0x7D2168 | mapz | 3497, overlaps other globals after 0x8142F4 |

  Use a capstone displacement scan limited to [base - 0x130, base + size] per grid, the same method as the stats-table move in FINDINGS 16.
- Size constants:
  - `0x210c6` x16, `0x4218c` x6, `0x8431` x7, `0x10863` x2.
  - Loop end pointer `0x8142F4` (rebuild) and `0x20FA1` (FUN_004446c0 end).
  - **Save/load FUN_004014a0** (all.c 422-563) writes mapz, 0x76EF10, 0x74DE48 and piratemap into the save **and checks the sizes**, so the **save format changes** and old saves need a converter or a size-tolerant loader.
- Width constants:
  - `0x1ce` x34 (e.g. bounds FUN_00444620, FUN_00463cd0 50291, FUN_00474f10 59548, FUN_004750c0 59686/59745/59797; text dump 54585; random pick FUN_00491940 74924).
  - `0x1cd` x14 (FUN_00467f90 53404 cell bound).
  - `0x47888` x5.
  - `0x70cb0` x4 (sea chart; also a "large distance" seed in FUN_004612b0 49769, leave that one).
- **Do not blindly replace 0x1ce**:
  - FUN_00413710 (all.c 10380) uses `(0x1ce x k)/6` as a **max route distance** (77/154 cells) for launching town ships. It sets transatlantic traffic rules and needs a design decision.
  - FUN_00493440 76880 uses x x 0x1ce + y as a hash key (fine while y < 462).

---

## 4. Strategic map (sea chart), treasure / lost-city maps, other world maps

### 4.1 Sea chart ("Map" button)
- Pause-menu case 6 (FUN_004b21a0, all.c ~96930) -> **FUN_004461c0** (0x4461C0), zoom 2/4/6 (by FUN_00405d90 count).
- Art: **CaribbeanMap2.bmp 2048x1290, CaribbeanMap4.bmp 4096x2580, CaribbeanMap6.bmp 6144x3870** (8-bit palettised, Pak4/Pak2).
  - These are 1024x645 "map units" x zoom.
  - They are paged in 1024 x 0x286 (646)-row windows by FUN_004458d0 / FUN_00445d40 (0x4458D0 / 0x445D40). Width and height come from the BMP header (dynamic).
- **World -> map units: FUN_00444a90** (0x444A90), via helper FUN_0044a670(v, div, mul, add) = round(v/div x mul) + add:
  - map_x = x_cell1000 x 800 / **462000** + 100 (pushes at 0x444A93 `0x64`, 0x444A95 `0x320`, 0x444A9A `0x70cb0`).
  - map_y = (**293000** - y) x 640 / 293000 + 5 (0x444AB1 `5`, 0x444AB3 `0x280`, 0x444AB8/0x444ABD `0x47888`).
  - Screen = (map - scroll) x W x zoom / 1024 and (map - scroll) x (H - 40) x zoom / 646.
  - The parchment spans map x 0..1024, i.e. world -231..2134; the world grid occupies map x 100..900.
- Initial scroll (FUN_004461c0 ~34050): `(cx<<10)/(W x z) - 0x105 / 0x7F / 0x57` and `(cy x 0x286)/(...) - 0x96/0xD2/0x46/0x32`.
- **Pan clamps** (all.c 34874-34890 and 35178-35195): scroll_x 100 .. 0x400 - 0x400/zoom, scroll_y 1 .. 0x286 - 0x286/zoom.
- Pan step: arrows +-0x28 / 0x78 x, +-0x1B / 0x50 y; edge scroll by iVar10.
- Labels:
  - maplabel.dta (Pak5, 0x10A8 bytes, loaded at 0x871A98 by FUN_004460e0; default FUN_00446050) holds per-zoom x per-major-town (0x2C) label parameters (tables 0x872300/0x872510/0x872720/0x872930). They look like offsets relative to the town (not verified).
  - FUN_00444770 hides labels in fixed screen regions (UI overlap; screen coordinates, not world).
- What must change for a 3500-wide world:
  - (a) **ART**: three new parchment BMPs, plus their region names (Atlantic, Mediterranean) painted in. The east must be drawn anyway.
  - (b) **CONST** in FUN_00444a90: either keep the pixel scale (0.433 map px per world x) and widen the map to ~1700 map units (BMP widths ~3400/6800/10200), or keep 1024 and rescale to fit 3500 (the Caribbean gets ~half as wide; the y scale 640/293000 can stay).
  - (c) **CONST**: both pan-clamp pairs (`0x400` -> new width), the initial-scroll `<<10` / `0x105`-type offsets, and the page loader's 0x400 window/row math only if the window size changes (it can stay 1024 wide).
  - (d) The map aspect is **not square** in vanilla (800/462 vs 640/293 per cell = 1.73 vs 2.18 px) and the parchment is drawn for that. Keep the same ratios for consistency.
- The zoom-1 overview `caribbeanmap.tga` (1024x645, Pak1) and `planning_map.tga` (256x256 stylised Caribbean, Pak0) have **no exe reference** (FINDINGS 13: background only). Low priority; possibly NIF/interface backgrounds.

### 4.2 Other screens with a built-in Caribbean map (ART + CONST)
- **Load/Save screen** FUN_004b6070 / FUN_004b6f60 (0x4B6070 / 0x4B6F60), "You are here." on **LoadSaveMap.dds** (512x512): x = cell x 270/462 + 260, y = cell x 215/293 + 84 (all.c 99589, 100148).
- **Pirate/villain info** FUN_0044a710 (0x44A710, ~36128): "You are here" plus last-seen markers on **pirateInfoBG.dds** (1024x1024, map inset at ~264..544 x 45..267): `(0x1ce|0x70cb0, 0x118, 0x108)` and `(0x125, 0xDE, 0x2D)`.
- pauseMenuBG.dds and the menu backgrounds show the Caribbean only as decoration.

### 4.3 Treasure maps and lost-city maps: **AUTO**
- FUN_00493440 (0x493440) draws map pieces procedurally from piratemap (coast_horizontalUpper/Lower.dds etc.) and landmark ids in 0x76EF10 (0x10 skull rock, 0x11, 0x12, ...), plus the treasuremap_icon_* NIFs.
- Lost cities are picked by FUN_00491940 (random cells with piratemap 9 all around).
  - **CONST**: its random pick uses x % 0x1ce and the walk-limit box 15000..0x6AC34 x 15000..280000 (all.c 74924-74930). Raise these to allow inland sites in Europe and Africa.
- New-game landmark seeding (FUN_0046c8d0 ~55159-55232): loop x 1..(0x39d-5)/2 = 460, y 1..0x124, plus the SW-diagonal and band test `0x20 < y < 0xF6, 5 + 2x + 3y > 0x207`.
  - **CONST**: the end constant 0x39d, so treasure and geyser spots also appear in the new land.

---

## 5. Other map-tied presentation and simulation

| item | where | finding | class |
|---|---|---|---|
| Sailing bounds ("strayed too far") | FUN_00460F50 (0x460F50, all.c 48941) + tools/patch_bounds.py | E x > 451200 (0x6E281 / 0x1AE4C400), SE corner 0x6AC35 / 0x8777, NE corner 0x347D9 / 0x41EB1 (215000000 / 270000000); walking 15000..0x445C1 / 0x6AC34 x 15000..280000 (0x1A10AB20 / 0x10B07601). FINDINGS 13. All must move east; the NE corner rule (x > 860 and y > 1150) needs redesign for an open Atlantic | CONST |
| Sea-chart and sailing town labels / models | cityloc 0x85B170 (drawn from cityloc, saved) | positions are AUTO; new **towns** are a separate project (44/45 major slots, text.ini @UNIQUES 44 entries, maplabel 0x2C tables, FINDINGS 14/14b) | LOGIC (town work) |
| Landmarks while walking | FUN_00465DB0 (per-cell, procedural from cell value and (x,y) hash; FINDINGS 24d) | AUTO on the new land once the grid covers it | AUTO |
| Reefs | FUN_004661xx, nav-3 cells, at new game | AUTO | AUTO |
| Random minor settlements | FUN_0046c8d0 all.c 54707: x = rand % 0x194 + 0x33 (51..454), y = rand % 0x107 + 0x14, with band/diagonal tests | to allow or forbid minors in Europe/Africa, change 0x194/0x33 or add an exclusion. Owner = nearest major, so an all-European coast would otherwise get Caribbean-nation settlements | CONST + design |
| Wind | FUN_004612b0 (all.c 49338-49369): single **global** wind DAT_007253BC (2^32 = 360 deg), target = 0x40000000 (east, "Wind is steady from the East") + random walk DAT_008CA930 x difficulty, 1/32 smoothing | no field; AUTO everywhere. Westerlies north of ~30 N would need a latitude- or x-based target (small hook at 0x4612B0+) | LOGIC (small, optional) |
| Ocean currents | no strings or code found ("current" only in shader names) | none exist | n/a (LOGIC if wanted) |
| Storms | FUN_0045a160 (all.c ~45240): 1/150 chance when none active, spawned at the player position +- FUN_004db210, cloud00.nif / stormcloud_sound.kfm (assets FUN_00429610) | position-independent | AUTO |
| Dolphins / parrots ("Gullz") | FUN_00496410 (all.c 78230): spawn by nav distance at the player cell (0x72CD80) vs config DolphinzStartAt / GullzEndAt (pirates.ini keys read by FUN_004d1a60 into 0x8CAB34..48); parrot update FUN_004975A0, bird flight FUN_00496820 | AUTO (needs the relocated nav grid) | AUTO |
| Random ship traffic | FUN_00413710 (0x413710) called 4x per sim tick (FUN_00467f90 all.c 52872, FUN_0046b790): picks a random **major town** (rand % 0x2C), needs town-player distance **3..0x73 (115) cells** (FUN_00412810 octagonal), and a destination within (0x1ce x k)/6 | traffic is player-centred, so **mid-Atlantic is empty** (no town within 460 units). Needs Atlantic island ports (Azores, Madeira, Canaries) and/or a new open-sea encounter spawner (fleets, privateers, Barbary corsairs) | LOGIC |
| Treasure fleet / "Europe" | slots 45 (world 1024, 1024 = fleet exit) and 46 (1776, 200 = spawn), route table 0x722A10 (FINDINGS 14) | with a real Spain on the map, re-point the exit to Cadiz/Seville (data) and drop the "vanish at exit" behaviour | LOGIC |
| Siege / raid targeting | FUN_00467F90 (sieges < 2000 units), raid code in our caves | distance rules are fine; cross-ocean raids would be slow | AUTO / design |
| Compass | compass.nif / compassFrame*.tga | heading only, no world coordinates | AUTO |
| Lighting, fog, water, sky | [NavLights], f3FogValues/f4FogColor shader constants, Wake.ini, WaterSparkle.ini, skydome006/night/lateday | global, camera-relative | AUTO |
| Map labels for regions ("Atlantic Ocean", "Caribbean Sea") | painted into the parchment BMPs and pirateinfobg/loadsavemap art | redraw | ART |

### 5.1 Sailing time scale and making a crossing long but not boring
- Calendar: DAT_0085A150 ticks; **6000 ticks = 1 month**, 72000 = 1 year (`@MONTH @NUM`, all.c 767 / 8269); the monthly tick FUN_00460480 runs when `% 6000 == 0`.
- Per sim step FUN_00467f90 advances the clock by **DAT_00725684 / 100** ticks (loop at all.c 52872) and runs 4 traffic spawns per tick. Ship movement is scaled by DAT_00725684 too (imul at 0x4680BE / 0x468134 / 0x469099 ...).
- DAT_00725684 is **already an adaptive time compression** (all.c 52328-52363, 53835-53842):
  - Base rate DAT_00725604 = (distance to the nearest ship + 1) x 2 (FUN_0046b8d0 0x46B9C2).
  - It is capped by half the distance to the nearest town (DAT_0072560c, 0x46B97C) and by land proximity (nav c < 5: (c + 1) x 100).
  - It is then clamped **200..599** (`cmp eax,0x257` / `mov eax,0x257` at **0x4686AD / 0x4686B4**).
  - It is multiplied by the camera-height factor DAT_008B98C0 (= DAT_008C8490), clamped 33..100, / 33, and smoothed 1/16 toward the target.
  - Overrides: 100 in combat/flag 0x8080, max 200 when flag 0x40 or a storm timer, 50 for flag 0x80xx. FUN_0046b790 forces 500 (fast-forward).
- So in empty ocean the game already runs at the max rate (~599 x 3 at full zoom-out). For a long but quick crossing, in rising order of effort:
  1. **CONST**: raise the 0x257 cap (and/or the 100 zoom cap) **only when nav == 5 and the nearest town is far**, e.g. a cave at 0x4686AD testing 0x72CD80 at the player cell and DAT_0072560c. The calendar keeps running, so the crossing costs realistic months (crew wages, food) while taking little real time.
  2. **LOGIC**: an "ocean passage" prompt at the edge of the Caribbean (like the vanilla "strayed too far" check): sail on (time compression x N) or auto-cross (skip with FUN_0046b790-style fast-forward, which already exists for 500 x n steps).
  3. **Content**: Atlantic islands as ports and stop-overs, plus mid-ocean encounters, so the crossing has decisions.
- Food and crew morale already tick with the calendar (monthly events), so a long crossing has a natural cost.

---

## 6. Summary checklist

| # | work | class |
|---|---|---|
| 1 | New coast and island tiles (H/T/N/B/.bhi; optional surf/trees/caustics/canopy) + [Terrain58..] in Pak9 landscape.ini; tile cap 100 is OK | ART (scriptable from ETOPO/GEBCO) |
| 2 | Offline piratemap / piratemap8 / piratemapz generator (replica of FUN_004e7060), ship in Pak9 | tool |
| 3 | Relocate the 6 nav grids to a new section sized for ~875 x 293; patch 0x210c6/0x4218c/0x8431/0x10863/0x8142F4/0x20FA1/0x1ce/0x1cd/0x47888/0x70cb0 sites selectively; keep stride 0x125 (do not grow y) | LOGIC + CONST (largest item) |
| 4 | Save format (FUN_004014a0 size checks) + converter for old saves | LOGIC |
| 5 | Sailing/walking bounds FUN_00460F50 (extend patch_bounds.py) | CONST |
| 6 | Sea chart: 3 new parchment BMPs + FUN_00444a90 scale + pan clamps / initial scroll; LoadSaveMap.dds + pirateInfoBG.dds insets + their constants | ART + CONST |
| 7 | Minor-town and landmark/lost-city placement ranges (0x194/0x33, 0x39d, FUN_00491940 box) | CONST |
| 8 | Ship traffic in the Atlantic (spawner is town- and player-centred), treasure fleet to real Spain, ship-launch distance rule (0x1ce/6) | LOGIC |
| 9 | Ocean time compression (0x4686AD cap) / passage prompt | CONST / LOGIC |
| 10 | Optional: latitude-dependent wind (FUN_004612b0), new Mediterranean textures (landscapehills.ini) | LOGIC / ART |
| AUTO | 3D streaming, ocean, sky, fog, storms, dolphins/parrots, reefs, walking landmarks, treasure-map drawing, nav-distance grid, compass, cityloc-based town models/labels | - |
