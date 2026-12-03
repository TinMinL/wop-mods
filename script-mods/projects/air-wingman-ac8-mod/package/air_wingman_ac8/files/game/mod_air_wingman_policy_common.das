module mod_air_wingman_policy_common shared

require math

let WINGMAN_CMD_DISPERSE = 0
let WINGMAN_CMD_FORM_UP = 1
let WINGMAN_CMD_ATTACK_TARGET = 2
let WINGMAN_CMD_COVER_ME = 3
let WINGMAN_CMD_HOLD_FIRE = 4
let WINGMAN_CMD_RTB = 5

let WINGMAN_FORM_FINGER_FOUR = 0
let WINGMAN_FORM_WEDGE = 1
let WINGMAN_FORM_ECHELON_RIGHT = 2
let WINGMAN_FORM_TRAIL = 3
let WINGMAN_FORM_SPREAD = 4

let WINGMAN_SAFETY_NONE = 0
let WINGMAN_SAFETY_BOUNDARY = 1
let WINGMAN_SAFETY_AIRPORT = 2
let WINGMAN_SAFETY_TERRAIN = 3
let WINGMAN_SAFETY_DEFENSE = 4

// Pure arbitration structs and helpers: zero engine or ECS bindings.

struct WingmanOrderState
  command : int = 3
  formation : int = 0
  holdFire : bool = false
  allowSpWeapon : bool = true
  attackMissingSec : float = 0.0
  returning : bool = false
  airborne : bool = false

struct WingmanOrderDecision
  nextCommand : int = 3
  phase : int = 9
  formationActive : bool = false
  holdFireEffective : bool = false
  allowSpWeaponEffective : bool = true
  attackMissingSec : float = 0.0
  autoFallbackToCover : bool = false
  rtbCompleted : bool = false
  safetyOwner : int = 0

def wingman_slot_offset(formation : int; slot : int) : float3
  let s = clamp(slot, 0, 2)
  if formation == WINGMAN_FORM_WEDGE
    if s == 0
      return float3(-105.0, 15.0, 105.0)
    elif s == 1
      return float3(-105.0, 32.0, -105.0)
    return float3(-205.0, 50.0, 205.0)
  elif formation == WINGMAN_FORM_ECHELON_RIGHT
    if s == 0
      return float3(-90.0, 18.0, -85.0)
    elif s == 1
      return float3(-165.0, 36.0, -165.0)
    return float3(-240.0, 54.0, -245.0)
  elif formation == WINGMAN_FORM_TRAIL
    if s == 0
      return float3(-150.0, 16.0, 25.0)
    elif s == 1
      return float3(-295.0, 34.0, -25.0)
    return float3(-440.0, 52.0, 25.0)
  elif formation == WINGMAN_FORM_SPREAD
    if s == 0
      return float3(-40.0, 16.0, 240.0)
    elif s == 1
      return float3(-40.0, 34.0, -240.0)
    return float3(-90.0, 52.0, 420.0)
  // Default: finger_four
  if s == 0
    return float3(-95.0, 15.0, 105.0)
  elif s == 1
    return float3(-105.0, 32.0, -105.0)
  return float3(-190.0, 48.0, -210.0)

def wingman_safety_owner(defending : bool; avoiding : bool; airportAvoid : bool; boundaryReturn : bool;
                         defenseOverrides : bool = true; terrainOverrides : bool = true;
                         airportOverrides : bool = true; boundaryOverrides : bool = true) : int
  if defending && defenseOverrides
    return WINGMAN_SAFETY_DEFENSE
  if avoiding && terrainOverrides
    return WINGMAN_SAFETY_TERRAIN
  if airportAvoid && airportOverrides
    return WINGMAN_SAFETY_AIRPORT
  if boundaryReturn && boundaryOverrides
    return WINGMAN_SAFETY_BOUNDARY
  return WINGMAN_SAFETY_NONE

struct WingmanControlConfig
  rejoinEnterDistM : float = 300.0
  rejoinExitDistM : float = 200.0
  rejoinEnterFwdM : float = 180.0
  rejoinExitFwdM : float = 110.0
  rejoinEnterAngDeg : float = 55.0
  rejoinExitAngDeg : float = 35.0
  posKp : float = 0.28
  posKd : float = 0.65
  rejoinPosKp : float = 0.22
  rejoinPosKd : float = 0.55
  farCatchupCapMps : float = 140.0
  throttleAccelFfGain : float = 0.018
  throttleSpeedKp : float = 0.022
  rejoinSpeedKp : float = 0.025
  wepEnterErrMps : float = 18.0
  wepExitErrMps : float = 8.0
  brakeDeadbandMps : float = 7.0
  brakeFullScaleMps : float = 25.0
  brakeOvershootM : float = 35.0
  overshootThrottleLimit : float = 0.40
  overshootAirbrakeLimit : float = 0.40
  brakeDisableAoaDeg : float = 11.0
  brakeDisableMaxG : float = 3.5
  brakeMaxDistM : float = 450.0
  jetMinManeuverSpeedMps : float = 165.0
  stall1gIasMps : float = 105.0
  critStallIasMps : float = 125.0
  enableEmergencyStallImpulse : bool = true

struct WingmanFlightSample
  ias : float = -1.0
  aoa : float = 0.0
  overload : float = 1.0
  omega : float3 = float3()
  accel : float3 = float3()
  hasAccel : bool = false
  power : float = -1.0
  afterburner : bool = false
  airbrake : float = -1.0
  hasAirbrake : bool = false
  criticallySlow : bool = false

struct WingmanSlotKinematics
  slotPos : float3 = float3()
  slotVel : float3 = float3()
  distSlot : float = 0.0
  eFwd : float = 0.0
  eLat : float = 0.0
  eVert : float = 0.0
  vRelFwd : float = 0.0
  vRelLat : float = 0.0
  angDeg : float = 0.0
  leadSpeed : float = 0.0
  wmSpeed : float = 0.0
  leadFwd : float3 = float3(1.0, 0.0, 0.0)

struct WingmanLongitudinalOrder
  throttleCmd : float = 0.0
  airbrakeCmd : float = 0.0
  tgtTas : float = 0.0
  eFwd : float = 0.0
  vRelFwd : float = 0.0
  rejoinState : bool = true
  stallTier : int = 0
  wepLatched : bool = false
  emergencyImpulseDv : float = 0.0

def wingman_overshoot_corridor(kin : WingmanSlotKinematics) : bool
  return abs(kin.eLat) <= 120.0 && abs(kin.eVert) <= 80.0

def wingman_overshoot_growing(kin : WingmanSlotKinematics; thresholdM : float) : bool
  return kin.eFwd < -max(50.0, thresholdM) && kin.vRelFwd < -8.0

def wingman_guided_power(command, targetSpeed, aircraftSpeed : float; stallTier : int) : float
  let excess = aircraftSpeed - targetSpeed
  if stallTier == 0 && excess > 12.0
    return clamp(1.0 - (excess - 12.0) * 0.022, 0.08, 1.0)
  return max(1.0, command)

def wingman_horizontal_forward(direction : float3) : float3
  let horizontal = float3(direction.x, 0.0, direction.z)
  let size = length(horizontal)
  return size > 0.0001 ? horizontal / size : float3(1.0, 0.0, 0.0)

def wingman_slot_world_horizontal(leaderPos : float3; leaderFwd : float3; offset : float3) : float3
  let forward = wingman_horizontal_forward(leaderFwd)
  let left = float3(-forward.z, 0.0, forward.x)
  return leaderPos + forward * offset.x + float3(0.0, offset.y, 0.0) + left * offset.z

def wingman_compute_slot_kinematics(leaderPos, leaderVel, leaderFwd, leaderOmega : float3;
                                     wingmanPos, wingmanVel, wingmanFwd, offset : float3) : WingmanSlotKinematics
  let forward = wingman_horizontal_forward(leaderFwd)
  let left = float3(-forward.z, 0.0, forward.x)
  let slotPos = wingman_slot_world_horizontal(leaderPos, leaderFwd, offset)
  let rotational = cross(leaderOmega, slotPos - leaderPos)
  let rotationalSpeed = length(rotational)
  let slotVel = leaderVel + (rotationalSpeed > 80.0 ? rotational * (80.0 / rotationalSpeed) : rotational)
  let error = slotPos - wingmanPos
  let relVel = slotVel - wingmanVel
  let headingCos = clamp(dot(wingman_horizontal_forward(wingmanFwd), forward), -1.0, 1.0)
  return WingmanSlotKinematics(slotPos = slotPos, slotVel = slotVel, distSlot = length(error),
    eFwd = dot(error, forward), eLat = dot(error, left), eVert = error.y,
    vRelFwd = dot(relVel, forward), vRelLat = dot(relVel, left),
    angDeg = acos(headingCos) * 57.29578, leadSpeed = length(leaderVel), wmSpeed = length(wingmanVel), leadFwd = forward)

def wingman_update_rejoin_state(prevRejoin : bool; distSlot, eFwd, angDeg : float; cfg : WingmanControlConfig) : bool
  if prevRejoin
    return !(distSlot < cfg.rejoinExitDistM && abs(eFwd) < cfg.rejoinExitFwdM && angDeg < cfg.rejoinExitAngDeg)
  return distSlot > cfg.rejoinEnterDistM || eFwd > cfg.rejoinEnterFwdM || angDeg > cfg.rejoinEnterAngDeg

def wingman_leader_safety_nudge(enabled : bool; radius : float; side : float;
                                 leaderPos, leaderVel, wingmanPos, wingmanVel : float3) : float
  let separation = wingmanPos - leaderPos
  if !enabled || length(separation) >= min(18.0, radius) || dot(separation, wingmanVel - leaderVel) >= 0.0
    return 0.0
  return side < 0.0 ? -25.0 : 25.0

def wingman_compute_longitudinal_controls(kin : WingmanSlotKinematics; lead, wm : WingmanFlightSample;
                                           cfg : WingmanControlConfig; wasRejoin : bool; prevTier : int;
                                           wepLatched : bool; prevBrake : float; lowAltitudeSink : bool;
                                           dt : float; trajectorySpeed : float = -1.0;
                                           trimOvershoot : bool = false; overshootPower : bool = false) : WingmanLongitudinalOrder
  let rejoin = wingman_update_rejoin_state(wasRejoin, kin.distSlot, kin.eFwd, kin.angDeg, cfg)
  let load = abs(wm.overload)
  let turnFloor = max(cfg.jetMinManeuverSpeedMps, min(260.0, cfg.stall1gIasMps * sqrt(max(1.0, load))))
  let iasValid = wm.ias >= 0.0
  let tier2 = wm.criticallySlow || lowAltitudeSink || (iasValid &&
    (wm.ias < cfg.critStallIasMps || (prevTier == 2 && wm.ias < 160.0)))
  let fastOvershoot = kin.eFwd < -80.0 && kin.wmSpeed - kin.leadSpeed >= 60.0
  let highEnergy = iasValid && (wm.ias >= 230.0 || fastOvershoot)
  let energyFloor = highEnergy ? cfg.jetMinManeuverSpeedMps : turnFloor
  let trajectory = trajectorySpeed > 0.0
  let growingOvershoot = trajectory && wingman_overshoot_growing(kin, cfg.brakeOvershootM)
  let independentPower = growingOvershoot && (trimOvershoot || overshootPower)
  let recoveryMargin = prevTier > 0 ? (independentPower && prevTier == 1 ? 2.0 : 15.0) : 0.0
  let lowSpeed = iasValid && wm.ias < energyFloor + recoveryMargin
  let loadedAtLowEnergy = iasValid && !highEnergy && wm.ias < max(turnFloor, 210.0) && wm.aoa > 15.0
  let tier1 = lowSpeed || loadedAtLowEnergy
  let tier = tier2 ? 2 : tier1 ? 1 : 0

  let headingCos = cos(kin.angDeg * 0.017453293)
  let turnBlend = rejoin ? clamp((0.70 - headingCos) / 0.70, 0.0, 1.0) : 0.0
  let slotSpeed = length(kin.slotVel)
  let refSpeed = slotSpeed + (max(kin.leadSpeed, cfg.jetMinManeuverSpeedMps) - slotSpeed) * turnBlend
  var pd = clamp(cfg.posKp * kin.eFwd + cfg.posKd * kin.vRelFwd, -45.0, 55.0)
  if rejoin
    pd = clamp(cfg.rejoinPosKp * kin.eFwd + cfg.rejoinPosKd * kin.vRelFwd, -25.0, max(0.0, cfg.farCatchupCapMps))
  // Convert the IAS floor to approximate TAS with this aircraft's live airspeed ratio.
  let safeIas = energyFloor + (tier > 0 ? 15.0 : 0.0)
  let overshootIasRoom = clamp((wm.ias - safeIas - 8.0) / 5.0, 0.0, 1.0)
  let iasToTas = iasValid && wm.ias > 1.0 ? max(1.0, kin.wmSpeed / wm.ias) : 1.0
  let decouplePower = independentPower && tier == 0
  let tgtTas = max(trajectory ? trajectorySpeed : refSpeed + pd, safeIas * iasToTas)
  let speedError = tgtTas - kin.wmSpeed
  let aheadOfSlot = kin.eFwd < -cfg.brakeOvershootM && kin.angDeg < 40.0 && kin.distSlot < 600.0 && wingman_overshoot_corridor(kin)
  let hardRejoin = kin.angDeg >= 45.0 || kin.distSlot >= 600.0
  let leadThrottle = lead.afterburner ? 1.10 : lead.power >= 0.0 ? min(1.0, lead.power) : 0.85
  let allowWep = lead.afterburner || speedError > cfg.wepEnterErrMps || (wepLatched && speedError >= cfg.wepExitErrMps)
  let leadAccel = clamp(dot(lead.accel, kin.leadFwd), -15.0, 15.0)

  var throttle = clamp(leadThrottle + cfg.throttleAccelFfGain * leadAccel + cfg.throttleSpeedKp * speedError,
    0.08, allowWep ? 1.10 : 1.00)
  if rejoin && !trajectory
    if aheadOfSlot && speedError < 0.0
      throttle = clamp(leadThrottle + cfg.rejoinSpeedKp * speedError, 0.08, 1.10)
    else
      throttle = speedError > 12.0 ? 1.10 : clamp(max(0.85, leadThrottle) + cfg.rejoinSpeedKp * speedError, 0.25, 1.10)
  if hardRejoin && !trajectory
    throttle = clamp(throttle, 0.95, 1.10)
  if decouplePower
    // Hold the safe speed on independent power when there is little IAS to shed.
    throttle = clamp(0.85 + (safeIas + 6.0 - wm.ias) * 0.035, 0.08, 0.92)
    if trimOvershoot
      let limit = clamp(cfg.overshootThrottleLimit, 0.08, 0.92)
      throttle = min(throttle, 0.92 + (limit - 0.92) * overshootIasRoom)
  if tier > 0
    throttle = 1.10

  // An aligned aircraft ahead of its slot can brake even in the rejoin distance band.
  let allowBrakeByState = !rejoin || (aheadOfSlot && kin.angDeg < 35.0)
  let brakeSafe = wm.aoa <= min(11.0, cfg.brakeDisableAoaDeg) && load <= min(3.5, cfg.brakeDisableMaxG)
  var brake = 0.0
  let brakeGeometry = (trajectory ? kin.angDeg < 35.0 && (kin.eFwd < 0.0 || kin.distSlot <= cfg.brakeMaxDistM) :
    !hardRejoin && allowBrakeByState && !(kin.distSlot > cfg.brakeMaxDistM && kin.eFwd > -10.0))
  let brakeAllowed = brakeGeometry && (!growingOvershoot || (decouplePower && trimOvershoot && overshootIasRoom > 0.0))
  if (brakeAllowed && wm.hasAirbrake && tier == 0 && iasValid && wm.ias >= energyFloor &&
      (brakeSafe || (highEnergy && prevBrake > 0.0)))
    let ff = lead.airbrake > 0.15 && kin.eFwd < 40.0 && speedError < 10.0 ? lead.airbrake * 0.90 : 0.0
    var fb = 0.0
    if -speedError > cfg.brakeDeadbandMps || (aheadOfSlot && kin.vRelFwd < 6.0)
      let bySpeed = clamp((-speedError - cfg.brakeDeadbandMps) / max(0.1, cfg.brakeFullScaleMps), 0.0, 1.0)
      let byPosition = clamp((-kin.eFwd - cfg.brakeOvershootM) / 55.0, 0.0, 1.0)
      fb = trajectory ? bySpeed : max(bySpeed, byPosition)
    let slotBrake = clamp((-kin.vRelFwd - cfg.brakeDeadbandMps) / max(0.1, cfg.brakeFullScaleMps), 0.0, 1.0)
    let target = (decouplePower ? slotBrake * overshootIasRoom * clamp(cfg.overshootAirbrakeLimit, 0.0, 1.0) :
      clamp(max(ff, fb), 0.0, 1.0))
    if !brakeSafe
      // A high-energy spike cannot increase the existing brake command.
      brake = min(prevBrake, target)
    elif !lead.afterburner || target > 0.0
      brake = prevBrake + (target - prevBrake) * (1.0 - exp(-max(0.0, dt) / 0.15))

  // A native warning or terrain can enter Tier 2, but only measured IAS below
  // 125 m/s can authorize an impulse. The adapter applies it along the nose.
  let canImpulse = tier == 2 && cfg.enableEmergencyStallImpulse && iasValid && wm.ias < min(125.0, cfg.critStallIasMps)
  let impulse = canImpulse ? min(max(0.0, 125.0 - wm.ias), 10.0 * max(0.0, dt)) : 0.0
  return WingmanLongitudinalOrder(throttleCmd = throttle, airbrakeCmd = brake, tgtTas = tgtTas,
    eFwd = kin.eFwd, vRelFwd = kin.vRelFwd, rejoinState = rejoin, stallTier = tier,
    wepLatched = !rejoin && !decouplePower && allowWep, emergencyImpulseDv = impulse)

let WINGMAN_MODE_OFF = 0
let WINGMAN_MODE_GUIDED_REJOIN = 1
let WINGMAN_MODE_APPROACH = 2
let WINGMAN_MODE_SOFT_LOCK = 3
let WINGMAN_WORLD_UP = float3(0.0, 1.0, 0.0)
let WINGMAN_GRAVITY = 9.80665

struct WingmanSoftLockConfig
  enabled : bool = true
  enterDistM : float = 65.0
  exitDistM : float = 180.0
  enterAngDeg : float = 20.0
  enterSpeedDiffMps : float = 25.0
  enterHoldSec : float = 1.0
  blendInSec : float = 0.8
  posKp : float = 0.75
  velKv : float = 3.2
  maxAccelMps2 : float = 45.0
  attKp : float = 3.5
  omegaKw : float = 6.0
  maxAngAccelRadS2 : float = 8.0
  trimAoaDeg : float = 2.5
  bankFilterTauSec : float = 0.45
  offsetSlideMps : float = 40.0
  naturalSwayAmpM : float = 1.5
  omegaAxisSign : float3 = float3(1.0)
  abortAttErrDeg : float = 45.0
  abortAttHoldSec : float = 0.4
  abortMaxG : float = 9.5
  abortMaxAoaDeg : float = 18.0
  abortMinIasMps : float = 130.0
  abortCooldownSec : float = 3.0

struct WingmanRejoinConfig
  guidedRejoinEnabled : bool = true
  trajectoryPrototype : bool = true
  maneuverCueEnabled : bool = true
  approachEnterDistM : float = 220.0
  approachExitDistM : float = 320.0
  rejoinEnterAngDeg : float = 45.0
  approachEnterAngDeg : float = 35.0
  funnelBackM : float = 300.0
  funnelThresholdDeg : float = 70.0
  maxBankDeg : float = 72.0
  maxTurnG : float = 4.5
  minRejoinSpeedMps : float = 220.0
  maxRejoinSpeedMps : float = 390.0

struct WingmanRallyConfig
  enableSafeTeleport : bool = true
  teleportThresholdM : float = 3500.0
  teleportBackOffsetM : float = 650.0
  teleportMinAglM : float = 300.0
  teleportCooldownSec : float = 20.0
  stalledRejoinSec : float = 25.0
  stalledDistM : float = 1200.0

struct WingmanSlotFrame
  fwd : float3 = float3(1.0, 0.0, 0.0)
  up : float3 = float3(0.0, 1.0, 0.0)
  left : float3 = float3(0.0, 0.0, 1.0)

struct WingmanMotion
  pos : float3 = float3()
  vel : float3 = float3()
  frame : WingmanSlotFrame = WingmanSlotFrame()
  flight : WingmanFlightSample = WingmanFlightSample()

struct WingmanModeState
  mode : int = 0
  age : float = 0.0
  hold : float = 0.0
  cooldown : float = 0.0
  attAge : float = 0.0
  lastAtt : float = 0.0
  abort : string = "none"

struct WingmanImpulse
  deltaVel : float3 = float3()
  deltaOmega : float3 = float3()
  stopSink : bool = false
  targetPos : float3 = float3()
  targetUp : float3 = float3(0.0, 1.0, 0.0)
  attErrDeg : float = 0.0
  rollErrDeg : float = 0.0
  targetSpeed : float = 0.0
  turnReqMps2 : float = 0.0
  turnCapMps2 : float = 0.0
  turnCmdMps2 : float = 0.0
  turnAuthority : float = 0.0
  targetBankDeg : float = 0.0
  targetPitchDeg : float = 0.0
  cueBankDeg : float = 0.0
  cuePitchDeg : float = 0.0
  trimOvershoot : bool = false
  overshootPower : bool = false

struct WingmanRallySpawn
  spawnPos : float3 = float3()
  spawnFwd : float3 = float3(1.0, 0.0, 0.0)
  spawnUp : float3 = float3(0.0, 1.0, 0.0)
  spawnSpeed : float = 0.0

def wingman_limit_vector(v : float3; limit : float) : float3
  let mag = length(v)
  return mag > max(0.0, limit) ? v * (max(0.0, limit) / mag) : v

def wingman_direction(v, fallback : float3) : float3
  let mag = length(v)
  return mag > 0.0001 ? v / mag : fallback

def wingman_build_3d_slot_frame(leadVel, leadTm0, smoothUp, prevLeft : float3) : WingmanSlotFrame
  let fwd = wingman_direction(length(leadVel) >= 30.0 ? leadVel : leadTm0, float3(1.0, 0.0, 0.0))
  var left = cross(fwd, smoothUp)
  if length(left) < 0.01
    left = prevLeft - fwd * dot(prevLeft, fwd)
    if length(left) < 0.01
      left = cross(fwd, abs(fwd.y) < 0.9 ? WINGMAN_WORLD_UP : float3(1.0, 0.0, 0.0))
  left = normalize(left)
  return WingmanSlotFrame(fwd = fwd, up = cross(left, fwd), left = left)

def wingman_frame_vector(frame : WingmanSlotFrame; localVector : float3) : float3
  return frame.fwd * localVector.x + frame.up * localVector.y + frame.left * localVector.z

// Convert the native roll axis to the geometric cross-product convention.
// The same sign mapping applies in the other direction when writing a command.
def wingman_omega_axes(calibration : float3) : float3
  return float3(-calibration.x, calibration.y, calibration.z)

def wingman_3d_kinematics(leader, wm : WingmanMotion; frame : WingmanSlotFrame;
                           offset, omega : float3; offsetVel : float3 = float3()) : WingmanSlotKinematics
  let relative = wingman_frame_vector(frame, offset)
  let pos = leader.pos + relative
  let vel = leader.vel + wingman_limit_vector(cross(omega, relative), 70.0) + offsetVel
  let error = pos - wm.pos
  let relVel = vel - wm.vel
  return WingmanSlotKinematics(slotPos = pos, slotVel = vel, distSlot = length(error),
    eFwd = dot(error, frame.fwd), eLat = dot(error, frame.left), eVert = dot(error, frame.up),
    vRelFwd = dot(relVel, frame.fwd), vRelLat = dot(relVel, frame.left),
    angDeg = acos(clamp(dot(wm.frame.fwd, frame.fwd), -1.0, 1.0)) * 57.29578,
    leadSpeed = length(leader.vel), wmSpeed = length(wm.vel), leadFwd = frame.fwd)

def wingman_trajectory_frame(velocity, bodyForward : float3) : WingmanSlotFrame
  let horizontal = float3(velocity.x, 0.0, velocity.z)
  let fwd = wingman_horizontal_forward(length_sq(horizontal) >= 900.0 ? horizontal : bodyForward)
  return WingmanSlotFrame(fwd = fwd, up = WINGMAN_WORLD_UP, left = cross(fwd, WINGMAN_WORLD_UP))

def wingman_trajectory_omega(velocity, acceleration : float3) : float3
  let speedSq = velocity.x * velocity.x + velocity.z * velocity.z
  if speedSq < 900.0
    return float3()
  let yaw = (velocity.z * acceleration.x - velocity.x * acceleration.z) / speedSq
  return WINGMAN_WORLD_UP * clamp(yaw, -0.6, 0.6)

def wingman_step_3d_mode(previous : WingmanModeState; kin : WingmanSlotKinematics; wm : WingmanFlightSample;
                         soft : WingmanSoftLockConfig; rejoin : WingmanRejoinConfig;
                         dt, upY, attErrDeg : float; near, active : bool; recoverSink : bool = false) : WingmanModeState
  if !active
    return WingmanModeState(cooldown = max(0.0, previous.cooldown - dt))
  var state = previous
  state.cooldown = max(0.0, previous.cooldown - dt)
  let aligned = kin.distSlot < rejoin.approachEnterDistM && kin.angDeg < rejoin.approachEnterAngDeg
  let crossTrackSpeed = abs(kin.vRelLat)
  let safeApproach = (upY > 0.35 && kin.eFwd > -35.0 && abs(kin.wmSpeed - kin.leadSpeed) < 60.0 &&
    crossTrackSpeed <= 20.0 &&
    !(wm.ias >= 0.0 && wm.ias < soft.abortMinIasMps + 15.0) && !wm.criticallySlow)
  if state.mode == WINGMAN_MODE_SOFT_LOCK
    state.attAge = (attErrDeg > soft.abortAttErrDeg && attErrDeg > previous.lastAtt) ? previous.attAge + dt : 0.0
    state.lastAtt = attErrDeg
    let reason = (upY < 0.0 ? "roll"
      : state.attAge > 0.0 && state.attAge + 0.000001 >= soft.abortAttHoldSec ? "att"
      : abs(wm.overload) > soft.abortMaxG ? "g"
      : abs(wm.aoa) > soft.abortMaxAoaDeg ? "aoa"
      : wm.ias >= 0.0 && wm.ias < soft.abortMinIasMps ? "ias"
      : near ? "near" : "none")
    if reason != "none"
      return WingmanModeState(mode = WINGMAN_MODE_GUIDED_REJOIN, cooldown = soft.abortCooldownSec,
        abort = reason, lastAtt = attErrDeg)
    if !soft.enabled || kin.distSlot > soft.exitDistM
      state.mode = rejoin.guidedRejoinEnabled ? WINGMAN_MODE_GUIDED_REJOIN : WINGMAN_MODE_APPROACH
  elif !rejoin.guidedRejoinEnabled
    state.mode = WINGMAN_MODE_APPROACH
  elif state.mode == WINGMAN_MODE_OFF
    state.mode = WINGMAN_MODE_GUIDED_REJOIN
  elif state.mode == WINGMAN_MODE_APPROACH
    if (upY < 0.25 || kin.distSlot > rejoin.approachExitDistM || kin.angDeg >= rejoin.rejoinEnterAngDeg ||
        crossTrackSpeed > 35.0 ||
        (kin.eFwd < -80.0 && kin.angDeg < 40.0) || wm.criticallySlow ||
        (wm.ias >= 0.0 && wm.ias < soft.abortMinIasMps))
      state.mode = WINGMAN_MODE_GUIDED_REJOIN
  else
    state.mode = (aligned && safeApproach && !near) ? WINGMAN_MODE_APPROACH : WINGMAN_MODE_GUIDED_REJOIN

  if state.mode == WINGMAN_MODE_APPROACH
    let ready = (soft.enabled && state.cooldown <= 0.0 && !near && kin.distSlot < soft.enterDistM &&
      kin.angDeg < soft.enterAngDeg && abs(kin.wmSpeed - kin.leadSpeed) < soft.enterSpeedDiffMps &&
      crossTrackSpeed <= 12.0 &&
      upY > 0.30 && wm.ias >= 165.0 && abs(wm.overload) <= soft.abortMaxG && abs(wm.aoa) <= soft.abortMaxAoaDeg)
    state.hold = ready && previous.mode == WINGMAN_MODE_APPROACH ? previous.hold + dt : 0.0
    if ready && state.hold + 0.000001 >= soft.enterHoldSec
      state.mode = WINGMAN_MODE_SOFT_LOCK
      state.abort = "none"
  else
    state.hold = 0.0
  state.age = state.mode == WINGMAN_MODE_SOFT_LOCK && previous.mode == WINGMAN_MODE_SOFT_LOCK ? previous.age + dt : 0.0
  if state.mode != WINGMAN_MODE_SOFT_LOCK
    state.attAge = 0.0
    state.lastAtt = 0.0
  if recoverSink && rejoin.guidedRejoinEnabled && state.mode != WINGMAN_MODE_GUIDED_REJOIN
    return WingmanModeState(mode = WINGMAN_MODE_GUIDED_REJOIN, cooldown = soft.abortCooldownSec,
      abort = "sink", lastAtt = state.lastAtt)
  return state

def wingman_limit_bank(fwd, desiredUp : float3; maxBank, minUpY : float; bankCueRad : float = 0.0) : float3
  let level = wingman_build_3d_slot_frame(float3(), fwd, WINGMAN_WORLD_UP, float3(0.0, 0.0, 1.0))
  let bankLimit = min(maxBank, acos(clamp(minUpY / max(0.001, level.up.y), 0.0, 1.0)))
  let bank = clamp(atan2(dot(desiredUp, level.left), dot(desiredUp, level.up)) + bankCueRad, -bankLimit, bankLimit)
  return level.up * cos(bank) + level.left * sin(bank)

def wingman_bank_deg(fwd, up : float3) : float
  let left = cross(wingman_horizontal_forward(fwd), WINGMAN_WORLD_UP)
  return atan2(dot(up, left), dot(up, cross(left, fwd))) * 57.29578

def wingman_attitude_impulse(wm : WingmanMotion; forward, up : float3; soft : WingmanSoftLockConfig;
                             dt, blend : float; var impulse : WingmanImpulse&; feedforward : float3 = float3())
  let trim = soft.trimAoaDeg * 0.017453293
  let goal = wingman_build_3d_slot_frame(float3(), forward * cos(trim) + up * sin(trim), up, wm.frame.left)
  impulse.targetUp = goal.up
  impulse.targetBankDeg = wingman_bank_deg(goal.fwd, goal.up)
  impulse.targetPitchDeg = asin(clamp(goal.fwd.y, -1.0, 1.0)) * 57.29578
  var rotation = (cross(wm.frame.fwd, goal.fwd) + cross(wm.frame.up, goal.up) + cross(wm.frame.left, goal.left)) * 0.5
  let trace = dot(wm.frame.fwd, goal.fwd) + dot(wm.frame.up, goal.up) + dot(wm.frame.left, goal.left)
  impulse.attErrDeg = atan2(length(rotation), clamp((trace - 1.0) * 0.5, -1.0, 1.0)) * 57.29578
  let upAtNose = goal.up - wm.frame.fwd * dot(goal.up, wm.frame.fwd)
  impulse.rollErrDeg = atan2(dot(upAtNose, wm.frame.left), dot(upAtNose, wm.frame.up)) * 57.29578
  // The cross sum is singular near a half turn. Pick the strongest diagonal axis there.
  if trace < -0.8 && length(rotation) < 0.35
    let along = wm.frame.fwd + goal.fwd
    let vertical = wm.frame.up + goal.up
    let lateral = wm.frame.left + goal.left
    let axis = length_sq(along) > length_sq(vertical) ? along : vertical
    let turn = length_sq(axis) > length_sq(lateral) ? axis : lateral
    rotation = normalize(turn) * (dot(turn, rotation) < 0.0 ? -1.0 : 1.0)
  let bodyRotation = float3(dot(rotation, wm.frame.fwd), dot(rotation, wm.frame.up), dot(rotation, wm.frame.left))
  let desired = feedforward + wingman_limit_vector(bodyRotation * wingman_omega_axes(soft.omegaAxisSign) * soft.attKp, 2.2)
  impulse.deltaOmega = wingman_limit_vector((desired - wm.flight.omega) * (blend * soft.omegaKw * dt),
    soft.maxAngAccelRadS2 * dt)

// The GUI requests only FOLLOW or ENTRY. Terminal states never re-arm themselves.
let WINGMAN_MODE_AEROBATIC = 4
let AERO_OFF = 0
let AEROBATIC_FOLLOW = 1
let COBRA_ENTRY = 2
let COBRA_PULL_UP = 3
let COBRA_RECOVER = 4
let COBRA_REJOIN = 5
let COBRA_HOLD = 6
let COBRA_LEVEL = 7
let COBRA_PREP = 8

def wingman_aero_label(stage : int) : string
  return (stage == AEROBATIC_FOLLOW ? "AEROBATIC_FOLLOW" : stage == COBRA_ENTRY ? "ENTRY" :
    stage == COBRA_PREP ? "PREP" : stage == COBRA_PULL_UP ? "PULL_UP" : stage == COBRA_RECOVER ? "RECOVER" :
    stage == COBRA_REJOIN ? "REJOIN" : stage == COBRA_HOLD ? "HOLD" : stage == COBRA_LEVEL ? "RECOVER_LEVEL" : "OFF")

struct WingmanAeroStep
  stage : int = 0
  reason : string = ""

def wingman_aero_clearance(relativePos, relativeVel : float3) : float
  let t = clamp(-dot(relativePos, relativeVel) / max(0.01, length_sq(relativeVel)), 0.0, 0.6)
  return length(relativePos + relativeVel * t)

def wingman_aero_alpha(wm : WingmanMotion) : float
  // Signed angle of attack from body axes and the simulated velocity (degrees).
  return atan2(-dot(wm.vel, wm.frame.up), dot(wm.vel, wm.frame.fwd)) * 57.29578

def wingman_aero_step(stage : int; age, agl, leadClearance, friendClearance, minSpacing, stallFloor, targetDeg : float;
                      wm : WingmanMotion; terrain : bool; maxG, maxAoa : float; friendMin : float = -1.0) : WingmanAeroStep
  let entry = stage == COBRA_ENTRY
  let prep = stage == COBRA_PREP
  let inCobraPull = stage == COBRA_PULL_UP || stage == COBRA_HOLD || stage == COBRA_RECOVER
  let alpha = wingman_aero_alpha(wm)
  let pitch = asin(clamp(wm.frame.fwd.y, -1.0, 1.0)) * 57.29578
  let stable = wm.frame.up.y > 0.75 && abs(pitch) < 18.0 && abs(alpha) < 15.0
  let spacing = max(35.0, minSpacing)
  let sep = friendMin >= 0.0 ? max(35.0, friendMin) : spacing
  // Unlock low-speed aerobatic envelope below 125 m/s while guarding true deep-stall floor.
  let activeFloor = inCobraPull ? min(70.0, stallFloor) : min(80.0, stallFloor)
  let speedOk = wm.flight.ias >= 125.0 && wm.flight.ias <= 225.0
  let attOk = stable && abs(wm.vel.y) <= 35.0 && length(wm.flight.omega) <= 0.55
  let reason = (terrain ? "terrain" :
    leadClearance < (entry ? max(100.0, spacing) : spacing) || friendClearance < (entry ? max(90.0, sep) : sep) ? "spacing" :
    !(wm.flight.ias > activeFloor) ? "stall" :
    (entry && !(agl >= 1200.0)) || (prep && agl < 1100.0) ? "height" :
    entry && wm.frame.up.y <= 0.35 ? "attitude" :
    prep && age >= 8.0 ? (!speedOk ? "speed" : "attitude") :
    abs(wm.flight.overload) > maxG || (stage == AEROBATIC_FOLLOW && max(abs(alpha), abs(wm.flight.aoa)) > maxAoa) ? "envelope" :
    (stage == COBRA_RECOVER || stage == COBRA_LEVEL) && age >= 7.0 ? "timeout" : "")
  if reason != ""
    return WingmanAeroStep(reason = reason)
  if entry || prep
    return WingmanAeroStep(stage = (speedOk && attOk) ? COBRA_PULL_UP : COBRA_PREP)
  if stage == COBRA_PULL_UP
    if (age > 0.25 && alpha < -5.0) || wm.frame.up.y < -0.08 || age >= 1.8 || wm.flight.ias < 95.0
      return WingmanAeroStep(stage = COBRA_RECOVER)
    if alpha >= clamp(targetDeg, 65.0, 85.0) - 1.0
      return WingmanAeroStep(stage = COBRA_HOLD)
  if stage == COBRA_HOLD && (age >= 0.20 || wm.flight.ias < 95.0 || alpha >= 88.0 || wm.frame.up.y < 0.0)
    return WingmanAeroStep(stage = COBRA_RECOVER)
  if stage == COBRA_RECOVER && abs(alpha - 3.5) <= 1.5 && abs(wm.flight.omega.z) < 0.3 && wm.frame.up.y > 0.35
    return WingmanAeroStep(stage = COBRA_LEVEL)
  if stage == COBRA_LEVEL && age >= 0.35 && stable && wm.flight.ias >= 125.0 && wm.vel.y > -20.0 && length(wm.flight.omega) < 0.45
    return WingmanAeroStep(stage = COBRA_REJOIN)
  if stage == COBRA_REJOIN
    return WingmanAeroStep(reason = "complete")
  return WingmanAeroStep(stage = stage)

def wingman_aero_level_out(wm : WingmanMotion; axisSign : float3; dt : float) : WingmanImpulse
  var cfg = WingmanSoftLockConfig(trimAoaDeg = 0.0, omegaAxisSign = axisSign * float3(1.0, 1.0, -1.0))
  let horizontal = wingman_horizontal_forward(wm.vel)
  let pitchUp = clamp(-wm.vel.y / 180.0, 0.0, 0.25)
  var impulse = WingmanImpulse()
  wingman_attitude_impulse(wm, normalize(horizontal + WINGMAN_WORLD_UP * pitchUp),
    WINGMAN_WORLD_UP, cfg, dt, 1.0, impulse)
  return impulse

def wingman_aero_impulse(stage : int; leader, wm : WingmanMotion; offset : float3; targetDeg, dt : float;
                         soft : WingmanSoftLockConfig; var throttle, brake : float&) : WingmanImpulse
  var cfg = soft
  cfg.trimAoaDeg = 0.0
  // Native pitch rate is nose-up on negative Z, measured in the game flight model.
  cfg.omegaAxisSign.z = -soft.omegaAxisSign.z
  var impulse = WingmanImpulse()
  brake = 0.0
  if stage == AEROBATIC_FOLLOW
    let frame = leader.frame
    let axes = wingman_omega_axes(cfg.omegaAxisSign)
    let worldOmega = wingman_frame_vector(frame, leader.flight.omega * axes)
    let bodyOmega = float3(dot(worldOmega, wm.frame.fwd), dot(worldOmega, wm.frame.up), dot(worldOmega, wm.frame.left)) * axes
    cfg.maxAngAccelRadS2 = clamp(soft.maxAngAccelRadS2 * 2.0, 12.0, 24.0)
    cfg.attKp = max(5.0, cfg.attKp)
    cfg.omegaKw = max(9.0, cfg.omegaKw)
    let error = leader.pos + wingman_frame_vector(frame, offset) - wm.pos
    let desired = leader.vel + wingman_limit_vector(cross(worldOmega, wingman_frame_vector(frame, offset)), 65.0) + wingman_limit_vector(error * 0.55, 55.0)
    impulse.deltaVel = wingman_limit_vector((desired - wm.vel) * 1.8 + leader.flight.accel, 65.0) * dt
    let leadDir = wingman_direction(leader.vel, frame.fwd)
    let eFwd = dot(error, leadDir)
    let speedErr = dot(desired - wm.vel, leadDir)
    let leadAccelFwd = dot(leader.flight.accel, leadDir)
    let overshootM = max(0.0, -eFwd)
    let excessSpeed = max(0.0, -speedErr)
    let decelDemand = excessSpeed + overshootM * 0.35 + max(0.0, -leadAccelFwd) * 0.8
    let baseThrottle = leader.flight.power > 0.0 ? leader.flight.power : clamp(length(leader.vel) / 280.0, 0.15, 0.85)
    let rawThrottle = clamp(baseThrottle + speedErr * 0.032 + leadAccelFwd * 0.025 - overshootM * 0.015, 0.0, 1.10)
    throttle = (decelDemand > 6.0 || overshootM > 15.0) ? 0.0 : rawThrottle
    if wm.flight.hasAirbrake && (decelDemand > 4.0 || (leader.flight.airbrake > 0.3 && speedErr < 5.0))
      brake = clamp(max((decelDemand - 4.0) / 18.0, leader.flight.airbrake * 0.85), 0.0, 1.0)
    wingman_attitude_impulse(wm, frame.fwd, frame.up, cfg, dt, 1.0, impulse, wingman_limit_vector(bodyOmega, 3.2))
  elif stage == COBRA_PREP
    let track = wingman_direction(wm.vel, wm.frame.fwd)
    let horizon = wingman_horizontal_forward(wm.vel)
    wingman_attitude_impulse(wm, horizon, WINGMAN_WORLD_UP, cfg, dt, 1.0, impulse)
    if wm.flight.ias > 210.0
      throttle = 0.0
      brake = wm.flight.hasAirbrake ? 1.0 : 0.0
      impulse.deltaVel += -track * clamp((wm.flight.ias - 185.0) * 0.25, 0.0, 18.0) * dt
    elif wm.flight.ias < 140.0
      throttle = 1.10
      brake = 0.0
      impulse.deltaVel += track * clamp((160.0 - wm.flight.ias) * 0.25, 0.0, 15.0) * dt
    else
      throttle = clamp(0.55 + (175.0 - wm.flight.ias) * 0.015, 0.0, 1.10)
      brake = wm.flight.hasAirbrake && wm.flight.ias > 195.0 ? clamp((wm.flight.ias - 195.0) / 25.0, 0.0, 0.75) : 0.0
  elif stage == COBRA_PULL_UP || stage == COBRA_HOLD
    throttle = 0.25
    brake = wm.flight.hasAirbrake ? 0.35 : 0.0
    let remaining = clamp(targetDeg, 65.0, 85.0) - wingman_aero_alpha(wm)
    let cap = stage == COBRA_HOLD ? 0.45 : 2.0
    let rate = -clamp(remaining * 0.085, -0.45, cap) * soft.omegaAxisSign.z
    impulse.deltaOmega = wingman_limit_vector((float3(0.0, 0.0, rate) - wm.flight.omega) * 14.0, 13.0) * dt
  else
    throttle = 1.10
    let track = wingman_direction(wm.vel, wm.frame.fwd)
    let level = wingman_trajectory_frame(wm.vel, wm.frame.fwd)
    if stage == COBRA_RECOVER
      // Unload relative to the moving velocity vector. Only roll/yaw use the attitude solver here.
      let alphaError = wingman_aero_alpha(wm) - 3.5
      wingman_attitude_impulse(wm, track, level.up, cfg, dt, 1.0, impulse)
      let rate = clamp(alphaError * 0.045, -0.6, 1.25) * soft.omegaAxisSign.z
      impulse.deltaOmega.z = clamp((rate - wm.flight.omega.z) * 10.0, -9.0, 9.0) * dt
    else
      let horizon = wingman_horizontal_forward(wm.vel)
      let cue = normalize(track * 0.65 + horizon * 0.35 + WINGMAN_WORLD_UP * 0.055)
      wingman_attitude_impulse(wm, cue, WINGMAN_WORLD_UP, cfg, dt, 1.0, impulse)
  return impulse

def wingman_lock_blend(age : float; cfg : WingmanSoftLockConfig) : float
  return clamp(age / max(0.001, cfg.blendInSec), 0.0, 1.0)

def wingman_compute_soft_lock_impulse(leader, wm : WingmanMotion; frame : WingmanSlotFrame;
                                      offset, omega : float3; cfg : WingmanSoftLockConfig;
                                      slot : int; age, dt : float) : WingmanImpulse
  let blend = wingman_lock_blend(age, cfg)
  let phase = age * 0.86 + float(slot) * 2.094395
  let sway = (frame.left * sin(phase) + frame.up * cos(phase) * 0.55) * (cfg.naturalSwayAmpM * blend)
  let relative = wingman_frame_vector(frame, offset) + sway
  let target = leader.pos + relative
  let slotVel = leader.vel + wingman_limit_vector(cross(omega, relative), 70.0)
  let desired = slotVel + wingman_limit_vector((target - wm.pos) * cfg.posKp, 55.0)
  let speed = clamp(length(desired), 170.0, clamp(length(leader.vel) + 60.0, 170.0, 410.0))
  let targetVel = wingman_direction(desired, frame.fwd) * speed
  // Start following the leader's new trajectory before a slot error accumulates.
  let accel = wingman_limit_vector(leader.flight.accel, cfg.maxAccelMps2) + (targetVel - wm.vel) * cfg.velKv
  let stress = max(abs(wm.flight.overload) / max(0.1, cfg.abortMaxG), abs(wm.flight.aoa) / max(0.1, cfg.abortMaxAoaDeg))
  let protect = clamp((1.0 - stress) / 0.25, 0.0, 1.0)
  var impulse = WingmanImpulse(deltaVel = wingman_limit_vector(accel * (blend * dt), cfg.maxAccelMps2 * dt) * protect,
    targetPos = target, targetSpeed = speed)
  let fwd = wingman_direction(wm.vel + impulse.deltaVel, wm.frame.fwd)
  let lift = accel - fwd * dot(accel, fwd) + WINGMAN_WORLD_UP * WINGMAN_GRAVITY
  let combinedUp = wingman_direction(lift - fwd * dot(lift, fwd), frame.up) * 0.80 + frame.up * 0.20
  // Keep the wingman upright and leave some margin for the pitch trim.
  let up = wingman_limit_bank(fwd, combinedUp, 1.50, 0.20)
  wingman_attitude_impulse(wm, fwd, up, cfg, dt, blend * protect, impulse)
  return impulse

def wingman_rejoin_needs_pullup(wingVy, leaderVy : float) : bool
  return wingVy < -45.0 && wingVy < min(0.0, leaderVy) - 35.0

// Follow a moving slot with bounded corrections. A distant pilot intercepts
// the projected track. Closer in, the slot's tangent and velocity do the work.
def wingman_compute_trajectory_impulse(leader, wm : WingmanMotion; frame : WingmanSlotFrame;
    kin : WingmanSlotKinematics; soft : WingmanSoftLockConfig; cfg : WingmanRejoinConfig;
    dt : float; avoidLeader : bool; leadOmega : float3 = float3();
    brakeOvershootM : float = 35.0; minIas : float = 165.0) : WingmanImpulse
  let fwd = wingman_direction(wm.vel, wm.frame.fwd)
  let slotTangent = wingman_direction(kin.slotVel, frame.fwd)
  let lookahead = clamp(kin.distSlot / max(100.0, kin.wmSpeed), 0.0, 3.0)
  let intercept = kin.slotPos + kin.slotVel * lookahead
  let course = wingman_direction(intercept - wm.pos, slotTangent)
  let correction = wingman_limit_vector((kin.slotPos - wm.pos) * (soft.posKp * 0.45), 70.0)
  let trackVel = kin.slotVel + correction
  let trackWeight = (clamp(1.0 - kin.distSlot / 1200.0, 0.0, 1.0) *
    clamp((100.0 - kin.angDeg) / 35.0, 0.0, 1.0))
  let aheadWeight = (clamp((-kin.eFwd - 35.0) / 85.0, 0.0, 1.0) *
    clamp((40.0 - kin.angDeg) / 12.0, 0.0, 1.0))
  let captureWeight = max(trackWeight, aheadWeight)
  let trackAim = wingman_direction(trackVel, slotTangent)
  var aim = wingman_direction(course * (1.0 - captureWeight) + trackAim * captureWeight, slotTangent)
  if avoidLeader
    let relative = wm.pos - leader.pos
    let awaySide = dot(relative, frame.left) < 0.0 ? -frame.left : frame.left
    let outward = wingman_direction(relative - fwd * dot(relative, fwd), awaySide)
    aim = wingman_direction(fwd + outward * 0.75, fwd)
  if dot(aim, fwd) < -0.95
    let side = wingman_horizontal_forward(fwd)
    let turn = cross(side, WINGMAN_WORLD_UP)
    aim = wingman_direction(aim + turn * (dot(aim, turn) < 0.0 ? -0.5 : 0.5), aim)

  let iasRatio = wm.flight.ias > 1.0 ? max(1.0, kin.wmSpeed / wm.flight.ias) : 1.0
  let minimum = 165.0 * iasRatio
  let trackSpeed = max(minimum, dot(trackVel, slotTangent))
  let catchSpeed = clamp(kin.leadSpeed + clamp(kin.distSlot * 0.08, 20.0, 100.0),
    cfg.minRejoinSpeedMps, max(cfg.minRejoinSpeedMps, cfg.maxRejoinSpeedMps))
  let closingSpeed = max(minimum, catchSpeed + (trackSpeed - catchSpeed) * captureWeight)
  let maxAccel = min(max(0.0, cfg.maxTurnG) * WINGMAN_GRAVITY, max(0.0, soft.maxAccelMps2))
  let pullUp = wingman_direction(WINGMAN_WORLD_UP - fwd * fwd.y, frame.fwd)
  let stopSink = wingman_rejoin_needs_pullup(wm.vel.y, leader.vel.y)
  let velocityError = aim * closingSpeed - wm.vel
  let command = velocityError * (soft.velKv * 0.70) + leader.flight.accel * trackWeight
  let lateral = command - fwd * dot(command, fwd)
  let stress = max(abs(wm.flight.overload) / max(0.1, soft.abortMaxG), abs(wm.flight.aoa) / max(0.1, soft.abortMaxAoaDeg))
  let authority = clamp((wm.frame.up.y - 0.20) / 0.11, 0.0, 1.0) * clamp((1.2 - stress) / 0.35, 0.0, 1.0)
  let steer = stopSink ? pullUp * maxAccel : wingman_limit_vector(lateral, maxAccel) * authority
  let overshootPower = (!stopSink && !avoidLeader && !wm.flight.criticallySlow &&
    wingman_overshoot_growing(kin, brakeOvershootM) && kin.angDeg < 30.0 &&
    leader.frame.up.y >= 0.85 && wm.frame.up.y >= 0.85 && length(leadOmega) < 0.30 &&
    abs(leader.vel.y) <= max(100.0, kin.leadSpeed) * 0.23 &&
    abs(wm.vel.y) <= max(100.0, kin.wmSpeed) * 0.23 && abs(leader.vel.y - wm.vel.y) < 30.0 &&
    abs(leader.flight.overload) <= 2.5 &&
    abs(wm.flight.overload) <= 2.45 && abs(wm.flight.aoa) < 11.0 && wm.flight.ias >= minIas)
  let trimOvershoot = overshootPower && abs(leader.vel.y) < 30.0 && abs(wm.vel.y) < 30.0
  let trimLimit = clamp((wm.flight.ias - minIas - 5.0) * iasRatio * 0.65, 0.0, 14.0)
  let axial = clamp((closingSpeed - kin.wmSpeed) * 0.65,
    overshootPower ? (trimOvershoot ? -trimLimit : 0.0) : -14.0, stopSink || overshootPower ? 0.0 : 14.0)
  var impulse = WingmanImpulse(deltaVel = (steer + fwd * axial) * dt,
    targetPos = kin.slotPos, targetSpeed = closingSpeed, stopSink = stopSink,
    turnReqMps2 = stopSink ? maxAccel : length(lateral), turnCapMps2 = maxAccel,
    turnCmdMps2 = length(steer), turnAuthority = stopSink ? 1.0 : authority,
    trimOvershoot = trimOvershoot, overshootPower = overshootPower)
  var bankCue = 0.0
  var pitchCue = 0.0
  if cfg.maneuverCueEnabled && !stopSink && !avoidLeader && !wm.flight.criticallySlow && !trimOvershoot
    // An angular rate can come before the velocity vector turns. Use a small
    // bias while near the slot, and keep the original translational controller.
    let cue = (clamp((180.0 - kin.distSlot) / 120.0, 0.0, 1.0) *
      clamp((35.0 - kin.angDeg) / 20.0, 0.0, 1.0) *
      clamp((wm.flight.ias - 150.0) / 35.0, 0.0, 1.0) *
      clamp((leader.frame.up.y - 0.30) / 0.35, 0.0, 1.0) * authority)
    bankCue = clamp(dot(leadOmega, leader.frame.fwd) * 0.22, -0.20, 0.20) * cue
    pitchCue = clamp(cross(leadOmega, leader.frame.fwd).y * 0.16, -0.075, 0.075) * cue
  impulse.cueBankDeg = bankCue * 57.29578
  impulse.cuePitchDeg = asin(pitchCue) * 57.29578
  let next = wingman_direction(wm.vel + impulse.deltaVel, fwd)
  let bank = clamp(cfg.maxBankDeg, 0.0, 89.0) * 0.017453293
  let trim = soft.trimAoaDeg * 0.017453293
  let pitchLimit = sin(max(0.0, bank - abs(trim)))
  let pitch = clamp(next.y + pitchCue, -pitchLimit, pitchLimit)
  let nose = wingman_horizontal_forward(next) * sqrt(max(0.0, 1.0 - pitch * pitch)) + WINGMAN_WORLD_UP * pitch
  let upFloor = (cos(bank) + nose.y * sin(trim)) / max(0.01, cos(trim))
  let lift = stopSink ? WINGMAN_WORLD_UP : steer + WINGMAN_WORLD_UP * WINGMAN_GRAVITY
  wingman_attitude_impulse(wm, nose, wingman_limit_bank(nose, lift, bank, upFloor, bankCue), soft, dt, 1.0, impulse)
  return impulse

def wingman_compute_guided_rejoin_impulse(leader, wm : WingmanMotion; frame : WingmanSlotFrame;
                                          offset : float3; kin : WingmanSlotKinematics; soft : WingmanSoftLockConfig;
                                          cfg : WingmanRejoinConfig; dt : float) : WingmanImpulse
  var target = kin.slotPos
  if kin.angDeg > cfg.funnelThresholdDeg
    target = leader.pos - frame.fwd * cfg.funnelBackM + frame.up * offset.y + frame.left * offset.z
  else
    target += kin.slotVel * clamp(kin.distSlot / max(100.0, kin.wmSpeed), 0.0, 0.8)
  let fwd = wingman_direction(wm.vel, wm.frame.fwd)
  // A co-heading overshoot must shed speed in a straight line. Avoid asking for a U-turn into a rear slot.
  let overshot = kin.eFwd < -35.0 && kin.angDeg < 40.0 && kin.distSlot < 600.0 && wingman_overshoot_corridor(kin)
  var aim = overshot ? frame.fwd : wingman_direction(target - wm.pos, frame.fwd)
  let heading = dot(aim, fwd)
  if heading < -0.95
    let side = cross(wingman_horizontal_forward(fwd), WINGMAN_WORLD_UP)
    aim = wingman_direction(aim + side * (dot(aim, side) < 0.0 ? -0.45 : 0.45), aim)
  let maxAccel = max(0.0, cfg.maxTurnG) * WINGMAN_GRAVITY
  // Recover bank before pulling towards a new heading.
  // At the allowed 72-degree bank, upY is about 0.31. Don't starve an already
  // positive-G turn of the lateral acceleration it needs to rejoin.
  let turnAuthority = clamp((wm.frame.up.y - 0.25) / 0.055, 0.0, 1.0)
  let stopSink = wingman_rejoin_needs_pullup(wm.vel.y, leader.vel.y)
  let pullUp = wingman_direction(WINGMAN_WORLD_UP - fwd * fwd.y, wingman_horizontal_forward(fwd))
  let pursuit = wingman_limit_vector((aim - fwd * dot(aim, fwd)) * (maxAccel * 2.0), maxAccel)
  // Blend from point pursuit to a damped lateral intercept near the slot.
  let captureDist = max(1.0, cfg.approachExitDistM - cfg.approachEnterDistM)
  let distanceWeight = clamp((cfg.approachExitDistM - kin.distSlot) / captureDist, 0.0, 1.0)
  let captureWeight = distanceWeight * clamp((cfg.funnelThresholdDeg - kin.angDeg) / 20.0, 0.0, 1.0)
  let crossAxis = wingman_direction(frame.left - fwd * dot(frame.left, fwd), float3())
  let crossSpeed = overshot ? 0.0 : clamp(kin.eLat * 0.35, -40.0, 40.0)
  let crossAccel = clamp((kin.vRelLat + crossSpeed) * 0.9, -maxAccel, maxAccel)
  let steering = wingman_limit_vector(pursuit + crossAxis * ((crossAccel - dot(pursuit, crossAxis)) * captureWeight), maxAccel)
  let climb = pullUp * max(0.0, dot(steering, pullUp))
  // A normal climb remains available at a positive bank. An inverted aircraft
  // still rolls upright first unless it is already in a rapidly worsening dive.
  let climbAuthority = clamp((wm.frame.up.y - 0.15) / 0.10, 0.0, 1.0)
  let lateral = stopSink ? pullUp * maxAccel : (steering - climb) * turnAuthority + climb * climbAuthority
  let desiredSpeed = clamp(kin.leadSpeed + clamp(kin.distSlot * 0.12, 30.0, 140.0),
    cfg.minRejoinSpeedMps, max(cfg.minRejoinSpeedMps, cfg.maxRejoinSpeedMps))
  let closingSpeed = stopSink ? max(170.0, kin.leadSpeed) : (overshot ? max(170.0, kin.leadSpeed - 18.0) : desiredSpeed)
  let axial = clamp((closingSpeed - kin.wmSpeed) * 0.65, -14.0, stopSink ? 0.0 : 14.0)
  var impulse = WingmanImpulse(deltaVel = (lateral + fwd * axial) * dt,
    targetPos = target, targetSpeed = closingSpeed, stopSink = stopSink)
  let vNext = wingman_direction(wm.vel + impulse.deltaVel, fwd)
  let maxBank = clamp(cfg.maxBankDeg, 0.0, 89.0) * 0.017453293
  let trim = soft.trimAoaDeg * 0.017453293
  let pitchLimit = sin(max(0.0, maxBank - abs(trim)))
  let y = clamp(vNext.y, -pitchLimit, pitchLimit)
  let nose = wingman_horizontal_forward(vNext) * sqrt(max(0.0, 1.0 - y * y)) + WINGMAN_WORLD_UP * y
  let upFloor = (cos(maxBank) + nose.y * sin(trim)) / max(0.01, cos(trim))
  let lift = stopSink ? WINGMAN_WORLD_UP : lateral + WINGMAN_WORLD_UP * WINGMAN_GRAVITY
  let up = wingman_limit_bank(nose, lift, maxBank, upFloor)
  wingman_attitude_impulse(wm, nose, up, soft, dt, 1.0, impulse)
  return impulse

def wingman_rally_due(cfg : WingmanRallyConfig; distance, elapsed, cooldown : float) : bool
  return (cfg.enableSafeTeleport && cooldown <= 0.0 &&
    (distance > cfg.teleportThresholdM || (elapsed >= cfg.stalledRejoinSec && distance > cfg.stalledDistM)))

def wingman_update_rejoin_progress(distance, dt : float; eligible : bool; var checkpoint, idleSec : float&)
  if !eligible
    checkpoint = -1.0
    idleSec = 0.0
  elif checkpoint < 0.0 || distance <= checkpoint - 30.0
    checkpoint = distance
    idleSec = 0.0
  else
    idleSec += dt

def wingman_slot_closing_speed(kin : WingmanSlotKinematics; pos, vel : float3) : float
  return kin.distSlot > 0.01 ? -dot(kin.slotPos - pos, kin.slotVel - vel) / kin.distSlot : 0.0

def wingman_ammo_drop(previous, current : int) : int
  return previous >= 0 ? max(0, previous - current) : 0

def wingman_force_rejoin_pending(request, completed : int) : bool
  return request > 0 && request != completed

def wingman_force_rejoin_leader_ready(velocity : float3; upY, ias : float) : bool
  return length(velocity) >= 165.0 && ias >= 150.0 && upY >= 0.75 && abs(velocity.y) <= 35.0

def wingman_terrain_margin(sinkMps : float; recovering : bool) : float
  let warning = 55.0 + clamp(sinkMps * 3.5, 0.0, 600.0)
  return recovering ? max(150.0, warning) : warning

def wingman_should_bind_approach(passive, treeChanged, leaderChanged, alreadyBound : bool;
                                 requestedOffset, boundOffset : float3) : bool
  return !passive && (treeChanged || leaderChanged || !alreadyBound ||
    length_sq(requestedOffset - boundOffset) > 0.01)

def wingman_compute_rally_spawn_tm(leaderPos, leaderFwd, offset : float3; leadSpeed, groundY : float;
                                    cfg : WingmanRallyConfig) : WingmanRallySpawn
  let fwd = wingman_horizontal_forward(leaderFwd)
  let left = cross(fwd, WINGMAN_WORLD_UP)
  // User tuning may increase the required safety margins above the hard floors.
  var pos = leaderPos - fwd * max(500.0, cfg.teleportBackOffsetM) + left * offset.z
  pos.y = max(leaderPos.y + offset.y, groundY + max(300.0, cfg.teleportMinAglM))
  return WingmanRallySpawn(spawnPos = pos, spawnFwd = fwd, spawnUp = WINGMAN_WORLD_UP,
    spawnSpeed = clamp(leadSpeed + 55.0, 220.0, 380.0))

def wingman_step_order(state : WingmanOrderState; dt : float; targetValid : bool; targetAlive : bool;
                       pursuerValid : bool; safetyOwner : int; targetTimeoutSec : float = 10.0) : WingmanOrderDecision
  var dec = WingmanOrderDecision()
  dec.nextCommand = state.command
  dec.attackMissingSec = state.attackMissingSec
  dec.safetyOwner = safetyOwner

  if safetyOwner != WINGMAN_SAFETY_NONE
    dec.formationActive = false
    dec.phase = 1
    dec.holdFireEffective = true
    dec.allowSpWeaponEffective = false
    return dec

  if state.command == WINGMAN_CMD_RTB
    if !state.returning && state.airborne
      dec.nextCommand = WINGMAN_CMD_COVER_ME
      dec.rtbCompleted = true
      dec.formationActive = !pursuerValid
      dec.phase = pursuerValid ? 2 : 9
      dec.holdFireEffective = state.holdFire
      dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
    else
      dec.formationActive = false
      dec.phase = 8
      dec.holdFireEffective = true
      dec.allowSpWeaponEffective = false
    return dec

  if !state.airborne
    dec.formationActive = false
    dec.phase = 6
    dec.holdFireEffective = state.holdFire
    dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
    return dec

  if state.command == WINGMAN_CMD_FORM_UP
    dec.formationActive = true
    dec.phase = 9
    dec.holdFireEffective = true
    dec.allowSpWeaponEffective = false
    return dec

  if state.command == WINGMAN_CMD_ATTACK_TARGET
    if targetValid && targetAlive
      dec.attackMissingSec = 0.0
      dec.formationActive = false
      dec.phase = 2
      dec.holdFireEffective = state.holdFire
      dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
      return dec
    let nextMissing = state.attackMissingSec + max(0.0, dt)
    dec.attackMissingSec = nextMissing
    if nextMissing >= targetTimeoutSec
      dec.nextCommand = WINGMAN_CMD_COVER_ME
      dec.attackMissingSec = 0.0
      dec.autoFallbackToCover = true
      dec.formationActive = !pursuerValid
      dec.phase = pursuerValid ? 2 : 9
      dec.holdFireEffective = state.holdFire
      dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
      return dec
    dec.formationActive = true
    dec.phase = 9
    dec.holdFireEffective = state.holdFire
    dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
    return dec

  if state.command == WINGMAN_CMD_COVER_ME
    if pursuerValid
      dec.formationActive = false
      dec.phase = 2
    else
      dec.formationActive = true
      dec.phase = 9
    dec.holdFireEffective = state.holdFire
    dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
    return dec

  // WINGMAN_CMD_DISPERSE or fallback
  dec.formationActive = false
  dec.phase = 1
  dec.holdFireEffective = state.holdFire
  dec.allowSpWeaponEffective = !state.holdFire && state.allowSpWeapon
  return dec
