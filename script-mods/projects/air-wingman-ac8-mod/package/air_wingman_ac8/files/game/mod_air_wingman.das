require ecs
require math
require math.base
require strings
require daslib/strings_boost
require daslib/type_traits
require Unit
require MPlayer
require Plane
require Weapon
require FlightModelWrap
require FlightControl
require GamePhys
require Mission
require DagorDataBlock
require Dacoll
require CollisionTraces
require %game.utils.utils_common
require %appGame.es.mod_air_wingman_policy_common
require %appGame.es.offline_air_inventory_common

def private wtoffline_wingman_control(actor : string; control : string; value : float; force : bool)
  using() <| $(var setting : DataBlock)
    add(setting, "objects", actor)
    add(setting, "controls", control)
    add(setting, "value", value)
    add(setting, "force", force)
    call_mission_action("unitSetControls", setting)

def private wtoffline_wingman_restore_tree(actor : string; boundaryOwned : bool)
  using() <| $(var properties : DataBlock)
    add(properties, "object", actor)
    add(properties, "useSearchRadar", true)
    call_mission_action("unitSetProperties", properties)
  if !boundaryOwned
    using() <| $(var behavior : DataBlock)
      add(behavior, "objects", actor)
      add(behavior, "name", "missionFighter")
      call_mission_action("unitLoadBehTree", behavior)

def private wtoffline_wingman_unit_ready(u : Unit const?) : bool
  return u != null && u.isAlive && !u.isLoading && !u.isDelayed && as_fmw(u) != null

def private wtoffline_wingman_is_human_unit(u : Unit const?) : bool
  let owner = u.myPlayer
  return owner != null && !owner.isBot

def private wtoffline_wingman_find_leader(leaderActor : string; var missionName : string&) : Unit const?
  let human = player_get_local()
  let own = human != null ? getOwnedUnit(*human) : null
  var leader : Unit const? = null
  if wtoffline_wingman_unit_ready(own)
    query(own.eid) <| $ [es] (unit__missionName : string)
      if !empty(unit__missionName)
        leader = own
        missionName = unit__missionName
  if leader != null
    return leader
  query() <| $ [es] (unit__missionName : string; unit__ref : UnitRef; wtoffline_air_ai__phase : int)
    if leader != null || wtoffline_air_ai__phase != 0 || empty(unit__missionName)
      return
    let unit = unit__ref.unit
    if (wtoffline_wingman_unit_ready(unit) && wtoffline_wingman_is_human_unit(unit) &&
        (unit__missionName == leaderActor || unit__missionName == "{leaderActor}_0" || leaderActor == "player"))
      leader = unit
      missionName = unit__missionName
  return leader

def private wingman_read_applied_controls(applied; hasEngine : bool; var sample : WingmanFlightSample&)
  static_if typeinfo is_pointer(applied)
    if applied != null
      wingman_read_applied_controls(*applied, hasEngine, sample)
  else
    static_if typeinfo has_field<powerAverage>(applied) || typeinfo safe_has_property<powerAverage>(applied)
      sample.power = clamp(float(applied.powerAverage), 0.0, 1.10)
    else
      if hasEngine
        sample.power = clamp(float(applied.getPower(0)), 0.0, 1.10)
    static_if typeinfo has_field<airBrake>(applied) || typeinfo safe_has_property<airBrake>(applied)
      sample.airbrake = clamp(float(applied.airBrake), 0.0, 1.0)

def private wingman_read_fm_omega(state) : float3
  static_if typeinfo is_pointer(state)
    if state != null
      return wingman_read_fm_omega(*state)
  else
    static_if typeinfo has_field<omega>(state) || typeinfo safe_has_property<omega>(state)
      let omega = state.omega
      return float3(omega.x, omega.y, omega.z)
  return float3()

def private wingman_has_fm_airbrake(props) : bool
  static_if typeinfo is_pointer(props)
    return props != null && wingman_has_fm_airbrake(*props)
  else
    static_if typeinfo has_field<bHasAirBrakeControl>(props) || typeinfo safe_has_property<bHasAirBrakeControl>(props)
      return props.bHasAirBrakeControl
  return false

def private safe_read_fm_sample(unit : Unit const?) : WingmanFlightSample
  var sample = WingmanFlightSample()
  if unit == null
    return sample
  let fmw = as_fmw(unit)
  if fmw != null
    sample.criticallySlow = fmw.isCriticallyLowSpeed

  // The ECS flight model is a handle. FlightModelWrap.fm is a pointer.
  query(unit.eid) <| $ [es] (var plane_net_phys : PlaneActor&)
    assume fm = plane_net_phys.phys
    sample.ias = float(fm.cache.indSpeed)
    static_if typeinfo has_field<aoa>(fm) || typeinfo safe_has_property<aoa>(fm)
      sample.aoa = float(fm.aoa)
    static_if typeinfo has_field<overload>(fm) || typeinfo safe_has_property<overload>(fm)
      sample.overload = float(fm.overload)
    elif typeinfo has_field<localAccel>(fm) || typeinfo safe_has_property<localAccel>(fm)
      sample.overload = float(fm.localAccel.y) / 9.80665
    static_if typeinfo has_field<accel>(fm) || typeinfo safe_has_property<accel>(fm)
      sample.accel = float3(fm.accel.x, fm.accel.y, fm.accel.z)
      sample.hasAccel = true
    static_if typeinfo has_field<currentState>(fm) || typeinfo safe_has_property<currentState>(fm)
      sample.omega = wingman_read_fm_omega(fm.currentState)
    let hasEngine = fm.EI != null && fm.EI.numEngines > 0
    wingman_read_applied_controls(fm.appliedCT, hasEngine, sample)
    if hasEngine && fmw != null && fmw.fm != null && sample.power >= 1.009
      // The native cockpit indicator also requires applied throttle in the afterburner range.
      sample.afterburner = *fm.EI->propulsion_isAfterburnerEffective(fmw.fm)
    sample.hasAirbrake = wingman_has_fm_airbrake(fm.props)

  if !(sample.ias >= 0.0) && fmw != null
    sample.ias = float(fmw.ias)
  return sample

def private wtoffline_wingman_release_overrides(actor : string; aiForcedPower : bool;
                                               var forcedPower : bool&; var forcedBrake : bool&)
  if forcedPower && !aiForcedPower
    wtoffline_wingman_control(actor, "power", 1.0, false)
  if forcedBrake
    wtoffline_wingman_control(actor, "airbrake", 0.0, false)
  forcedPower = false
  forcedBrake = false

def private wtoffline_wingman_nudge(inside : bool; candidate, dt : float;
                                   var age, current : float&; var spent : bool&) : float
  age = max(0.0, age - dt)
  if !inside
    spent = false
  if age <= 0.0 && !spent && candidate != 0.0
    spent = true
    current = candidate
    age = 1.5
  return age > 0.0 ? current : 0.0

def private wtoffline_wingman_separation(unit : Unit const?; slot : int; radius : float;
                                        var inside : bool&) : float
  var nudge = 0.0
  var nearest = radius
  if nearest <= 0.0
    return nudge
  query() <| $ [es] (unit__ref : UnitRef; wtoffline_wingman__isPlayerWingman : bool; wtoffline_wingman__slot : int)
    let other = unit__ref.unit
    if !wtoffline_wingman__isPlayerWingman || other == null || other.eid == unit.eid || !other.isAlive || other.isDelayed
      return
    let separation = unit.pos - other.pos
    let distance = length(separation)
    if distance < nearest
      nearest = distance
      inside = true
      let closing = distance < 0.1 || dot(separation, unit.vel - other.vel) < 0.0
      nudge = closing ? (slot > wtoffline_wingman__slot ? 20.0 : -20.0) : 0.0
  return nudge

def private wtoffline_wingman_load_formation_tree(actor : string; passive : bool)
  using() <| $(var behavior : DataBlock)
    add(behavior, "objects", actor)
    add(behavior, "name", passive ? "offlineAirWingmanSoftLock" : "offlineAirWingmanFormation")
    call_mission_action("unitLoadBehTree", behavior)

def private wtoffline_wingman_hold_fire(actor : string)
  using() <| $(var properties : DataBlock)
    add(properties, "object", actor)
    add(properties, "avoidFriendlyFire", true)
    add(properties, "useSearchRadar", false)
    add(properties, "targetAir", false)
    add(properties, "targetGnd", false)
    add(properties, "useAuxWeapon", false)
    add(properties, "attack_type", "hold_fire")
    call_mission_action("unitSetProperties", properties)

def private wtoffline_wingman_bind(actor, leaderActor : string; offset : float3)
  using() <| $(var move : DataBlock)
    add(move, "object", actor)
    add(move, "target", leaderActor)
    add(move, "follow_target", true)
    add(move, "follow_offset", offset)
    add(move, "altRange", float2(-100000.0, 100000.0))
    call_mission_action("unitMoveTo", move)

def private wtoffline_wingman_low_clearance(point : float3; margin : float) : bool
  var waterHeight = 0.0
  if traceht_water(point, waterHeight) && point.y - waterHeight < margin
    return true
  let origin = point + float3(0.0, 1500.0, 0.0)
  var depth = 1500.0 + margin
  return tracedown_normalized(origin, depth, ETF_LMESH | ETF_HEIGHTMAP | ETF_RI | ETF_RI_PHYS | ETF_STRUCTURES)

def private wtoffline_wingman_terrain_imminent(unit : Unit const?; recovering : bool) : bool
  let velocity = unit.vel
  if wtoffline_wingman_low_clearance(unit.pos, wingman_terrain_margin(-velocity.y, recovering))
    return true
  // At the forward sample, take the conservative vertical projection.
  let future = unit.pos + float3(velocity.x, min(0.0, velocity.y), velocity.z) * 2.5
  return wtoffline_wingman_low_clearance(future, recovering ? 150.0 : 55.0)

def private wtoffline_wingman_surface_y(point : float3; var groundY : float&) : bool
  let origin = point + float3(0.0, 12000.0, 0.0)
  var depth = 30000.0
  let hitGround = tracedown_normalized(origin, depth, ETF_LMESH | ETF_HEIGHTMAP)
  var waterHeight = 0.0
  let hitWater = traceht_water(point, waterHeight)
  if !hitGround && !hitWater
    return false
  groundY = hitGround ? origin.y - depth : waterHeight
  if hitWater
    groundY = max(groundY, waterHeight)
  let obstacleTop = max(groundY, point.y) + 1000.0
  var obstacleDepth = obstacleTop - groundY
  if tracedown_normalized(float3(origin.x, obstacleTop, origin.z), obstacleDepth, ETF_RI | ETF_RI_PHYS | ETF_STRUCTURES)
    groundY = max(groundY, obstacleTop - obstacleDepth)
  return true

def private wtoffline_wingman_rally(var aircraft : UnitRef&; leader : Unit const?; fwd, offset : float3; cfg : WingmanRallyConfig;
                                   var reservedPos : float3&; manualFrame : WingmanSlotFrame = WingmanSlotFrame();
                                   manualVelocity : float3 = float3()) : bool
  // setTm needs the mutable flight-model wrapper, as in the native drone launcher.
  var fmw = as_fmw(aircraft.unit)
  if fmw == null
    return false
  let unit = aircraft.unit
  let preliminary = wingman_compute_rally_spawn_tm(leader.pos, fwd, offset, length(leader.vel), -100000.0, cfg)
  var groundY = 0.0
  if !wtoffline_wingman_surface_y(preliminary.spawnPos, groundY)
    return false
  let spawn = wingman_compute_rally_spawn_tm(leader.pos, fwd, offset, length(leader.vel), groundY, cfg)
  let pos = spawn.spawnPos
  let manual = length_sq(manualVelocity) > 0.0
  if manual
    for seconds in fixed_array(0.67, 1.33, 2.0)
      let future = pos + manualVelocity * seconds
      if !wtoffline_wingman_surface_y(future, groundY) || future.y - groundY < max(300.0, cfg.teleportMinAglM)
        return false
  if length_sq(leader.pos - pos) < 250000.0
    return false
  var clear = true
  query() <| $ [es] (unit__ref : UnitRef; wtoffline_wingman__rallyReserveSec : float = 0.0;
                    wtoffline_wingman__rallyReservedPos : float3 = float3())
    let other = unit__ref.unit
    if other == null || other.eid == unit.eid || !other.isAlive || other.isDelayed || other.army != unit.army
      return
    if (length_sq(other.pos - pos) < 250000.0 ||
        (wtoffline_wingman__rallyReserveSec > 0.0 && length_sq(wtoffline_wingman__rallyReservedPos - pos) < 250000.0))
      clear = false
  if !clear
    return false
  var rallyTm : float3x4
  rallyTm[0] = manual ? manualFrame.fwd : spawn.spawnFwd
  rallyTm[1] = manual ? manualFrame.up : spawn.spawnUp
  rallyTm[2] = manual ? manualFrame.left : cross(spawn.spawnFwd, spawn.spawnUp)
  rallyTm[3] = pos
  let speed = manual ? manualVelocity : spawn.spawnFwd * spawn.spawnSpeed
  var applied = false
  query(unit.eid) <| $ [es] (var plane_net_phys : PlaneActor&)
    *fmw |> setTm(false, rallyTm)
    plane_net_phys.phys |> flight_model_setVelocityRough(speed)
    applied = true
  if applied
    reservedPos = pos
  return applied

def private wtoffline_wingman_force_status(actor : string; seq : int; status : string; var previous : das_string&)
  if status != string(previous)
    previous := status
    print("WTOFFLINE wingman force rejoin actor={actor} seq={seq} status={status}\n")

// GUI formation admission uses the native player's first airborne sample.
[es(tag=server, no_order)]
def wtoffline_wingman_leader_flight_es(_act : UpdateStageInfoAct;
  var unit__ref : UnitRef&;
  wtoffline_air_ai__phase : int;
  var wtoffline_wingman__leaderForward : float3&; var wtoffline_wingman__leaderAirborne : bool&;
  var wtoffline_wingman__leaderSelectedTarget : EntityId&)
  if wtoffline_air_ai__phase != 0
    return
  let unit : Unit const? = unit__ref.unit
  wtoffline_wingman__leaderSelectedTarget = INVALID_ENTITY_ID
  if !wtoffline_wingman_unit_ready(unit)
    wtoffline_wingman__leaderAirborne = false
    return
  let human = player_get_local()
  let own = human != null ? getOwnedUnit(*human) : null
  if (own != null && own.eid == unit.eid) || wtoffline_wingman_is_human_unit(unit)
    let fmw = as_fmw(unit)
    // The stock air contact excludes surface units. Publish the human selection before that filter.
    let selected = get_unit_target(unit__ref.unit)
    if selected != null && selected.isAlive && !selected.isDelayed && !selected.isLoading && selected.army != unit.army
      wtoffline_wingman__leaderSelectedTarget = selected.eid
    wtoffline_wingman__leaderForward = unit.unitTm[0]
    wtoffline_wingman__leaderAirborne = fmw != null && !fmw.isOnGround

// Sample native aircraft inventory at 2 Hz for selected wingmen, independent of the flight query.
[es(tag=server, no_order)]
def wtoffline_wingman_cas_inventory_es(act : UpdateStageInfoAct; unit__ref : UnitRef;
  wtoffline_wingman__isPlayerWingman : bool; wtoffline_wingman__modEnabled : bool;
  var wtoffline_wingman__casClock : float&; var wtoffline_wingman__casStores : int&)
  if !wtoffline_wingman__modEnabled || !wtoffline_wingman__isPlayerWingman
    wtoffline_wingman__casStores = -1
    wtoffline_wingman__casClock = 0.0
    return
  wtoffline_wingman__casClock -= act.dt
  if wtoffline_wingman__casClock > 0.0
    return
  wtoffline_wingman__casClock = 0.5
  let unit = unit__ref.unit
  var stores = 0
  for group in fixed_array(WeaponTriggerGroups.TRIGGER_GROUP_BOMBS, WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS,
                           WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS_TERTIARY)
    stores += wtoffline_air_group_ammo(unit, group)
  wtoffline_wingman__casStores = stores

// Keep the phase-9 state query within the engine's ECS component budget.
struct WingmanAeroRequest
  stage : int = 0
  age : float = 0.0
  targetDeg : float = 80.0

def private wtoffline_read_aero(eid : EntityId) : WingmanAeroRequest
  var request = WingmanAeroRequest()
  query(eid) <| $ [es] (wtoffline_wingman__aeroStage : int; wtoffline_wingman__aeroAge : float; wtoffline_wingman__cobraTargetDeg : float)
    request.stage = wtoffline_wingman__aeroStage
    request.age = wtoffline_wingman__aeroAge
    request.targetDeg = wtoffline_wingman__cobraTargetDeg
  return request

def private wtoffline_write_aero(eid : EntityId; stage : int; age : float; reason : string)
  query(eid) <| $ [es] (var wtoffline_wingman__aeroStage : int&; var wtoffline_wingman__aeroAge : float&;
                          var wtoffline_wingman__aeroStatus : das_string&)
    wtoffline_wingman__aeroStage = stage
    wtoffline_wingman__aeroAge = age
    if reason != ""
      wtoffline_wingman__aeroStatus := reason

def private wtoffline_cancel_aero(eid : EntityId; actor : string; stage : int; reason : string)
  wtoffline_write_aero(eid, AERO_OFF, 0.0, reason)
  print("WTOFFLINE wingman aerobatic actor={actor} from={wingman_aero_label(stage)} stage=OFF reason={reason}\n")

def private wtoffline_friend_clearance(unit, leader : Unit const?) : float
  var clearance = 1000000.0
  query() <| $ [es] (unit__ref : UnitRef)
    let other = unit__ref.unit
    if other != null && other.eid != unit.eid && other.eid != leader.eid && other.army == unit.army && other.isAlive && !other.isDelayed
      clearance = min(clearance, wingman_aero_clearance(unit.pos - other.pos, unit.vel - other.vel))
  return clearance

def private wtoffline_apply_wingman_impulse(eid : EntityId; dv, dOmega : float3) : bool
  var applied = false
  query(eid) <| $ [es] (var plane_net_phys : PlaneActor&)
    plane_net_phys.phys |> flight_model_addImpulseImmediately(dv, dOmega)
    applied = true
  return applied

def private wtoffline_wingman_read_guidance_config(eid : EntityId;
  var softLock : WingmanSoftLockConfig&; var strongRejoin : WingmanRejoinConfig&; var rally : WingmanRallyConfig&) : bool
  var softLockFound = false
  query(eid) <| $ [es] (wtoffline_wingman__softLockEnabled : bool;
    wtoffline_wingman__softLockEnterDistM : float;
    wtoffline_wingman__softLockExitDistM : float;
    wtoffline_wingman__softLockEnterAngDeg : float;
    wtoffline_wingman__softLockEnterSpeedDiffMps : float;
    wtoffline_wingman__softLockEnterHoldSec : float;
    wtoffline_wingman__softLockBlendInSec : float;
    wtoffline_wingman__softLockPosKp : float;
    wtoffline_wingman__softLockVelKv : float;
    wtoffline_wingman__softLockMaxAccelMps2 : float;
    wtoffline_wingman__softLockAttKp : float;
    wtoffline_wingman__softLockOmegaKw : float;
    wtoffline_wingman__softLockMaxAngAccelRadS2 : float;
    wtoffline_wingman__softLockTrimAoaDeg : float;
    wtoffline_wingman__softLockBankFilterTauSec : float;
    wtoffline_wingman__softLockOffsetSlideMps : float;
    wtoffline_wingman__softLockNaturalSwayAmpM : float;
    wtoffline_wingman__omegaAxisSign : float3;
    wtoffline_wingman__softLockAbortAttErrDeg : float;
    wtoffline_wingman__softLockAbortAttHoldSec : float;
    wtoffline_wingman__softLockAbortMaxG : float;
    wtoffline_wingman__softLockAbortMaxAoaDeg : float;
    wtoffline_wingman__softLockAbortMinIasMps : float;
    wtoffline_wingman__softLockAbortCooldownSec : float)
    softLock = WingmanSoftLockConfig(
      enabled = wtoffline_wingman__softLockEnabled,
      enterDistM = wtoffline_wingman__softLockEnterDistM,
      exitDistM = wtoffline_wingman__softLockExitDistM,
      enterAngDeg = wtoffline_wingman__softLockEnterAngDeg,
      enterSpeedDiffMps = wtoffline_wingman__softLockEnterSpeedDiffMps,
      enterHoldSec = wtoffline_wingman__softLockEnterHoldSec,
      blendInSec = wtoffline_wingman__softLockBlendInSec,
      posKp = wtoffline_wingman__softLockPosKp,
      velKv = wtoffline_wingman__softLockVelKv,
      maxAccelMps2 = wtoffline_wingman__softLockMaxAccelMps2,
      attKp = wtoffline_wingman__softLockAttKp,
      omegaKw = wtoffline_wingman__softLockOmegaKw,
      maxAngAccelRadS2 = wtoffline_wingman__softLockMaxAngAccelRadS2,
      trimAoaDeg = wtoffline_wingman__softLockTrimAoaDeg,
      bankFilterTauSec = wtoffline_wingman__softLockBankFilterTauSec,
      offsetSlideMps = wtoffline_wingman__softLockOffsetSlideMps,
      naturalSwayAmpM = wtoffline_wingman__softLockNaturalSwayAmpM,
      omegaAxisSign = wtoffline_wingman__omegaAxisSign,
      abortAttErrDeg = wtoffline_wingman__softLockAbortAttErrDeg,
      abortAttHoldSec = wtoffline_wingman__softLockAbortAttHoldSec,
      abortMaxG = wtoffline_wingman__softLockAbortMaxG,
      abortMaxAoaDeg = wtoffline_wingman__softLockAbortMaxAoaDeg,
      abortMinIasMps = wtoffline_wingman__softLockAbortMinIasMps,
      abortCooldownSec = wtoffline_wingman__softLockAbortCooldownSec)
    softLockFound = true
  if !softLockFound
    return false

  var rejoinFound = false
  query(eid) <| $ [es] (wtoffline_wingman__guidedRejoinEnabled : bool;
    wtoffline_wingman__strongTrajectoryPrototype : bool;
    wtoffline_wingman__strongManeuverCueEnabled : bool;
    wtoffline_wingman__strongApproachEnterDistM : float;
    wtoffline_wingman__strongApproachExitDistM : float;
    wtoffline_wingman__strongRejoinEnterAngDeg : float;
    wtoffline_wingman__strongApproachEnterAngDeg : float;
    wtoffline_wingman__strongFunnelBackM : float;
    wtoffline_wingman__strongFunnelThresholdDeg : float;
    wtoffline_wingman__strongMaxBankDeg : float;
    wtoffline_wingman__strongMaxTurnG : float;
    wtoffline_wingman__strongMinRejoinSpeedMps : float;
    wtoffline_wingman__strongMaxRejoinSpeedMps : float;
    wtoffline_wingman__rallyEnableSafeTeleport : bool;
    wtoffline_wingman__rallyTeleportThresholdM : float;
    wtoffline_wingman__rallyTeleportBackOffsetM : float;
    wtoffline_wingman__rallyTeleportMinAglM : float;
    wtoffline_wingman__rallyTeleportCooldownSec : float;
    wtoffline_wingman__rallyStalledRejoinSec : float;
    wtoffline_wingman__rallyStalledDistM : float)
    strongRejoin = WingmanRejoinConfig(
      guidedRejoinEnabled = wtoffline_wingman__guidedRejoinEnabled,
      trajectoryPrototype = wtoffline_wingman__strongTrajectoryPrototype,
      maneuverCueEnabled = wtoffline_wingman__strongManeuverCueEnabled,
      approachEnterDistM = wtoffline_wingman__strongApproachEnterDistM,
      approachExitDistM = wtoffline_wingman__strongApproachExitDistM,
      rejoinEnterAngDeg = wtoffline_wingman__strongRejoinEnterAngDeg,
      approachEnterAngDeg = wtoffline_wingman__strongApproachEnterAngDeg,
      funnelBackM = wtoffline_wingman__strongFunnelBackM,
      funnelThresholdDeg = wtoffline_wingman__strongFunnelThresholdDeg,
      maxBankDeg = wtoffline_wingman__strongMaxBankDeg,
      maxTurnG = wtoffline_wingman__strongMaxTurnG,
      minRejoinSpeedMps = wtoffline_wingman__strongMinRejoinSpeedMps,
      maxRejoinSpeedMps = wtoffline_wingman__strongMaxRejoinSpeedMps)
    rally = WingmanRallyConfig(
      enableSafeTeleport = wtoffline_wingman__rallyEnableSafeTeleport,
      teleportThresholdM = wtoffline_wingman__rallyTeleportThresholdM,
      teleportBackOffsetM = wtoffline_wingman__rallyTeleportBackOffsetM,
      teleportMinAglM = wtoffline_wingman__rallyTeleportMinAglM,
      teleportCooldownSec = wtoffline_wingman__rallyTeleportCooldownSec,
      stalledRejoinSec = wtoffline_wingman__rallyStalledRejoinSec,
      stalledDistM = wtoffline_wingman__rallyStalledDistM)
    rejoinFound = true
  return rejoinFound

// The native ES owns non-formation orders and is muted during phase 9.
[es(tag=server, after=wtoffline_air_participant_es)]
def wtoffline_air_wingman_es(act : UpdateStageInfoAct;
  var unit__ref : UnitRef&;
  unit__missionName : string;
  wtoffline_air_ai__observe : bool;
  wtoffline_air_ai__keepCruise : bool;
  var wtoffline_air_ai__phase : int&;
  wtoffline_air_ai__sample : float;
  wtoffline_air_ai__boundaryOwned : bool;
  wtoffline_air_ai__forcedPower : bool;
  wtoffline_air_ai__notchActive : bool;
  wtoffline_air_ai__airportAvoid : bool;
  wtoffline_air_ai__avoiding : bool;
  wtoffline_air_ai__altitudeRecovery : bool;
  var wtoffline_air_ai__lastPhase : int&;
  wtoffline_wingman__modEnabled : bool;
  wtoffline_wingman__isPlayerWingman : bool;
  wtoffline_wingman__slot : int;
  wtoffline_wingman__leaderActor : string;
  wtoffline_wingman__command : int;
  wtoffline_wingman__formation : int;
  wtoffline_wingman__holdFire : bool;
  wtoffline_wingman__allowSpWeapon : bool;
  wtoffline_wingman__commandSeq : int;
  wtoffline_wingman__forceRejoinSeq : int;
  wtoffline_wingman__slotOffset : float3;
  wtoffline_wingman__rejoinEnterDistM : float;
  wtoffline_wingman__rejoinExitDistM : float;
  wtoffline_wingman__rejoinEnterFwdM : float;
  wtoffline_wingman__rejoinExitFwdM : float;
  wtoffline_wingman__rejoinEnterAngDeg : float;
  wtoffline_wingman__rejoinExitAngDeg : float;
  wtoffline_wingman__posKp : float;
  wtoffline_wingman__posKd : float;
  wtoffline_wingman__rejoinPosKp : float;
  wtoffline_wingman__rejoinPosKd : float;
  wtoffline_wingman__throttleAccelFfGain : float;
  wtoffline_wingman__throttleSpeedKp : float;
  wtoffline_wingman__rejoinSpeedKp : float;
  wtoffline_wingman__wepEnterErrMps : float;
  wtoffline_wingman__wepExitErrMps : float;
  wtoffline_wingman__brakeDeadbandMps : float;
  wtoffline_wingman__brakeFullScaleMps : float;
  wtoffline_wingman__brakeOvershoot : float;
  wtoffline_wingman__overshootThrottleLimit : float;
  wtoffline_wingman__overshootAirbrakeLimit : float;
  wtoffline_wingman__brakeDisableAoaDeg : float;
  wtoffline_wingman__brakeDisableMaxG : float;
  wtoffline_wingman__brakeMaxDist : float;
  wtoffline_wingman__jetMinSpeed : float;
  wtoffline_wingman__stall1gIasMps : float;
  wtoffline_wingman__critStallIasMps : float;
  wtoffline_wingman__farCatchupCap : float;
  wtoffline_wingman__ctrlInterval : float;
  wtoffline_wingman__enableLeaderSafety : bool;
  wtoffline_wingman__leaderSafetyM : float;
  wtoffline_wingman__wingmanSepM : float;
  wtoffline_wingman__enableEmergencyStallImpulse : bool;
  wtoffline_wingman__diagEnabled : bool;
  wtoffline_wingman__diagInterval : float;
  var wtoffline_wingman__softLockState : int&;
  var wtoffline_wingman__softLockAge : float&;
  var wtoffline_wingman__softLockHoldSec : float&;
  var wtoffline_wingman__softLockAbortCd : float&;
  var wtoffline_wingman__softLockAttErrAge : float&;
  var wtoffline_wingman__smoothedOffset : float3&;
  var wtoffline_wingman__smoothLeadUp : float3&;
  var wtoffline_wingman__smoothLeadOmega : float3&;
  var wtoffline_wingman__smoothLeadAccel : float3&;
  var wtoffline_wingman__prevLeadLeft : float3&;
  var wtoffline_wingman__rejoinElapsedSec : float&;
  var wtoffline_wingman__rejoinProgressDist : float&;
  var wtoffline_wingman__rallyCdLeft : float&;
  var wtoffline_wingman__forceRejoinSeenSeq : int&;
  var wtoffline_wingman__forceRejoinDoneSeq : int&;
  var wtoffline_wingman__forceRejoinStatus : das_string&;
  var wtoffline_wingman__rallyTpCount : int&;
  var wtoffline_wingman__rallyReserveSec : float&;
  var wtoffline_wingman__terrainYieldSec : float&;
  var wtoffline_wingman__terrainProbeSec : float&;
  var wtoffline_wingman__rallyReservedPos : float3&;
  var wtoffline_wingman__lastAttErrDeg : float&;
  var wtoffline_wingman__lastAbortReason : das_string&;
  var wtoffline_wingman__lastDvMag : float&;
  var wtoffline_wingman__lastDOmMag : float&;
  var wtoffline_wingman__activePassiveTree : bool&;
  var wtoffline_wingman__prevSample : float&;
  var wtoffline_wingman__behTreeOwned : bool&;
  var wtoffline_wingman__lastAppliedSeq : int&;
  var wtoffline_wingman__lastAppliedCmd : int&;
  var wtoffline_wingman__lastAppliedHold : bool&;
  var wtoffline_wingman__lastAppliedSp : bool&;
  var wtoffline_wingman__forcedPower : bool&;
  var wtoffline_wingman__forcedBrake : bool&;
  var wtoffline_wingman__boundLeader : das_string&;
  var wtoffline_wingman__boundLeaderEid : EntityId&;
  var wtoffline_wingman__boundForm : int&;
  var wtoffline_wingman__boundSlot : int&;
  var wtoffline_wingman__boundOffset : float3&;
  var wtoffline_wingman__bindSentCount : int&;
  var wtoffline_wingman__ctrlAccumSec : float&;
  var wtoffline_wingman__diagAccumSec : float&;
  var wtoffline_wingman__rejoinActive : bool&;
  var wtoffline_wingman__stallTier : int&;
  var wtoffline_wingman__abLatch : bool&;
  var wtoffline_wingman__prevLeadVel : float3&;
  var wtoffline_wingman__accelReady : bool&;
  var wtoffline_wingman__cmdPwr : float&;
  var wtoffline_wingman__cmdBrk : float&;
  var wtoffline_wingman__tgtTas : float&;
  var wtoffline_wingman__lastImpDv : float&;
  var wtoffline_wingman__impRequests : int&;
  var wtoffline_wingman__impHits : int&;
  var wtoffline_wingman__leaderNudgeAge : float&;
  var wtoffline_wingman__leaderNudge : float&;
  var wtoffline_wingman__leaderNudgeSpent : bool&;
  var wtoffline_wingman__separationNudgeAge : float&;
  var wtoffline_wingman__separationNudge : float&;
  var wtoffline_wingman__separationNudgeSpent : bool&)
  if act.dt <= 0.0
    return
  let participantTick = wtoffline_air_ai__sample > wtoffline_wingman__prevSample
  wtoffline_wingman__prevSample = wtoffline_air_ai__sample
  let assigned = wtoffline_wingman__modEnabled && wtoffline_wingman__isPlayerWingman
  let unit = unit__ref.unit
  let ready = wtoffline_wingman_unit_ready(unit)
  let aero = ((unit != null && (assigned || wtoffline_wingman__softLockState == WINGMAN_MODE_AEROBATIC))
    ? wtoffline_read_aero(unit.eid) : WingmanAeroRequest())
  let request = assigned && ready ? wtoffline_wingman__forceRejoinSeq : 0
  if request != wtoffline_wingman__forceRejoinSeenSeq
    let old = wtoffline_wingman__forceRejoinSeenSeq
    if wingman_force_rejoin_pending(old, wtoffline_wingman__forceRejoinDoneSeq)
      print("WTOFFLINE wingman force rejoin actor={unit__missionName} seq={old} status=closed last={wtoffline_wingman__forceRejoinStatus}\n")
    wtoffline_wingman__forceRejoinSeenSeq = request
    wtoffline_wingman__forceRejoinStatus := ""
  let manualPending = wingman_force_rejoin_pending(request, wtoffline_wingman__forceRejoinDoneSeq)

  let dt = clamp(act.dt, 0.001, 0.05)
  wtoffline_wingman__rallyCdLeft = max(0.0, wtoffline_wingman__rallyCdLeft - act.dt)
  wtoffline_wingman__rallyReserveSec = max(0.0, wtoffline_wingman__rallyReserveSec - act.dt)
  let recoveringTerrain = wtoffline_wingman__terrainYieldSec > 0.0
  wtoffline_wingman__terrainYieldSec = max(0.0, wtoffline_wingman__terrainYieldSec - act.dt)
  wtoffline_wingman__terrainProbeSec = max(0.0, wtoffline_wingman__terrainProbeSec - act.dt)
  let safety = wingman_safety_owner(wtoffline_air_ai__notchActive, wtoffline_air_ai__avoiding || wtoffline_air_ai__altitudeRecovery,
    wtoffline_air_ai__airportAvoid, wtoffline_air_ai__boundaryOwned, true, true, true, true)
  let phase9 = assigned && ready && wtoffline_air_ai__phase == 9
  let nearSink = phase9 && unit.vel.y < -30.0 && wtoffline_wingman_low_clearance(unit.pos, 80.0)
  if assigned && ready && (phase9 || recoveringTerrain) && wtoffline_wingman__terrainProbeSec <= 0.0
    wtoffline_wingman__terrainProbeSec = 0.15
    if wtoffline_wingman_terrain_imminent(unit, recoveringTerrain)
      if !recoveringTerrain
        var surfaceY = 0.0
        let found = wtoffline_wingman_surface_y(unit.pos, surfaceY)
        let agl = found ? unit.pos.y - surfaceY : -1.0
        let impactSec = found && unit.vel.y < -1.0 ? max(0.0, agl) / -unit.vel.y : -1.0
        print("WTOFFLINE wingman terrain yield actor={unit__missionName} sink={unit.vel.y} agl={agl} verticalImpactSec={impactSec}\n")
      wtoffline_wingman__terrainYieldSec = 2.5
  if aero.stage != AERO_OFF && nearSink
    wtoffline_wingman__terrainYieldSec = max(wtoffline_wingman__terrainYieldSec, 2.5)
  if assigned && ready && wtoffline_air_ai__phase == 9
    if safety != WINGMAN_SAFETY_NONE || wtoffline_wingman__terrainYieldSec > 0.0
      wtoffline_air_ai__phase = 1
  let formationActive = assigned && wtoffline_air_ai__phase == 9

  if aero.stage != AERO_OFF && (!formationActive || !ready)
    let reason = nearSink || wtoffline_wingman__terrainYieldSec > 0.0 || safety == WINGMAN_SAFETY_TERRAIN ? "terrain" : "takeover"
    if reason == "terrain" && ready && !wtoffline_air_ai__boundaryOwned
      let motion = WingmanMotion(vel = unit.vel, flight = safe_read_fm_sample(unit),
        frame = WingmanSlotFrame(fwd = unit.unitTm[0], up = unit.unitTm[1], left = unit.unitTm[2]))
      var signs = float3(1.0)
      query(unit.eid) <| $ [es] (wtoffline_wingman__omegaAxisSign : float3)
        signs = wtoffline_wingman__omegaAxisSign
      let level = wingman_aero_level_out(motion, signs, dt)
      let applied = wtoffline_apply_wingman_impulse(unit.eid, level.deltaVel, level.deltaOmega)
      print("WTOFFLINE wingman aerobatic actor={unit__missionName} slot={wtoffline_wingman__slot} stage=LEVEL_OUT applied={applied} yieldSec={wtoffline_wingman__terrainYieldSec}\n")
    wtoffline_cancel_aero(unit.eid, unit__missionName, aero.stage, reason)
  if !formationActive
    if manualPending
      let waiting = wtoffline_wingman__terrainYieldSec > 0.0 ? "terrain" : (safety != WINGMAN_SAFETY_NONE ? "native_safety" : "await_formation")
      wtoffline_wingman_force_status(unit__missionName, request, waiting, wtoffline_wingman__forceRejoinStatus)
    wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
    wtoffline_wingman__softLockAge = 0.0
    wtoffline_wingman__softLockHoldSec = 0.0
    wtoffline_wingman__softLockAbortCd = max(0.0, wtoffline_wingman__softLockAbortCd - act.dt)
    wtoffline_wingman__rejoinElapsedSec = 0.0
    wtoffline_wingman__rejoinProgressDist = -1.0
    let wasFormation = wtoffline_wingman__behTreeOwned
    if wasFormation && ready
      wtoffline_wingman_restore_tree(unit__missionName, wtoffline_air_ai__boundaryOwned)
      // The native ES may have run already this frame. Require one fresh task
      // on the next native sample even if its phase/target look unchanged.
      wtoffline_air_ai__lastPhase = 9
    if wasFormation
      wtoffline_wingman__behTreeOwned = false
      wtoffline_wingman__boundLeaderEid = INVALID_ENTITY_ID
      wtoffline_wingman__bindSentCount = 0
      wtoffline_wingman__lastImpDv = 0.0
      wtoffline_wingman__impRequests = 0
      wtoffline_wingman__impHits = 0
      wtoffline_wingman__ctrlAccumSec = 0.0
      wtoffline_wingman__diagAccumSec = 0.0
      wtoffline_wingman__leaderNudgeAge = 0.0
      wtoffline_wingman__leaderNudgeSpent = false
      wtoffline_wingman__separationNudgeAge = 0.0
      wtoffline_wingman__separationNudgeSpent = false
    wtoffline_wingman_release_overrides(unit__missionName, wtoffline_air_ai__forcedPower,
      wtoffline_wingman__forcedPower, wtoffline_wingman__forcedBrake)
    if !assigned || !ready || !wtoffline_air_ai__observe || wtoffline_air_ai__phase == 0
      return
    let changed = (wasFormation || wtoffline_wingman__commandSeq != wtoffline_wingman__lastAppliedSeq
      || wtoffline_wingman__command != wtoffline_wingman__lastAppliedCmd
      || wtoffline_wingman__holdFire != wtoffline_wingman__lastAppliedHold
      || wtoffline_wingman__allowSpWeapon != wtoffline_wingman__lastAppliedSp)
    let restrictWeapons = wtoffline_wingman__holdFire || !wtoffline_wingman__allowSpWeapon
    let nativeSafety = (wtoffline_air_ai__boundaryOwned || wtoffline_air_ai__notchActive ||
      wtoffline_air_ai__airportAvoid || wtoffline_air_ai__avoiding || wtoffline_air_ai__altitudeRecovery)
    if (changed && (!nativeSafety || restrictWeapons)) || (restrictWeapons && participantTick)
      using() <| $(var properties : DataBlock)
        add(properties, "object", unit__missionName)
        add(properties, "avoidFriendlyFire", true)
        add(properties, "useAuxWeapon", !restrictWeapons)
        if wtoffline_wingman__holdFire
          add(properties, "targetAir", false)
          add(properties, "targetGnd", false)
          add(properties, "attack_type", "hold_fire")
        elif !nativeSafety && wtoffline_air_ai__phase >= 1 && wtoffline_air_ai__phase <= 3
          add(properties, "targetAir", wtoffline_air_ai__phase != 3)
          add(properties, "targetGnd", wtoffline_air_ai__phase == 3)
          add(properties, "attack_type", "fire_at_will")
        call_mission_action("unitSetProperties", properties)
      wtoffline_wingman__lastAppliedSeq = wtoffline_wingman__commandSeq
      wtoffline_wingman__lastAppliedCmd = wtoffline_wingman__command
      wtoffline_wingman__lastAppliedHold = wtoffline_wingman__holdFire
      wtoffline_wingman__lastAppliedSp = wtoffline_wingman__allowSpWeapon
      if changed
        print("WTOFFLINE wingman weapon policy actor={unit__missionName} phase={wtoffline_air_ai__phase} seq={wtoffline_wingman__commandSeq} holdFire={wtoffline_wingman__holdFire} auxAllowed={!restrictWeapons} keepCruise={wtoffline_air_ai__keepCruise}\n")
    return

  // Formation flight ownership (phase == 9)
  if !ready
    wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
    wtoffline_wingman__behTreeOwned = false
    wtoffline_wingman__boundLeaderEid = INVALID_ENTITY_ID
    wtoffline_wingman__forcedPower = false
    wtoffline_wingman__forcedBrake = false
    return

  let interval = max(0.0, wtoffline_wingman__ctrlInterval)
  let diagInterval = max(0.1, wtoffline_wingman__diagInterval)
  wtoffline_wingman__ctrlAccumSec += act.dt
  wtoffline_wingman__diagAccumSec += act.dt
  let elapsed = wtoffline_wingman__ctrlAccumSec
  let aeroHandoff = wtoffline_wingman__softLockState == WINGMAN_MODE_AEROBATIC && aero.stage == AERO_OFF
  var controlDue = aeroHandoff || interval <= 0.0 || elapsed + 0.000001 >= interval
  let diagDue = wtoffline_wingman__diagEnabled && wtoffline_wingman__diagAccumSec + 0.000001 >= diagInterval
  if controlDue
    wtoffline_wingman__ctrlAccumSec = interval > 0.0 ? max(0.0, elapsed - floor((elapsed + 0.000001) / interval) * interval) : 0.0

  var leaderMissionName = ""
  let leader = wtoffline_wingman_find_leader(wtoffline_wingman__leaderActor, leaderMissionName)
  var softLock = WingmanSoftLockConfig()
  var strongRejoin = WingmanRejoinConfig()
  var rally = WingmanRallyConfig()
  if leader == null || !wtoffline_wingman_read_guidance_config(unit.eid, softLock, strongRejoin, rally)
    if aero.stage != AERO_OFF
      wtoffline_cancel_aero(unit.eid, unit__missionName, aero.stage, "no_leader")
    if manualPending
      let reason = leader == null ? "no_leader" : "missing_config"
      wtoffline_wingman_force_status(unit__missionName, request, reason, wtoffline_wingman__forceRejoinStatus)
    if wtoffline_wingman__behTreeOwned
      wtoffline_wingman_restore_tree(unit__missionName, false)
      wtoffline_wingman__behTreeOwned = false
    wtoffline_air_ai__phase = 1
    wtoffline_air_ai__lastPhase = 9
    wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
    wtoffline_wingman__boundLeaderEid = INVALID_ENTITY_ID
    wtoffline_wingman__accelReady = false
    wtoffline_wingman_release_overrides(unit__missionName, false,
      wtoffline_wingman__forcedPower, wtoffline_wingman__forcedBrake)
    return

  let trajectory = strongRejoin.trajectoryPrototype && strongRejoin.guidedRejoinEnabled
  let defaultOffset = wingman_slot_offset(wtoffline_wingman__formation, wtoffline_wingman__slot)
  let slotOffset = length(wtoffline_wingman__slotOffset) > 0.1 ? wtoffline_wingman__slotOffset : defaultOffset
  let leaderChanged = (leader.eid != wtoffline_wingman__boundLeaderEid ||
    leaderMissionName != string(wtoffline_wingman__boundLeader))
  if !wtoffline_wingman__behTreeOwned || leaderChanged
    wtoffline_wingman__rejoinActive = true
    wtoffline_wingman__abLatch = false
    wtoffline_wingman__stallTier = 0
    wtoffline_wingman__cmdBrk = 0.0
    wtoffline_wingman__accelReady = false
    wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
    wtoffline_wingman__softLockAge = 0.0
    wtoffline_wingman__softLockHoldSec = 0.0
    wtoffline_wingman__softLockAttErrAge = 0.0
    wtoffline_wingman__lastAttErrDeg = 0.0
    wtoffline_wingman__lastAbortReason := "none"
    wtoffline_wingman__rejoinElapsedSec = 0.0
    wtoffline_wingman__rejoinProgressDist = -1.0
    wtoffline_wingman__bindSentCount = 0
    wtoffline_wingman__boundOffset = slotOffset
    wtoffline_wingman__smoothedOffset = slotOffset
    wtoffline_wingman__smoothLeadUp = leader.unitTm[1]
    wtoffline_wingman__prevLeadLeft = leader.unitTm[2]
    wtoffline_wingman__smoothLeadOmega = float3()
    wtoffline_wingman__smoothLeadAccel = float3()
    wtoffline_wingman__boundLeader := leaderMissionName
    wtoffline_wingman__boundLeaderEid = leader.eid
    wtoffline_wingman_hold_fire(unit__missionName)

  let leadNudge = wingman_leader_safety_nudge(wtoffline_wingman__enableLeaderSafety,
    wtoffline_wingman__leaderSafetyM, slotOffset.z, leader.pos, leader.vel, unit.pos, unit.vel)
  let leadDistance = length(unit.pos - leader.pos)
  let leaderInside = (wtoffline_wingman__enableLeaderSafety &&
    leadDistance < min(wtoffline_wingman__leaderSafetyM, 18.0))
  let sideNudge = wtoffline_wingman_nudge(leaderInside, leadNudge, dt,
    wtoffline_wingman__leaderNudgeAge, wtoffline_wingman__leaderNudge, wtoffline_wingman__leaderNudgeSpent)
  if controlDue
    var separationInside = false
    let separationNudge = wtoffline_wingman_separation(unit, wtoffline_wingman__slot,
      wtoffline_wingman__wingmanSepM, separationInside)
    wtoffline_wingman_nudge(separationInside, separationNudge, elapsed,
      wtoffline_wingman__separationNudgeAge, wtoffline_wingman__separationNudge, wtoffline_wingman__separationNudgeSpent)
  let heightNudge = wtoffline_wingman__separationNudgeAge > 0.0 ? wtoffline_wingman__separationNudge : 0.0
  let slotAim = slotOffset + float3(0.0, heightNudge, sideNudge)

  var lead = safe_read_fm_sample(leader)
  let wm = safe_read_fm_sample(unit)
  if wtoffline_wingman__accelReady
    let sample = wingman_limit_vector((leader.vel - wtoffline_wingman__prevLeadVel) / max(0.015, act.dt), 80.0)
    let alpha = 1.0 - exp(-dt / 0.22)
    wtoffline_wingman__smoothLeadAccel += (sample - wtoffline_wingman__smoothLeadAccel) * alpha
  wtoffline_wingman__prevLeadVel = leader.vel
  wtoffline_wingman__accelReady = true
  if !lead.hasAccel
    lead.accel = wtoffline_wingman__smoothLeadAccel
  var trackingLead = lead
  trackingLead.accel = wtoffline_wingman__smoothLeadAccel
  let leadBody = WingmanSlotFrame(fwd = leader.unitTm[0], up = leader.unitTm[1], left = leader.unitTm[2])
  let wmBody = WingmanSlotFrame(fwd = unit.unitTm[0], up = unit.unitTm[1], left = unit.unitTm[2])
  let leaderMotion = WingmanMotion(pos = leader.pos, vel = leader.vel, frame = leadBody, flight = trackingLead)
  let wingMotion = WingmanMotion(pos = unit.pos, vel = unit.vel, frame = wmBody, flight = wm)
  // This branch is the sole flight controller for the performing entity.
  if aero.stage != AERO_OFF
    var groundY = 0.0
    let measured = (aero.stage == COBRA_ENTRY || aero.stage == COBRA_PREP || diagDue || aero.age == 0.0) && wtoffline_wingman_surface_y(unit.pos, groundY)
    let agl = measured ? unit.pos.y - groundY : -1.0
    let leadClearance = wingman_aero_clearance(unit.pos - leader.pos, unit.vel - leader.vel)
    let friendly = wtoffline_friend_clearance(unit, leader)
    let next = wingman_aero_step(aero.stage, aero.age, agl, leadClearance, friendly,
      wtoffline_wingman__leaderSafetyM,
      max(wtoffline_wingman__critStallIasMps, wtoffline_wingman__stall1gIasMps), aero.targetDeg, wingMotion,
      nearSink, aero.stage == AEROBATIC_FOLLOW ? max(24.0, softLock.abortMaxG) : max(14.0, softLock.abortMaxG),
      max(80.0, softLock.abortMaxAoaDeg), wtoffline_wingman__wingmanSepM)
    let changed = next.stage != aero.stage
    let age = changed ? 0.0 : aero.age + act.dt
    wtoffline_write_aero(unit.eid, next.stage, age, next.reason)
    var power = 1.0
    var brake = 0.0
    var output = WingmanImpulse()
    if next.stage != AERO_OFF
      wtoffline_wingman__smoothedOffset += wingman_limit_vector(slotAim - wtoffline_wingman__smoothedOffset,
        max(8.0, softLock.offsetSlideMps) * dt)
      output = wingman_aero_impulse(next.stage, leaderMotion, wingMotion, wtoffline_wingman__smoothedOffset,
        aero.targetDeg, dt, softLock, power, brake)
    if changed || diagDue || aero.age == 0.0
      print("WTOFFLINE wingman aerobatic actor={unit__missionName} slot={wtoffline_wingman__slot} from={wingman_aero_label(aero.stage)} stage={wingman_aero_label(next.stage)} reason={next.reason} age={aero.age} agl={agl} ias={wm.ias} aoa={wingman_aero_alpha(wingMotion)} targetDeg={aero.targetDeg} nG={wm.overload} bankDeg={wingman_bank_deg(wmBody.fwd, wmBody.up)} leadM={leadClearance} friendM={friendly} pitchRate={wm.omega.z} dPitch={output.deltaOmega.z} cmdPwr={power} cmdBrk={brake} actPwr={wm.power} actBrk={wm.airbrake}\n")
    if next.stage != AERO_OFF
      if !wtoffline_wingman__behTreeOwned || !wtoffline_wingman__activePassiveTree
        wtoffline_wingman_load_formation_tree(unit__missionName, true)
        wtoffline_wingman__behTreeOwned = true
        wtoffline_wingman__activePassiveTree = true
        wtoffline_air_ai__lastPhase = 9
      if controlDue || changed || aero.age == 0.0
        wtoffline_wingman_control(unit__missionName, "power", power, true)
        wtoffline_wingman_control(unit__missionName, "airbrake", brake, true)
        wtoffline_wingman__cmdPwr = power
        wtoffline_wingman__cmdBrk = brake
        wtoffline_wingman__forcedPower = true
        wtoffline_wingman__forcedBrake = true
      wtoffline_wingman__softLockState = WINGMAN_MODE_AEROBATIC
      wtoffline_wingman__softLockAge = 0.0
      wtoffline_wingman__softLockHoldSec = 0.0
      wtoffline_wingman__softLockAttErrAge = 0.0
      wtoffline_wingman__rejoinElapsedSec = 0.0
      wtoffline_wingman__rejoinProgressDist = -1.0
      if diagDue
        wtoffline_wingman__diagAccumSec = 0.0
      if wtoffline_apply_wingman_impulse(unit.eid, output.deltaVel, output.deltaOmega)
        return
      wtoffline_cancel_aero(unit.eid, unit__missionName, next.stage, "no_leader")
    // Release any pull-up brake on the very frame of the handoff.
    controlDue = true
  if wtoffline_wingman__softLockState == WINGMAN_MODE_AEROBATIC || aero.stage != AERO_OFF
    wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
    wtoffline_wingman__cmdBrk = 0.0
    wtoffline_wingman__rallyCdLeft = max(2.0, wtoffline_wingman__rallyCdLeft)
    wtoffline_wingman__softLockAbortCd = max(1.0, softLock.abortCooldownSec)
  let leadOmega = wingman_frame_vector(leadBody, lead.omega * wingman_omega_axes(softLock.omegaAxisSign))
  let rollMix = clamp((abs(lead.omega.x) - 1.2) / 2.0, 0.0, 0.65)
  let filteredUp = wingman_direction(leadBody.up * (1.0 - rollMix) + WINGMAN_WORLD_UP * rollMix, leadBody.up)
  let bankAlpha = 1.0 - exp(-dt / max(0.001, softLock.bankFilterTauSec))
  wtoffline_wingman__smoothLeadUp = wingman_direction(
    wtoffline_wingman__smoothLeadUp + (filteredUp - wtoffline_wingman__smoothLeadUp) * bankAlpha,
    wtoffline_wingman__smoothLeadUp)
  wtoffline_wingman__smoothLeadOmega += (leadOmega - wtoffline_wingman__smoothLeadOmega) * bankAlpha
  let frame = (trajectory ? wingman_trajectory_frame(leader.vel, leadBody.fwd) :
    wingman_build_3d_slot_frame(leader.vel, leadBody.fwd,
      wtoffline_wingman__smoothLeadUp, wtoffline_wingman__prevLeadLeft))
  wtoffline_wingman__prevLeadLeft = frame.left
  let priorMode = wtoffline_wingman__softLockState
  let oldOffset = wtoffline_wingman__smoothedOffset
  if trajectory || priorMode == WINGMAN_MODE_SOFT_LOCK
    wtoffline_wingman__smoothedOffset += wingman_limit_vector(slotAim - wtoffline_wingman__smoothedOffset,
      softLock.offsetSlideMps * dt)
  else
    wtoffline_wingman__smoothedOffset = slotAim
  let offset = wtoffline_wingman__smoothedOffset
  let near = leadDistance < 15.0 || nearSink
  let slotOmega = trajectory ? wingman_trajectory_omega(leader.vel, trackingLead.accel) : wtoffline_wingman__smoothLeadOmega
  let offsetVel = trajectory ? wingman_frame_vector(frame, (offset - oldOffset) / max(0.001, dt)) : float3()
  var spatial = wingman_3d_kinematics(leaderMotion, wingMotion, frame, offset, slotOmega, offsetVel)
  if trajectory
    let wingTrack = wingman_trajectory_frame(unit.vel, wmBody.fwd)
    spatial.angDeg = acos(clamp(dot(wingTrack.fwd, frame.fwd), -1.0, 1.0)) * 57.29578
  let previous = WingmanModeState(mode = priorMode, age = wtoffline_wingman__softLockAge,
    hold = wtoffline_wingman__softLockHoldSec, cooldown = wtoffline_wingman__softLockAbortCd,
    attAge = wtoffline_wingman__softLockAttErrAge, lastAtt = wtoffline_wingman__lastAttErrDeg,
    abort = string(wtoffline_wingman__lastAbortReason))
  var impulse = WingmanImpulse()
  if trajectory
    impulse = wingman_compute_trajectory_impulse(leaderMotion, wingMotion, frame, spatial, softLock, strongRejoin, dt,
      leadDistance < 15.0, nearSink ? float3() : leadOmega, wtoffline_wingman__brakeOvershoot, wtoffline_wingman__jetMinSpeed)
  elif priorMode == WINGMAN_MODE_SOFT_LOCK
    impulse = wingman_compute_soft_lock_impulse(leaderMotion, wingMotion, frame, offset,
      wtoffline_wingman__smoothLeadOmega, softLock, wtoffline_wingman__slot, previous.age + act.dt, dt)
  let recoverSink = wingman_rejoin_needs_pullup(unit.vel.y, leader.vel.y)
  let step = wingman_step_3d_mode(previous, spatial, wm, softLock, strongRejoin, act.dt, wmBody.up.y,
    impulse.attErrDeg, near, true, recoverSink)
  let mode = step.mode
  let guided = mode == WINGMAN_MODE_GUIDED_REJOIN && strongRejoin.guidedRejoinEnabled
  let locked = mode == WINGMAN_MODE_SOFT_LOCK
  let passive = trajectory || guided || locked
  let blend = !trajectory && locked ? wingman_lock_blend(step.age, softLock) : 0.0
  if !trajectory && guided
    impulse = wingman_compute_guided_rejoin_impulse(leaderMotion, wingMotion, frame, offset, spatial, softLock, strongRejoin, dt)
  elif !trajectory && (!locked || priorMode != WINGMAN_MODE_SOFT_LOCK)
    impulse = WingmanImpulse()
  wtoffline_wingman__softLockState = mode
  wtoffline_wingman__softLockAge = step.age
  wtoffline_wingman__softLockHoldSec = step.hold
  wtoffline_wingman__softLockAbortCd = step.cooldown
  wtoffline_wingman__softLockAttErrAge = step.attAge
  wtoffline_wingman__lastAttErrDeg = step.lastAtt
  if step.abort != previous.abort
    wtoffline_wingman__lastAbortReason := step.abort
  if priorMode == WINGMAN_MODE_SOFT_LOCK && !locked && step.abort != "none"
    print("WTOFFLINE wingman soft lock abort actor={unit__missionName} abort={step.abort} attErr={step.lastAtt}\n")
  if trajectory
    wingman_update_rejoin_progress(spatial.distSlot, act.dt, guided && spatial.distSlot > rally.stalledDistM,
      wtoffline_wingman__rejoinProgressDist, wtoffline_wingman__rejoinElapsedSec)
  else
    wtoffline_wingman__rejoinProgressDist = -1.0
    wtoffline_wingman__rejoinElapsedSec = guided ? wtoffline_wingman__rejoinElapsedSec + act.dt : 0.0
  let treeChanged = !wtoffline_wingman__behTreeOwned || passive != wtoffline_wingman__activePassiveTree
  if treeChanged
    wtoffline_wingman_load_formation_tree(unit__missionName, passive)
    wtoffline_wingman__behTreeOwned = true
    wtoffline_wingman__activePassiveTree = passive
    wtoffline_air_ai__lastPhase = 9
  if wingman_should_bind_approach(passive, treeChanged, leaderChanged, wtoffline_wingman__bindSentCount > 0,
      slotOffset, wtoffline_wingman__boundOffset)
    wtoffline_wingman_bind(unit__missionName, leaderMissionName, slotOffset)
    wtoffline_wingman__boundOffset = slotOffset
    wtoffline_wingman__bindSentCount = 1
    print("WTOFFLINE wingman approach bind actor={unit__missionName} form={wtoffline_wingman__formation} slot={wtoffline_wingman__slot} offset={slotOffset}\n")
  wtoffline_wingman__boundSlot = wtoffline_wingman__slot
  wtoffline_wingman__boundForm = wtoffline_wingman__formation
  var rallied = false
  var manualReady = false
  if manualPending && controlDue
    let waiting = (!rally.enableSafeTeleport ? "disabled" :
      (wtoffline_wingman__rallyCdLeft > 0.0 ? "cooldown" :
      (!wingman_force_rejoin_leader_ready(leader.vel, leadBody.up.y, lead.ias) ? "leader_unstable" : "")))
    manualReady = waiting == ""
    if !manualReady && !(waiting == "cooldown" && string(wtoffline_wingman__forceRejoinStatus) == "unsafe_slot")
      wtoffline_wingman_force_status(unit__missionName, request, waiting, wtoffline_wingman__forceRejoinStatus)
  let automaticReady = !manualPending && guided && wingman_rally_due(rally, spatial.distSlot,
    wtoffline_wingman__rejoinElapsedSec, wtoffline_wingman__rallyCdLeft)
  if controlDue && (manualReady || automaticReady)
    var rallyOffset = slotOffset
    // Trail offsets can share the same lateral lane. Space the three return routes in that case.
    if abs(rallyOffset.z) < 35.0
      rallyOffset.z = wtoffline_wingman__slot == 1 ? -105.0 : wtoffline_wingman__slot == 2 ? 210.0 : 105.0
    let rallyFrame = manualReady ? wingman_build_3d_slot_frame(leader.vel, leadBody.fwd, leadBody.up, leadBody.left) : frame
    let rallyVelocity = manualReady ? leader.vel : float3()
    for candidate in fixed_array(rallyOffset, rallyOffset + float3(0.0, 0.0, 550.0), rallyOffset - float3(0.0, 0.0, 550.0))
      if wtoffline_wingman_rally(unit__ref, leader, rallyFrame.fwd, candidate, rally,
          wtoffline_wingman__rallyReservedPos, rallyFrame, rallyVelocity)
        rallied = true
        break
    if rallied
      wtoffline_wingman__rallyTpCount++
      if wtoffline_wingman__diagEnabled
        let reason = manualReady ? "manual" : (spatial.distSlot > rally.teleportThresholdM ? "distance" : "rejoin_time")
        let closing = wingman_slot_closing_speed(spatial, wingMotion.pos, wingMotion.vel)
        print("WTOFFLINE wingman rally actor={unit__missionName} seq={wtoffline_wingman__commandSeq} cmd={wtoffline_wingman__command} reason={reason} distSlot={spatial.distSlot} closingMps={closing} rejoinSec={wtoffline_wingman__rejoinElapsedSec} rallyTp={wtoffline_wingman__rallyTpCount}\n")
      wtoffline_wingman__rallyCdLeft = max(0.0, rally.teleportCooldownSec)
      wtoffline_wingman__rejoinElapsedSec = 0.0
      wtoffline_wingman__rejoinProgressDist = -1.0
      wtoffline_wingman__rallyReserveSec = 1.0
      if manualReady
        wtoffline_wingman__forceRejoinDoneSeq = request
        wtoffline_wingman__forceRejoinStatus := "applied"
        print("WTOFFLINE wingman force rejoin actor={unit__missionName} seq={request} status=applied pos={wtoffline_wingman__rallyReservedPos} vel={rallyVelocity} upY={rallyFrame.up.y}\n")
        if !passive
          wtoffline_wingman_load_formation_tree(unit__missionName, true)
          wtoffline_wingman__activePassiveTree = true
        wtoffline_wingman__softLockState = WINGMAN_MODE_OFF
        wtoffline_wingman__softLockAge = 0.0
        wtoffline_wingman__softLockHoldSec = 0.0
        wtoffline_wingman__softLockAttErrAge = 0.0
        wtoffline_wingman__lastAttErrDeg = 0.0
        wtoffline_wingman__lastAbortReason := "none"
        wtoffline_wingman_release_overrides(unit__missionName, false,
          wtoffline_wingman__forcedPower, wtoffline_wingman__forcedBrake)
        return
    else
      // Retry a blocked or unmeasured landing point without tracing it 20 times per second.
      wtoffline_wingman__rallyCdLeft = 0.75
      if manualReady
        wtoffline_wingman_force_status(unit__missionName, request, "unsafe_slot", wtoffline_wingman__forceRejoinStatus)

  let kin = passive ? spatial : wingman_compute_slot_kinematics(leader.pos, leader.vel, leader.unitTm[0],
    leadOmega, unit.pos, unit.vel, unit.unitTm[0], slotAim)
  var ctrl = WingmanLongitudinalOrder()
  if controlDue
    let cfg = WingmanControlConfig(
      rejoinEnterDistM = wtoffline_wingman__rejoinEnterDistM,
      rejoinExitDistM = wtoffline_wingman__rejoinExitDistM,
      rejoinEnterFwdM = wtoffline_wingman__rejoinEnterFwdM,
      rejoinExitFwdM = wtoffline_wingman__rejoinExitFwdM,
      rejoinEnterAngDeg = wtoffline_wingman__rejoinEnterAngDeg,
      rejoinExitAngDeg = wtoffline_wingman__rejoinExitAngDeg,
      posKp = wtoffline_wingman__posKp,
      posKd = wtoffline_wingman__posKd,
      rejoinPosKp = wtoffline_wingman__rejoinPosKp,
      rejoinPosKd = wtoffline_wingman__rejoinPosKd,
      throttleAccelFfGain = wtoffline_wingman__throttleAccelFfGain,
      throttleSpeedKp = wtoffline_wingman__throttleSpeedKp,
      rejoinSpeedKp = wtoffline_wingman__rejoinSpeedKp,
      wepEnterErrMps = wtoffline_wingman__wepEnterErrMps,
      wepExitErrMps = wtoffline_wingman__wepExitErrMps,
      brakeDeadbandMps = wtoffline_wingman__brakeDeadbandMps,
      brakeFullScaleMps = wtoffline_wingman__brakeFullScaleMps,
      brakeOvershootM = wtoffline_wingman__brakeOvershoot,
      overshootThrottleLimit = wtoffline_wingman__overshootThrottleLimit,
      overshootAirbrakeLimit = wtoffline_wingman__overshootAirbrakeLimit,
      brakeDisableAoaDeg = wtoffline_wingman__brakeDisableAoaDeg,
      brakeDisableMaxG = wtoffline_wingman__brakeDisableMaxG,
      brakeMaxDistM = wtoffline_wingman__brakeMaxDist,
      jetMinManeuverSpeedMps = wtoffline_wingman__jetMinSpeed,
      stall1gIasMps = wtoffline_wingman__stall1gIasMps,
      critStallIasMps = wtoffline_wingman__critStallIasMps,
      farCatchupCapMps = wtoffline_wingman__farCatchupCap,
      enableEmergencyStallImpulse = wtoffline_wingman__enableEmergencyStallImpulse
    )
    ctrl = wingman_compute_longitudinal_controls(kin, lead, wm, cfg,
      wtoffline_wingman__rejoinActive, wtoffline_wingman__stallTier, wtoffline_wingman__abLatch,
      wtoffline_wingman__cmdBrk, nearSink, interval > 0.0 ? interval : act.dt,
      trajectory ? impulse.targetSpeed : -1.0, impulse.trimOvershoot, impulse.overshootPower)
    let alignedOvershoot = (kin.eFwd < -cfg.brakeOvershootM && kin.angDeg < 40.0 && kin.distSlot < 600.0 &&
      wingman_overshoot_corridor(kin))
    if !trajectory && guided && (!alignedOvershoot || impulse.stopSink)
      ctrl.throttleCmd = wingman_guided_power(ctrl.throttleCmd, impulse.targetSpeed, kin.wmSpeed, ctrl.stallTier)
      ctrl.airbrakeCmd = 0.0
      ctrl.tgtTas = impulse.targetSpeed
    elif !trajectory && locked
      if lead.power >= 0.0 && ctrl.stallTier == 0
        ctrl.throttleCmd = lead.afterburner ? 1.10 : clamp(lead.power, 0.08, 1.0)
      if (ctrl.stallTier == 0 && wm.hasAirbrake && lead.airbrake >= 0.0 &&
          wm.ias >= 165.0 && abs(wm.aoa) <= cfg.brakeDisableAoaDeg && abs(wm.overload) <= cfg.brakeDisableMaxG)
        ctrl.airbrakeCmd = clamp(lead.airbrake, 0.0, 1.0)
      ctrl.tgtTas = impulse.targetSpeed > 0.0 ? impulse.targetSpeed : kin.leadSpeed

  // Compare the measured controls to the previous command before writing the
  // next one. Sampling just after forcing power hides native overwrites.
  if diagDue
    let age = wtoffline_wingman__diagAccumSec
    wtoffline_wingman__diagAccumSec = max(0.0, age - floor((age + 0.000001) / diagInterval) * diagInterval)
    let state = wtoffline_wingman__rejoinActive ? "REJOIN" : "STAY"
    let playerBindingMatches = wtoffline_wingman__bindSentCount > 0
    let leaderSource = passive ? "ecs" : "sent"
    let activeTree = passive ? "offlineAirWingmanSoftLock" : "offlineAirWingmanFormation"
    let modeLabel = locked ? "SOFT_LOCK" : guided ? "REJOIN" : "APPROACH"
    let leadPwr = lead.afterburner ? 1.10 : lead.power
    let leadLeft = dot(unit.pos - leader.pos, float3(-kin.leadFwd.z, 0.0, kin.leadFwd.x))
    print("WTOFFLINE wingman formation actor={unit__missionName} slot={wtoffline_wingman__boundSlot} form={wtoffline_wingman__boundForm} tree={activeTree} state={state} stallTier={wtoffline_wingman__stallTier} bindSent={wtoffline_wingman__bindSentCount} selLeaderMatch={playerBindingMatches} selLeaderSource={leaderSource} distSlot={kin.distSlot} closingMps={wingman_slot_closing_speed(spatial, wingMotion.pos, wingMotion.vel)} eFwd={kin.eFwd} eLat={kin.eLat} slotVRelLat={spatial.vRelLat} eVert={kin.eVert} leadG={lead.overload} leadVy={leader.vel.y} wmVy={unit.vel.y} leadAy={trackingLead.accel.y} vRelFwd={kin.vRelFwd} angDeg={kin.angDeg} leadSpd={kin.leadSpeed} leadIas={lead.ias} leadPwr={leadPwr} leadAb={lead.afterburner ? 1 : 0} leadBrk={lead.airbrake} wmSpd={kin.wmSpeed} wmIas={wm.ias} tgtTas={wtoffline_wingman__tgtTas} aoa={wm.aoa} nG={wm.overload} upY={unit.unitTm[1].y} cmdPwr={wtoffline_wingman__cmdPwr} actPwr={wm.power} actAb={wm.afterburner ? 1 : 0} cmdBrk={wtoffline_wingman__cmdBrk} actBrk={wm.airbrake} guideMode={mode} guideFwd={dot(wingman_slot_world_horizontal(leader.pos, leader.unitTm[0], wtoffline_wingman__boundOffset) - unit.pos, wingman_horizontal_forward(unit.unitTm[0]))} impReq={wtoffline_wingman__impRequests} impHit={wtoffline_wingman__impHits} impDv={wtoffline_wingman__lastImpDv} leadLeft={leadLeft} mode={modeLabel} trajectory={trajectory} trimOvershoot={impulse.trimOvershoot} overshootPower={impulse.overshootPower} cueOn={trajectory && strongRejoin.maneuverCueEnabled} cueBankDeg={impulse.cueBankDeg} cuePitchDeg={impulse.cuePitchDeg} leadBankDeg={wingman_bank_deg(leadBody.fwd, leadBody.up)} wmBankDeg={wingman_bank_deg(wmBody.fwd, wmBody.up)} bankCmdDeg={impulse.targetBankDeg} bankCapDeg={clamp(strongRejoin.maxBankDeg, 0.0, 89.0)} pitchCmdDeg={impulse.targetPitchDeg} turnReqMps2={impulse.turnReqMps2} turnCapMps2={impulse.turnCapMps2} turnCmdMps2={impulse.turnCmdMps2} turnAuthority={impulse.turnAuthority} rejoinSec={wtoffline_wingman__rejoinElapsedSec} stopSink={impulse.stopSink} lockBlend={blend} attErr={impulse.attErrDeg} rollErr={impulse.rollErrDeg} goalUpY={impulse.targetUp.y} leadUpY={leadBody.up.y} rollOmega={wm.omega.x} rollDvCmd={impulse.deltaOmega.x} dvMag={wtoffline_wingman__lastDvMag} dOmMag={wtoffline_wingman__lastDOmMag} abort={step.abort} rallyTp={wtoffline_wingman__rallyTpCount}\n")
    wtoffline_wingman__lastImpDv = 0.0
    wtoffline_wingman__impRequests = 0
    wtoffline_wingman__impHits = 0

  if controlDue
    wtoffline_wingman_control(unit__missionName, "airbrake", ctrl.airbrakeCmd, true)
    wtoffline_wingman_control(unit__missionName, "power", ctrl.throttleCmd, true)
    wtoffline_wingman__forcedPower = true
    wtoffline_wingman__forcedBrake = true
    wtoffline_wingman__rejoinActive = ctrl.rejoinState
    wtoffline_wingman__stallTier = ctrl.stallTier
    wtoffline_wingman__abLatch = ctrl.wepLatched
    wtoffline_wingman__cmdPwr = ctrl.throttleCmd
    wtoffline_wingman__cmdBrk = ctrl.airbrakeCmd
    wtoffline_wingman__tgtTas = ctrl.tgtTas
  var recovery = 0.0
  if (controlDue && ctrl.stallTier == 2 && wtoffline_wingman__enableEmergencyStallImpulse && wm.ias >= 0.0 &&
      wm.ias < 125.0 && ctrl.emergencyImpulseDv > 0.0)
    recovery = ctrl.emergencyImpulseDv
    wtoffline_wingman__impRequests++
  wtoffline_wingman__lastDvMag = 0.0
  wtoffline_wingman__lastDOmMag = 0.0
  if !rallied && (passive || recovery > 0.0)
    // At stall, don't add a normal rejoin steering impulse on top of the nose-forward rescue.
    let suspendGuidance = nearSink || wm.criticallySlow || (wm.ias >= 0.0 && wm.ias < 125.0)
    let dv = (suspendGuidance ? float3() : impulse.deltaVel) + wmBody.fwd * recovery
    let dOmega = suspendGuidance ? float3() : impulse.deltaOmega
    if wtoffline_apply_wingman_impulse(unit.eid, dv, dOmega)
      wtoffline_wingman__lastDvMag = length(dv)
      wtoffline_wingman__lastDOmMag = length(dOmega)
      if recovery > 0.0
        wtoffline_wingman__impHits++
        wtoffline_wingman__lastImpDv = max(wtoffline_wingman__lastImpDv, recovery)

def private wtoffline_wingman_contact_actor(eid : EntityId) : string
  var actor = "unresolved"
  query(eid) <| $ [es] (unit__missionName : string)
    actor = unit__missionName
  return actor

[es(tag=server, after=wtoffline_air_wingman_es)]
def wtoffline_wingman_combat_diagnostics_es(act : UpdateStageInfoAct;
  var unit__ref : UnitRef&;
  unit__missionName : string;
  wtoffline_air_ai__target : string;
  wtoffline_air_ai__phase : int;
  wtoffline_wingman__modEnabled : bool;
  wtoffline_wingman__isPlayerWingman : bool;
  wtoffline_wingman__diagEnabled : bool;
  wtoffline_wingman__diagInterval : float;
  wtoffline_wingman__command : int;
  wtoffline_wingman__commandSeq : int;
  wtoffline_wingman__holdFire : bool;
  wtoffline_wingman__allowSpWeapon : bool;
  var wtoffline_wingman__combatDiagAge : float&;
  var wtoffline_wingman__combatDiagSeq : int&;
  var wtoffline_wingman__combatDiagGuns : int&;
  var wtoffline_wingman__combatDiagMissiles : int&)
  let unit : Unit const? = unit__ref.unit
  let phase = wtoffline_air_ai__phase
  if (!wtoffline_wingman__modEnabled || !wtoffline_wingman__isPlayerWingman || !wtoffline_wingman__diagEnabled ||
      !(phase == 9 || (phase >= 1 && phase <= 3)) || !wtoffline_wingman_unit_ready(unit))
    wtoffline_wingman__combatDiagAge = 0.0
    wtoffline_wingman__combatDiagSeq = -1
    wtoffline_wingman__combatDiagGuns = -1
    wtoffline_wingman__combatDiagMissiles = -1
    return
  wtoffline_wingman__combatDiagAge += act.dt
  if (wtoffline_wingman__combatDiagSeq == wtoffline_wingman__commandSeq &&
      wtoffline_wingman__combatDiagAge < max(1.0, wtoffline_wingman__diagInterval))
    return
  wtoffline_wingman__combatDiagAge = 0.0
  wtoffline_wingman__combatDiagSeq = wtoffline_wingman__commandSeq
  let target = get_unit_target(unit__ref.unit)
  var acquiredActor = "-"
  var acquiredRange = -1.0
  if target != null && target.isAlive && !target.isDelayed && !target.isLoading
    acquiredRange = length(target.pos - unit.pos)
    acquiredActor = wtoffline_wingman_contact_actor(target.eid)
  var guns = 0
  for group in fixed_array(WeaponTriggerGroups.TRIGGER_GROUP_PRIMARY, WeaponTriggerGroups.TRIGGER_GROUP_SECONDARY,
                           WeaponTriggerGroups.TRIGGER_GROUP_MACHINE_GUN)
    guns += wtoffline_air_group_ammo(unit, group)
  let missiles = wtoffline_air_group_ammo(unit, WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS_SECONDARY)
  let gunDrop = wingman_ammo_drop(wtoffline_wingman__combatDiagGuns, guns)
  let missileDrop = wingman_ammo_drop(wtoffline_wingman__combatDiagMissiles, missiles)
  wtoffline_wingman__combatDiagGuns = guns
  wtoffline_wingman__combatDiagMissiles = missiles
  print("WTOFFLINE wingman combat actor={unit__missionName} seq={wtoffline_wingman__commandSeq} cmd={wtoffline_wingman__command} phase={phase} taskTarget={wtoffline_air_ai__target} acquiredActor={acquiredActor} sensor=unknown acquiredRangeM={acquiredRange} gunRounds={guns} gunDrop={gunDrop} airMissiles={missiles} missileDrop={missileDrop} holdFire={wtoffline_wingman__holdFire} allowSpWeapon={wtoffline_wingman__allowSpWeapon}\n")
