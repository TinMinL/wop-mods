const fs = require("node:fs");
const path = require("node:path");

const [runnerPath, dataDir] = process.argv.slice(2);
const factory = require(path.resolve(runnerPath));
const modPath = path.resolve(__dirname, "../package/naval_ai_overhaul/files/gui/mod_naval_ai.nut");
const source = fs.readFileSync(modPath, "utf8").replace(/return \{\r?\n  isEnabled,/, "return {\n  pickCandidateFromBucket,\n  isEnabled,");
const read = (name) => JSON.parse(fs.readFileSync(path.join(dataDir, name), "utf8"));
const literal = (value) => {
  if (Array.isArray(value)) return `[${value.map(literal).join(",")}]`;
  if (value !== null && typeof value === "object") {
    return `{${Object.entries(value).map(([key, item]) => `[${JSON.stringify(key)}]=${literal(item)}`).join(",")}}`;
  }
  return JSON.stringify(value);
};

const units = Object.fromEntries(Object.entries(read("unit-catalog.json").units).filter(([, unit]) =>
  ["boats", "ships"].includes(unit.shopGroup)).map(([name, unit]) => {
  const fields = ["inShop", "masterUnit", "slaveUnits", "shopGroup", "class", "country",
    "battleRatingsByMode", "battleRatings", "battleRating", "normalResearch"];
  return [name, Object.fromEntries(fields.filter(field => field in unit).map(field => [field, unit[field]]))];
}));
const rawLayouts = read("arcade-naval-spawns.json");
const mapId = "africa_gulf_ndom_arcade_0";
const layout = rawLayouts[mapId];
const boatOnly = Object.fromEntries(Object.entries(layout).map(([side, points]) => [side, { boats: points.boats }]));
const shipOnly = Object.fromEntries(Object.entries(layout).map(([side, points]) => [side, { ships: points.ships }]));
const hidden = read("hidden-vehicle-pool.json");
const firstBoat = Object.keys(units).find(name => units[name].shopGroup === "boats" &&
  units[name].country === "country_usa" && units[name].inShop);
const firstShip = Object.keys(units).find(name => units[name].shopGroup === "ships" &&
  units[name].country === "country_usa" && units[name].inShop);
const reserve = layout["1"].boats[0];
const human = { id: "human", actor: "human", isHuman: true, unit: firstBoat, lineup: [firstBoat], spawnTm: reserve.tm };
const configs = {
  legacyDefaults: { mixedRoster: { matchBattleRatingBand: true } },
  restricted: { mixedRoster: { ignoreBattleRatingLimit: false, matchBattleRatingBand: true } },
  boatStand: { mixedRoster: { respectBoatOnlySpawn: true } },
};

function battle(id, rating, selectedLayout = layout) {
  const teams = [1, 2].map(army => ({
    army,
    players: Array.from({ length: 12 }, (_, index) => {
      const country = index === 11 ? "country_fixture_missing" : "country_usa";
      const group = selectedLayout[army].boats ? "boats" : "ships";
      const point = selectedLayout[army][group][index + (army === 1 && group === "boats" ? 1 : 0)];
      const unit = group === "boats" ? firstBoat : firstShip;
      return { id: `${army}-${index}`, actor: `${army === 1 ? "ally" : "enemy"}_${index}`,
        army, country, unit, lineup: [unit, unit, unit, unit], lifeIndex: 0,
        spawnArea: point.name, spawnTm: point.tm, persona: "regular" };
    }),
  }));
  teams[0].players.push(human);
  return { id, difficulty: "arcade", unit: firstBoat, modeRules: {
    group: "fleet", lineup: [firstBoat], battleRating: rating, maxBattleRating: rating,
    map: { id: selectedLayout === layout ? mapId : selectedLayout === boatOnly ? "fixture_boats" : "fixture_ships",
      playerNativeSpawnPoints: selectedLayout === shipOnly ? {} : { boats: [reserve] },
      captures: [{ name: "capture_0", tm: reserve.tm }] },
  }, botPlan: { teams } };
}

const program = `
let catalog = { units = ${literal(units)} }
let hidden = ${literal({ crateExclusiveUnits: hidden.crateExclusiveUnits })}
let layouts = ${literal({ [mapId]: layout, fixture_boats: boatOnly, fixture_ships: shipOnly })}
let cfg = { value = ${literal(configs.legacyDefaults)} }
function getConfig(path, _options) {
  if (path.endswith("unit-catalog.json")) return catalog
  if (path.endswith("hidden-vehicle-pool.json")) return hidden
  if (path.endswith("arcade-naval-spawns.json")) return layouts
  return cfg.value
}
let profile = {
  getUnitGroup = @(name) catalog.units?[name].shopGroup
  getUnitClass = @(name) catalog.units?[name]["class"]
}
local makeBlock = null
makeBlock = function() {
  let block = {
    type = null, tm = null, object = null, objects = null, name = null, target = null
    shouldKeepFormation = null, playerAttracted = null, fireRandom = null, aiEnabled = null
    checkVisibilityTarget = null, avoidFriendlyFire = null, avoidObstacles = null
    advancedCollisionAvoidance = null, ignoreCollisions = null, movementTraceRI = null
    lockSpeed = null, startFullSpeed = null, speed = null, targetAir = null, targetGnd = null
    useAuxWeapon = null, attack_type = null, accuracy = null, effShootingRate = null
  }
  block.addBlock <- function(name) {
    if (!(name in this))
      this[name] <- makeBlock()
    return this[name]
  }
  block.addNewBlock <- block.addBlock
  return block
}
let math = require("math")
let imports = {
  require = @(name) name.endswith("profile.nut") ? profile : null
  ecs = { SqQuery = @(_name, _query) @(_callback) null, TYPE_STRING = 0, TYPE_INT = 0, TYPE_FLOAT = 0, TYPE_BOOL = 0 }
  DataBlock = makeBlock
  Point3 = @(x, y, z) {x, y, z}
  get_arg_value_by_name = @(_name) "/fixture"
  get_mission_time = @() 1.0
  CHAT_MODE_SQUAD = 0
  loadJson = getConfig
  log = @(_msg) null
  floor = math.floor
  sqrt = math.sqrt
  min = math.min
  max = math.max
}
let compiled = compilestring(${JSON.stringify(source)}, "mod_naval_ai.nut", imports)
let mod = compiled()
let testPool = array(10).map(@(_, idx) {name = $"fixture_{idx}", brArcade = 1.0 + idx, normal = true})
let testCache = { byBucket = { cruiser = testPool }, byCountryBucket = { ["country_test:cruiser"] = testPool } }
let fullSelection = { keepCountry = true, ignoreBr = true, sessionBr = 1.0, difficulty = "arcade" }
let upperSelection = fullSelection.__merge({sessionBr = 10.0})
let counts = {}
for (local seed = 0; seed < 100; seed++) {
  let low = mod.pickCandidateFromBucket(testCache, "country_test", "cruiser", fullSelection, seed, {})
  let high = mod.pickCandidateFromBucket(testCache, "country_missing", "cruiser", upperSelection, seed, {})
  assert(low == high)
  counts[low] <- (counts?[low] ?? 0) + 1
}
assert(counts.len() == 10)
foreach (name, count in counts)
  assert(count == 10, name)
assert(mod.pickCandidateFromBucket(testCache, "country_test", "cruiser", fullSelection, 0, { fixture_0 = true }) == "fixture_1")
let restricted = fullSelection.__merge({ignoreBr = false})
assert(mod.pickCandidateFromBucket(testCache, "country_test", "cruiser", restricted, 9, {}) == "fixture_0")

function kind(unit) {
  let row = catalog.units[unit]
  if (row.shopGroup == "boats") return "boat"
  if (row["class"] == "exp_destroyer") return "destroyer"
  return unit.contains("_battleship_") || unit.contains("_battlecruiser_") ? "battleship" : "cruiser"
}
let berthKey = @(tm) $"{tm[3][0]}:{tm[3][2]}"
let sameBerth = @(a,b) berthKey(a) == berthKey(b)
let starting = ${literal(battle("shared-seed", 1.0))}
let high = ${literal(battle("shared-seed", 8.7))}
let respawnSnapshot = ${literal(battle("shared-seed", 1.0))}
let highMod = compiled()
assert(mod.syncActiveBattle(starting))
assert(highMod.syncActiveBattle(high))
let respawns = { boat = 0, destroyer = 0, cruiser = 0, battleship = 0 }
foreach (idx, team in starting.botPlan.teams) {
  let kinds = { boat = 0, destroyer = 0, cruiser = 0, battleship = 0 }
  let berths = {}
  let openers = {}
  let authored = layouts[starting.modeRules.map.id][team.army.tostring()]
  foreach (slot, bot in team.players) {
    let close = high.botPlan.teams[idx].players[slot]
    if (bot?.isHuman ?? false) {
      assert(bot.unit == starting.unit && bot.lineup.len() == 1 && sameBerth(bot.spawnTm, ${literal(reserve.tm)}))
      continue
    }
    assert(bot.unit == close.unit)
    assert(bot.lineup.len() == 4)
    foreach (life, unit in bot.lineup) {
      assert(unit == close.lineup[life])
      let row = catalog.units[unit]
      assert(!hidden.crateExclusiveUnits.contains(unit) && !unit.contains("dummy") && !unit.contains("ferry_barge"))
      if (slot < 11) assert(row.country == "country_usa", unit)
    }
    let group = profile.getUnitGroup(bot.unit)
    kinds[kind(bot.unit)]++
    assert(!(bot.unit in openers))
    openers[bot.unit] <- true
    assert(authored[group].findvalue(@(point) sameBerth(point.tm, bot.spawnTm)) != null, bot.actor)
    let key = berthKey(bot.spawnTm)
    assert(!(key in berths))
    berths[key] <- true
    if (team.army == 1)
      assert(!sameBerth(bot.spawnTm, ${literal(reserve.tm)}))
  }
  assert(kinds.boat == 2 && kinds.destroyer == 3 && kinds.cruiser + kinds.battleship == 7)
  assert(kinds.cruiser > 0 && kinds.battleship > 0)
}
assert(starting.modeRules.battleRating == 1.0 && starting.modeRules.lineup[0] == starting.unit)
assert(sameBerth(starting.modeRules.map.playerNativeSpawnPoints.boats[0].tm, ${literal(reserve.tm)}))

foreach (side, team in starting.botPlan.teams)
  foreach (idx, bot in team.players) {
    if (bot?.isHuman ?? false) continue
    let block = imports.DataBlock
    let full = block()
    full.areas <- block()
    let tm = bot.spawnTm.map(@(axis) imports.Point3(axis[0], axis[1], axis[2]))
    full.areas.addBlock("battle_center").tm <- clone tm
    full.areas.addBlock($"bot_spawn_{bot.actor}").tm <- clone tm
    mod.addStartOrders(block(), full, starting, bot, idx, team)
    let initialGroup = profile.getUnitGroup(bot.unit)
    let nextLife = respawnSnapshot.botPlan.teams[side].players[idx]
    let native = layouts[starting.modeRules.map.id][team.army.tostring()]
    foreach (life, unit in bot.lineup) {
      let group = profile.getUnitGroup(unit)
      if (life == 0 || group == initialGroup) continue
      nextLife.lifeIndex = life
      nextLife.weapon <- "stale"
      nextLife.customMounts <- ["stale"]
      cfg.value = ${literal(configs.restricted)}
      assert(mod.syncActiveBattle(respawnSnapshot))
      assert(nextLife.unit == unit && !("weapon" in nextLife) && !("customMounts" in nextLife))
      let target = mod.resolveBotRespawnTarget(nextLife, group)
      if (target == null) {
        // On a ships-only berth, a small boat may use the opening berth.
        assert(initialGroup == "ships" && group == "boats")
        continue
      }
      let bucket = kind(nextLife.unit)
      respawns[bucket]++
      let alias = full.areas[target]
      assert(alias.tm[3].x == nextLife.spawnTm[3][0] && alias.tm[3].z == nextLife.spawnTm[3][2])
      assert(native[group].findvalue(@(point) sameBerth(point.tm, nextLife.spawnTm)) != null)
      let actions = mod.buildRespawnActions(nextLife, starting)
      if (["battleship", "cruiser"].contains(bucket))
        assert(full.areas?[actions.unitMoveTo.target] != null)
    }
  }
foreach (bucket, count in respawns)
  assert(count > 0, bucket)

let banded = ${literal(battle("banded", 1.0))}
assert(mod.syncActiveBattle(banded))
assert(banded.botPlan.teams[0].players[0].lineup.findvalue(@(name) kind(name) != "boat") == null)
cfg.value = ${literal(configs.boatStand)}
let keep = ${literal(battle("original-boat-berths", 1.0))}
assert(mod.syncActiveBattle(keep))
foreach (team in keep.botPlan.teams)
  foreach (bot in team.players)
    assert(bot.lineup.findvalue(@(name) kind(name) != "boat") == null)
cfg.value = ${literal(configs.legacyDefaults)}
let shallow = ${literal(battle("boat-map", 1.0, boatOnly))}
assert(mod.syncActiveBattle(shallow))
foreach (team in shallow.botPlan.teams)
  foreach (bot in team.players)
    assert(bot.lineup.findvalue(@(name) kind(name) != "boat") == null)
let deep = ${literal(battle("ship-map", 8.7, shipOnly))}
assert(mod.syncActiveBattle(deep))
assert(deep.botPlan.teams[0].players.findvalue(@(bot) !(bot?.isHuman ?? false) && kind(bot.unit) == "boat") != null)
print("NAVAL_ROSTER_OK")
`;

(async () => {
  const bytes = [];
  const sink = byte => { if (byte !== null) bytes.push(byte); };
  const vm = await factory({ preRun: [module => module.FS.init(null, sink, sink)] });
  const status = vm.ccall("quirrel_eval", "number", ["string", "number"], [program, 15000]);
  const output = Buffer.from(bytes).toString("utf8");
  console.log(output);
  if (status !== 0 || !output.includes("NAVAL_ROSTER_OK")) process.exitCode = 1;
})().catch(error => { console.error(error); process.exitCode = 1; });
