const fs = require("node:fs");
const path = require("node:path");

const runner = require(path.resolve(process.argv[2]));
const source = fs.readFileSync(
  path.resolve(__dirname, "../package/air_wingman_ac8/files/gui/mod_air_wingman_orders.nut"), "utf8"
);
const threatPatches = JSON.parse(fs.readFileSync(
  path.resolve(__dirname, "../package/air_wingman_ac8/script_mod.json"), "utf8"
)).textPatches.filter(patch => patch.target === "reactivegui/twsstate.nut");
const threatScript = [
  threatPatches[1].content,
  ...threatPatches.slice(2).map(patch => patch.anchors[0] + patch.content + "}"),
  "return interop"
].join("\n");
const radioSource = process.argv[3] ? fs.readFileSync(process.argv[3], "utf8") : null;
let radioExercise = "";
if (radioSource != null) {
  const limit = radioSource.match(/^const LIMIT_SHOW_VOICE_MESSAGE_PETALS = .*$/mu)?.[0];
  const categories = radioSource.match(/let wingmanCategoryNames = [\s\S]+?(?=\n\n)/u)?.[0];
  const route = radioSource.match(/local showVoiceMessageList = null[\s\S]+?(?=registerRespondent\("showVoiceMessageListNative")/u)?.[0];
  if (limit == null || categories == null || route == null) throw new Error("Missing patched radio route");
  const radioScript = [
    "local localNativeRadio = true", limit, categories, route, "return { showVoiceMessageList, getCategoryLoc }"
  ].join("\n");
  radioExercise = `
let radioState = { menu = [], callback = null, category = "", closed = 0, nativeCancels = 0 }
let radio = compilestring(${JSON.stringify(radioScript)}, "voicemessages.nut", {
  wingmanOrders = mod, loc = @(v) v,
  voiceMessageNames = [{ category = "native_group", name = "native_message" }],
  HIDDEN_CATEGORY_NAME = "hidden", NUM_FAVORITE_VOICE_MESSAGES = 0,
  isInArray = @(v, arr) arr.contains(v),
  getCantUseVoiceMessagesReason = @(_squad) "", getAircraftByName = @(_name) null,
  get_player_unit_name = @() "wingman_unit", chatSystemMessage = @(_reason) null,
  getVoiceMessageListLine = @(_index, _isCategory, name, _squad, _target, _msg) { name = name },
  get_option_favorite_voice_message = @(_index) -1, format = @(text, _target) text,
  closeCurVoicemenu = @() radioState.closed++,
  on_voice_message_button = function(index) { assert(index == -1); radioState.nativeCancels++ },
  onVoiceMessageAnswer = @(_index) null,
  require = @(_name) { active = @() true },
  guiStartVoicemenu = function(params) {
    radioState.menu = params.menu
    radioState.callback = params.callbackFunc
    radioState.category = params.category
    assert(params.squadMsg)
    return true
  }
})()
function openRejoinMenu() {
  assert(radio.showVoiceMessageList(true, "", true, ""))
  assert(radioState.menu[0].offlineCategory == "native_group" && radioState.menu[1].offlineCategory == "wingman")
  radioState.callback(1)
  assert(radioState.category == "wingman" && radioState.menu.len() == 8)
  assert(radioState.menu[0].type == "group" && radioState.menu[0].offlineCategory == "wingman_rejoin")
  assert(radioState.menu[0]?.wingmanOrderId == null)
  radioState.callback(0)
  assert(radioState.category == "wingman_rejoin" && radio.getCategoryLoc("wingman_rejoin") == "集合与归队")
  assert(radioState.menu.len() == 2 && radioState.menu[0].wingmanOrderId == "form_up")
  assert(radioState.menu[1].wingmanOrderId == "force_rejoin")
  assert(logs.filter(@(s) s.contains("wingman order=")).len() == 0)
}
settings.rally.enableSafeTeleport = true
logs.clear()
openRejoinMenu()
assert(radioState.nativeCancels == 1)
radioState.callback(0)
postFormation()
assert(radioState.closed == 1 && comp.wtoffline_wingman__forceRejoinSeq == 0)
assert(logs.filter(@(s) s.contains("wingman order=")).len() == 1)
assert(logs.findvalue(@(s) s.contains("wingman order=FORM_UP")) != null)
logs.clear()
openRejoinMenu()
radioState.callback(1)
postFormation()
assert(radioState.closed == 2 && radioState.nativeCancels == 1 && comp.wtoffline_wingman__forceRejoinSeq > 0)
assert(logs.filter(@(s) s.contains("wingman order=")).len() == 1)
assert(logs.findvalue(@(s) s.contains("wingman order=FORCE_REJOIN")) != null)
assert(radio.showVoiceMessageList(true, "wingman", true, ""))
let atkItem = radioState.menu[1]
assert(atkItem.type == "group" && atkItem.offlineCategory == "wingman_attack" && atkItem?.wingmanOrderId == null)
radioState.callback(1)
assert(radioState.category == "wingman_attack" && radio.getCategoryLoc("wingman_attack") == "进攻与对地 CAS")
assert(radioState.menu.len() == 2 && radioState.menu[0].wingmanOrderId == "attack" && radioState.menu[1].wingmanOrderId == "cas")
foreach (index, group in ["wingman_weapons", "wingman_formation", "wingman_aerobatics"]) {
  assert(radio.showVoiceMessageList(true, "wingman", true, ""))
  let item = radioState.menu[4 + index]
  assert(item.type == "group" && item.offlineCategory == group && item?.wingmanOrderId == null)
  radioState.callback(4 + index)
  assert(radioState.category == group && radio.getCategoryLoc(group) != group)
  assert(radioState.menu.len() == (index == 0 ? 3 : index == 1 ? 8 : 4))
  foreach (leaf in radioState.menu)
    assert(leaf.type == "shortcut" && leaf.wingmanOrderId != null)
  let chosen = [2, 4, 2][index]
  let before = radioState.closed
  radioState.callback(chosen)
  assert(radioState.closed == before + 1)
}
print("WINGMAN_RADIO_OK")
`;
}
const program = `
let settings = { defaultCommand = "form_up", squadGreenMarker = false, formationFlight = { useFollowTarget = true } }
let logs = []
let flight = { airborne = false }
let contact = {
  wtoffline_wingman__leaderAirborne = false, team = 1, wtoffline_life__alive = true,
  wtoffline_air_ai__phase = 0, wtoffline_air_ai__contact = 88
}
let clock = { msec = 1, mission = 0.0 }
settings.formationStartup <- { joinDelaySec = 0.0, slotStaggerSec = 0.0 }
let comp = {
  unit__missionName = "ally_0_0", wtoffline_life__alive = true, wtoffline_life__delayed = false,
  wtoffline_air_ai__cmHeld = false, wtoffline_air_ai__cmRollForced = false
}
let squadChat = []
let extraPlanes = {}
let enemyPlanes = {}
let surfaces = {}
let aircraftTypes = {}
let math = require("math")
let ecs = {
  TYPE_BOOL = 0, TYPE_INT = 0, TYPE_STRING = 0, TYPE_FLOAT = 0, TYPE_POINT3 = 0, TYPE_EID = 0, INVALID_ENTITY_ID = 0,
  SqQuery = function(name, terms) {
    if (name == "wtoffline_wingman_player_unit")
      return function(eid, callback = null) {
        contact.wtoffline_wingman__leaderAirborne = flight.airborne
        if (callback != null)
          callback(eid, contact)
        else
          eid(1, contact)
      }
    if (name == "wtoffline_wingman_world_target")
      return function(id, fn = null) {
        if (fn == null) {
          foreach (eid, obj in surfaces) id(eid, obj)
        }
        else if (id in surfaces) fn(id, surfaces[id])
      }
    if (name == "wtoffline_wingman_aerobatics") {
      foreach (term in terms.comps_rw)
        comp[term[0]] <- term[0] == "wtoffline_wingman__aeroStatus" ? "" : 0
      return function(eid, callback = null) {
        if (callback == null) {
          eid(71, comp)
          foreach (id, plane in extraPlanes) eid(id, plane)
          return
        }
        if (eid == 71) callback(eid, comp)
        else if (eid in extraPlanes) callback(eid, extraPlanes[eid])
      }
    }
    if (name == "wtoffline_wingman_enemy_aggro")
      return function(callback) {
        foreach (eid, plane in enemyPlanes) callback(eid, plane)
      }
    if (name != "wtoffline_wingman_sync")
      return @(_callback) null
    foreach (term in terms.comps_rw)
      if (!(term[0] in comp))
        comp[term[0]] <- null
    return function(callback) {
      callback(71, comp)
      foreach (eid, plane in extraPlanes) callback(eid, plane)
    }
  }
}
let mod = compilestring(${JSON.stringify(source)}, "mod_air_wingman_orders.nut", {
  ecs, require = @(_path) { active = @() true,
    onOfflineMessage = function(sender, text, _mode, _radio, meta) {
      assert(meta.isSquadMember && type(meta.isMyself) == "bool")
      squadChat.append({ sender, text, self = meta.isMyself })
    }, getUnitGroup = @(_name) "aviation", getUnitClass = @(name) aircraftTypes?[name]?.kind,
    getUnitRating = @(name,_mode,_group) aircraftTypes?[name]?.rating, getLinkedUnits = @() {},
    getProfile = @() { activeBattle = { modeRules = { group = "aviation" } } } }, Point3 = @(x, y, z) { x, y, z },
  get_arg_value_by_name = @(_name) "/fixture", get_time_msec = @() clock.msec, get_mission_time = @() clock.mission,
  file_exists = @(_path) true, loadJson = @(_path, _opts) settings,
  setTimeout = @(_delay, _cb) null, CHAT_MODE_SQUAD = 0, eventbus_subscribe = @(_topic, _cb) null,
  max = math.max, min = math.min, sqrt = math.sqrt, clamp = @(v, lo, hi) math.max(lo, math.min(hi,v)), log = @(message) logs.append(message)
})()

let wingman = { eid = 71, aircraftName = "wingman_unit", actorName = "ally_0", isDead = false, team = 1 }
let leader = { eid = 1, actorName = "player_0", isDead = false, isDelayed = false, isLocal = true }
let battle = {
  modeRules = { group = "aviation" }, id = "battle",
  botPlan = { teams = [{ army = 1, players = [{ actor = "ally_0", id = 3, unit = "wingman_unit", airAi = { role = "fighter" } }] }] }
}
let byEid = { ["71"] = wingman }
let state = { airborne = true, returning = false, returnReason = "" }
let states = { ["71"] = state }
let tableRows = { ["0"] = leader, ["1"] = wingman }

function sync(rows, expectedReason = null, cover = false) {
  mod.reset()
  logs.clear()
  comp.wtoffline_air_ai__phase = 1
  mod.preAirUpdate(battle, rows, byEid, states, 1.0)
  mod.postAirUpdate(battle, rows, byEid, states, 1.0, {}, @(_r, _rows, _distance) false)
  let summary = logs.findvalue(@(s) s.contains("wingman ecs sync"))
  assert(summary != null)
  assert(summary.contains(cover ? "cmd=3" : "cmd=1"))
  if (expectedReason == null) {
    assert(comp.wtoffline_air_ai__phase == 9, "Player in native rows must allow phase 9")
    assert(comp.wtoffline_air_ai__target == "player_0")
    assert(mod.isWingmanOwned(71, comp, state, null))
    assert(summary.contains("commandWritten=1 appliedPhase9=1"))
  }
  else {
    assert(comp.wtoffline_air_ai__phase == 1)
    assert(summary.contains("commandWritten=0 appliedPhase9=0"))
    assert(summary.contains($"skipped=[ally_0_0:{expectedReason}]"), summary)
  }
}

sync(tableRows)
sync([leader, wingman])
sync({ ["1"] = wingman }, "no_player")
settings.formationFlight.useFollowTarget = false
sync(tableRows, "follow_off")
settings.formationFlight.useFollowTarget = true
comp.wtoffline_air_ai__cmHeld = true
sync(tableRows, "cm_held")
comp.wtoffline_air_ai__cmHeld = false
comp.wtoffline_air_ai__cmRollForced = true
sync(tableRows, "cm_roll")
comp.wtoffline_air_ai__cmRollForced = false
comp.wtoffline_wingman__terrainYieldSec <- 1.5
sync(tableRows, "terrain")
comp.wtoffline_wingman__terrainYieldSec = 0.0
settings.defaultCommand = "cover"
sync(tableRows, null, true)
sync({}, "no_player", true)

byEid["88"] <- { eid = 88, actorName = "enemy_0", aircraftName = "enemy_unit", isDead = false, team = 2 }
sync(tableRows, null, true)
function applyOrder(name, pursuing = false) {
  logs.clear()
  assert(mod.issueOrder(name, true))
  mod.postAirUpdate(battle, tableRows, byEid, states, 1.5, {}, @(_r, _rows, _distance) pursuing)
  return logs.findvalue(@(s) s.contains("wingman ecs sync"))
}
assert(applyOrder("cover").contains("cover=escort"))
class CloseContactPoint {
  function _sub(_other) { return this }
  function lengthSq() { return 10000.0 }
}
leader.team <- 1
leader.nativePos <- CloseContactPoint()
byEid["88"].nativePos <- CloseContactPoint()
byEid["88"].acquiredContact <- leader.eid.tostring()
contact.wtoffline_air_ai__contact = 0
mod.preAirUpdate(battle, tableRows, byEid, states, 1.1)
assert(!mod.issueOrder("attack", true))
assert(logs.findvalue(@(m) m.contains("rejected: no valid player contact acquiredEid=0 sensor=unknown")) != null)
contact.wtoffline_air_ai__contact = 88
mod.preAirUpdate(battle, tableRows, byEid, states, 1.2)
assert(logs.findvalue(@(m) m.contains("player contact eid=88 actor=enemy_0") && m.contains("rangeM=100")) != null)
comp.wtoffline_air_ai__keepCruise = true
let intercept = applyOrder("cover", true)
assert(intercept.contains("cover=intercept") && intercept.contains("tasks=[ally_0_0:intercept:enemy_0]"))
assert(comp.wtoffline_air_ai__phase == 2 && !comp.wtoffline_air_ai__keepCruise)
comp.wtoffline_air_ai__keepCruise = true
assert(applyOrder("attack").contains("tasks=[ally_0_0:attack:enemy_0]"))
assert(logs.findvalue(@(m) m.contains("source=player_contact sensor=unknown rangeM=100")) != null)
assert(comp.wtoffline_air_ai__phase == 2 && comp.wtoffline_air_ai__target == "enemy_0")
assert(!comp.wtoffline_air_ai__keepCruise)
assert(applyOrder("form_up").contains("appliedPhase9=1"))
comp.wtoffline_air_ai__keepCruise = true
assert(applyOrder("disperse").contains("tasks=[ally_0_0:native]"))
assert(comp.wtoffline_air_ai__phase == 1 && comp.wtoffline_air_ai__target == "battle_center")
assert(!comp.wtoffline_air_ai__keepCruise)
assert(applyOrder("hold_fire").contains("holdFire=true"))
assert(comp.wtoffline_wingman__holdFire)
assert(applyOrder("hold_fire").contains("holdFire=false"))
assert(applyOrder("toggle_sp_weapon").contains("allowSpWeapon=false"))
assert(!comp.wtoffline_wingman__allowSpWeapon)
assert(applyOrder("toggle_sp_weapon").contains("allowSpWeapon=true"))

let weapons = mod.getWheelMenuItems(false, "wingman_weapons")
assert(",".join(weapons.map(@(w) w.id)) == "hold_fire,toggle_sp_weapon,weapons_default")
let attacks = mod.getWheelMenuItems(false, "wingman_attack")
assert(",".join(attacks.map(@(w) w.id)) == "attack,cas")
applyOrder("hold_fire")
applyOrder("toggle_sp_weapon")
assert(comp.wtoffline_wingman__holdFire && !comp.wtoffline_wingman__allowSpWeapon)
assert(mod.tryHandleChatCommand("/spweapon"))
mod.postAirUpdate(battle, tableRows, byEid, states, 1.5, {})
assert(comp.wtoffline_wingman__holdFire && comp.wtoffline_wingman__allowSpWeapon)
assert(squadChat.top().text.contains("仍保持停火"))
assert(mod.tryHandleChatCommand("/weaponsdefault"))
applyOrder("cover")
assert(!comp.wtoffline_wingman__holdFire && comp.wtoffline_wingman__allowSpWeapon)
assert(squadChat.findvalue(@(r) r.self && r.text.contains("默认武器")) != null)
foreach (idx, key in ["finger_four", "wedge", "echelon_right", "trail", "spread"]) {
  if (idx == 0) applyOrder("disperse")
  applyOrder(key)
  assert(comp.wtoffline_wingman__formation == idx && comp.wtoffline_air_ai__phase == 9)
  let items = mod.getWheelMenuItems(false, "wingman_formation")
  assert(items[idx].id == key && items[idx].label.contains("[当前]"))
}
applyOrder("attack")
assert(mod.tryHandleChatCommand("/formation trail"))
mod.postAirUpdate(battle, tableRows, byEid, states, 2, {})
assert(comp.wtoffline_wingman__formation == 4 && comp.wtoffline_air_ai__phase == 2 && comp.wtoffline_air_ai__target == "enemy_0")
assert(mod.getWheelMenuItems(false, "wingman_formation")[3].label.contains("[预选]"))
applyOrder("rtb")
applyOrder("wedge")
mod.preAirUpdate(battle, tableRows, byEid, states, 2.1)
assert(state.returning && state.returnReason == "wingman_rtb")
applyOrder("cycle_formation")
assert(comp.wtoffline_wingman__command == 5 && comp.wtoffline_wingman__formation == 4)
state.returning = false
mod.preAirUpdate(battle, tableRows, byEid, states, 2.2)
mod.postAirUpdate(battle, tableRows, byEid, states, 2.2, {}, @(_a,_b,_c) false)
assert(comp.wtoffline_wingman__formation == 2 && comp.wtoffline_wingman__command == 3)

foreach (eid in [72, 73]) {
  let actor = $"ally_{eid}"
  extraPlanes[eid] <- clone comp
  extraPlanes[eid].unit__missionName = actor
  byEid[eid.tostring()] <- wingman.__merge({ eid, actorName = actor })
  states[eid.tostring()] <- clone state
  battle.botPlan.teams[0].players.append({ id = eid, actor, unit = "wingman_unit", airAi = {role = "fighter"} })
}
mod.preAirUpdate(battle, tableRows, byEid, states, 2.3)
applyOrder("form_up")
assert(mod.tryHandleChatCommand("/aerofollow"))
assert(comp.wtoffline_wingman__aeroStage == 1 && comp.wtoffline_wingman__slot == 0)
foreach (_eid, plane in extraPlanes)
  assert(plane.wtoffline_wingman__aeroStage == 1)
assert(mod.tryHandleChatCommand("/cobra"))
assert(comp.wtoffline_wingman__aeroStage == 2 && !mod.issueOrder("cobra_demo", true))
foreach (_eid, plane in extraPlanes)
  assert(plane.wtoffline_wingman__aeroStage == 0 && plane.wtoffline_air_ai__phase == 9)
foreach (stage in [1, 2, 3, 4, 5, 6, 7]) {
  comp.wtoffline_wingman__aeroStage = stage
  assert(mod.tryHandleChatCommand("/aeroabort") && comp.wtoffline_wingman__aeroStage == 0)
  assert(mod.issueOrder("cobra_demo", true))
}
comp.wtoffline_wingman__aeroStatus = "height"
comp.wtoffline_wingman__aeroStage = 0
mod.preAirUpdate(battle, tableRows, byEid, states, 2.4)
assert(squadChat.top().text.contains("离地高度不足") && !squadChat.top().self)
// Exercise game-coordinate selection and per-aircraft stores with three distinct entities.
class WorldPos {
  x = 0.0; y = 0.0; z = 0.0
  constructor(a,b,c) { this.x=a; this.y=b; this.z=c }
  function _sub(p) { let v = clone this; v.x-=p.x; v.y-=p.y; v.z-=p.z; return v }
  function lengthSq() { return this.x*this.x + this.y*this.y + this.z*this.z }
}
let savedPos = leader.nativePos
leader.nativePos = WorldPos(0,1200,0)
wingman.nativePos <- leader.nativePos
foreach (id,_plane in extraPlanes) byEid[id.tostring()].nativePos <- leader.nativePos
contact.wtoffline_wingman__leaderSelectedTarget <- 0
contact.wtoffline_wingman__leaderForward <- WorldPos(1,0,0)
function surface(id, name, kind, x, team=2) {
  surfaces[id] <- {unit__missionName=name, unit__className=kind, team,
    wtoffline_life__alive=true, wtoffline_life__delayed=false, wtoffline_life__pos=WorldPos(x,0,0)}
}
surface(91,"ship_a","ships/test",3000)
surface(92,"tank_b","tankModels/test",-1300)
surface(93,"neutral","tankModels/test",1500,0)
comp.wtoffline_wingman__casStores <- 2
comp.wtoffline_air_ai__gunRounds <- 90
extraPlanes[72].wtoffline_wingman__casStores <- 0
extraPlanes[72].wtoffline_air_ai__gunRounds <- 60
extraPlanes[73].wtoffline_wingman__casStores <- 0
extraPlanes[73].wtoffline_air_ai__gunRounds <- 0
function casTick() {
  mod.preAirUpdate(battle,tableRows,byEid,states,3.0)
  mod.postAirUpdate(battle,tableRows,byEid,states,3.0,{},@(_a,_b,_c) false)
}
contact.wtoffline_air_ai__contact = 0
casTick()
assert(mod.tryHandleChatCommand("/cas"))
casTick()
assert(comp.wtoffline_air_ai__phase==3 && comp.wtoffline_air_ai__target=="ship_a")
assert(extraPlanes[72].wtoffline_air_ai__phase==3 && extraPlanes[73].wtoffline_air_ai__phase==9)
assert(logs.findvalue(@(s) s.contains("mode=guns")) != null)
// Native air contact stays invalid for tanks. Only the human selection supplies this target.
contact.wtoffline_wingman__leaderSelectedTarget = 92
casTick()
assert(comp.wtoffline_air_ai__target=="tank_b")
applyOrder("hold_fire")
assert(comp.wtoffline_air_ai__phase==9 && comp.wtoffline_wingman__holdFire)
applyOrder("toggle_sp_weapon")
applyOrder("hold_fire")
assert(comp.wtoffline_air_ai__phase==3 && !comp.wtoffline_wingman__allowSpWeapon)
comp.wtoffline_air_ai__avoiding <- true
comp.wtoffline_air_ai__phase = 1
casTick()
assert(comp.wtoffline_air_ai__phase==1)
comp.wtoffline_air_ai__avoiding = false
surfaces[92].wtoffline_life__alive=false
casTick()
assert(comp.wtoffline_wingman__command==3 && comp.wtoffline_air_ai__phase==9)
surfaces.clear()
contact.wtoffline_air_ai__contact = 88
applyOrder("weapons_default")

foreach (key in ["finger_four","wedge","echelon_right","trail","spread"]) {
  applyOrder(key)
  applyOrder("spacing_standard")
  let baseOffset = comp.wtoffline_wingman__slotOffset
  foreach (preset,ratio in {tight=0.55,standard=1.0,wide=1.5}) {
    assert(mod.tryHandleChatCommand($"/spacing {preset}"))
    casTick()
    let pos = comp.wtoffline_wingman__slotOffset
    assert(math.fabs(pos.x-baseOffset.x*ratio)<0.02 && math.fabs(pos.y-baseOffset.y*ratio)<0.02 && math.fabs(pos.z-baseOffset.z*ratio)<0.02)
  }
}
settings.formationFlight.leaderSafetyRadiusM <- 210.0
settings.formationFlight.wingmanSeparationM <- 195.0
applyOrder("trail")
applyOrder("spacing_tight")
assert(mod.issueOrder("aerobatic_follow",true))
casTick()
let points = [comp.wtoffline_wingman__slotOffset, extraPlanes[72].wtoffline_wingman__slotOffset, extraPlanes[73].wtoffline_wingman__slotOffset]
foreach (i,p in points) {
  assert(p.x*p.x+p.y*p.y+p.z*p.z >= 209.99*209.99)
  for (local j=0;j<i;j++) {
    let q=points[j]
    assert((p.x-q.x)*(p.x-q.x)+(p.y-q.y)*(p.y-q.y)+(p.z-q.z)*(p.z-q.z) >= 194.99*194.99)
  }
}
assert(mod.issueOrder("aerobatic_abort",true))
foreach (_id,p in extraPlanes) assert(p.wtoffline_wingman__aeroStage==0)
settings.formationFlight.$rawdelete("leaderSafetyRadiusM")
settings.formationFlight.$rawdelete("wingmanSeparationM")
extraPlanes.clear()
leader.nativePos = savedPos
wingman.$rawdelete("nativePos")
battle.botPlan.teams[0].players.resize(1)

settings.defaultCommand = "form_up"
settings.rally <- { enableSafeTeleport = false, teleportThresholdM = 4500.0, teleportBackOffsetM = 600.0,
  teleportMinAglM = 250.0, teleportCooldownSec = 30.0 }
sync(tableRows)
assert(comp.wtoffline_wingman__rallyEnableSafeTeleport && comp.wtoffline_wingman__rallyTeleportThresholdM == 3500.0)
assert(comp.wtoffline_wingman__softLockEnabled && comp.wtoffline_wingman__guidedRejoinEnabled)
assert(comp.wtoffline_wingman__strongTrajectoryPrototype)
assert(comp.wtoffline_wingman__strongManeuverCueEnabled)
assert(comp.wtoffline_wingman__overshootThrottleLimit == 0.40 && comp.wtoffline_wingman__overshootAirbrakeLimit == 0.40)
settings.softLock <- { omegaAxisSign = [-1.0, 1.0, -1.0], offsetSlideMps = 28.0 }
settings.strongRejoin <- { maxBankDeg = 64.0, guidedRejoinEnabled = false, trajectoryPrototype = false, maneuverCueEnabled = false }
settings.speedMatching <- { overshootThrottleLimit = 0.55, overshootAirbrakeLimit = 0.25 }
settings.rally.teleportThresholdM = 5000.0
clock.msec += 2001
mod.preAirUpdate(battle, tableRows, byEid, states, 3.0)
mod.postAirUpdate(battle, tableRows, byEid, states, 3.0, {}, @(_r, _rows, _distance) false)
assert(!comp.wtoffline_wingman__rallyEnableSafeTeleport && comp.wtoffline_wingman__rallyTeleportThresholdM == 5000.0)
assert(!comp.wtoffline_wingman__guidedRejoinEnabled && comp.wtoffline_wingman__strongMaxBankDeg == 64.0)
assert(!comp.wtoffline_wingman__strongTrajectoryPrototype)
assert(!comp.wtoffline_wingman__strongManeuverCueEnabled)
assert(comp.wtoffline_wingman__overshootThrottleLimit == 0.55 && comp.wtoffline_wingman__overshootAirbrakeLimit == 0.25)
assert(comp.wtoffline_wingman__softLockOffsetSlideMps == 28.0)
let axes = comp.wtoffline_wingman__omegaAxisSign
assert(axes.x == -1.0 && axes.y == 1.0 && axes.z == -1.0)

leader.aircraftName <- "su47_s37"
class NativePoint {
  x = 0.0
  y = 0.0
  z = 0.0
  constructor(px, py, pz) {
    this.x = px
    this.y = py
    this.z = pz
  }
}
class NativeMatrix {
  rows = null
  constructor() {
    this.rows = [NativePoint(0, 0, 1), NativePoint(0, 1, 0), NativePoint(-1, 0, 0), NativePoint(0, 1000, 0)]
  }
  function _get(index) {
    return this.rows[index]
  }
}
let playerTm = NativeMatrix()
let botWeapon = @(unit) $"native_{unit}_air_to_air"
function botSpawnTm(x, z) {
  return [[1, 0, 0], [0, 1, 0], [0, 0, 1], [x, 1000, z]]
}
function bot(id, x, z, unit) {
  return { id, actor = $"ally_{id}", unit, weapon = "old", custom = "old", customMounts = [1],
    airFuel = {}, airAi = {role = "fighter", flightControls = {airbrake = false}}, spawnTm = botSpawnTm(x, z) }
}
let ahead = bot(0, 0, 15, "su_34")
let near = bot(1, 10, -20, "su_34")
let mid = bot(2, 0, -100, "su_34")
let far = bot(3, 0, -160, "su_34")
let enemy = bot(9, -10, 0, "su_34")
let roster = {
  id = "roster", unit = "su47_s37", modeRules = {group = "aviation", airAi = {}},
  botPlan = {teams = [{army = 1, players = [ahead, far, near, mid]}, {army = 2, players = [enemy]}]}
}
settings.squadRoster <- {matchPlayerAircraft = "same_unit"}
assert(mod.prepareSquadRoster(roster, playerTm, botWeapon))
assert(ahead.unit == "su_34" && enemy.unit == "su_34")
foreach (item in [near, mid, far]) {
  assert(item.unit == "su47_s37")
  assert(item.weapon == "native_su47_s37_air_to_air")
  assert(!("custom" in item) && !("customMounts" in item) && !("airFuel" in item))
}
let refreshed = clone roster
let missingPreset = bot(2, -100, 0, "su47_s37")
missingPreset.$rawdelete("weapon")
let existingPreset = bot(3, -160, 0, "su47_s37")
existingPreset.weapon = "existing_valid_preset"
refreshed.botPlan = {teams = [{army = 1, players = [bot(1, -20, 10, "some_new_jet"), missingPreset, existingPreset]}]}
assert(mod.syncSquadRoster(refreshed))
assert(refreshed.botPlan.teams[0].players[0].unit == "su47_s37")
assert(refreshed.botPlan.teams[0].players[0].weapon == "native_su47_s37_air_to_air")
assert(missingPreset.weapon == "native_su47_s37_air_to_air")
assert(existingPreset.weapon == "existing_valid_preset")

let related = bot(4, -20, 0, "su47orig_cube")
let unrelated = bot(5, -30, 0, "su_34")
roster.id = "family"
roster.botPlan.teams[0].players = [related, unrelated]
settings.squadRoster.matchPlayerAircraft = "same_family"
assert(mod.prepareSquadRoster(roster, playerTm, botWeapon))
assert(related.unit == "su47orig_cube" && unrelated.unit == "su47orig_cube")
assert(related.weapon == "old" && unrelated.weapon == "native_su47orig_cube_air_to_air")

aircraftTypes["su47_s37"] <- {kind="fighter",rating=10.0}
aircraftTypes["peer_x"] <- {kind="fighter",rating=10.3}
let peer = bot(7,-20,0,"peer_x"), other = bot(8,-30,0,"different")
roster.id = "class_fallback"
roster.botPlan.teams[0].players = [peer,other]
assert(mod.prepareSquadRoster(roster,playerTm,botWeapon) && other.unit=="peer_x")
roster.id = "no_peer"
roster.botPlan.teams[0].players = [bot(7,-20,0,"different")]
assert(mod.prepareSquadRoster(roster,playerTm,botWeapon) && roster.botPlan.teams[0].players[0].unit=="su47_s37")
let untouched = bot(6, -10, 0, "su_34")
roster.id = "off"
roster.botPlan.teams[0].players = [untouched]
settings.squadRoster.matchPlayerAircraft = "off"
assert(mod.prepareSquadRoster(roster, playerTm, @(_unit) assert(false, "off must not resolve weapon presets")))
assert(untouched.unit == "su_34" && untouched.weapon == "old")

settings.defaultCommand = "form_up"
settings.formationStartup.joinDelaySec = 3.0
settings.formationStartup.slotStaggerSec = 1.0
battle.unit <- "su47_s37"
battle.modeRules.airAi <- {}
battle.botPlan.teams[0].players = [bot(0, 0, -30, "wingman_unit"), bot(8, 0, -20, "wingman_unit")]
assert(mod.prepareSquadRoster(battle, playerTm, botWeapon))
mod.reset()
comp.wtoffline_air_ai__phase = 1
foreach (frame in [
    { time = 10.0, airborne = false, reason = "leader_ground" },
    { time = 11.0, airborne = true, reason = "join_delay" },
    { time = 14.0, airborne = true, reason = "join_delay" },
    { time = 15.0, airborne = true, reason = null } ]) {
  flight.airborne = frame.airborne
  logs.clear()
  mod.preAirUpdate(battle, tableRows, byEid, states, frame.time)
  mod.postAirUpdate(battle, tableRows, byEid, states, frame.time, {}, @(_r, _rows, _distance) false)
  if (frame.reason != null)
    assert(comp.wtoffline_air_ai__phase == 1)
  else
    assert(comp.wtoffline_wingman__slot == 1 && comp.wtoffline_air_ai__phase == 9)
  if (frame.reason != null && frame.time != 14.0)
    assert(logs.findvalue(@(s) s.contains(frame.reason)) != null)
}

let mainMenu = mod.getWheelMenuItems()
assert(mainMenu.len() == 8 && mainMenu[0].category == "wingman_rejoin")
foreach (index, id in ["wingman_attack", "cover", "disperse", "wingman_weapons", "wingman_formation", "wingman_aerobatics", "rtb"])
  assert((mainMenu[index + 1]?.id ?? mainMenu[index + 1]?.category) == id)
let postFormation = @() mod.postAirUpdate(battle, tableRows, byEid, states, 15.5, {}, @(_r, _rows, _distance) false)
clock.mission = 15.5
settings.rally.enableSafeTeleport = true
assert(mod.tryHandleChatCommand("/forcerejoin"))
postFormation()
let rejoinSeq = comp.wtoffline_wingman__forceRejoinSeq
assert(rejoinSeq > 0 && comp.wtoffline_air_ai__phase == 9)
assert(mod.issueOrder("hold_fire", true))
postFormation()
assert(comp.wtoffline_wingman__forceRejoinSeq == rejoinSeq)
assert(mod.issueOrder("disperse", true))
postFormation()
assert(comp.wtoffline_wingman__forceRejoinSeq == 0 && comp.wtoffline_air_ai__phase == 1)
assert(mod.issueOrder("force_rejoin", true))
state.returning = true
postFormation()
assert(comp.wtoffline_wingman__forceRejoinSeq > rejoinSeq && comp.wtoffline_air_ai__phase == 1)
assert(logs.findvalue(@(s) s.contains("ally_0_0:rtb")) != null)
clock.mission = 27.6
postFormation()
assert(comp.wtoffline_wingman__forceRejoinSeq == 0)
assert(logs.findvalue(@(s) s.contains("force rejoin window closed")) != null)
state.returning = false
settings.rally.enableSafeTeleport = false
assert(!mod.issueOrder("force_rejoin", true))

${radioExercise}
let threatClock = { now = 0, spectator = false, replay = false, killer = false, alive = true, offline = true }
let threatLogs = []
let threatEnv = {
  interop = {},
  wtofflineThreatArg = @(_) threatClock.offline ? "fixture" : null,
  wtofflineThreatTime = @() threatClock.now,
  wtofflineWingmanThreatLog = @(msg) threatLogs.append(msg),
  isSpectatorMode = { get = @() threatClock.spectator },
  isPlayingReplay = { get = @() threatClock.replay },
  isInKillerCamera = { get = @() threatClock.killer },
  isUnitAlive = { get = @() threatClock.alive },
  playerUnitName = { get = @() "fixture_plane" }
}
let probe = compilestring(${JSON.stringify(threatScript)}, "wingman_threat_probe.nut", threatEnv)()
assert(threatLogs.len() == 1 && threatLogs[0].contains("probe ready"))
probe.updateRwrTarget(0, 0.1, 0.2, 0.0, 0.0, true, true, true, 0)
assert(threatLogs.len() == 3 && threatLogs[1].contains("signal=radar_track") && threatLogs[2].contains("signal=radar_launch"))
probe.updateRwrTarget(0, 0.1, 0.2, 0.0, 0.0, true, true, true, 0)
assert(threatLogs.len() == 3)
probe.updateMlwsTarget(0, 0.1, 0.2, 0.0, 0.0, false, false, false, 0, 0, 0.4)
assert(threatLogs.len() == 3)
threatClock.now = 800
threatClock.spectator = true
probe.updateMlwsTarget(0, 0.1, 0.2, 0.0, 0.0, true, false, false, 0, 0, 0.4)
assert(threatLogs.len() == 3)
threatClock.spectator = false
probe.updateMlwsTarget(0, 0.1, 0.2, 0.0, 0.0, true, false, false, 0, 0, 0.4)
assert(threatLogs.len() == 4 && threatLogs[3].contains("signal=missile_warning") && threatLogs[3].contains("unit=fixture_plane"))

// Enemy player aggression tests (off / standard / aggressive / hunter / maxChasers / airfield defense / chat)
leader.nativePos = WorldPos(0.0, 1500.0, 0.0)
function mkEnemy(eid, actor, x, role = "fighter", phase = 1, returning = false) {
  let pos = WorldPos(x, 1500.0, 0.0)
  enemyPlanes[eid] <- {
    unit__missionName = actor, team = 2,
    wtoffline_life__alive = true, wtoffline_life__delayed = false,
    wtoffline_life__pos = pos,
    wtoffline_air_ai__phase = phase, wtoffline_air_ai__target = phase == 2 ? "ally_9" : "battle_center",
    wtoffline_air_ai__keepCruise = true, wtoffline_wingman__focusPlayer = false
  }
  byEid[eid.tostring()] <- { eid, actorName = actor, aircraftName = "enemy_jet", isDead = false, team = 2, nativePos = pos }
  states[eid.tostring()] <- { airborne = true, returning = returning, phase = phase, target = enemyPlanes[eid].wtoffline_air_ai__target }
  return { id = eid, actor = actor, unit = "enemy_jet", airAi = { role = role } }
}
let enemyTeamPlayers = [
  mkEnemy(201, "enemy_1", 8000.0, "fighter", 1, false),
  mkEnemy(202, "enemy_2", 14000.0, "interceptor", 2, false),
  mkEnemy(203, "enemy_3", 26000.0, "fighter", 1, false),
  mkEnemy(204, "enemy_4", 45000.0, "bvr", 1, false),
  mkEnemy(205, "enemy_5", 5000.0, "bomber", 1, false),
  mkEnemy(206, "enemy_6", 6000.0, "fighter", 1, true)
]
battle.botPlan.teams = [
  battle.botPlan.teams[0],
  { army = 2, players = enemyTeamPlayers }
]
battle.modeRules.map <- { airfields = { t1 = [{ tm = [[1,0,0],[0,1,0],[0,0,1],[-50000.0,0.0,0.0]] }] } }
function tickAggro(t = 20.0) {
  clock.msec += 2100
  mod.preAirUpdate(battle, tableRows, byEid, states, t)
  mod.postAirUpdate(battle, tableRows, byEid, states, t, {}, @(_r, _rows, _d) false)
}
settings.enemyPlayerAggro <- { mode = "off", maxChasers = 2 }
tickAggro(20.0)
assert(!enemyPlanes[201].wtoffline_wingman__focusPlayer && enemyPlanes[201].wtoffline_air_ai__phase == 1)

settings.enemyPlayerAggro <- { mode = "standard", maxChasers = 2 }
tickAggro(21.0)
assert(enemyPlanes[201].wtoffline_wingman__focusPlayer && enemyPlanes[201].wtoffline_air_ai__target == "player_0")
assert(!enemyPlanes[202].wtoffline_wingman__focusPlayer && !enemyPlanes[203].wtoffline_wingman__focusPlayer)
assert(!enemyPlanes[205].wtoffline_wingman__focusPlayer && !enemyPlanes[206].wtoffline_wingman__focusPlayer)

settings.enemyPlayerAggro <- { mode = "aggressive", maxChasers = 3 }
tickAggro(22.0)
assert(enemyPlanes[201].wtoffline_wingman__focusPlayer && enemyPlanes[202].wtoffline_wingman__focusPlayer && enemyPlanes[203].wtoffline_wingman__focusPlayer)
assert(!enemyPlanes[204].wtoffline_wingman__focusPlayer && !enemyPlanes[205].wtoffline_wingman__focusPlayer && !enemyPlanes[206].wtoffline_wingman__focusPlayer)

assert(mod.tryHandleChatCommand("/aggro hunter") && mod.tryHandleChatCommand("/aggromax 4"))
tickAggro(23.0)
assert(enemyPlanes[204].wtoffline_wingman__focusPlayer && !enemyPlanes[205].wtoffline_wingman__focusPlayer && !enemyPlanes[206].wtoffline_wingman__focusPlayer)

leader.nativePos = WorldPos(-51000.0, 1500.0, 0.0)
tickAggro(24.0)
foreach (_id, ep in enemyPlanes)
  assert(!ep.wtoffline_wingman__focusPlayer)

print("WINGMAN_FORMATION_OK")
`;

(async () => {
  const bytes = [];
  const sink = (byte) => { if (byte !== null) bytes.push(byte); };
  const vm = await runner({ preRun: [module => module.FS.init(null, sink, sink)] });
  const status = vm.ccall("quirrel_eval", "number", ["string", "number"], [program, 10000]);
  const output = Buffer.from(bytes).toString("utf8");
  console.log(output);
  if (status !== 0 || !output.includes("WINGMAN_FORMATION_OK")) process.exitCode = 1;
})().catch(error => { console.error(error); process.exitCode = 1; });
