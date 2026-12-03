const fs = require("node:fs");
const path = require("node:path");

const [runnerPath, dataDir] = process.argv.slice(2);
const factory = require(path.resolve(runnerPath));
const modPath = path.resolve(__dirname, "../package/naval_ai_overhaul/files/gui/mod_naval_ai.nut");
const source = fs.readFileSync(modPath, "utf8").replace(/return \{\r?\n  isEnabled,/, "return {\n  pickCandidateFromBucket,\n  isEnabled,");
const settingsSource = fs.readFileSync(path.join(path.dirname(modPath), "mod_naval_settings.nut"), "utf8");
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
    crewSkillK = null
  }
  block.addBlock <- function(name) {
    if (!(name in this))
      this[name] <- makeBlock()
    return this[name]
  }
  block.addNewBlock <- block.addBlock
  block.setFrom <- function(other) { this.tm = clone other.tm }
  return block
}
let math = require("math")
let settings = compilestring(${JSON.stringify(settingsSource)}, "mod_naval_settings.nut", {
  get_arg_value_by_name = @(_name) "/fixture", loadJson = getConfig, saveJson = @(_file, _data, _opts) false
  log = @(_msg) null, min = math.min, max = math.max
  require = @(_name) null
})()
let entities = []
let bindings = {}
let fakeBullets = {
  getBulletsInfoForPrimaryGuns = @(_unit) []
  getBulletsList = @(_unit, slot, _options) slot != 0 ? null : {
    values = ["ap_tank","he_tank"],saveValues = ["AP","HE"],isBulletBelt=false,caliber=0.3
  }
  getWeaponBlkNameByGroupIdx = @(_unit,_slot) "test_main"
  getBulletsSetData = @(_unit, name) {bullets=[name]}
}
function bindModule(name) {
  if (name.endswith("profile.nut")) return profile
  if (name.endswith("mod_naval_settings.nut")) return settings
  if (name.endswith("dagui_library.nut")) return {getAircraftByName=@(unit) {name=unit, shop={maxSpeed=70.0}, minChars={arcade={maxSpeed=-10.0}}}}
  if (name.endswith("bulletsInfo.nut")) return fakeBullets
  return null
}
let imports = {
  require = bindModule
  ecs = { SqQuery = function(name, query) { bindings[name] <- query.comps_rw; return function(callback) { foreach (i, e in entities) callback(i,e) } }, TYPE_STRING = 0, TYPE_INT = 0, TYPE_FLOAT = 0, TYPE_BOOL = 0 }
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
  assert(kinds.boat == 4 && kinds.destroyer == 2 && kinds.cruiser == 2 && kinds.battleship == 4)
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
    let initialBucket = kind(bot.unit)
    let nextLife = respawnSnapshot.botPlan.teams[side].players[idx]
    let native = layouts[starting.modeRules.map.id][team.army.tostring()]
    foreach (life, unit in bot.lineup) {
      let group = profile.getUnitGroup(unit)
      if (life == 0 || kind(unit) == initialBucket) continue
      nextLife.lifeIndex = life
      nextLife.weapon <- "stale"
      nextLife.customMounts <- ["stale"]
      cfg.value = ${literal(configs.restricted)}
      assert(mod.syncActiveBattle(respawnSnapshot))
      assert(nextLife.unit == unit && !("weapon" in nextLife) && !("customMounts" in nextLife))
      let target = mod.resolveBotRespawnTarget(nextLife, group)
      assert(target != null)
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

let vanilla = ${literal(battle("vanilla", 4.3))}
cfg.value = {enabled=false, mixedRoster={enabled=true}, playerSpawnBoost={enabled=true}}
let stockUnit = vanilla.botPlan.teams[0].players[0].unit
assert(!mod.syncActiveBattle(vanilla) && !mod.isEnabled() && !mod.confirmPlayerSpawn(vanilla,vanilla.unit))
assert(vanilla.botPlan.teams[0].players[0].unit == stockUnit)
cfg.value = {mixedRoster={enabled=true,ignoreBattleRatingLimit=true},berthSeparation={enabled=false}}
let unchangedBerths = ${literal(battle("berths-off", 4.3))}
let original = unchangedBerths.botPlan.teams[0].players.map(@(bot) bot?.spawnArea)
assert(mod.syncActiveBattle(unchangedBerths))
foreach (idx, bot in unchangedBerths.botPlan.teams[0].players)
  assert(bot?.spawnArea == original[idx])
cfg.value = ${literal(configs.restricted)}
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
local previous = null
foreach (preset in ["easy","standard","challenge","expert","hardcore"]) {
  let r = settings.rules({navalAiDifficulty={enemy={preset}}}, "enemy")
  if (previous != null) {
    assert(r.accuracy > previous.accuracy && r.rate > previous.rate)
    assert(r.dcFactor < previous.dcFactor && r.speedFactor > previous.speedFactor)
    assert(r.windowFactor < previous.windowFactor && r.ammo > previous.ammo)
  }
  previous = r
}
let choices = {enemy={preset="custom",gunnery=100,shooting=0,damageControl=100,aggression=100,ammo=100},
               ally={preset="custom",gunnery=0,shooting=100,damageControl=0,aggression=0,ammo=0}}
let r = settings.rules({navalAiDifficulty=choices},"enemy")
assert(r.accuracy > 0.999 && r.rate < 0.051 && r.avoidTriple)
assert(settings.rules({navalAiDifficulty={enemy={preset="unknown"}}},"enemy").preset=="standard")
let limited = settings.rules({navalAiDifficulty={ally={preset="custom",gunnery=-20,ammo=200,shooting="broken"}}},"ally")
assert(limited.accuracy==0.05 && limited.ammo==100 && limited.rate>0.52 && limited.rate<0.53)
cfg.value = {mixedRoster={enabled=false},navalAiDifficulty=choices}
let capital = catalog.units.findindex(@(u) u.shopGroup=="ships" && u["class"]=="exp_battleship")
  ?? catalog.units.keys().findvalue(@(name) name.contains("_battleship_"))
assert(capital!=null)
let teams = [1,2].map(@(army) {army, players=[{army,actor=army==1?"ally_0":"enemy_0",
  unit=capital,persona="regular",lineup=[capital],lifeIndex=0}]})
let fleet = {id="difficulty-first",unit=starting.unit,difficulty="arcade",lives=[{}],modeRules={group="fleet",id="fleet",map={captures=[]}},botPlan={teams}}
mod.syncActiveBattle(fleet)
foreach (team in teams) {
  let bot=team.players[0]
  let comp={unit__missionName=bot.actor+"_0",unit__className=capital}
  foreach (field in bindings.wtoffline_naval_ai_configure) comp[field[0]] <- null
  entities.append(comp)
  let props=makeBlock()
  let actor=makeBlock()
  actor.addBlock("props").skill <- 2
  let request=makeBlock()
  request.addBlock("props").skill <- 2
  mod.applyStartProperties(props,actor,bot,fleet.modeRules)
  mod.applyRespawnRequest(request,bot,fleet)
  assert(actor.crewSkillK==request.crewSkillK && actor.props.skill==request.props.skill)
  assert(bot.army==1 ? actor.props.skill==1 && actor.crewSkillK==0.05
                     : actor.props.skill==4 && actor.crewSkillK==1.0)
  let resp=mod.buildRespawnActions(bot,fleet).unitSetProperties
  assert(props.accuracy==resp.accuracy && props.effShootingRate==resp.effShootingRate && props.speed==resp.speed)
  assert(bot.army==1 ? props.accuracy==0.05 && props.effShootingRate>0.999
                     : props.accuracy>0.999 && props.effShootingRate<0.051)
  let block={}
  assert(mod.applyNavalAmmo(block,capital,bot.actor,bot.army))
  assert(block.bullets0==(bot.army==1 ? "HE" : "AP"))
}
let player = {unit__missionName="player_0",unit__className=starting.unit}
foreach (fields in bindings)
  foreach (field in fields) player[field[0]] <- null
entities.append(player)
mod.tick(fleet)
assert(player.wtoffline_naval_ai__classTier == mod.classifyTier(starting.unit))
assert(entities[1].wtoffline_naval_ai__targetBias == 1 && entities[1].wtoffline_naval_ai__playerFocus == 1)
assert(player.wtoffline_naval_player__spawnIndex < 0)
assert(!mod.confirmPlayerSpawn(fleet, capital))
assert(mod.confirmPlayerSpawn(fleet, starting.unit))
assert(!mod.confirmPlayerSpawn(fleet, starting.unit))
mod.tick(fleet)
assert(player.wtoffline_naval_player__spawnIndex == 0 && player.wtoffline_naval_player__targetKmh == 36.0)
fleet.lives.append({})
mod.tick(fleet)
assert(player.wtoffline_naval_player__spawnIndex < 0)
assert(mod.confirmPlayerSpawn(fleet, starting.unit))
mod.tick(fleet)
assert(player.wtoffline_naval_player__spawnIndex == 1)
assert(entities[0].wtoffline_naval_ai__dcInterval==4.0 && !entities[0].wtoffline_naval_ai__avoidTriplePenalty)
assert(entities[1].wtoffline_naval_ai__dcInterval==0.25 && entities[1].wtoffline_naval_ai__avoidTriplePenalty)
assert(entities[0].wtoffline_naval_ai__actor=="ally_0" && entities[1].wtoffline_naval_ai__actor=="enemy_0")
assert(entities[0].wtoffline_naval_ai__accuracy < entities[1].wtoffline_naval_ai__accuracy)
assert(entities[0].wtoffline_naval_ai__stuckWindow > entities[1].wtoffline_naval_ai__stuckWindow)
assert(entities[0].wtoffline_naval_ai__cruiseSpeedKmh < entities[1].wtoffline_naval_ai__cruiseSpeedKmh)
cfg.value = {mixedRoster={enabled=false},playerSpawnBoost={enabled=false},navalAiDifficulty={ally={preset="expert"},enemy={preset="easy"}}}
mod.syncActiveBattle(fleet)
mod.tick(fleet)
assert(entities[0].wtoffline_naval_ai__accuracy==0.05)
fleet.id="difficulty-next"
mod.syncActiveBattle(fleet)
mod.tick(fleet)
assert(entities[0].wtoffline_naval_ai__accuracy > entities[1].wtoffline_naval_ai__accuracy)
assert(player.wtoffline_naval_player__spawnIndex < 0 && !mod.confirmPlayerSpawn(fleet, starting.unit))
assert(entities[0].wtoffline_naval_ai__capitalsFlank && entities[1].wtoffline_naval_ai__capitalsFlank)
let easy = settings.rules({navalAiDifficulty={ally={preset="easy"}}},"ally")
let hard = settings.rules({navalAiDifficulty={enemy={preset="hardcore"}}},"enemy")
assert(easy.skill==1 && easy.crewSkillK==0.05 && easy.accuracy==0.10 && easy.rate==0.15)
assert(hard.skill==4 && hard.crewSkillK==1.0 && hard.accuracy>0.999 && hard.rate>0.999)
let custom = @(level) settings.rules({navalAiDifficulty={ally={preset="custom",gunnery=level,damageControl=level}}},"ally")
assert(custom(50).crewSkillK==0.45 && custom(60).crewSkillK>0.45 && custom(60).crewSkillK<0.70)
assert(entities[0].wtoffline_naval_ai__skill==4 && entities[1].wtoffline_naval_ai__skill==1)
let shipStock = ${literal(battle("stock-lineups", 5.0, shipOnly))}
let destroyer = catalog.units.findindex(@(u) u.shopGroup=="ships" && u["class"]=="exp_destroyer")
assert(destroyer != null)
foreach (team in shipStock.botPlan.teams)
  foreach (i,bot in team.players)
    if (!(bot?.isHuman ?? false)) {
      bot.unit = i % 2 == 0 ? capital : destroyer
      bot.lineup = [bot.unit]
    }
cfg.value = {mixedRoster={enabled=false},berthSeparation={enabled=true}}
assert(mod.syncActiveBattle(shipStock))
foreach (team in shipStock.botPlan.teams) {
  let taken = {}
  local farthestDD = 0.0
  local nearestBB = 1.0e30
  foreach (i,bot in team.players) {
    if (bot?.isHuman ?? false) continue
    assert(bot.unit == (i % 2 == 0 ? capital : destroyer) && bot.lineup.len()==1 && bot.lineup[0]==bot.unit)
    assert(!(bot.spawnArea in taken))
    taken[bot.spawnArea] <- true
    let center = shipStock.modeRules.map.captures[0].tm[3]
    let pos = bot.spawnTm[3]
    let d = (pos[0]-center[0])*(pos[0]-center[0]) + (pos[2]-center[2])*(pos[2]-center[2])
    if (bot.unit==capital) nearestBB = math.min(nearestBB,d)
    else farthestDD = math.max(farthestDD,d)
  }
  assert(farthestDD <= nearestBB)
}
foreach (focus, expected in {auto=3, low=0, standard=1, aggressive=2, focus=3}) {
  fleet.id = "nightmare-"+focus
  cfg.value = {mixedRoster={enabled=false},berthSeparation={enabled=false},targeting={playerFocus=focus},
    navalAiDifficulty={enemy={preset="nightmare"}}}
  mod.syncActiveBattle(fleet)
  mod.tick(fleet)
  assert(entities[1].wtoffline_naval_ai__playerFocus == expected)
  assert(entities[0].wtoffline_naval_ai__playerFocus == 0)
}
fleet.id = "stock-targets"
cfg.value = {mixedRoster={enabled=false},berthSeparation={enabled=false},navigationSafety={enabled=false},
  targeting={enabled=false},enableAutoDamageControl=false,ammoPolicy={enabled=false}}
mod.syncActiveBattle(fleet)
mod.tick(fleet)
let orders = mod.buildRespawnActions(teams[1].players[0],fleet)
assert(orders.unitMoveTo.target=="battle_center" && orders.unitAttackTarget.fireRandom && !orders.unitAttackTarget.playerAttracted)
assert(!entities[1].wtoffline_naval_ai__navigate && entities[1].wtoffline_naval_ai__targetBias < 0)
assert(!entities[1].wtoffline_naval_ai__autoDamageControl && !mod.applyNavalAmmo({},capital,"enemy_0",2))
print("NAVAL_DIFFICULTY_OK")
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
