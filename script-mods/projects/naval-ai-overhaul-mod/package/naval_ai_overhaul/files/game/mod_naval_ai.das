require ecs
require app
require math
require math.base
require strings
require daslib/strings_boost
require daslib/type_traits
require DagorMath
require DagorDataBlock
require Mission
require Unit
require MPlayer
require IGroundModel
require WarShipModel
require WTDamageModel
require dm
require Dacoll
require CollisionTraces
require level
require %game.unit.repair_system_common
require %game.unit.repair_system_events
require %game.unit.extinguish_system_common
require %game.unit.extinguish_system_events
require %game.unit.unit_events
require %game.unit.ship_events
require %appGame.es.mod_naval_ai_policy_common

def private wtoffline_naval_is_ship_unit(unit : Unit const?) : bool
  if unit == null
    return false
  static_if typeinfo has_field<isShip>(*unit) || typeinfo safe_has_property<isShip>(*unit)
    return unit.isShip
  else
    return as_ship(unit) != null

def private wtoffline_naval_is_human_unit(unit : Unit const?) : bool
  if unit == null
    return false
  static_if typeinfo has_field<isHumanPlayer>(*unit) || typeinfo safe_has_property<isHumanPlayer>(*unit)
    return unit.isHumanPlayer
  else
    return false

def private wtoffline_naval_is_delayed_unit(unit : Unit const?) : bool
  if unit == null
    return true
  static_if typeinfo has_field<isDelayed>(*unit) || typeinfo safe_has_property<isDelayed>(*unit)
    return unit.isDelayed
  else
    return false

def private wtoffline_naval_unit_uid(unit : Unit const?; fallbackEid : EntityId) : int
  if unit != null
    static_if typeinfo has_field<id>(*unit) || typeinfo safe_has_property<id>(*unit)
      return int(unit.id)
  return int(uint(fallbackEid))

def private wtoffline_naval_horiz_speed(unit : Unit const?) : float
  if unit == null
    return 0.0
  static_if typeinfo has_field<vel>(*unit) || typeinfo safe_has_property<vel>(*unit)
    let v = unit.vel
    return sqrt(v.x * v.x + v.z * v.z)
  else
    return 0.0

// The GUI arms only the profile's confirmed deployment. Keep the consumed
// life in the server module, because changeUnit can replace the player entity.
var g_naval_spawn_battle = 0
var g_naval_spawn_life = -1

[es(tag=server, no_order)]
def wtoffline_naval_player_spawn_es(act : UpdateStageInfoAct;
                                     eid : EntityId;
                                     unit__ref : UnitRef;
                                     unit__missionName : string;
                                     unit__className : string;
                                     wtoffline_naval_player__battleKey : int;
                                     wtoffline_naval_player__spawnIndex : int;
                                     wtoffline_naval_player__targetKmh : float;
                                     var wtoffline_naval_player__probe : float&)
  if wtoffline_naval_player__spawnIndex < 0 || wtoffline_naval_player__targetKmh <= 0.0
    wtoffline_naval_player__probe = 0.0
    return
  let unit = unit__ref.unit
  if unit == null || !unit.isAlive || !wtoffline_naval_is_ship_unit(unit) || !wtoffline_naval_is_human_unit(unit) || wtoffline_naval_is_delayed_unit(unit)
    return
  let localPlayer = player_get_local()
  if localPlayer == null
    return
  let controlled = getControlledUnit(*localPlayer)
  if controlled == null || controlled.eid != eid
    return
  static_if typeinfo has_field<isLoading>(*unit) || typeinfo safe_has_property<isLoading>(*unit)
    if unit.isLoading
      return
  static_if typeinfo has_field<vel>(*unit) || typeinfo safe_has_property<vel>(*unit)
    let battle = wtoffline_naval_player__battleKey
    let life = wtoffline_naval_player__spawnIndex
    let speedMps = wtoffline_naval_horiz_speed(unit)
    if g_naval_spawn_battle == battle && life <= g_naval_spawn_life
      if life == g_naval_spawn_life && wtoffline_naval_player__probe > 0.0
        wtoffline_naval_player__probe -= act.dt
        if wtoffline_naval_player__probe <= 0.0
          print("WTOFFLINE naval player spawn boost actor={unit__missionName} hull={unit__className} battle={battle} life={life} targetKmh={wtoffline_naval_player__targetKmh} sampledMps={speedMps} command=unitSetProperties\n")
      return
    g_naval_spawn_battle = battle
    g_naval_spawn_life = life
    wtoffline_naval_player__probe = 0.0
    if !naval_player_spawn_should_boost(speedMps)
      return
    using() <| $(var properties : DataBlock)
      add(properties, "object", unit__missionName)
      add(properties, "startFullSpeed", true)
      add(properties, "speed", wtoffline_naval_player__targetKmh)
      add(properties, "throttle", 60.0)
      call_mission_action("unitSetProperties", properties)
    wtoffline_naval_player__probe = 1.0

def private wtoffline_naval_ship_incapacitated(ship : WarShipModel const?) : bool
  if ship == null
    return true
  var blocked = false
  static_if typeinfo has_field<isVeryFewCrew>(*ship) || typeinfo safe_has_property<isVeryFewCrew>(*ship)
    if ship.isVeryFewCrew
      blocked = true
  static_if typeinfo has_field<isCoverDestroyed>(*ship) || typeinfo safe_has_property<isCoverDestroyed>(*ship)
    if ship.isCoverDestroyed
      blocked = true
  return blocked

def private wtoffline_naval_app_time() : float
  let app = get_app()
  if app == null
    return 0.0
  static_if typeinfo has_field<usefulTotalTime>(*app) || typeinfo safe_has_property<usefulTotalTime>(*app)
    return float(app.usefulTotalTime)
  else
    return 0.0

def private wtoffline_naval_is_ai_actor(name : string) : bool
  return starts_with(name, "ally_") || starts_with(name, "enemy_")

def private wtoffline_naval_water_depth(pos : float3; waterLevel : float) : float
  let traceStart = float3(pos.x, waterLevel + 500.0, pos.z)
  var groundDistance = 1500.0
  if !tracedown_normalized(traceStart, groundDistance, ETF_LMESH | ETF_HEIGHTMAP)
    return 1000.0
  return waterLevel - (traceStart.y - groundDistance)

def private wtoffline_naval_rotate_xz(fwd : float3; angle : float) : float3
  let c = cos(angle)
  let s = sin(angle)
  return float3(fwd.x * c - fwd.z * s, 0.0, fwd.z * c + fwd.x * s)

def private wtoffline_naval_terrain_blocked(pos : float3; dir : float3; waterY : float; dist : float) : bool
  var hdir = float3(dir.x, 0.0, dir.z)
  if length_sq(hdir) < 0.001
    return false
  hdir = normalize(hdir)
  let solids = ETF_LMESH | ETF_HEIGHTMAP | ETF_RI | ETF_RI_PHYS | ETF_STRUCTURES
  let low = float3(pos.x, max(pos.y, waterY) + 3.0, pos.z)
  let high = float3(pos.x, max(pos.y, waterY) + 9.0, pos.z)
  return rayhit_normalized(low, hdir, dist, solids, -1) || rayhit_normalized(high, hdir, dist, solids, -1)

def private wtoffline_naval_has_direct_gunnery_target(selfEid : EntityId;
                                                      selfTeam : int;
                                                      selfPos : float3;
                                                      waterY : float;
                                                      maxRange : float) : bool
  var found = false
  let rangeSq = maxRange * maxRange
  let eye = float3(selfPos.x, max(selfPos.y, waterY) + 18.0, selfPos.z)
  let mask = ETF_LMESH | ETF_HEIGHTMAP
  query() <| $ [es] (eid aka otherEid : EntityId;
                     team aka otherTeam : int;
                     unit__ref aka otherUnit : UnitRef)
    if found || otherEid == selfEid || otherTeam == selfTeam || (otherTeam != 1 && otherTeam != 2)
      return
    let ounit = otherUnit.unit
    if ounit == null || !ounit.isAlive || wtoffline_naval_is_delayed_unit(ounit) || !wtoffline_naval_is_ship_unit(ounit)
      return
    let dx = ounit.pos.x - selfPos.x
    let dz = ounit.pos.z - selfPos.z
    let dSq = dx * dx + dz * dz
    if dSq <= 1.0 || dSq > rangeSq
      return
    let tgt = float3(ounit.pos.x, max(ounit.pos.y, waterY) + 12.0, ounit.pos.z)
    let delta = tgt - eye
    let dLen = length(delta)
    if dLen <= 1.0
      return
    let dir = delta / dLen
    if !rayhit_normalized(eye, dir, max(10.0, dLen - 25.0), mask, -1)
      found = true
  return found

[es(tag=server)]
def wtoffline_naval_combat_es(evt : EventUnitDamage;
                              eid : EntityId;
                              team : int;
                              wtoffline_naval_ai__crossAggro : bool;
                              wtoffline_naval_ai__targetBias : int;
                              var wtoffline_naval_ai__attacker : int&;
                              var wtoffline_naval_ai__threat : float&;
                              var wtoffline_naval_ai__hitAt : float&;
                              var wtoffline_naval_ai__targetThink : float&;
                              wtoffline_naval_ai__enabled : bool;
                              var wtoffline_naval_ai__lastCombatAt : float&)
  if !wtoffline_naval_ai__enabled || evt.damage <= 0.0
    return
  let now = wtoffline_naval_app_time()
  wtoffline_naval_ai__lastCombatAt = now
  if !!evt.offender.eid && evt.offender.eid != eid
    query(evt.offender.eid) <| $ [es] (team aka offenderTeam : int;
                                       wtoffline_naval_ai__enabled aka offEnabled : bool;
                                       var wtoffline_naval_ai__lastCombatAt aka offLastCombatAt : float&)
      if offenderTeam != team && (offenderTeam == 1 || offenderTeam == 2) && wtoffline_naval_ai__crossAggro && wtoffline_naval_ai__targetBias >= 0
        let attacker = int(uint(evt.offender.eid))
        let previous = attacker == wtoffline_naval_ai__attacker ? naval_decayed_threat(wtoffline_naval_ai__threat, now - wtoffline_naval_ai__hitAt) : 0.0
        wtoffline_naval_ai__threat = naval_hit_threat(previous, float(evt.damage))
        wtoffline_naval_ai__attacker = attacker
        wtoffline_naval_ai__hitAt = now
        if previous < 76.0 && wtoffline_naval_ai__threat >= 76.0
          wtoffline_naval_ai__targetThink = 0.0
      if offEnabled
        offLastCombatAt = now

def private wtoffline_naval_send_move(actor : string; targetArea : string)
  using() <| $(var move : DataBlock)
    add(move, "object", actor)
    add(move, "target", targetArea)
    add(move, "shouldKeepFormation", false)
    call_mission_action("unitMoveTo", move)

def private wtoffline_naval_apply_properties(actor : string;
                                             accuracy : float;
                                             rate : float;
                                             speedKmh : float)
  using() <| $(var blk : DataBlock)
    add(blk, "object", actor)
    add(blk, "aiEnabled", true)
    add(blk, "checkVisibilityTarget", true)
    add(blk, "avoidFriendlyFire", true)
    add(blk, "avoidObstacles", true)
    add(blk, "advancedCollisionAvoidance", true)
    add(blk, "ignoreCollisions", false)
    add(blk, "movementTraceRI", true)
    add(blk, "lockSpeed", false)
    add(blk, "startFullSpeed", true)
    add(blk, "speed", speedKmh)
    add(blk, "targetAir", true)
    add(blk, "targetGnd", true)
    add(blk, "useAuxWeapon", true)
    add(blk, "attack_type", "fire_at_will")
    add(blk, "accuracy", accuracy)
    add(blk, "effShootingRate", rate)
    call_mission_action("unitSetProperties", blk)

def private wtoffline_naval_issue_attack(actor : string; target : string; attract : bool; randomFire : bool)
  using() <| $(var attack : DataBlock)
    add(attack, "object", actor)
    add(attack, "target", target)
    add(attack, "playerAttracted", attract)
    add(attack, "fireRandom", randomFire)
    call_mission_action("unitAttackTarget", attack)

// Kept in its own ECS system to stay below the engine's per-query component limit.
[es(tag=server, no_order)]
def wtoffline_naval_target_es(act : UpdateStageInfoAct; eid : EntityId; team : int;
                              unit__ref : UnitRef; wtoffline_naval_ai__actor : string; wtoffline_naval_ai__treeLoaded : bool;
                              wtoffline_naval_ai__enabled : bool; wtoffline_naval_ai__classTier : int;
                              wtoffline_naval_ai__targetBias : int; wtoffline_naval_ai__crossAggro : bool;
                              wtoffline_naval_ai__playerFocus : int;
                              var wtoffline_naval_ai__attacker : int&; var wtoffline_naval_ai__threat : float&;
                              wtoffline_naval_ai__hitAt : float; var wtoffline_naval_ai__targetThink : float&;
                              var wtoffline_naval_ai__locked : int&; var wtoffline_naval_ai__switchAt : float&;
                              var wtoffline_naval_ai__targetLife : int&)
  let unit = unit__ref.unit
  if !wtoffline_naval_ai__enabled || unit == null || !unit.isAlive || wtoffline_naval_is_delayed_unit(unit)
    wtoffline_naval_ai__targetLife = -1
    wtoffline_naval_ai__locked = -2
    wtoffline_naval_ai__attacker = -1
    wtoffline_naval_ai__threat = 0.0
    return
  let actor = wtoffline_naval_ai__actor
  if !wtoffline_naval_ai__treeLoaded || actor.empty() || wtoffline_naval_is_human_unit(unit)
    return
  let life = wtoffline_naval_unit_uid(unit, eid)
  if life != wtoffline_naval_ai__targetLife
    wtoffline_naval_ai__locked = -2
    wtoffline_naval_ai__targetThink = 0.0
    wtoffline_naval_ai__targetLife = life
    wtoffline_naval_ai__attacker = -1
    wtoffline_naval_ai__threat = 0.0
  let squad = team == 1 ? "bot_air_targets_enemy" : "bot_air_targets_ally"
  if wtoffline_naval_ai__targetBias < 0
    if wtoffline_naval_ai__locked != -1 && wtoffline_naval_ai__locked != -2
      wtoffline_naval_issue_attack(actor, squad, false, true)
    wtoffline_naval_ai__locked = -1
    return
  wtoffline_naval_ai__targetThink -= act.dt
  if wtoffline_naval_ai__targetThink > 0.0
    return
  wtoffline_naval_ai__targetThink = 4.0 + float(uint(eid) % 11u) * 0.1
  let now = wtoffline_naval_app_time()
  let last = wtoffline_naval_ai__locked
  let focus = wtoffline_naval_ai__playerFocus
  let holdRange = naval_gunnery_hold_range(wtoffline_naval_ai__classTier)
  let eye = unit.pos + float3(0.0, 18.0, 0.0)
  var best = -1
  var bestActor = ""
  var bestScore = -1.0e9
  var bestThreat = 0.0
  var bestTier = 0
  var bestPlayer = false
  var attract = false
  var currentLegal = false
  query() <| $ [es] (eid aka candidate : EntityId; team aka side : int; unit__ref aka refUnit : UnitRef;
                     unit__missionName aka missionName : string; wtoffline_naval_ai__actor aka configuredActor : string;
                     wtoffline_naval_ai__classTier aka tier : int)
    if side == team || (side != 1 && side != 2) || candidate == eid || missionName.empty() || tier <= 0
      return
    let other = refUnit.unit
    if other == null || !other.isAlive || wtoffline_naval_is_delayed_unit(other) || !wtoffline_naval_is_ship_unit(other)
      return
    let player = wtoffline_naval_is_human_unit(other)
    let target = player && (missionName == "player" || missionName == "player_0") ? "player" : configuredActor.empty() ? missionName : configuredActor
    let delta = other.pos + float3(0.0, 12.0, 0.0) - eye
    let distance = length(delta)
    if distance <= 1.0
      return
    let dir = delta / distance
    let visible = !rayhit_normalized(eye, dir, max(1.0, distance - 25.0), ETF_LMESH | ETF_HEIGHTMAP, -1)
    let id = int(uint(candidate))
    let locked = id == last
    currentLegal = currentLegal || locked
    let diff = abs(tier - wtoffline_naval_ai__classTier)
    let threat = id == wtoffline_naval_ai__attacker ? naval_decayed_threat(wtoffline_naval_ai__threat, now - wtoffline_naval_ai__hitAt) : 0.0
    let impaired = wtoffline_naval_ship_incapacitated(as_ship(other))
    let score = naval_target_score(diff, wtoffline_naval_ai__targetBias, wtoffline_naval_ai__crossAggro, focus, player, distance / holdRange, visible, impaired, locked, threat)
    if score > bestScore || (score == bestScore && id < best)
      best = id
      bestActor = target
      bestScore = score
      bestThreat = threat
      bestTier = tier
      bestPlayer = player
      attract = naval_attract_player(player, visible, focus, diff)
  if best == last || (best != -1 && naval_keep_lock(currentLegal, now - wtoffline_naval_ai__switchAt, bestThreat))
    return
  wtoffline_naval_ai__locked = best
  wtoffline_naval_ai__switchAt = now
  let chosen = best == -1 ? squad : bestActor
  wtoffline_naval_issue_attack(actor, chosen, attract, best == -1)
  print("WTOFFLINE naval target {actor} -> {chosen} (tier={bestTier}, score={bestScore}, aggro={bestThreat}, isPlayer={bestPlayer})\n")

def private wtoffline_naval_issue_evade(unit : Unit?; dir : float3; distance : float; speedMps : float)
  var targetTm = unit.unitTm
  var dest = unit.pos + dir * distance
  dest.y = get_water_level()
  targetTm[0] = dir
  targetTm[1] = float3(0.0, 1.0, 0.0)
  targetTm[2] = float3(-dir.z, 0.0, dir.x)
  targetTm[3] = dest
  set_destination_way_point(unit, "USE_SPLINE", targetTm, speedMps)

[es(tag=server, no_order)]
def wtoffline_naval_ai_es(act : UpdateStageInfoAct;
                          eid : EntityId;
                          var unit__ref : UnitRef&;
                          unit__missionName : string;
                          unit__className : string;
                          team : int;
                          wtoffline_naval_ai__enabled : bool;
                          wtoffline_naval_ai__classTier : int;
                          wtoffline_naval_ai__actor : string;
                          wtoffline_naval_ai__accuracy : float;
                          wtoffline_naval_ai__skill : int;
                          wtoffline_naval_ai__crewSkillK : float;
                          wtoffline_naval_ai__formationSlot : int;
                          wtoffline_naval_ai__rate : float;
                          wtoffline_naval_ai__useShipBot : bool;
                          wtoffline_naval_ai__treeName : string;
                          wtoffline_naval_ai__navigate : bool;
                          wtoffline_naval_ai__stuckWindow : float;
                          wtoffline_naval_ai__deepStuckWindow : float;
                          wtoffline_naval_ai__combatHoldSec : float;
                          wtoffline_naval_ai__deepThreshold : float;
                          wtoffline_naval_ai__stuckMinMove : float;
                          wtoffline_naval_ai__capitalArrival : float;
                          wtoffline_naval_ai__smallArrival : float;
                          wtoffline_naval_ai__lookAhead : float;
                          wtoffline_naval_ai__minDepth : float;
                          wtoffline_naval_ai__cruiseSpeedKmh : float;
                          wtoffline_naval_ai__boatsNearest : bool;
                          wtoffline_naval_ai__destroyersSupport : bool;
                          wtoffline_naval_ai__capitalsFlank : bool;
                          wtoffline_naval_ai__repairing : bool;
                          var wtoffline_naval_ai__lastCombatAt : float&;
                          var wtoffline_naval_ai__lastUnitId : int&;
                          var wtoffline_naval_ai__treeLoaded : bool&;
                          var wtoffline_naval_ai__navThink : float&;
                          var wtoffline_naval_ai__progressTime : float&;
                          var wtoffline_naval_ai__progressOrigin : float3&;
                          var wtoffline_naval_ai__unstuckUntil : float&;
                          var wtoffline_naval_ai__unstuckCooldown : float&;
                          var wtoffline_naval_ai__unstuckSide : float&;
                          var wtoffline_naval_ai__unstuckCount : int&;
                          var wtoffline_naval_ai__shallowCount : int&;
                          var wtoffline_naval_ai__consecutiveStucks : int&;
                          var wtoffline_naval_ai__lastGoal : das_string&;
                          var wtoffline_naval_ai__goalIndex : int&;
                          var wtoffline_naval_ai__diagnosed : bool&)
  let unit = unit__ref.unit
  if !wtoffline_naval_ai__enabled || unit == null || !unit.isAlive || wtoffline_naval_is_delayed_unit(unit) || !wtoffline_naval_is_ship_unit(unit) || wtoffline_naval_is_human_unit(unit) || !wtoffline_naval_is_ai_actor(unit__missionName)
    if unit == null || !unit.isAlive
      wtoffline_naval_ai__treeLoaded = false
      wtoffline_naval_ai__lastGoal := ""
      wtoffline_naval_ai__goalIndex = -1
      wtoffline_naval_ai__progressTime = 0.0
      wtoffline_naval_ai__unstuckUntil = 0.0
      wtoffline_naval_ai__consecutiveStucks = 0
      wtoffline_naval_ai__lastCombatAt = -1000.0
    return

  let curUnitId = wtoffline_naval_unit_uid(unit, eid)
  if curUnitId != wtoffline_naval_ai__lastUnitId
    wtoffline_naval_ai__lastUnitId = curUnitId
    wtoffline_naval_ai__treeLoaded = false
    wtoffline_naval_ai__diagnosed = false
    wtoffline_naval_ai__lastGoal := ""
    wtoffline_naval_ai__goalIndex = -1
    wtoffline_naval_ai__progressOrigin = unit.pos
    wtoffline_naval_ai__progressTime = 0.0
    wtoffline_naval_ai__unstuckUntil = 0.0
    wtoffline_naval_ai__unstuckCooldown = 0.0
    wtoffline_naval_ai__consecutiveStucks = 0
    wtoffline_naval_ai__lastCombatAt = -1000.0

  let speedKmh = wtoffline_naval_ai__cruiseSpeedKmh > 1.0 ? wtoffline_naval_ai__cruiseSpeedKmh : naval_cruise_speed_kmh(wtoffline_naval_ai__classTier)
  if !wtoffline_naval_ai__treeLoaded
    let tree = !wtoffline_naval_ai__treeName.empty() ? wtoffline_naval_ai__treeName : "offlineShipBot"
    if wtoffline_naval_ai__useShipBot
      using() <| $(var behavior : DataBlock)
        add(behavior, "objects", unit__missionName)
        add(behavior, "name", tree)
        call_mission_action("unitLoadBehTree", behavior)
    wtoffline_naval_apply_properties(unit__missionName, wtoffline_naval_ai__accuracy, wtoffline_naval_ai__rate, speedKmh)
    set_unit_attack_type(unit, "fire_at_will")
    wtoffline_naval_ai__treeLoaded = true
    wtoffline_naval_ai__progressOrigin = unit.pos
    wtoffline_naval_ai__progressTime = 0.0
    if !wtoffline_naval_ai__diagnosed
      wtoffline_naval_ai__diagnosed = true
      print("WTOFFLINE naval AI initialized actor={unit__missionName} unit={unit__className} tier={wtoffline_naval_ai__classTier} army={team} accuracy={wtoffline_naval_ai__accuracy} rate={wtoffline_naval_ai__rate} skill={wtoffline_naval_ai__skill} crewSkillK={wtoffline_naval_ai__crewSkillK} flank={wtoffline_naval_ai__capitalsFlank} tree={tree} speedKmh={speedKmh}\n")

  if !wtoffline_naval_ai__navigate
    return
  wtoffline_naval_ai__navThink -= act.dt
  if wtoffline_naval_ai__navThink > 0.0
    return
  let tickDt = 1.0
  wtoffline_naval_ai__navThink = tickDt

  let now = wtoffline_naval_app_time()
  let speedMps = speedKmh / 3.6
  let safeDepth = naval_min_safe_depth(wtoffline_naval_ai__classTier, wtoffline_naval_ai__minDepth)

  var fwd = float3(unit.unitTm[0].x, 0.0, unit.unitTm[0].z)
  if length_sq(fwd) < 0.001
    fwd = float3(1.0, 0.0, 0.0)
  else
    fwd = normalize(fwd)

  let waterY = get_water_level()
  let look = max(60.0, wtoffline_naval_ai__lookAhead)
  let depthHere = wtoffline_naval_water_depth(unit.pos, waterY)
  let depthNear = wtoffline_naval_water_depth(unit.pos + fwd * (look * 0.45), waterY)
  let depthFar = wtoffline_naval_water_depth(unit.pos + fwd * look, waterY)
  let depthCenter = min(depthNear, depthFar)
  let leftDir = wtoffline_naval_rotate_xz(fwd, 0.785398)
  let rightDir = wtoffline_naval_rotate_xz(fwd, -0.785398)
  let depthLeft = wtoffline_naval_water_depth(unit.pos + leftDir * (look * 0.75), waterY)
  let depthRight = wtoffline_naval_water_depth(unit.pos + rightDir * (look * 0.75), waterY)
  let minSurroundingDepth = min(depthHere, min(depthCenter, min(depthLeft, depthRight)))

  let goalStr = string(wtoffline_naval_ai__lastGoal)
  let hasActiveGoal = !goalStr.empty() && goalStr != "__unstuck__" && goalStr != "__shallow__"
  var distToGoal = -1.0
  var goalDir = fwd
  if hasActiveGoal
    let goalPos = get_area_center_by_name(goalStr)
    if goalPos != float3(0.0)
      let gx = goalPos.x - unit.pos.x
      let gz = goalPos.z - unit.pos.z
      distToGoal = sqrt(gx * gx + gz * gz)
      if distToGoal > 1.0
        goalDir = float3(gx / distToGoal, 0.0, gz / distToGoal)

  let arrivalRadius = naval_arrival_radius(wtoffline_naval_ai__classTier, wtoffline_naval_ai__capitalArrival, wtoffline_naval_ai__smallArrival)
  let deepThresh = max(safeDepth * 3.0, wtoffline_naval_ai__deepThreshold)
  let speedMpsCur = wtoffline_naval_horiz_speed(unit)
  let nearShallow = minSurroundingDepth < max(6.0, deepThresh)
  var terrainBlocked = wtoffline_naval_terrain_blocked(unit.pos, fwd, waterY, 140.0)
  if !terrainBlocked && hasActiveGoal && distToGoal > 140.0
    terrainBlocked = wtoffline_naval_terrain_blocked(unit.pos, goalDir, waterY, 140.0)
  let recentCombat = wtoffline_naval_ai__lastCombatAt > 0.0 && (now - wtoffline_naval_ai__lastCombatAt) <= max(5.0, wtoffline_naval_ai__combatHoldSec)
  let hasGunneryLos = !nearShallow && !terrainBlocked && !recentCombat && wtoffline_naval_has_direct_gunnery_target(eid, team, unit.pos, waterY, naval_gunnery_hold_range(wtoffline_naval_ai__classTier))
  let inDeepCombat = recentCombat || hasGunneryLos

  // 1. Depth / terrain-block / active-goal / deep-gunnery-aware stall detection & backoff recovery
  let stall = naval_evaluate_stall(
    unit.pos,
    wtoffline_naval_ai__progressOrigin,
    wtoffline_naval_ai__progressTime,
    tickDt,
    wtoffline_naval_ai__stuckWindow,
    wtoffline_naval_ai__deepStuckWindow,
    wtoffline_naval_ai__stuckMinMove,
    minSurroundingDepth,
    deepThresh,
    hasActiveGoal,
    distToGoal,
    arrivalRadius,
    speedMpsCur,
    terrainBlocked,
    wtoffline_naval_ai__repairing,
    inDeepCombat,
    wtoffline_naval_ai__consecutiveStucks
  )
  if stall.resetOrigin
    wtoffline_naval_ai__progressOrigin = unit.pos
    if stall.kind == NAVAL_STUCK_NONE
      wtoffline_naval_ai__consecutiveStucks = 0
  wtoffline_naval_ai__progressTime = stall.nextTime
  if stall.kind != NAVAL_STUCK_NONE && now >= wtoffline_naval_ai__unstuckCooldown
    wtoffline_naval_ai__unstuckUntil = now + stall.evadeDuration
    wtoffline_naval_ai__unstuckCooldown = now + stall.cooldownSec
    wtoffline_naval_ai__unstuckSide = -wtoffline_naval_ai__unstuckSide
    wtoffline_naval_ai__unstuckCount++
    wtoffline_naval_ai__consecutiveStucks++
    let depthL60 = wtoffline_naval_water_depth(unit.pos + wtoffline_naval_rotate_xz(fwd, 1.047198) * 140.0, waterY)
    let depthR60 = wtoffline_naval_water_depth(unit.pos + wtoffline_naval_rotate_xz(fwd, -1.047198) * 140.0, waterY)
    let depthL120 = wtoffline_naval_water_depth(unit.pos + wtoffline_naval_rotate_xz(fwd, 2.094395) * 120.0, waterY)
    let depthR120 = wtoffline_naval_water_depth(unit.pos + wtoffline_naval_rotate_xz(fwd, -2.094395) * 120.0, waterY)
    let depthBack = wtoffline_naval_water_depth(unit.pos - fwd * 120.0, waterY)
    let isDeepStall = stall.kind == NAVAL_STUCK_DEEP_STALL
    let escapeDir = naval_choose_unstuck_direction(fwd, depthL60, depthR60, depthL120, depthR120, depthBack, wtoffline_naval_ai__unstuckSide, isDeepStall)
    wtoffline_naval_issue_evade(unit, escapeDir, stall.evadeDist, speedMps)
    wtoffline_naval_ai__lastGoal := "__unstuck__"
    print("WTOFFLINE naval unstuck actor={unit__missionName} eid={eid} kind={stall.kind} attempt={wtoffline_naval_ai__unstuckCount} consec={wtoffline_naval_ai__consecutiveStucks} minDepth={minSurroundingDepth} nearShallow={nearShallow} blocked={terrainBlocked} hasGoal={hasActiveGoal} inCombat={inDeepCombat} distGoal={distToGoal} cooldown={stall.cooldownSec}\n")
    return

  if now < wtoffline_naval_ai__unstuckUntil
    return

  // 2. Forward water-depth sector probe (250m look-ahead)
  if wtoffline_naval_ai__lookAhead > 10.0
    let shallowDecision = naval_choose_evade_direction(fwd, depthCenter, depthLeft, depthRight, safeDepth, wtoffline_naval_ai__unstuckSide)
    if shallowDecision.needEvade
      wtoffline_naval_issue_evade(unit, shallowDecision.dir, 180.0, speedMps)
      wtoffline_naval_ai__unstuckUntil = now + 4.0
      wtoffline_naval_ai__shallowCount++
      wtoffline_naval_ai__lastGoal := "__shallow__"
      print("WTOFFLINE naval shallow actor={unit__missionName} eid={eid} count={wtoffline_naval_ai__shallowCount} depthC={depthCenter} depthL={depthLeft} depthR={depthRight} safe={safeDepth}\n")
      return

  // 3. Class-stratified objective assignment over live wtoffline_map_context
  query() <| $ [es] (wtoffline_map__capture0 : string;
                     wtoffline_map__capture1 : string;
                     wtoffline_map__capture2 : string;
                     wtoffline_map__owner0 : int;
                     wtoffline_map__owner1 : int;
                     wtoffline_map__owner2 : int)
    var capCount = 0
    if !wtoffline_map__capture0.empty()
      capCount++
    if !wtoffline_map__capture1.empty()
      capCount++
    if !wtoffline_map__capture2.empty()
      capCount++
    if capCount <= 0
      return

    let p0 = !wtoffline_map__capture0.empty() ? get_area_center_by_name(wtoffline_map__capture0) : float3(0.0)
    let p1 = !wtoffline_map__capture1.empty() ? get_area_center_by_name(wtoffline_map__capture1) : float3(0.0)
    let p2 = !wtoffline_map__capture2.empty() ? get_area_center_by_name(wtoffline_map__capture2) : float3(0.0)

    var assigned0 = 0
    var assigned1 = 0
    var assigned2 = 0
    query() <| $ [es] (eid aka otherEid : EntityId;
                       team aka otherTeam : int;
                       unit__ref aka otherUnit : UnitRef;
                       wtoffline_naval_ai__enabled aka otherEnabled : bool;
                       wtoffline_naval_ai__goalIndex aka otherGoal : int)
      if otherEid != eid && otherEnabled && otherTeam == team && otherUnit.unit != null && otherUnit.unit.isAlive && !wtoffline_naval_is_delayed_unit(otherUnit.unit)
        if otherGoal == 0
          assigned0++
        elif otherGoal == 1
          assigned1++
        elif otherGoal == 2
          assigned2++

    let goalIdx = naval_select_objective_index(
      wtoffline_naval_ai__classTier,
      wtoffline_naval_ai__formationSlot,
      team,
      unit.pos,
      capCount,
      p0, p1, p2,
      wtoffline_map__owner0, wtoffline_map__owner1, wtoffline_map__owner2,
      assigned0, assigned1, assigned2,
      wtoffline_naval_ai__boatsNearest,
      wtoffline_naval_ai__destroyersSupport,
      wtoffline_naval_ai__capitalsFlank
    )
    if goalIdx < 0
      return

    wtoffline_naval_ai__goalIndex = goalIdx
    let rawCap = goalIdx == 0 ? wtoffline_map__capture0 : goalIdx == 1 ? wtoffline_map__capture1 : wtoffline_map__capture2
    var desiredArea = rawCap
    let spreadArea = "bot_goal_{wtoffline_naval_ai__actor}_{goalIdx}"
    if get_area_center_by_name(spreadArea) != float3(0.0)
      desiredArea = spreadArea
    if wtoffline_naval_ai__classTier >= NAVAL_TIER_CRUISER_AA && wtoffline_naval_ai__capitalsFlank
      let flankArea = "naval_flank_{wtoffline_naval_ai__actor}_{wtoffline_naval_ai__classTier}_{goalIdx}"
      let flankPos = get_area_center_by_name(flankArea)
      if flankPos != float3(0.0)
        let flankDepth = wtoffline_naval_water_depth(flankPos, waterY)
        if flankDepth >= safeDepth
          desiredArea = flankArea

    if !desiredArea.empty() && desiredArea != string(wtoffline_naval_ai__lastGoal)
      wtoffline_naval_send_move(unit__missionName, desiredArea)
      wtoffline_naval_ai__lastGoal := desiredArea

[es(tag=server, no_order)]
def wtoffline_naval_damage_control_es(act : UpdateStageInfoAct;
                                      eid : EntityId;
                                      unit__ref : UnitRef;
                                      unit__missionName : string;
                                      wtoffline_naval_ai__enabled : bool;
                                      wtoffline_naval_ai__autoDamageControl : bool;
                                      wtoffline_naval_ai__avoidTriplePenalty : bool;
                                      wtoffline_naval_ai__dcInterval : float;
                                      wtoffline_naval_ai__dcOrder : int;
                                      var wtoffline_naval_ai__dcThink : float&;
                                      var wtoffline_naval_ai__lastDcAction : int&;
                                      var wtoffline_naval_ai__repairing : bool&;
                                      ship_damage_control__isPresetBased : bool;
                                      fire_damage__isBurn : bool;
                                      extinguish_system_extinguish_time_end : float;
                                      extinguish_system_is_assisting : bool;
                                      extinguish_system_next_extinguisher_time : float;
                                      extinguish_system_extinguisher_count : int;
                                      extinguish_system_extinguisher_count_max : int;
                                      extinguish_system_penalty_without_mod : bool;
                                      repair_system_remaining_repair_time : float;
                                      repair_system_delay_time_to_repair : float;
                                      repair_system_state : uint;
                                      repair_system_speed_multiplier : float;
                                      repair_system_repair_hp_multiplier : float;
                                      repair_system_parts_id : PartIdList;
                                      repair_system_parts_state : UInt32List;
                                      repair_system_parts_hp : Point4List;
                                      ship__repairBreachesRemainingTime : float;
                                      ship__unwateringRemainingTime : float;
                                      ship__waterMassVelMult : float;
                                      ship_breaches__amountToRepair : FloatList;
                                      ship_cover_parts__water : Point4List)
  let unit = unit__ref.unit
  if !wtoffline_naval_ai__enabled || !wtoffline_naval_ai__autoDamageControl || unit == null || !unit.isAlive || wtoffline_naval_is_delayed_unit(unit) || !wtoffline_naval_is_ship_unit(unit) || wtoffline_naval_is_human_unit(unit) || !wtoffline_naval_is_ai_actor(unit__missionName)
    wtoffline_naval_ai__repairing = false
    return
  let unwaterActive = ship__repairBreachesRemainingTime > 0.0f || ship__unwateringRemainingTime > 0.0f
  let repairActive = repair_system_remaining_repair_time > 0.0f || repair_system_delay_time_to_repair > 0.0f
  wtoffline_naval_ai__repairing = repairActive || unwaterActive

  if ship_damage_control__isPresetBased
    return
  let ship = as_ship(unit)
  if wtoffline_naval_ship_incapacitated(ship)
    return

  wtoffline_naval_ai__dcThink -= act.dt
  if wtoffline_naval_ai__dcThink > 0.0
    return
  wtoffline_naval_ai__dcThink = clamp(wtoffline_naval_ai__dcInterval, 0.25, 5.0)

  var hasBreach = false
  for amt in ship_breaches__amountToRepair
    if amt > 0.0f
      hasBreach = true
      break

  var hasWater = false
  if ship__waterMassVelMult > 0.0f
    for water in ship_cover_parts__water
      if water.x > 0.0f
        hasWater = true
        break

  let gm = as_gm(unit)
  let extAvailable = is_extinguisher_available(gm, extinguish_system_extinguisher_count, extinguish_system_extinguisher_count_max, extinguish_system_penalty_without_mod)
  let extActive = is_extinguisher_active(fire_damage__isBurn, extinguish_system_is_assisting, extinguish_system_extinguish_time_end)
  let needExtinguish = fire_damage__isBurn && extAvailable && (extActive || extinguish_system_next_extinguisher_time < 0.0f)

  let needUnwatering = hasBreach || hasWater
  let needRepair = is_repair_needed(
    unit,
    repair_system_state,
    repair_system_speed_multiplier,
    repair_system_repair_hp_multiplier,
    repair_system_parts_id,
    repair_system_parts_state,
    repair_system_parts_hp,
    true, true, false, false
  )

  let state = NavalDcState(
    needUnwatering = needUnwatering,
    needExtinguish = needExtinguish,
    needRepair = needRepair,
    unwateringActive = unwaterActive,
    extinguishActive = extActive,
    repairActive = repairActive,
    avoidTriplePenaltyOverlap = wtoffline_naval_ai__avoidTriplePenalty,
    orderCode = wtoffline_naval_ai__dcOrder
  )
  let decision = naval_dc_arbitrate(state)

  if decision.stopRepair
    sendEvent(eid, EventRepairSystemRequestRepair(repair = false))
  if decision.stopExtinguish
    sendEvent(eid, EventExtinguishSystemTurnOffExtinguisher())
  if decision.stopUnwatering
    sendEvent(eid, EventShipRequestRepairBreaches(repair = false))

  if decision.startUnwatering
    sendEvent(eid, EventShipRequestRepairBreaches(repair = true))
  if decision.startExtinguish
    sendEvent(eid, EventExtinguishSystemActivateExtinguisher(assisteeId = INVALID_ENTITY_ID))
  if decision.startRepair
    sendEvent(eid, EventRepairSystemRequestRepair(repair = true))

  if decision.chosenProcess != wtoffline_naval_ai__lastDcAction
    wtoffline_naval_ai__lastDcAction = decision.chosenProcess
    if decision.chosenProcess != NAVAL_DC_NONE
      print("WTOFFLINE naval DC actor={unit__missionName} eid={eid} proc={decision.chosenProcess} interval={wtoffline_naval_ai__dcInterval} avoidTriple={wtoffline_naval_ai__avoidTriplePenalty} breach={hasBreach} water={hasWater} burn={fire_damage__isBurn} repair={needRepair}\n")
