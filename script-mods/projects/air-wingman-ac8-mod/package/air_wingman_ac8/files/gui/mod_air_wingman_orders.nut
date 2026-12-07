import "%sqstd/ecs.nut" as ecs
from "dagor.math" import Point3
from "dagor.system" import get_arg_value_by_name
from "dagor.fs" import file_exists
from "%sqstd/json.nut" import loadJson
from "dagor.workcycle" import setTimeout
from "dagor.time" import get_time_msec
from "mission" import get_mission_time
from "chat" import CHAT_MODE_SQUAD
from "eventbus" import eventbus_subscribe
from "math" import max, min, clamp, sqrt
from "%globalScripts/logs.nut" import log

function safeRequire(path) {
  try {
    return require(path)
  }
  catch (err) {
    log($"WTOFFLINE wingman optional require failed path={path} err={err}")
    return null
  }
}

let profile = safeRequire("%scripts/offline/profile.nut")

const CMD_DISPERSE = 0
const CMD_FORM_UP = 1
const CMD_ATTACK_TARGET = 2
const CMD_COVER_ME = 3
const CMD_HOLD_FIRE = 4
const CMD_RTB = 5
const CMD_CAS = 6

const FORM_FINGER_FOUR = 0
const FORM_WEDGE = 1
const FORM_ECHELON_RIGHT = 2
const FORM_TRAIL = 3
const FORM_SPREAD = 4

const COVER_RADIUS_M = 5000.0
const TARGET_LOST_TIMEOUT_SEC = 10.0

let FORMATION_ORDER = ["finger_four", "wedge", "echelon_right", "trail", "spread"]
let FORMATION_CODES = {
  finger_four = FORM_FINGER_FOUR,
  wedge = FORM_WEDGE,
  echelon_right = FORM_ECHELON_RIGHT,
  trail = FORM_TRAIL,
  spread = FORM_SPREAD
}
let DEFAULT_FORMATIONS = {
  finger_four = { label = "指尖四机编队", offsets = [[-95.0, 15.0, 105.0], [-105.0, 32.0, -105.0], [-190.0, 48.0, -210.0]] },
  wedge = { label = "楔形编队", offsets = [[-105.0, 15.0, 105.0], [-105.0, 32.0, -105.0], [-205.0, 50.0, 205.0]] },
  echelon_right = { label = "右梯队", offsets = [[-90.0, 18.0, -85.0], [-165.0, 36.0, -165.0], [-240.0, 54.0, -245.0]] },
  trail = { label = "纵队跟进", offsets = [[-150.0, 16.0, 25.0], [-295.0, 34.0, -25.0], [-440.0, 52.0, 25.0]] },
  spread = { label = "宽散开警戒", offsets = [[-40.0, 16.0, 240.0], [-40.0, 34.0, -240.0], [-90.0, 52.0, 420.0]] }
}
let DEFAULT_SPEED_MATCHING = {
  kpForward = 0.35,
  minSafeSpeedMps = 95.0,
  jetMinManeuverSpeedMps = 165.0,
  stall1gIasMps = 105.0,
  minSpeedLeaderRatio = 0.72,
  catchupCapMps = 90.0,
  afterburnerEngageDistM = 500.0,
  afterburnerCutoffDistM = 150.0,
  airbrakeOvershootM = 60.0,
  brakeMaxDistM = 450.0,
  brakeMinHeadingCos = 0.70,
  rejoinEnterDistM = 300.0,
  rejoinExitDistM = 200.0,
  rejoinEnterFwdM = 180.0,
  rejoinExitFwdM = 110.0,
  rejoinEnterAngDeg = 55.0,
  rejoinExitAngDeg = 35.0,
  posKp = 0.28,
  posKd = 0.65,
  rejoinPosKp = 0.22,
  rejoinPosKd = 0.55,
  throttleAccelFfGain = 0.018,
  throttleSpeedKp = 0.022,
  rejoinSpeedKp = 0.025,
  wepEnterErrMps = 18.0,
  wepExitErrMps = 8.0,
  brakeDeadbandMps = 7.0,
  brakeFullScaleMps = 25.0,
  brakeOvershootM = 35.0,
  overshootThrottleLimit = 0.40,
  overshootAirbrakeLimit = 0.40,
  brakeDisableAoaDeg = 11.0,
  brakeDisableMaxG = 3.5,
  critStallIasMps = 125.0
}
let DEFAULT_SAFETY = {
  defenseOverridesFormation = true,
  terrainOverridesFormation = true,
  airportAvoidOverridesFormation = true,
  boundaryReturnOverridesFormation = true
}
let COMMAND_CODES = {
  disperse = CMD_DISPERSE,
  form_up = CMD_FORM_UP,
  attack = CMD_ATTACK_TARGET,
  cover = CMD_COVER_ME,
  rtb = CMD_RTB
}
let DEFAULT_SQUAD_ROSTER = { matchPlayerAircraft = "same_unit" }
let DEFAULT_ENEMY_AGGRO = { mode = "off", maxChasers = 3 }
let AGGRO_MODES = ["off", "standard", "aggressive", "hunter"]
let AGGRO_LABELS = { off = "原版（关闭）", standard = "积极（局部优先）", aggressive = "猎杀（大范围追击）", hunter = "王牌围剿（全图锁猎）" }
let DEFAULT_FORMATION_STARTUP = { preferBehind = true, joinDelaySec = 3.0, slotStaggerSec = 1.0 }
let AIR_COMBAT_ROLES = ["fighter", "interceptor", "bvr", "multipath"]

// ECS queries must be instantiated during module initialization.
let playerUnitQuery = ecs.SqQuery("wtoffline_wingman_player_unit", {
  comps_ro = [
    ["wtoffline_wingman__leaderForward", ecs.TYPE_POINT3],
    ["wtoffline_wingman__leaderSelectedTarget", ecs.TYPE_EID],
    ["wtoffline_wingman__leaderAirborne", ecs.TYPE_BOOL, false],
    ["unit__missionName", ecs.TYPE_STRING],
    ["wtoffline_air_ai__phase", ecs.TYPE_INT],
    ["wtoffline_air_ai__contact", ecs.TYPE_EID],
    ["team", ecs.TYPE_INT],
    ["wtoffline_life__alive", ecs.TYPE_BOOL, true],
    ["wtoffline_life__delayed", ecs.TYPE_BOOL, true]
  ]
})

let worldTargetQuery = ecs.SqQuery("wtoffline_wingman_world_target", {
  comps_ro = [
    ["unit__missionName", ecs.TYPE_STRING],
    ["unit__className", ecs.TYPE_STRING],
    ["wtoffline_life__pos", ecs.TYPE_POINT3],
    ["team", ecs.TYPE_INT],
    ["wtoffline_life__alive", ecs.TYPE_BOOL, true],
    ["wtoffline_life__delayed", ecs.TYPE_BOOL, true]
  ]
})

// The GUI writes a stage once per player request. The server owns every later transition.
let aeroQuery = ecs.SqQuery("wtoffline_wingman_aerobatics", {
  comps_ro = [["wtoffline_air_ai__phase", ecs.TYPE_INT], ["wtoffline_wingman__isPlayerWingman", ecs.TYPE_BOOL]],
  comps_rw = [["wtoffline_wingman__aeroStage", ecs.TYPE_INT], ["wtoffline_wingman__aeroAge", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__aeroStatus", ecs.TYPE_STRING], ["wtoffline_wingman__cobraTargetDeg", ecs.TYPE_FLOAT]]
})
const AERO_FOLLOW = 1
const COBRA_ENTRY = 2
let performers = {}
local aeroOrder = null
let aeroReasons = {
  terrain = "地形净空不足，交还避险", spacing = "与长机或友机间隔不足", stall = "表速不足或接近失速",
  height = "离地高度不足或地面高度未知", speed = "未能在整备时间内调至 125–225 米/秒表速窗口，取消试演", attitude = "进入姿态不稳",
  envelope = "姿态或过载超限", timeout = "改出超过限时", takeover = "当前任务已接管",
  no_leader = "长机或飞控数据失去", complete = "已恢复安全姿态，正在归队", roster = "僚机已离队"
}

let wingmanSyncQuery = ecs.SqQuery("wtoffline_wingman_sync", {
  comps_ro = [
    ["unit__missionName", ecs.TYPE_STRING],
    ["wtoffline_life__alive", ecs.TYPE_BOOL, true],
    ["wtoffline_life__delayed", ecs.TYPE_BOOL, true],
    ["wtoffline_air_ai__cmHeld", ecs.TYPE_BOOL, false],
    ["wtoffline_air_ai__cmRollForced", ecs.TYPE_BOOL, false],
    ["wtoffline_wingman__casStores", ecs.TYPE_INT, -1],
    ["wtoffline_air_ai__gunRounds", ecs.TYPE_INT, -1],
    ["wtoffline_air_ai__notchActive", ecs.TYPE_BOOL, false],
    ["wtoffline_air_ai__airportAvoid", ecs.TYPE_BOOL, false],
    ["wtoffline_air_ai__avoiding", ecs.TYPE_BOOL, false],
    ["wtoffline_air_ai__altitudeRecovery", ecs.TYPE_BOOL, false],
    ["wtoffline_wingman__terrainYieldSec", ecs.TYPE_FLOAT, 0.0]
  ],
  comps_rw = [
    ["wtoffline_air_ai__phase", ecs.TYPE_INT],
    ["wtoffline_air_ai__target", ecs.TYPE_STRING],
    ["wtoffline_air_ai__keepCruise", ecs.TYPE_BOOL],
    ["wtoffline_wingman__modEnabled", ecs.TYPE_BOOL],
    ["wtoffline_wingman__isPlayerWingman", ecs.TYPE_BOOL],
    ["wtoffline_wingman__slot", ecs.TYPE_INT],
    ["wtoffline_wingman__leaderActor", ecs.TYPE_STRING],
    ["wtoffline_wingman__command", ecs.TYPE_INT],
    ["wtoffline_wingman__formation", ecs.TYPE_INT],
    ["wtoffline_wingman__targetActor", ecs.TYPE_STRING],
    ["wtoffline_wingman__holdFire", ecs.TYPE_BOOL],
    ["wtoffline_wingman__allowSpWeapon", ecs.TYPE_BOOL],
    ["wtoffline_wingman__commandSeq", ecs.TYPE_INT],
    ["wtoffline_wingman__forceRejoinSeq", ecs.TYPE_INT],
    ["wtoffline_wingman__slotOffset", ecs.TYPE_POINT3],
    ["wtoffline_wingman__rejoinEnterDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinExitDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinEnterFwdM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinExitFwdM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinEnterAngDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinExitAngDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__posKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__posKd", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinPosKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinPosKd", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__throttleAccelFfGain", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__throttleSpeedKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rejoinSpeedKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__wepEnterErrMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__wepExitErrMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeDeadbandMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeFullScaleMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeOvershoot", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__overshootThrottleLimit", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__overshootAirbrakeLimit", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeDisableAoaDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeDisableMaxG", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__brakeMaxDist", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__jetMinSpeed", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__stall1gIasMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__critStallIasMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__farCatchupCap", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockEnabled", ecs.TYPE_BOOL],
    ["wtoffline_wingman__softLockEnterDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockExitDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockEnterAngDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockEnterSpeedDiffMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockEnterHoldSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockBlendInSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockPosKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockVelKv", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockMaxAccelMps2", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAttKp", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockOmegaKw", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockMaxAngAccelRadS2", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockTrimAoaDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockBankFilterTauSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockOffsetSlideMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockNaturalSwayAmpM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__omegaAxisSign", ecs.TYPE_POINT3],
    ["wtoffline_wingman__softLockAbortAttErrDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAbortAttHoldSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAbortMaxG", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAbortMaxAoaDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAbortMinIasMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__softLockAbortCooldownSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__guidedRejoinEnabled", ecs.TYPE_BOOL],
    ["wtoffline_wingman__strongTrajectoryPrototype", ecs.TYPE_BOOL],
    ["wtoffline_wingman__strongManeuverCueEnabled", ecs.TYPE_BOOL],
    ["wtoffline_wingman__strongApproachEnterDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongApproachExitDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongRejoinEnterAngDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongApproachEnterAngDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongFunnelBackM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongFunnelThresholdDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongMaxBankDeg", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongMaxTurnG", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongMinRejoinSpeedMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__strongMaxRejoinSpeedMps", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyEnableSafeTeleport", ecs.TYPE_BOOL],
    ["wtoffline_wingman__rallyTeleportThresholdM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyTeleportBackOffsetM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyTeleportMinAglM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyTeleportCooldownSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyStalledRejoinSec", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__rallyStalledDistM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__useFollowTarget", ecs.TYPE_BOOL],
    ["wtoffline_wingman__followAggressiveness", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__ctrlInterval", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__enableLeaderSafety", ecs.TYPE_BOOL],
    ["wtoffline_wingman__leaderSafetyM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__wingmanSepM", ecs.TYPE_FLOAT],
    ["wtoffline_wingman__enableEmergencyStallImpulse", ecs.TYPE_BOOL],
    ["wtoffline_wingman__diagEnabled", ecs.TYPE_BOOL],
    ["wtoffline_wingman__diagInterval", ecs.TYPE_FLOAT]
  ]
})

let enemyAggroQuery = ecs.SqQuery("wtoffline_wingman_enemy_aggro", {
  comps_ro = [
    ["unit__missionName", ecs.TYPE_STRING],
    ["team", ecs.TYPE_INT],
    ["wtoffline_life__alive", ecs.TYPE_BOOL, true],
    ["wtoffline_life__delayed", ecs.TYPE_BOOL, true],
    ["wtoffline_life__pos", ecs.TYPE_POINT3]
  ],
  comps_rw = [
    ["wtoffline_air_ai__phase", ecs.TYPE_INT],
    ["wtoffline_air_ai__target", ecs.TYPE_STRING],
    ["wtoffline_air_ai__keepCruise", ecs.TYPE_BOOL],
    ["wtoffline_wingman__focusPlayer", ecs.TYPE_BOOL]
  ]
})

let DEFAULT_SOFT_LOCK = {
  enabled = true,
  enterDistM = 65.0,
  exitDistM = 180.0,
  enterAngDeg = 20.0,
  enterSpeedDiffMps = 25.0,
  enterHoldSec = 1.0,
  blendInSec = 0.8,
  posKp = 0.75,
  velKv = 3.2,
  maxAccelMps2 = 45.0,
  attKp = 3.5,
  omegaKw = 6.0,
  maxAngAccelRadS2 = 8.0,
  trimAoaDeg = 2.5,
  bankFilterTauSec = 0.45,
  offsetSlideMps = 40.0,
  naturalSwayAmpM = 1.5,
  omegaAxisSign = [1.0, 1.0, 1.0],
  abortAttErrDeg = 45.0,
  abortAttHoldSec = 0.4,
  abortMaxG = 9.5,
  abortMaxAoaDeg = 18.0,
  abortMinIasMps = 130.0,
  abortCooldownSec = 3.0
}
let DEFAULT_STRONG_REJOIN = {
  guidedRejoinEnabled = true,
  trajectoryPrototype = true,
  maneuverCueEnabled = true,
  approachEnterDistM = 220.0,
  approachExitDistM = 320.0,
  rejoinEnterAngDeg = 45.0,
  approachEnterAngDeg = 35.0,
  funnelBackM = 300.0,
  funnelThresholdDeg = 70.0,
  maxBankDeg = 72.0,
  maxTurnG = 4.5,
  minRejoinSpeedMps = 220.0,
  maxRejoinSpeedMps = 390.0
}
let DEFAULT_RALLY = {
  enableSafeTeleport = true,
  teleportThresholdM = 3500.0,
  teleportBackOffsetM = 650.0,
  teleportMinAglM = 300.0,
  teleportCooldownSec = 20.0,
  stalledRejoinSec = 25.0,
  stalledDistM = 1200.0,
  farCatchupBoostMps = 140.0
}
let DEFAULT_FORMATION_FLIGHT = {
  useFollowTarget = true,
  fmImpulseAssist = false,
  fmImpulseMaxAccelMps2 = 18.0,
  fmImpulseMaxDecelMps2 = 25.0,
  fmImpulseDeadbandMps = 15.0,
  leaderSafetyRadiusM = 18.0,
  wingmanSeparationM = 20.0,
  alignVelocityOnTeleport = true,
  followAggressiveness = 1.0,
  controlIntervalSec = 0.05,
  enableLeaderSafety = false,
  enableEmergencyStallImpulse = true
}
let DEFAULT_DIAGNOSTICS = {
  enabled = true,
  intervalSec = 1.0
}

local cachedConfig = null
local cachedConfigAtMsec = -100000
local currentBattleId = null
local commandSeq = 0
local forceRejoin = null
local activeCommand = CMD_COVER_ME
local activeFormation = "finger_four"
local presetFormation = "finger_four"
local holdFire = false
local allowSpWeapon = true
local targetActor = ""
local targetEidStr = ""
local targetLabel = ""
local targetIsGround = false
local targetWasAlive = false
local attackMissingSince = -1.0
local rtbRequestedActors = {}
local rtbInProgressActors = {}
local lastCoverCalloutAt = -100.0
local lastPollAt = 0.0
let slotByBotId = {}
let modJoinedSquadIds = {}
let pendingSquadOps = {}
local lastWingmanRosterSig = ""
local lastEcsSyncSig = ""
local cachedWingmen = []
local cachedPlayerActor = "player"
local cachedPlayerReady = false
local cachedPlayerPos = null
local playerEid = null
local casTarget = null
let casModes = {}
let activeHunters = {}
local aggroModeOverride = null
local aggroMaxOverride = null
local lastEnemyAggroSig = ""
local lastPlayerContactEid = ecs.INVALID_ENTITY_ID
local playerAirborneAt = null
local cachedByEid = {}

function clearRtbTracking() {
  rtbRequestedActors.clear()
  rtbInProgressActors.clear()
}

function defaultConfig() {
  return {
    enabled = true,
    wingmanCount = 3,
    squadRoster = clone DEFAULT_SQUAD_ROSTER,
    enemyPlayerAggro = clone DEFAULT_ENEMY_AGGRO,
    formationStartup = clone DEFAULT_FORMATION_STARTUP,
    defaultCommand = "cover",
    defaultFormation = "finger_four",
    formations = clone DEFAULT_FORMATIONS,
    speedMatching = clone DEFAULT_SPEED_MATCHING,
    safetyPriority = clone DEFAULT_SAFETY,
    inputs = { radioWheelEnabled = true, quickHotkeysEnabled = true },
    squadGreenMarker = true,
    softLock = clone DEFAULT_SOFT_LOCK,
    strongRejoin = clone DEFAULT_STRONG_REJOIN,
    rally = clone DEFAULT_RALLY,
    formationFlight = clone DEFAULT_FORMATION_FLIGHT,
    diagnostics = clone DEFAULT_DIAGNOSTICS
  }
}

let SUBTABLE_MERGE_KEYS = {
  squadRoster = true,
  enemyPlayerAggro = true,
  formationStartup = true,
  formations = true,
  speedMatching = true,
  safetyPriority = true,
  inputs = true,
  softLock = true,
  strongRejoin = true,
  rally = true,
  formationFlight = true,
  diagnostics = true
}

function reloadConfig(force = false) {
  let nowMsec = get_time_msec()
  if (!force && cachedConfig != null && nowMsec - cachedConfigAtMsec < 2000)
    return cachedConfig
  cachedConfigAtMsec = nowMsec
  let cfg = defaultConfig()
  let projectDir = get_arg_value_by_name("offlineProjectDir")
  if (projectDir != null) {
    let path = $"{projectDir}/work/mod-runtime/script-mods/air_wingman_ac8.json"
    if (file_exists(path)) {
      try {
        let loaded = loadJson(path, { logger = null })
        if (type(loaded) == "table") {
          foreach (k, v in loaded) {
            if ((k in SUBTABLE_MERGE_KEYS) && type(v) == "table" && type(cfg?[k]) == "table") {
              let merged = clone cfg[k]
              foreach (sk, sv in v)
                merged[sk] <- sv
              cfg[k] <- merged
            }
            else
              cfg[k] <- v
          }
        }
      }
      catch (err) {
        log($"WTOFFLINE wingman loadJson failed path={path} err={err}")
      }
    }
  }
  // The loader preserves saved values on upgrade. Migrate the shipped 0.2.9 preset in memory.
  let ff = cfg.formationFlight
  if (ff.useFollowTarget == false && ff.leaderSafetyRadiusM == 80.0 && ff.alignVelocityOnTeleport == false) {
    ff.useFollowTarget = true
    ff.alignVelocityOnTeleport = true
    if (ff.wingmanSeparationM == 60.0)
      ff.wingmanSeparationM = 20.0
    if (cfg.diagnostics.intervalSec == 5.0)
      cfg.diagnostics.intervalSec = 1.0
  }
  if (ff.leaderSafetyRadiusM == 80.0)
    ff.leaderSafetyRadiusM = 18.0
  // Upgrade only the unchanged pre-0.4.0 rally preset. Keep custom tuning.
  let rr = cfg.rally
  if (!rr.enableSafeTeleport && rr.teleportThresholdM == 4500.0 && rr.teleportBackOffsetM == 600.0
      && rr.teleportMinAglM == 250.0 && rr.teleportCooldownSec == 30.0)
    cfg.rally = rr.__merge(DEFAULT_RALLY, { farCatchupBoostMps = rr.farCatchupBoostMps,
      stalledRejoinSec = rr.stalledRejoinSec, stalledDistM = rr.stalledDistM })
  cachedConfig = cfg
  return cfg
}

function isEnabled() {
  return reloadConfig()?.enabled ?? true
}

function isAirBattleActive() {
  let active = profile?.getProfile?()?.activeBattle
  if (active == null || (active?.deploymentPending ?? false))
    return false
  return (active?.modeRules?.group ?? "") == "aviation"
}

function isWheelAvailable() {
  let cfg = reloadConfig()
  return (cfg?.enabled ?? true) && (cfg?.inputs?.radioWheelEnabled ?? true) && isAirBattleActive()
}

function formationLabel(cfg, key) {
  return cfg?.formations?[key]?.label ?? DEFAULT_FORMATIONS?[key]?.label ?? "指尖四机编队"
}

let LEGACY_FORMATION_OFFSETS = {
  finger_four = [[-95.0, 18.0, 90.0], [-95.0, 32.0, -90.0], [-175.0, 48.0, 170.0]],
  wedge = [[-100.0, 18.0, 95.0], [-100.0, 34.0, -95.0], [-185.0, 50.0, 180.0]],
  echelon_right = [[-90.0, 18.0, 85.0], [-165.0, 36.0, 165.0], [-240.0, 54.0, 245.0]],
  trail = [[-120.0, 22.0, 30.0], [-220.0, 42.0, -30.0], [-320.0, 62.0, 30.0]],
  spread = [[-160.0, 70.0, 260.0], [-160.0, 95.0, -260.0], [-300.0, 130.0, 460.0]]
}

let SPACING = { tight = 0.55, standard = 1.0, wide = 1.5 }
let SPACING_LABEL = { tight = "紧密", standard = "标准", wide = "宽大" }
local spacingOverride = null
local lastSpacingConfig = null

function spacingName(cfg) {
  let preset = cfg?.formationSpacing ?? "standard"
  if (lastSpacingConfig != preset) {
    spacingOverride = null
    lastSpacingConfig = preset
  }
  return spacingOverride ?? ((preset in SPACING) ? preset : "standard")
}

function distance3(a, b) {
  let x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2]
  return sqrt(x*x + y*y + z*z)
}

function formationOffsets(cfg, formKey) {
  let defaults = DEFAULT_FORMATIONS[formKey].offsets
  let custom = cfg?.formations?[formKey]?.offsets
  local offsets = []
  for (local i = 0; i < 3; i++) {
    let row = custom?[i]
    let legacy = LEGACY_FORMATION_OFFSETS[formKey][i]
    let valid = type(row) == "array" && row.len() == 3 && row.findindex(@(n) type(n) != "float" && type(n) != "integer") == null
    offsets.append(valid && row != null && (row[0] != legacy[0] || row[1] != legacy[1] || row[2] != legacy[2]) ? row : defaults[i])
  }
  // Coincident slots cannot be repaired by multiplication. Use the known distinct layout.
  for (local i = 0; i < 3; i++) {
    if (distance3(offsets[i], [0,0,0]) < 1.0)
      offsets = defaults
    for (local j = 0; j < i; j++)
      if (distance3(offsets[i], offsets[j]) < 1.0)
        offsets = defaults
  }
  local scale = SPACING[spacingName(cfg)] * (aeroOrder == "aerobatic_follow" ? 0.80 : 1.0)
  let leaderMin = max(40.0, cfg?.formationFlight?.leaderSafetyRadiusM ?? 18.0)
  let friendMin = max(40.0, cfg?.formationFlight?.wingmanSeparationM ?? 20.0)
  for (local i = 0; i < 3; i++) {
    scale = max(scale, leaderMin / distance3(offsets[i], [0,0,0]))
    for (local j = 0; j < i; j++)
      scale = max(scale, friendMin / distance3(offsets[i], offsets[j]))
  }
  return offsets.map(@(v) Point3(v[0]*scale, v[1]*scale, v[2]*scale))
}

function stopPerformer(eid, reason) {
  aeroQuery(eid, function(_eid, c) {
    c.wtoffline_wingman__aeroStage = 0
    c.wtoffline_wingman__aeroAge = 0.0
    c.wtoffline_wingman__aeroStatus = reason
  })
  let w = performers[eid]
  log($"WTOFFLINE wingman aerobatic actor={w.actor} slot={w.slot} stage=OFF reason={reason}")
  performers.$rawdelete(eid)
}

function stopAerobatics(reason) {
  foreach (eid in performers.keys())
    stopPerformer(eid, reason)
  aeroOrder = null
}

function reset(battleId = null) {
  if (battleId != null && battleId == currentBattleId)
    return
  spacingOverride = null
  stopAerobatics("reset")
  // A GUI reload can lose its local selection while an ECS entity is still flying.
  aeroQuery(function(_eid, c) {
    if (c.wtoffline_wingman__aeroStage != 0) {
      c.wtoffline_wingman__aeroStage = 0
      c.wtoffline_wingman__aeroAge = 0.0
      c.wtoffline_wingman__aeroStatus = "reset"
    }
  })
  currentBattleId = battleId
  let cfg = reloadConfig(true)
  commandSeq = 0
  forceRejoin = null
  activeCommand = COMMAND_CODES?[cfg?.defaultCommand ?? "cover"] ?? CMD_COVER_ME
  let defForm = cfg?.defaultFormation ?? "finger_four"
  activeFormation = (defForm in FORMATION_CODES) ? defForm : "finger_four"
  presetFormation = activeFormation
  holdFire = false
  allowSpWeapon = true
  targetActor = ""
  targetEidStr = ""
  targetLabel = ""
  targetIsGround = false
  targetWasAlive = false
  attackMissingSince = -1.0
  clearRtbTracking()
  lastCoverCalloutAt = -100.0
  lastPollAt = 0.0
  slotByBotId.clear()
  modJoinedSquadIds.clear()
  pendingSquadOps.clear()
  cachedWingmen = []
  lastWingmanRosterSig = ""
  lastEcsSyncSig = ""
  cachedPlayerActor = "player"
  cachedPlayerReady = false
  cachedPlayerPos = null
  playerEid = null
  casTarget = null
  casModes.clear()
  activeHunters.clear()
  aggroModeOverride = null
  aggroMaxOverride = null
  lastEnemyAggroSig = ""
  lastPlayerContactEid = ecs.INVALID_ENTITY_ID
  playerAirborneAt = null
  cachedByEid = {}
}

function syncSquadGreenMarkers(active, wantGreen) {
  if (active?.id == null || (active?.deploymentPending ?? false))
    return
  let teams = active?.botPlan?.teams
  if (type(teams) != "array")
    return

  let botsById = {}
  let squadOneIds = {}
  foreach (t in teams) {
    if ((t?.army ?? -1) != 1)
      continue
    let players = t?.players
    if (type(players) != "array")
      continue
    foreach (b in players) {
      let bid = b?.id
      if (bid == null)
        continue
      botsById[bid] <- b
      if ((b?.squadId ?? -1) == 1)
        squadOneIds[bid] <- true
    }
  }

  let desiredIds = {}
  if (wantGreen) {
    foreach (w in cachedWingmen)
      if (w?.id != null)
        desiredIds[w.id] <- w
  }

  let applyCmd = profile?.applyCommand
  if (applyCmd == null)
    return

  foreach (bid in modJoinedSquadIds.keys()) {
    if (wantGreen && (bid in desiredIds) && !(botsById?[bid]?.departed ?? false))
      continue
    if (bid in pendingSquadOps)
      continue
    if (!(bid in botsById) || !(bid in squadOneIds)) {
      modJoinedSquadIds.$rawdelete(bid)
      continue
    }
    let botId = bid
    let battleId = active.id
    pendingSquadOps[botId] <- false
    try {
      applyCmd("set_bot_squad", { battleId, botId, joined = false }, function(ok, _res) {
        if (botId in pendingSquadOps)
          pendingSquadOps.$rawdelete(botId)
        if (ok) {
          if (botId in modJoinedSquadIds)
            modJoinedSquadIds.$rawdelete(botId)
          log($"WTOFFLINE wingman squad green synced bot={botId} joined=false")
        }
      })
    }
    catch (err) {
      if (botId in pendingSquadOps)
        pendingSquadOps.$rawdelete(botId)
      log($"WTOFFLINE wingman squad green leave error bot={botId} err={err}")
    }
  }

  if (!wantGreen)
    return

  local pendingCount = 0
  foreach (_bid, joining in pendingSquadOps)
    if (joining)
      pendingCount++
  local count = squadOneIds.len() + pendingCount
  foreach (w in cachedWingmen) {
    if (count >= 3)
      break
    let botId = w?.id
    if (botId == null || (botId in squadOneIds) || (botId in pendingSquadOps))
      continue
    let battleId = active.id
    let actor = w?.actor ?? ""
    let slot = w?.slot ?? -1
    pendingSquadOps[botId] <- true
    count++
    try {
      applyCmd("set_bot_squad", { battleId, botId, joined = true }, function(ok, _res) {
        if (botId in pendingSquadOps)
          pendingSquadOps.$rawdelete(botId)
        if (ok) {
          modJoinedSquadIds[botId] <- true
          log($"WTOFFLINE wingman squad green synced bot={botId} actor={actor} slot={slot} joined=true")
        }
      })
    }
    catch (err) {
      if (botId in pendingSquadOps)
        pendingSquadOps.$rawdelete(botId)
      log($"WTOFFLINE wingman squad green join error bot={botId} err={err}")
    }
  }
}

function syncDisabledToEcs() {
  lastEcsSyncSig = ""
  lastEnemyAggroSig = ""
  activeHunters.clear()
  syncSquadGreenMarkers(profile?.getProfile?()?.activeBattle, false)
  wingmanSyncQuery(function(_eid, comp) {
    if (comp.wtoffline_wingman__isPlayerWingman || comp.wtoffline_wingman__modEnabled) {
      comp.wtoffline_wingman__isPlayerWingman = false
      comp.wtoffline_wingman__modEnabled = false
      comp.wtoffline_wingman__slot = -1
      comp.wtoffline_wingman__forceRejoinSeq = 0
    }
  })
  enemyAggroQuery(function(_eid, comp) {
    if (comp.wtoffline_wingman__focusPlayer)
      comp.wtoffline_wingman__focusPlayer = false
  })
}

function emitSquadChat(sender, text, quickVoice = "", isMyself = false) {
  let chat = safeRequire("%scripts/offline/chat.nut")
  if (!(chat?.active?() ?? false))
    return
  let now = get_mission_time()
  safeRequire("%scripts/chat/mpChatModel.nut")?.onOfflineMessage?(
    sender, text, CHAT_MODE_SQUAD, true, { team = 1, time = now, isMyself, isSquadMember = true }
  )
  if (quickVoice != "")
    safeRequire("%scripts/offline/radioaudio.nut")?.enqueue?({ quick = quickVoice, time = now })
}

function sendWingmanReply(text, quickVoice = "", delaySec = 0.75) {
  let expectedBattle = currentBattleId
  let responder = cachedWingmen.len() > 0 ? cachedWingmen[0] : null
  if (responder == null) {
    emitSquadChat("", $"[编队无线电] {text}", "")
    return
  }
  let slotNum = (responder?.slot ?? 0) + 2
  let responderName = responder?.name ?? "僚机"
  let line = $"{slotNum}号机 {responderName}：{text}"
  if (delaySec <= 0.0) {
    emitSquadChat(responderName, line, quickVoice)
    return
  }
  setTimeout(delaySec, function() {
    let chat = safeRequire("%scripts/offline/chat.nut")
    if (!(chat?.active?() ?? false) || currentBattleId != expectedBattle || !isEnabled())
      return
    emitSquadChat(responderName, line, quickVoice)
  })
}

function readPlayerContact() {
  local foundEid = ecs.INVALID_ENTITY_ID
  playerUnitQuery(function(_eid, comp) {
    if (foundEid != ecs.INVALID_ENTITY_ID)
      return
    let team = comp?.team ?? 1
    let alive = comp?.wtoffline_life__alive ?? false
    let delayed = comp?.wtoffline_life__delayed ?? false
    if (team != 1 || !alive || delayed)
      return
    let phase = comp?.wtoffline_air_ai__phase ?? -1
    let missionName = comp?.unit__missionName ?? ""
    if (phase == 0 || missionName == cachedPlayerActor || missionName == "player_0")
      foundEid = comp?.wtoffline_air_ai__contact ?? ecs.INVALID_ENTITY_ID
  })
  return foundEid
}

function playerContactRange(row) {
  return cachedPlayerPos == null || row?.nativePos == null
    ? -1.0 : sqrt((row.nativePos - cachedPlayerPos).lengthSq())
}

function resolvePlayerContact(foundEid) {
  if (foundEid == ecs.INVALID_ENTITY_ID)
    return null
  let key = foundEid.tostring()
  let row = cachedByEid?[key]
  if (row != null && !(row?.isDead ?? true) && !(row?.isDelayed ?? false) && (row?.team ?? 1) != 1) {
    let actor = row?.actorName ?? ""
    if (actor != "")
      return { eidStr = key, actor, label = row?.aircraftName ?? actor, isGround = false, range = playerContactRange(row) }
  }
  local worldInfo = null
  worldTargetQuery(foundEid, function(_eid, tcomp) {
    let alive = tcomp?.wtoffline_life__alive ?? false
    let delayed = tcomp?.wtoffline_life__delayed ?? false
    let team = tcomp?.team ?? 1
    let missionName = tcomp?.unit__missionName ?? ""
    if (!alive || delayed || team == 1 || missionName == "")
      return
    let cls = tcomp?.unit__className ?? ""
    let isGround = cls.startswith("tankModels/") || cls.startswith("wheeled_vehicles/") || cls.startswith("artillery/") || cls.startswith("structures/")
    worldInfo = { eidStr = key, actor = missionName, label = missionName, isGround, range = playerContactRange(row) }
  })
  return worldInfo
}

function casSurface(eid, c) {
  let name = c?.unit__missionName ?? ""
  if (name == "" || c?.team != 2 || !c.wtoffline_life__alive || c.wtoffline_life__delayed)
    return null
  let cls = c.unit__className
  let slash = cls.indexof("/")
  let group = profile?.getUnitGroup?(slash == null ? cls : cls.slice(slash + 1))
  if (!["army","boats","ships"].contains(group) && !["tankModels/","wheeled_vehicles/","artillery/","structures/","ships/","boats/"].findvalue(@(prefix) cls.startswith(prefix)))
    return null
  return {eid, actor = name, pos = c.wtoffline_life__pos}
}

function surfaceById(eid) {
  local found = null
  if (eid != null && eid != ecs.INVALID_ENTITY_ID)
    worldTargetQuery(eid, function(id,c) { found = casSurface(id,c) })
  return found
}

function selectedCasSurface() {
  if (playerEid == null) return null
  local selected = ecs.INVALID_ENTITY_ID
  playerUnitQuery(playerEid, function(_id, c) { selected = c.wtoffline_wingman__leaderSelectedTarget })
  return surfaceById(selected)
}

function selectCasTarget() {
  let locked = selectedCasSurface()
  if (locked != null) return locked
  if (playerEid == null || cachedPlayerPos == null) return null
  local fwd = null
  playerUnitQuery(playerEid, function(_id,c) { fwd = c?.wtoffline_wingman__leaderForward })
  if (fwd == null) return null
  local result = null, best = 6000.0 * 6000.0
  worldTargetQuery(function(id,c) {
    let candidate = casSurface(id,c)
    if (candidate == null) return
    let d = candidate.pos - cachedPlayerPos
    let ahead = d.x*fwd.x + d.y*fwd.y + d.z*fwd.z
    let sq = d.lengthSq()
    if (ahead > 0 && ahead*ahead >= 0.25*sq && sq < best) {
      result = candidate
      best = sq
    }
  })
  return result
}

function findNearestPursuer(playerRow, byEid, radius = COVER_RADIUS_M) {
  if (playerRow?.nativePos == null || playerRow?.eid == null || type(byEid) != "table")
    return null
  let radiusSq = radius * radius
  let playerEidStr = playerRow.eid.tostring()
  let playerTeam = playerRow?.team ?? 1
  local best = null
  local bestDistSq = radiusSq
  foreach (_key, other in byEid) {
    if ((other?.isDead ?? true) || (other?.isDelayed ?? false) || (other?.team ?? playerTeam) == playerTeam || other?.nativePos == null)
      continue
    let distSq = (other.nativePos - playerRow.nativePos).lengthSq()
    if (distSq > radiusSq)
      continue
    let lockingPlayer = (other?.acquiredContact ?? "") == playerEidStr
    if (lockingPlayer && (best == null || distSq < bestDistSq)) {
      best = other
      bestDistSq = distSq
    }
  }
  return best
}

local rosterBattleId = null
let rosterSlots = {}
local rosterFlightControls = {}

function airframeDesignator(unit) {
  local name = ""
  local digits = 0
  for (local i = 0; i < unit.len(); i++) {
    let ch = unit.slice(i, i + 1)
    let digit = ch >= "0" && ch <= "9"
    if (digits >= 2 && !digit)
      return name
    if (digits == 1 && !digit && ch != "_" && ch != "-")
      return name + ch.tolower()
    if (ch != "_" && ch != "-")
      name += ch.tolower()
    if (digit)
      digits++
  }
  return digits > 0 ? name : unit
}

function sameAircraftFamily(a, b, linked) {
  if (a == b)
    return true
  let aMaster = linked?[a]?.masterUnit ?? ""
  let bMaster = linked?[b]?.masterUnit ?? ""
  if (aMaster == b || bMaster == a || (aMaster != "" && aMaster == bMaster))
    return true
  return airframeDesignator(a) == airframeDesignator(b)
}

function syncSquadRoster(active) {
  if (rosterBattleId == null || active?.id != rosterBattleId || active?.modeRules?.group != "aviation")
    return false
  let allies = active.botPlan.teams.findvalue(@(t) t.army == 1)?.players ?? []
  foreach (bot in allies) {
    let selection = rosterSlots?[bot.actor]
    if (selection?.unit == null || (bot?.departed ?? false))
      continue
    if (selection.unit == bot.unit) {
      if (bot?.weapon == null)
        bot.weapon <- selection.weapon
      continue
    }
    bot.unit = selection.unit
    // Stock combat.nut consumes the named preset from the same roster as missionbuilder.
    bot.weapon <- selection.weapon
    foreach (key in ["custom", "customMounts", "airFuel"])
      if (key in bot)
        bot.$rawdelete(key)
    if (bot?.airAi != null) {
      bot.airAi = bot.airAi.__merge({ flightControls = rosterFlightControls?[selection.unit] ?? {},
        role = "fighter", sourcePreset = "" })
      bot.selectedRole <- "air_defense"
    }
  }
  return rosterSlots.len() > 0
}

function prepareSquadRoster(active, playerTm, botWeapon) {
  if (active?.id == null || active?.modeRules?.group != "aviation" || active?.modeRules?.airAi == null)
    return false
  if (rosterBattleId == active.id)
    return syncSquadRoster(active)
  rosterBattleId = active.id
  rosterSlots.clear()
  rosterFlightControls = {}
  let cfg = reloadConfig(true)
  if (!(cfg?.enabled ?? true))
    return false
  let playerUnit = active?.unit ?? ""
  let requestedMode = cfg?.squadRoster?.matchPlayerAircraft
  let mode = ["same_unit","same_family","off"].contains(requestedMode) ? requestedMode : "same_unit"
  let match = (mode == "same_unit" || mode == "same_family")
    && (profile?.getUnitGroup?(playerUnit) ?? "") == "aviation"
  let linked = mode == "same_family" ? (profile?.getLinkedUnits?() ?? {}) : {}
  let allies = active.botPlan.teams.findvalue(@(t) t.army == 1)?.players ?? []
  let candidates = []
  let preferBehind = cfg?.formationStartup?.preferBehind ?? true
  // The mission stores the player's TMatrix as native Point3 rows. The bot plan stores JSON arrays.
  let playerPos = playerTm?[3]
  let playerForward = playerTm?[0]
  foreach (bot in allies) {
    if ((bot?.isHuman ?? false) || (bot?.departed ?? false) || bot?.airAi == null
        || bot?.id == null || (bot?.actor ?? "") == "")
      continue
    let spawn = bot?.spawnTm?[3]
    let hasSpawn = spawn != null && playerPos != null
    let dx = hasSpawn ? spawn[0] - playerPos.x : 0.0
    let dy = hasSpawn ? spawn[1] - playerPos.y : 0.0
    let dz = hasSpawn ? spawn[2] - playerPos.z : 0.0
    let behind = hasSpawn && playerForward != null && dx * playerForward.x + dz * playerForward.z < -10.0
    let distance = hasSpawn ? dx * dx + dy * dy + dz * dz : 1.0e20
    let fighter = AIR_COMBAT_ROLES.contains(bot.airAi.role)
    candidates.append({ bot, positionRank = preferBehind && !behind ? 1 : 0, distance, roleRank = fighter ? 0 : 1 })
  }
  candidates.sort(@(a, b) a.positionRank <=> b.positionRank || a.distance <=> b.distance
    || a.roleRank <=> b.roleRank || a.bot.actor <=> b.bot.actor)
  local familyUnit = playerUnit, familyReason = "same_unit"
  if (mode == "same_family" && match) {
    let family = candidates.findvalue(@(c) sameAircraftFamily(playerUnit,c.bot.unit,linked))
    let cls = profile?.getUnitClass?(playerUnit)
    let difficulty = active.modeRules?.difficulty ?? "realistic"
    let rating = profile?.getUnitRating?(playerUnit,difficulty,"aviation")
    let peer = family != null || cls == null || cls == "" || rating == null ? null :
      candidates.findvalue(function(c) {
        let br = profile?.getUnitRating?(c.bot.unit,difficulty,"aviation")
        return profile?.getUnitClass?(c.bot.unit) == cls && br != null && br >= rating-0.34 && br <= rating+0.34
      })
    familyUnit = family?.bot.unit ?? peer?.bot.unit ?? playerUnit
    familyReason = family != null ? "family" : peer != null ? "class_rating" : "player_fallback"
  }
  let count = min(candidates.len(), clamp(cfg?.wingmanCount ?? 3, 0, 3))
  for (local slot = 0; slot < count; slot++) {
    let bot = candidates[slot].bot
    let unit = !match ? null : mode == "same_family" && sameAircraftFamily(playerUnit, bot.unit, linked) ? bot.unit : familyUnit
    rosterSlots[bot.actor] <- { slot, unit, weapon = unit == null ? null : botWeapon(unit) }
    let reason = !match ? "original" : familyReason
    log($"WTOFFLINE wingman roster slot={slot} actor={bot.actor} mode={mode} original={bot.unit} assigned={unit ?? bot.unit} reason={reason}")
  }
  if (match) {
    let dir = get_arg_value_by_name("offlineProjectDir")
    if (dir != null && file_exists($"{dir}/data/air-flight-controls.json"))
      try { rosterFlightControls = loadJson($"{dir}/data/air-flight-controls.json", { logger = null })?.units ?? {} }
      catch (_err) {}
  }
  let selected = ", ".join(candidates.slice(0, count).map(@(item) item.bot.actor), true)
  log($"WTOFFLINE wingman opening roster mode={mode} playerUnit={playerUnit} selected=[{selected}]")
  return syncSquadRoster(active)
}

function selectWingmen(active, byEid, cfg) {
  let maxCount = clamp(cfg?.wingmanCount ?? 3, 0, 3)
  let teams = active?.botPlan?.teams
  let allyTeam = type(teams) == "array" ? teams.findvalue(@(t) (t?.army ?? -1) == 1) : null
  let players = allyTeam?.players
  let bots = type(players) == "array" ? players : []
  let byActor = {}
  if (type(byEid) == "table") {
    foreach (_k, row in byEid) {
      let actorName = row?.actorName ?? ""
      if (actorName != "" && !(row?.isLocal ?? false) && !(row?.isDead ?? true) && !(row?.isDelayed ?? false) && !(row?.readyToDie ?? false) && (row?.team ?? -1) == 1)
        byActor[actorName] <- row
    }
  }

  // Prune dead/departed entries from slot table when life ends permanently.
  let liveBotIds = {}
  let plannedRoster = rosterBattleId != null && rosterBattleId == active?.id && rosterSlots.len() > 0 ? rosterSlots : null
  foreach (bot in bots) {
    let botActor = bot?.actor ?? ""
    let botId = bot?.id
    if (botActor == "" || botId == null)
      continue
    if (plannedRoster != null && !(botActor in plannedRoster))
      continue
    let row = byActor?[botActor]
    if (row != null && (row?.aircraftName ?? "") == (bot?.unit ?? "") && !(bot?.departed ?? false)) {
      liveBotIds[botId] <- { bot, row }
      if (plannedRoster != null)
        slotByBotId[botId] <- plannedRoster[botActor].slot
    }
  }
  foreach (bid in slotByBotId.keys())
    if (!(bid in liveBotIds) && (bots.findvalue(@(b) b?.id == bid)?.departed ?? true))
      slotByBotId.$rawdelete(bid)

  let usedSlots = {}
  let selected = []
  // Keep previously assigned slots first so wingmen stay in stable wing positions.
  foreach (bid, info in liveBotIds) {
    if (bid in slotByBotId) {
      let s = slotByBotId[bid]
      if (s >= 0 && s < maxCount && !(s in usedSlots)) {
        usedSlots[s] <- true
        let actor = info.bot?.actor ?? ""
        selected.append({ slot = s, bot = info.bot, row = info.row, id = bid, name = info.bot?.name ?? actor, actor })
      }
    }
  }

  let candidates = []
  foreach (bid, info in liveBotIds) {
    if (bid in slotByBotId)
      continue
    let inHeroSquad = (info.bot?.squadId ?? -1) == 1
    let role = info.bot?.airAi?.role ?? "fighter"
    let isFighter = AIR_COMBAT_ROLES.contains(role)
    let prio = (inHeroSquad ? 0 : 10) + (isFighter ? 0 : 5)
    let actor = info.bot?.actor ?? ""
    candidates.append({ prio, actor, bid, bot = info.bot, row = info.row })
  }
  candidates.sort(@(a, b) a.prio <=> b.prio || a.actor <=> b.actor)

  foreach (cand in candidates) {
    if (selected.len() >= maxCount)
      break
    local freeSlot = -1
    for (local s = 0; s < maxCount; s++) {
      if (!(s in usedSlots)) {
        freeSlot = s
        break
      }
    }
    if (freeSlot < 0)
      break
    usedSlots[freeSlot] <- true
    slotByBotId[cand.bid] <- freeSlot
    selected.append({ slot = freeSlot, bot = cand.bot, row = cand.row, id = cand.bid, name = cand.bot?.name ?? cand.actor, actor = cand.actor })
  }

  selected.sort(@(a, b) a.slot <=> b.slot)
  return selected
}

function pollAerobatics() {
  foreach (eid in performers.keys()) {
    let w = performers[eid]
    if (cachedWingmen.findvalue(@(item) item.row.eid == eid) == null) {
      stopPerformer(eid, "roster")
      continue
    }
    local reason = "roster"
    aeroQuery(eid, function(_eid, c) {
      reason = c.wtoffline_wingman__aeroStage != 0 ? "" : c.wtoffline_wingman__aeroStatus
    })
    if (reason != "") {
      emitSquadChat(w.name, $"[编队特技] {aeroReasons?[reason] ?? reason}。")
      performers.$rawdelete(eid)
    }
  }
  if (performers.len() == 0)
    aeroOrder = null
}

function issueAerobatics(id, cfg, playerName, silent) {
  pollAerobatics()
  if (id == "aerobatic_abort" || (aeroOrder == id && id != "cobra_demo")) {
    stopAerobatics("manual")
    if (!silent)
      emitSquadChat(playerName, "[编队特技] 已关闭，恢复普通编队。", "", true)
    return true
  }
  if (id == "cobra_demo" && aeroOrder == id) {
    if (!silent) sendWingmanReply("正在试演，请先中止或等待归队。", "", 0)
    return false
  }
  stopAerobatics("switch")
  let candidates = cachedWingmen.map(function(w) {
    let distance = playerContactRange(w.row)
    return { w, rank = w.slot == 0 ? -1.0 : distance >= 0 ? distance : 1.0e12 }
  })
  candidates.sort(@(a,b) a.rank <=> b.rank || a.w.slot <=> b.w.slot)
  foreach (candidate in candidates) {
    let w = candidate.w
    if (activeCommand == CMD_ATTACK_TARGET || activeCommand == CMD_CAS || activeCommand == CMD_RTB || activeCommand == CMD_DISPERSE)
      break
    local accepted = false
    aeroQuery(w.row.eid, function(_eid, c) {
      if (c.wtoffline_air_ai__phase != 9 || !c.wtoffline_wingman__isPlayerWingman)
        return
      let target = cfg?.aerobatics?.cobraTargetAoaDeg
      c.wtoffline_wingman__cobraTargetDeg = (type(target) == "integer" || type(target) == "float")
        ? clamp(target.tofloat(), 65.0, 85.0) : 80.0
      c.wtoffline_wingman__aeroAge = 0.0
      c.wtoffline_wingman__aeroStatus = ""
      c.wtoffline_wingman__aeroStage = id == "cobra_demo" ? COBRA_ENTRY : AERO_FOLLOW
      accepted = true
    })
    if (accepted) {
      performers[w.row.eid] <- w
      aeroOrder = id
      forceRejoin = null
      let action = id == "cobra_demo" ? "请求眼镜蛇试演，正在自动调速整备" : "开始超机动跟飞"
      if (!silent)
        emitSquadChat(playerName, $"[单机特技] {w.name}，{action}。", "", true)
      let stage = id == "cobra_demo" ? "ENTRY" : "AEROBATIC_FOLLOW"
      log($"WTOFFLINE wingman aerobatic actor={w.actor} slot={w.slot} request={id} stage={stage}")
      if (id != "aerobatic_follow") break
    }
  }
  if (performers.len() > 0) return true
  if (!silent)
    sendWingmanReply("当前没有可接管的在编僚机，请先普通集合。", "", 0)
  log($"WTOFFLINE wingman aerobatic request={id} stage=OFF reason=no_formation")
  return false
}

function issueOrder(orderId, silent = false) {
  let cfg = reloadConfig(true)
  if (!(cfg?.enabled ?? true) || !isAirBattleActive())
    return false

  let playerName = profile?.getProfile?()?.name ?? "长机"
  if (["aerobatic_follow", "aerobatic_single", "cobra_demo", "aerobatic_abort"].contains(orderId))
    return issueAerobatics(orderId, cfg, playerName, silent)
  if (orderId == "form_up" || orderId == "force_rejoin") {
    let force = orderId == "force_rejoin"
    if (force && (!(cfg?.rally?.enableSafeTeleport ?? true) || !(cfg?.formationFlight?.useFollowTarget ?? true))) {
      log("WTOFFLINE wingman order=FORCE_REJOIN rejected: disabled")
      if (!silent)
        sendWingmanReply("强制归队不可用，请检查编队和安全汇聚设置。", "voice_message_no")
      return false
    }
    let requested = {}
    if (force) {
      foreach (w in cachedWingmen) {
        let eid = w?.row?.eid
        if (eid != null)
          requested[eid.tostring()] <- true
      }
      if (requested.len() == 0) {
        log("WTOFFLINE wingman order=FORCE_REJOIN rejected: no wingmen")
        if (!silent)
          sendWingmanReply("当前没有可呼叫的僚机。", "voice_message_no")
        return false
      }
    }
    stopAerobatics("order")
    activeCommand = CMD_FORM_UP
    activeFormation = presetFormation
    targetActor = ""
    targetEidStr = ""
    attackMissingSince = -1.0
    clearRtbTracking()
    commandSeq++
    forceRejoin = force ? { seq = commandSeq, until = get_mission_time() + 12.0, eids = requested } : null
    if (force) {
      if (!silent)
        emitSquadChat(playerName, "[编队指令] 强制归队，在安全位置重建编队！", "", true)
      log($"WTOFFLINE wingman order=FORCE_REJOIN formation={activeFormation} seq={commandSeq} count={requested.len()}")
      return true
    }
    if (!silent) {
      emitSquadChat(playerName, $"[编队指令] 集合编队，保持{formationLabel(cfg, activeFormation)}！", "voice_message_follow_me", true)
      sendWingmanReply($"收到，向长机靠拢并保持{formationLabel(cfg, activeFormation)}！", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=FORM_UP formation={activeFormation} seq={commandSeq}")
    return true
  }

  if (orderId == "cas") {
    let target = selectCasTarget()
    if (target == null || cachedWingmen.len() == 0) {
      if (!silent) sendWingmanReply("没有可用僚机或敌方地面／水面目标，保持当前任务。", "", 0)
      return false
    }
    stopAerobatics("order")
    forceRejoin = null
    clearRtbTracking()
    casModes.clear()
    casTarget = target
    activeCommand = CMD_CAS
    targetActor = target.actor
    commandSeq++
    if (!silent) emitSquadChat(playerName, $"[跟随 CAS] 向 {target.actor} 跟进，武器许可继续有效。", "", true)
    log($"WTOFFLINE wingman cas target={target.actor} eid={target.eid} seq={commandSeq}")
    return true
  }
  if (orderId == "attack") {
    let acquiredEid = readPlayerContact()
    let contact = resolvePlayerContact(acquiredEid)
    if (contact == null) {
      if (!silent) {
        emitSquadChat(playerName, "[编队指令] 攻击我锁定的目标！", "voice_message_request_target", true)
        sendWingmanReply("未发现长机指定目标，维持当前任务。", "voice_message_no")
      }
      log($"WTOFFLINE wingman order=ATTACK_TARGET rejected: no valid player contact acquiredEid={acquiredEid} sensor=unknown")
      return false
    }
    stopAerobatics("order")
    activeCommand = CMD_ATTACK_TARGET
    forceRejoin = null
    targetActor = contact.actor
    targetEidStr = contact.eidStr
    targetLabel = contact.label
    targetIsGround = contact.isGround
    targetWasAlive = true
    attackMissingSince = -1.0
    clearRtbTracking()
    commandSeq++
    if (!silent) {
      emitSquadChat(playerName, $"[编队指令] 集火我锁定的目标（{targetLabel}）！", "voice_message_attack_target", true)
      sendWingmanReply($"收到，正在接敌攻击目标 {targetLabel}！", "voice_message_attacking_target")
    }
    log($"WTOFFLINE wingman order=ATTACK_TARGET target={targetActor} eid={targetEidStr} seq={commandSeq} source=player_contact sensor=unknown rangeM={contact.range}")
    return true
  }

  if (orderId == "cover") {
    stopAerobatics("order")
    activeCommand = CMD_COVER_ME
    forceRejoin = null
    targetActor = ""
    targetEidStr = ""
    attackMissingSince = -1.0
    clearRtbTracking()
    commandSeq++
    if (!silent) {
      emitSquadChat(playerName, "[编队指令] 护航掩护，清除追尾威胁！", "voice_message_cover_me", true)
      sendWingmanReply("收到，正在贴近掩护长机！", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=COVER_ME seq={commandSeq}")
    return true
  }

  if (orderId == "disperse") {
    stopAerobatics("order")
    activeCommand = CMD_DISPERSE
    forceRejoin = null
    targetActor = ""
    targetEidStr = ""
    attackMissingSince = -1.0
    clearRtbTracking()
    commandSeq++
    if (!silent) {
      emitSquadChat(playerName, "[编队指令] 散开，自由猎杀目标！", "", true)
      sendWingmanReply("明白，编队散开自由狩猎！", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=DISPERSE seq={commandSeq}")
    return true
  }

  if (orderId == "hold_fire") {
    holdFire = !holdFire
    commandSeq++
    if (!silent) {
      let stateText = holdFire ? "停火待命（武器保险已锁，保留防御规避）" : "解除停火，允许自由开火"
      emitSquadChat(playerName, $"[编队指令] {stateText}！", "", true)
      sendWingmanReply(holdFire ? "收到，严格停火待命！" : "收到，武器解除保险，自由开火！", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=HOLD_FIRE holdFire={holdFire} seq={commandSeq}")
    return true
  }

  if (orderId == "toggle_sp_weapon") {
    allowSpWeapon = !allowSpWeapon
    commandSeq++
    if (!silent) {
      let permission = allowSpWeapon ? "允许导弹与特殊武器" : "禁用导弹，仅机炮"
      let status = holdFire ? "，全队仍保持停火" : ""
      emitSquadChat(playerName, $"[编队指令] {permission}{status}。", "", true)
      sendWingmanReply($"收到，{permission}{status}。", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=SP_WEAPON allowSpWeapon={allowSpWeapon} seq={commandSeq}")
    return true
  }

  if (orderId.startswith("spacing_")) {
    let key = orderId.slice(8)
    if (!(key in SPACING)) return false
    spacingName(cfg)
    spacingOverride = key
    if (!silent) emitSquadChat(playerName, $"[编队间距] {SPACING_LABEL[key]} {SPACING[key]}x。", "", true)
    log($"WTOFFLINE wingman spacing preset={key} multiplier={SPACING[key]}")
    return true
  }
  if (orderId == "weapons_default") {
    holdFire = false
    allowSpWeapon = true
    commandSeq++
    if (!silent) {
      emitSquadChat(playerName, "[编队指令] 恢复默认武器许可。", "", true)
      sendWingmanReply("收到，解除停火，允许导弹。", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=WEAPONS_DEFAULT holdFire={holdFire} allowSpWeapon={allowSpWeapon} seq={commandSeq}")
    return true
  }

  if (orderId == "cycle_formation" || orderId in FORMATION_CODES) {
    let idx = FORMATION_ORDER.indexof(presetFormation) ?? 0
    presetFormation = orderId == "cycle_formation" ? FORMATION_ORDER[(idx + 1) % FORMATION_ORDER.len()] : orderId
    let deferred = activeCommand == CMD_ATTACK_TARGET || activeCommand == CMD_CAS || activeCommand == CMD_RTB
    if (!deferred) {
      activeFormation = presetFormation
      if (activeCommand == CMD_DISPERSE)
        activeCommand = CMD_FORM_UP
      commandSeq++
    }
    let lbl = formationLabel(cfg, presetFormation)
    let action = deferred ? "已预选，当前任务完成后采用" : "切换队形"
    if (!silent) {
      emitSquadChat(playerName, $"[编队指令] {action}：{lbl}。", "", true)
      sendWingmanReply($"收到，{action}：{lbl}。", "voice_message_yes")
    }
    log($"WTOFFLINE wingman order=FORMATION preset={presetFormation} form={activeFormation} deferred={deferred} cmd={activeCommand} seq={commandSeq}")
    return true
  }

  if (orderId == "rtb") {
    stopAerobatics("order")
    activeCommand = CMD_RTB
    forceRejoin = null
    targetActor = ""
    targetEidStr = ""
    attackMissingSince = -1.0
    clearRtbTracking()
    foreach (w in cachedWingmen)
      rtbRequestedActors[w.actor] <- true
    commandSeq++
    if (!silent) {
      emitSquadChat(playerName, "[编队指令] 全队脱离返航补给！", "voice_message_return_to_base", true)
      sendWingmanReply("收到，正在返航降落补给！", "voice_message_return_to_base")
    }
    log($"WTOFFLINE wingman order=RTB count={cachedWingmen.len()} seq={commandSeq}")
    return true
  }

  return false
}

function getWheelMenuItems(_squad = false, category = "wingman") {
  if (category == "wingman_rejoin")
    return [
      { id = "form_up", label = "1. 普通集合 (Form Up)" },
      { id = "force_rejoin", label = "2. 强制归队 (Force Rejoin)" }
    ]

  if (category == "wingman_attack")
    return [
      { id = "attack", label = "1. 攻击锁定目标 (Attack Target)" },
      { id = "cas", label = "2. 跟随 CAS（对地／海支援）" }
    ]

  let cfg = reloadConfig()
  if (category == "wingman_weapons")
    return [
      { id = "hold_fire", label = holdFire ? "1. 解除停火" : "1. 停火待命" },
      { id = "toggle_sp_weapon", label = allowSpWeapon ? "2. 禁用导弹（仅机炮）" : "2. 允许导弹" },
      { id = "weapons_default", label = "3. 恢复默认武器许可" }
    ]
  if (category == "wingman_formation") {
    let items = []
    foreach (i, key in FORMATION_ORDER) {
      let mark = key == activeFormation ? " [当前]" : key == presetFormation ? " [预选]" : ""
      items.append({ id = key, label = $"{i + 1}. {formationLabel(cfg, key)}{mark}" })
    }
    foreach (key in ["tight", "standard", "wide"]) {
      let mark = key == spacingName(cfg) ? " [当前间距]" : ""
      items.append({ id = $"spacing_{key}", label = $"{items.len()+1}. {SPACING_LABEL[key]} {SPACING[key]}x{mark}" })
    }
    return items
  }
  if (category == "wingman_aerobatics")
    return [
      { id = "aerobatic_follow", label = aeroOrder == "aerobatic_follow" ? "1. 关闭全队超机动跟随" : "1. 全队超机动跟随" },
      { id = "cobra_demo", label = "2. 单机眼镜蛇机动试演" },
      { id = "aerobatic_abort", label = "3. 全队中止特技并回编队" },
      { id = "aerobatic_single", label = aeroOrder == "aerobatic_single" ? "4. 关闭单机跟飞" : "4. 单机特技跟飞" }
    ]
  return [
    { category = "wingman_rejoin", label = "1. 集合与归队" },
    { category = "wingman_attack", label = "2. 进攻与对地 CAS" },
    { id = "cover", label = "3. 掩护我 (Cover Me)" },
    { id = "disperse", label = "4. 散开猎杀 (Disperse)" },
    { category = "wingman_weapons", label = "5. 武器许可" },
    { category = "wingman_formation", label = "6. 选择队形与间距" },
    { category = "wingman_aerobatics", label = "7. 实验特技 / 超机动" },
    { id = "rtb", label = "8. 返航补给 (RTB)" }
  ]
}

function onNativeQuickMessage(quickId, _squad = false) {
  if (!isEnabled() || !isAirBattleActive())
    return
  if (quickId == "voice_message_follow_me")
    issueOrder("form_up", true)
  else if (quickId == "voice_message_cover_me")
    issueOrder("cover", true)
  else if (quickId == "voice_message_attack_target")
    issueOrder("attack", true)
  else if (quickId == "voice_message_return_to_base")
    issueOrder("rtb", true)
}

function effectiveAggroMode(cfg) {
  if (aggroModeOverride != null && AGGRO_MODES.contains(aggroModeOverride))
    return aggroModeOverride
  let raw = cfg?.enemyPlayerAggro?.mode
  return AGGRO_MODES.contains(raw) ? raw : "off"
}

function effectiveAggroMax(cfg) {
  if (typeof aggroMaxOverride == "integer" && aggroMaxOverride >= 0)
    return aggroMaxOverride
  let raw = cfg?.enemyPlayerAggro?.maxChasers
  return typeof raw == "integer" && raw >= 0 ? raw : 3
}

function isPlayerInAlliedAirfieldDefense(pos, active, playerTeam) {
  if (pos == null)
    return false
  let fields = active?.modeRules?.map?.airfields?[playerTeam == 1 ? "t1" : "t2"] ?? []
  foreach (field in fields) {
    let tm = field?.tm
    if (tm == null)
      continue
    let dx = pos.x - tm[3][0]
    let dz = pos.z - tm[3][2]
    if (dx * dx + dz * dz < 8000.0 * 8000.0)
      return true
  }
  return false
}

function tryHandleChatCommand(rawText) {
  if (type(rawText) != "string")
    return false
  let cfg = reloadConfig()
  if (!(cfg?.enabled ?? true) || !(cfg?.inputs?.quickHotkeysEnabled ?? true) || !isAirBattleActive())
    return false
  let text = rawText.strip().tolower()
  if (text == "/formup" || text == "/form") {
    issueOrder("form_up")
    return true
  }
  if (text == "/forcerejoin") {
    issueOrder("force_rejoin")
    return true
  }
  if (text == "/attack") {
    issueOrder("attack")
    return true
  }
  if (text == "/cover") {
    issueOrder("cover")
    return true
  }
  if (text == "/disperse") {
    issueOrder("disperse")
    return true
  }
  if (text == "/holdfire") {
    issueOrder("hold_fire")
    return true
  }
  if (text == "/spweapon" || text == "/gunsonly") {
    issueOrder("toggle_sp_weapon")
    return true
  }
  if (text == "/rtb") {
    issueOrder("rtb")
    return true
  }
  if (text == "/spacing" || text.startswith("/spacing ")) {
    let key = text.slice(8).strip()
    if (key in SPACING) issueOrder($"spacing_{key}")
    else sendWingmanReply($"当前间距 {spacingName(cfg)}。可选 /spacing tight、standard 或 wide。", "", 0)
    return true
  }
  let extra = { ["/cas"] = "cas", ["/aerosingle"] = "aerobatic_single", ["/weaponsdefault"] = "weapons_default", ["/aerofollow"] = "aerobatic_follow",
    ["/cobra"] = "cobra_demo", ["/aeroabort"] = "aerobatic_abort" }
  if (text in extra) {
    issueOrder(extra[text])
    return true
  }
  if (text == "/formation" || text.startswith("/formation ")) {
    let key = text.slice(10).strip()
    if (key == "" || key in FORMATION_CODES)
      issueOrder(key == "" ? "cycle_formation" : key)
    else
      sendWingmanReply("未知队形，请用轮盘第 6 项选择。", "", 0)
    return true
  }
  if (text == "/aggro" || text.startswith("/aggro ")) {
    let key = text.len() > 6 ? text.slice(7).strip() : ""
    if (key == "") {
      let cur = effectiveAggroMode(cfg)
      let cap = effectiveAggroMax(cfg)
      sendWingmanReply($"敌机进攻欲望：{AGGRO_LABELS?[cur] ?? cur}，上限 {cap == 0 ? "不限" : cap.tostring()}。可选 /aggro off|standard|aggressive|hunter、/aggromax 0..8。", "", 0)
      return true
    }
    if (AGGRO_MODES.contains(key)) {
      aggroModeOverride = key
      lastEnemyAggroSig = ""
      sendWingmanReply($"敌机进攻玩家欲望已切至：{AGGRO_LABELS?[key] ?? key}。", "", 0)
      log($"WTOFFLINE wingman enemy aggro override mode={key}")
    }
    else
      sendWingmanReply("未知模式，请用 /aggro off|standard|aggressive|hunter。", "", 0)
    return true
  }
  if (text == "/aggromax" || text.startswith("/aggromax ")) {
    let arg = text.len() > 9 ? text.slice(10).strip() : ""
    local parsed = -1
    try { parsed = arg.tointeger() } catch (_err) { parsed = -1 }
    if (arg != "" && parsed >= 0 && parsed <= 8) {
      aggroMaxOverride = parsed
      lastEnemyAggroSig = ""
      sendWingmanReply($"敌机同时追击上限已设为：{(parsed == 0 ? "不限" : $"{parsed} 架")}。", "", 0)
      log($"WTOFFLINE wingman enemy aggro override max={parsed}")
    }
    else
      sendWingmanReply("请传入 0～8 整数（0 为不限），例如 /aggromax 4。", "", 0)
    return true
  }
  return false
}

function preAirUpdate(active, nativeRows, byEid, states, now) {
  reset(active?.id)
  cachedPlayerReady = false
  let cfg = reloadConfig()
  if (!(cfg?.enabled ?? true) || (active?.modeRules?.group ?? "") != "aviation") {
    stopAerobatics("disabled")
    cachedWingmen = []
    return
  }

  lastPollAt = now
  cachedByEid = type(byEid) == "table" ? byEid : {}
  let rows = (type(nativeRows) == "array" || type(nativeRows) == "table") ? nativeRows : []
  let playerRow = rows.findvalue(@(r) (r?.isLocal ?? false) && !(r?.isDead ?? true) && !(r?.isDelayed ?? false))
  cachedPlayerActor = playerRow?.actorName ?? "player"
  cachedPlayerReady = playerRow != null
  cachedPlayerPos = playerRow?.nativePos
  playerEid = playerRow?.eid
  if (cfg?.diagnostics?.enabled ?? true) {
    let acquiredEid = cachedPlayerReady ? readPlayerContact() : ecs.INVALID_ENTITY_ID
    if (acquiredEid != lastPlayerContactEid) {
      lastPlayerContactEid = acquiredEid
      let acquired = acquiredEid != ecs.INVALID_ENTITY_ID
      let row = cachedByEid?[acquiredEid.tostring()]
      let source = acquired ? "player_contact" : "none"
      log($"WTOFFLINE wingman player contact eid={acquiredEid} actor={row?.actorName ?? "-"} source={source} sensor=unknown rangeM={playerContactRange(row)}")
    }
  }
  if (playerAirborneAt == null && playerRow?.eid != null)
    playerUnitQuery(playerRow.eid, function(_eid, comp) {
      if (comp?.wtoffline_wingman__leaderAirborne ?? false)
        playerAirborneAt = now
    })
  cachedWingmen = selectWingmen(active, cachedByEid, cfg)
  pollAerobatics()
  let rosterSig = ", ".join(cachedWingmen.map(@(w) $"{w.slot}:{w.actor}:{w.name}"), true)
  if (rosterSig != lastWingmanRosterSig) {
    lastWingmanRosterSig = rosterSig
    log($"WTOFFLINE wingman squad synced count={cachedWingmen.len()} leader={cachedPlayerActor} roster=[{rosterSig}]")
  }

  // Per-wingman RTB state machine handoff into native airparticipants.nut returning loop
  if (activeCommand == CMD_RTB) {
    let liveWingmanActors = {}
    foreach (w in cachedWingmen)
      liveWingmanActors[w.actor] <- true
    foreach (actorKey in rtbRequestedActors.keys())
      if (!(actorKey in liveWingmanActors))
        rtbRequestedActors.$rawdelete(actorKey)
    foreach (actorKey in rtbInProgressActors.keys())
      if (!(actorKey in liveWingmanActors))
        rtbInProgressActors.$rawdelete(actorKey)

    foreach (w in cachedWingmen) {
      let eid = w?.row?.eid
      let key = eid != null ? eid.tostring() : null
      let st = key != null ? states?[key] : null
      if (st == null)
        continue
      let returning = st?.returning ?? false
      let airborne = st?.airborne ?? false
      if (w.actor in rtbRequestedActors) {
        if (!returning && airborne) {
          st.returning = true
          st.returnReason = "wingman_rtb"
          rtbRequestedActors.$rawdelete(w.actor)
          rtbInProgressActors[w.actor] <- true
          log($"WTOFFLINE wingman RTB initiated actor={w.actor}")
        }
        else if (returning) {
          rtbRequestedActors.$rawdelete(w.actor)
          rtbInProgressActors[w.actor] <- true
          log($"WTOFFLINE wingman RTB adopted native returning actor={w.actor}")
        }
      }
      else if (w.actor in rtbInProgressActors) {
        if (!returning && airborne) {
          rtbInProgressActors.$rawdelete(w.actor)
          log($"WTOFFLINE wingman RTB wingman_rejoined actor={w.actor} remainingReq={rtbRequestedActors.len()} remainingProg={rtbInProgressActors.len()}")
        }
      }
    }

    if (rtbRequestedActors.len() == 0 && rtbInProgressActors.len() == 0) {
      activeCommand = CMD_COVER_ME
      commandSeq++
      sendWingmanReply("全部僚机返航补给完成，已重新起飞归队护航！", "voice_message_follow_me", 0.2)
      log("WTOFFLINE wingman RTB all finished -> COVER_ME")
    }
  }

  if (activeCommand == CMD_CAS) {
    let locked = selectedCasSurface()
    let current = locked ?? surfaceById(casTarget?.eid)
    if (current == null) {
      activeCommand = CMD_COVER_ME
      targetActor = ""
      casModes.clear()
      commandSeq++
      sendWingmanReply("支援目标已清空，回编队掩护。", "", 0)
      log("WTOFFLINE wingman cas state=rejoin reason=target_clear")
    }
    else if (current.eid != casTarget?.eid) {
      casModes.clear()
      targetActor = current.actor
      commandSeq++
    }
    casTarget = current
  }

  // ATTACK_TARGET lifecycle: target killed or lost > 10s -> auto-fallback to COVER_ME
  if (activeCommand == CMD_ATTACK_TARGET) {
    local targetAlive = false
    local worldTargetDead = false
    if (targetEidStr != "") {
      let trow = cachedByEid?[targetEidStr]
      if (trow != null)
        targetAlive = !(trow?.isDead ?? true) && !(trow?.isDelayed ?? false)
      else {
        foreach (r in rows) {
          let rEid = r?.eid
          if (rEid != null && rEid.tostring() == targetEidStr && !(r?.isDead ?? true) && !(r?.isDelayed ?? false))
            targetAlive = true
        }
      }
      if (!targetAlive) {
        // Also check world-AI entity by mission actor name
        worldTargetQuery(function(_eid, tcomp) {
          if ((tcomp?.unit__missionName ?? "") == targetActor) {
            if ((tcomp?.wtoffline_life__alive ?? false) && !(tcomp?.wtoffline_life__delayed ?? false))
              targetAlive = true
            else if (!(tcomp?.wtoffline_life__alive ?? true))
              worldTargetDead = true
          }
        })
      }
    }
    if (targetAlive) {
      targetWasAlive = true
      attackMissingSince = -1.0
    }
    else {
      let killedRow = rows.findvalue(function(r) {
        let rEid = r?.eid
        return rEid != null && rEid.tostring() == targetEidStr
      })
      let confirmedKilled = targetWasAlive && (
        worldTargetDead
        || (cachedByEid?[targetEidStr]?.isDead ?? false)
        || (killedRow?.isDead ?? false)
      )
      if (confirmedKilled) {
        activeCommand = CMD_COVER_ME
        targetActor = ""
        targetEidStr = ""
        targetWasAlive = false
        attackMissingSince = -1.0
        commandSeq++
        sendWingmanReply("目标已摧毁，自动转回护航掩护！", "voice_message_well_done", 0.3)
        log("WTOFFLINE wingman ATTACK_TARGET target destroyed -> COVER_ME")
      }
      else {
        if (attackMissingSince < 0.0)
          attackMissingSince = now
        if (now - attackMissingSince >= TARGET_LOST_TIMEOUT_SEC) {
          activeCommand = CMD_COVER_ME
          targetActor = ""
          targetEidStr = ""
          targetWasAlive = false
          attackMissingSince = -1.0
          commandSeq++
          sendWingmanReply("指定目标丢失超过 10 秒，返回护航掩护！", "voice_message_no", 0.3)
          log("WTOFFLINE wingman ATTACK_TARGET target lost > 10s -> COVER_ME")
        }
      }
    }
  }
}

function applyEnemyPlayerAggro(active, playerRow, eidMap, states, boundaryTracks, cfg) {
  let mode = effectiveAggroMode(cfg)
  let maxChasers = effectiveAggroMax(cfg)
  let playerTeam = playerRow?.team ?? 1
  if (mode == "off" || playerRow == null || !cachedPlayerReady || cachedPlayerPos == null
      || isPlayerInAlliedAirfieldDefense(cachedPlayerPos, active, playerTeam)) {
    activeHunters.clear()
    enemyAggroQuery(function(_eid, comp) {
      if (comp.wtoffline_wingman__focusPlayer)
        comp.wtoffline_wingman__focusPlayer = false
    })
    let offSig = $"{mode}:{maxChasers}:0:off"
    if (offSig != lastEnemyAggroSig) {
      lastEnemyAggroSig = offSig
      log($"WTOFFLINE wingman enemy aggro mode={mode} max={maxChasers} active=0 hunters=[]")
    }
    return
  }

  let enemyRoles = {}
  foreach (t in (active?.botPlan?.teams ?? [])) {
    if ((t?.army ?? -1) == playerTeam)
      continue
    foreach (b in (t?.players ?? [])) {
      let actor = b?.actor ?? ""
      if (actor == "")
        continue
      let role = b?.airAi?.role ?? "fighter"
      enemyRoles[actor] <- role
      enemyRoles[$"{actor}_0"] <- role
    }
  }

  let rangeLimit = mode == "standard" ? 18000.0 : mode == "aggressive" ? 38000.0 : 1.0e9
  let hysteresis = mode == "standard" ? 3500.0 : mode == "aggressive" ? 6000.0 : 12000.0
  let playerEidStr = playerRow?.eid != null ? playerRow.eid.tostring() : ""
  let candidates = []

  enemyAggroQuery(function(eid, comp) {
    if (comp.team == playerTeam || !comp.wtoffline_life__alive || comp.wtoffline_life__delayed)
      return
    let key = eid.tostring()
    let st = states?[key]
    let boundaryReturning = boundaryTracks?[key]?.returning ?? false
    if (st == null || !(st?.airborne ?? false) || (st?.returning ?? false) || boundaryReturning)
      return
    let phase = comp.wtoffline_air_ai__phase
    if (phase != 1 && phase != 2)
      return
    let actor = comp.unit__missionName
    let role = enemyRoles?[actor] ?? "fighter"
    if (mode != "hunter" && !AIR_COMBAT_ROLES.contains(role))
      return
    if (mode == "hunter" && ["bomber", "zone"].contains(role))
      return
    let rolePriority = AIR_COMBAT_ROLES.contains(role) ? 0 : 1
    let row = eidMap?[key]
    let pos = row?.nativePos ?? comp.wtoffline_life__pos
    if (pos == null)
      return
    let delta = pos - cachedPlayerPos
    let dist = sqrt(delta.lengthSq())
    if (dist > rangeLimit)
      return
    if (mode == "standard" && phase == 2 && comp.wtoffline_air_ai__target != cachedPlayerActor
        && !(key in activeHunters) && dist > 10000.0)
      return
    let acquiredMe = (playerEidStr != "" && (row?.acquiredContact ?? "") == playerEidStr)
      || (lastPlayerContactEid != ecs.INVALID_ENTITY_ID && lastPlayerContactEid == eid)
    let retaliationBonus = acquiredMe ? 6000.0 : 0.0
    let keepBonus = (key in activeHunters) ? hysteresis : 0.0
    let score = dist - keepBonus - retaliationBonus + (rolePriority * 25000.0)
    candidates.append({ key, actor, score })
  })

  candidates.sort(@(a, b) a.score <=> b.score || a.actor <=> b.actor)
  let limit = maxChasers == 0 ? candidates.len() : min(candidates.len(), maxChasers)
  let chosenKeys = {}
  let hunterActors = []
  for (local i = 0; i < limit; i++) {
    let item = candidates[i]
    chosenKeys[item.key] <- true
    hunterActors.append(item.actor)
  }

  activeHunters.clear()
  foreach (k, v in chosenKeys)
    activeHunters[k] <- v

  enemyAggroQuery(function(eid, comp) {
    let key = eid.tostring()
    if (key in chosenKeys) {
      comp.wtoffline_air_ai__phase = 2
      comp.wtoffline_air_ai__target = cachedPlayerActor
      comp.wtoffline_air_ai__keepCruise = false
      comp.wtoffline_wingman__focusPlayer = true
      if (key in states) {
        states[key].phase = 2
        states[key].target = cachedPlayerActor
      }
    }
    else if (comp.wtoffline_wingman__focusPlayer)
      comp.wtoffline_wingman__focusPlayer = false
  })

  let huntersSig = ", ".join(hunterActors, true)
  let aggroSig = $"{mode}:{maxChasers}:{limit}:{huntersSig}:{cachedPlayerActor}"
  if (aggroSig != lastEnemyAggroSig) {
    lastEnemyAggroSig = aggroSig
    log($"WTOFFLINE wingman enemy aggro mode={mode} max={maxChasers} active={limit} hunters=[{huntersSig}] player={cachedPlayerActor}")
  }
}

// Leave native resource/RTB bookkeeping live, but only its own actors get new tasks.
function isWingmanOwned(eid, comp, state, boundary) {
  if (!comp.wtoffline_wingman__isPlayerWingman || comp.wtoffline_air_ai__phase != 9
      || !cachedPlayerReady || !state.airborne || state.returning || (boundary?.returning ?? false)
      || activeCommand == CMD_DISPERSE || !(cachedConfig?.formationFlight?.useFollowTarget ?? true))
    return false
  let wingman = cachedWingmen.findvalue(@(w) w?.row?.eid == eid)
  return wingman != null && (activeCommand != CMD_RTB
    || (!(wingman.actor in rtbRequestedActors) && !(wingman.actor in rtbInProgressActors)))
}

function postAirUpdate(active, nativeRows, byEid, states, now, boundaryTracks, pursuedFn = null) {
  let cfg = reloadConfig()
  if (!(cfg?.enabled ?? true) || (active?.modeRules?.group ?? "") != "aviation") {
    syncDisabledToEcs()
    return
  }

  let rows = (type(nativeRows) == "array" || type(nativeRows) == "table") ? nativeRows : []
  let eidMap = type(byEid) == "table" ? byEid : {}
  let playerRow = rows.findvalue(@(r) (r?.isLocal ?? false) && !(r?.isDead ?? true) && !(r?.isDelayed ?? false))
  let byEidSlot = {}
  let byActorSlot = {}
  foreach (w in cachedWingmen) {
    let wEid = w?.row?.eid
    if (wEid != null)
      byEidSlot[wEid.tostring()] <- w
    let actor = w?.actor ?? ""
    if (actor != "") {
      byActorSlot[actor] <- w
      byActorSlot[$"{actor}_0"] <- w
    }
  }

  local pursuer = null
  if (activeCommand == CMD_COVER_ME && playerRow != null) {
    let hasPursuer = pursuedFn != null ? pursuedFn(playerRow, eidMap, COVER_RADIUS_M) : true
    if (hasPursuer)
      pursuer = findNearestPursuer(playerRow, eidMap, COVER_RADIUS_M)
  }
  if (pursuer != null && now - lastCoverCalloutAt >= 15.0) {
    lastCoverCalloutAt = now
    let pursuerName = pursuer?.aircraftName ?? pursuer?.actorName ?? "敌机"
    sendWingmanReply($"发现敌机 {pursuerName} 接近长机，正在拦截！", "voice_message_attacking_target", 0.2)
  }

  let sm = cfg?.speedMatching ?? DEFAULT_SPEED_MATCHING
  let softLock = cfg?.softLock ?? DEFAULT_SOFT_LOCK
  let strongRejoin = cfg?.strongRejoin ?? DEFAULT_STRONG_REJOIN
  let rally = cfg?.rally ?? DEFAULT_RALLY
  let signs = softLock?.omegaAxisSign
  let omegaAxisSign = type(signs) == "array" && signs.len() == 3
    ? Point3(signs[0] < 0 ? -1.0 : 1.0, signs[1] < 0 ? -1.0 : 1.0, signs[2] < 0 ? -1.0 : 1.0)
    : Point3(1.0, 1.0, 1.0)
  let ff = cfg?.formationFlight ?? DEFAULT_FORMATION_FLIGHT
  let diag = cfg?.diagnostics ?? DEFAULT_DIAGNOSTICS
  if (activeCommand != CMD_ATTACK_TARGET && activeCommand != CMD_CAS && activeCommand != CMD_RTB)
    activeFormation = presetFormation
  let offsets = formationOffsets(cfg, activeFormation)
  let formCode = FORMATION_CODES?[activeFormation] ?? FORM_FINGER_FOUR
  let startup = cfg?.formationStartup ?? DEFAULT_FORMATION_STARTUP
  let joinDelay = max(0.0, startup?.joinDelaySec ?? 3.0)
  let stagger = max(0.0, startup?.slotStaggerSec ?? 1.0)
  let wantGreen = (cfg?.squadGreenMarker ?? true) && activeCommand != CMD_DISPERSE
  syncSquadGreenMarkers(active, wantGreen)

  local syncedCount = 0
  local commandWrittenCount = 0
  local appliedPhase9Count = 0
  let syncedActors = []
  let phase9Actors = []
  let taskedActors = []
  let skippedActors = []
  if (forceRejoin != null && get_mission_time() >= forceRejoin.until) {
    log($"WTOFFLINE wingman force rejoin window closed seq={forceRejoin.seq}")
    forceRejoin = null
  }

  wingmanSyncQuery(function(eid, comp) {
    let key = eid.tostring()
    let missionName = comp?.unit__missionName ?? ""
    let w = byEidSlot?[key] ?? byActorSlot?[missionName]
    comp.wtoffline_wingman__forceRejoinSeq = (w != null && (forceRejoin?.eids?[key] ?? false)) ? forceRejoin.seq : 0
    if (w == null || !(comp?.wtoffline_life__alive ?? false) || (comp?.wtoffline_life__delayed ?? false)) {
      comp.wtoffline_wingman__modEnabled = true
      comp.wtoffline_wingman__isPlayerWingman = false
      comp.wtoffline_wingman__slot = -1
      return
    }

    syncedCount++
    syncedActors.append($"{w.slot}:{missionName}")
    comp.wtoffline_wingman__modEnabled = true
    comp.wtoffline_wingman__isPlayerWingman = true
    comp.wtoffline_wingman__slot = w.slot
    comp.wtoffline_wingman__leaderActor = cachedPlayerActor
    comp.wtoffline_wingman__command = activeCommand
    comp.wtoffline_wingman__formation = formCode
    comp.wtoffline_wingman__targetActor = targetActor
    comp.wtoffline_wingman__holdFire = holdFire
    comp.wtoffline_wingman__allowSpWeapon = allowSpWeapon
    comp.wtoffline_wingman__commandSeq = commandSeq
    comp.wtoffline_wingman__slotOffset = offsets[w.slot]
    comp.wtoffline_wingman__rejoinEnterDistM = (sm?.rejoinEnterDistM ?? 300.0).tofloat()
    comp.wtoffline_wingman__rejoinExitDistM = (sm?.rejoinExitDistM ?? 200.0).tofloat()
    comp.wtoffline_wingman__rejoinEnterFwdM = (sm?.rejoinEnterFwdM ?? 180.0).tofloat()
    comp.wtoffline_wingman__rejoinExitFwdM = (sm?.rejoinExitFwdM ?? 110.0).tofloat()
    comp.wtoffline_wingman__rejoinEnterAngDeg = (sm?.rejoinEnterAngDeg ?? 55.0).tofloat()
    comp.wtoffline_wingman__rejoinExitAngDeg = (sm?.rejoinExitAngDeg ?? 35.0).tofloat()
    comp.wtoffline_wingman__posKp = (sm?.posKp ?? 0.28).tofloat()
    comp.wtoffline_wingman__posKd = (sm?.posKd ?? 0.65).tofloat()
    comp.wtoffline_wingman__rejoinPosKp = (sm?.rejoinPosKp ?? 0.22).tofloat()
    comp.wtoffline_wingman__rejoinPosKd = (sm?.rejoinPosKd ?? 0.55).tofloat()
    comp.wtoffline_wingman__throttleAccelFfGain = (sm?.throttleAccelFfGain ?? 0.018).tofloat()
    comp.wtoffline_wingman__throttleSpeedKp = (sm?.throttleSpeedKp ?? 0.022).tofloat()
    comp.wtoffline_wingman__rejoinSpeedKp = (sm?.rejoinSpeedKp ?? 0.025).tofloat()
    comp.wtoffline_wingman__wepEnterErrMps = (sm?.wepEnterErrMps ?? 18.0).tofloat()
    comp.wtoffline_wingman__wepExitErrMps = (sm?.wepExitErrMps ?? 8.0).tofloat()
    comp.wtoffline_wingman__brakeDeadbandMps = (sm?.brakeDeadbandMps ?? 7.0).tofloat()
    comp.wtoffline_wingman__brakeFullScaleMps = (sm?.brakeFullScaleMps ?? 25.0).tofloat()
    comp.wtoffline_wingman__brakeOvershoot = (sm?.brakeOvershootM ?? 35.0).tofloat()
    comp.wtoffline_wingman__overshootThrottleLimit = (sm?.overshootThrottleLimit ?? 0.40).tofloat()
    comp.wtoffline_wingman__overshootAirbrakeLimit = (sm?.overshootAirbrakeLimit ?? 0.40).tofloat()
    comp.wtoffline_wingman__brakeDisableAoaDeg = (sm?.brakeDisableAoaDeg ?? 11.0).tofloat()
    comp.wtoffline_wingman__brakeDisableMaxG = (sm?.brakeDisableMaxG ?? 3.5).tofloat()
    comp.wtoffline_wingman__brakeMaxDist = (sm?.brakeMaxDistM ?? 450.0).tofloat()
    comp.wtoffline_wingman__jetMinSpeed = (sm?.jetMinManeuverSpeedMps ?? 165.0).tofloat()
    comp.wtoffline_wingman__stall1gIasMps = (sm?.stall1gIasMps ?? 105.0).tofloat()
    comp.wtoffline_wingman__critStallIasMps = (sm?.critStallIasMps ?? 125.0).tofloat()
    comp.wtoffline_wingman__farCatchupCap = (rally?.farCatchupBoostMps ?? 140.0).tofloat()
    comp.wtoffline_wingman__softLockEnabled = softLock?.enabled ?? true
    comp.wtoffline_wingman__softLockEnterDistM = (softLock?.enterDistM ?? 65.0).tofloat()
    comp.wtoffline_wingman__softLockExitDistM = (softLock?.exitDistM ?? 180.0).tofloat()
    comp.wtoffline_wingman__softLockEnterAngDeg = (softLock?.enterAngDeg ?? 20.0).tofloat()
    comp.wtoffline_wingman__softLockEnterSpeedDiffMps = (softLock?.enterSpeedDiffMps ?? 25.0).tofloat()
    comp.wtoffline_wingman__softLockEnterHoldSec = (softLock?.enterHoldSec ?? 1.0).tofloat()
    comp.wtoffline_wingman__softLockBlendInSec = (softLock?.blendInSec ?? 0.8).tofloat()
    comp.wtoffline_wingman__softLockPosKp = (softLock?.posKp ?? 0.75).tofloat()
    comp.wtoffline_wingman__softLockVelKv = (softLock?.velKv ?? 3.2).tofloat()
    comp.wtoffline_wingman__softLockMaxAccelMps2 = (softLock?.maxAccelMps2 ?? 45.0).tofloat()
    comp.wtoffline_wingman__softLockAttKp = (softLock?.attKp ?? 3.5).tofloat()
    comp.wtoffline_wingman__softLockOmegaKw = (softLock?.omegaKw ?? 6.0).tofloat()
    comp.wtoffline_wingman__softLockMaxAngAccelRadS2 = (softLock?.maxAngAccelRadS2 ?? 8.0).tofloat()
    comp.wtoffline_wingman__softLockTrimAoaDeg = (softLock?.trimAoaDeg ?? 2.5).tofloat()
    comp.wtoffline_wingman__softLockBankFilterTauSec = (softLock?.bankFilterTauSec ?? 0.45).tofloat()
    comp.wtoffline_wingman__softLockOffsetSlideMps = (softLock?.offsetSlideMps ?? 40.0).tofloat()
    comp.wtoffline_wingman__softLockNaturalSwayAmpM = (softLock?.naturalSwayAmpM ?? 1.5).tofloat()
    comp.wtoffline_wingman__omegaAxisSign = omegaAxisSign
    comp.wtoffline_wingman__softLockAbortAttErrDeg = (softLock?.abortAttErrDeg ?? 45.0).tofloat()
    comp.wtoffline_wingman__softLockAbortAttHoldSec = (softLock?.abortAttHoldSec ?? 0.4).tofloat()
    comp.wtoffline_wingman__softLockAbortMaxG = (softLock?.abortMaxG ?? 9.5).tofloat()
    comp.wtoffline_wingman__softLockAbortMaxAoaDeg = (softLock?.abortMaxAoaDeg ?? 18.0).tofloat()
    comp.wtoffline_wingman__softLockAbortMinIasMps = (softLock?.abortMinIasMps ?? 130.0).tofloat()
    comp.wtoffline_wingman__softLockAbortCooldownSec = (softLock?.abortCooldownSec ?? 3.0).tofloat()
    comp.wtoffline_wingman__guidedRejoinEnabled = strongRejoin?.guidedRejoinEnabled ?? true
    comp.wtoffline_wingman__strongTrajectoryPrototype = strongRejoin?.trajectoryPrototype ?? true
    comp.wtoffline_wingman__strongManeuverCueEnabled = strongRejoin?.maneuverCueEnabled ?? true
    comp.wtoffline_wingman__strongApproachEnterDistM = (strongRejoin?.approachEnterDistM ?? 220.0).tofloat()
    comp.wtoffline_wingman__strongApproachExitDistM = (strongRejoin?.approachExitDistM ?? 320.0).tofloat()
    comp.wtoffline_wingman__strongRejoinEnterAngDeg = (strongRejoin?.rejoinEnterAngDeg ?? 45.0).tofloat()
    comp.wtoffline_wingman__strongApproachEnterAngDeg = (strongRejoin?.approachEnterAngDeg ?? 35.0).tofloat()
    comp.wtoffline_wingman__strongFunnelBackM = (strongRejoin?.funnelBackM ?? 300.0).tofloat()
    comp.wtoffline_wingman__strongFunnelThresholdDeg = (strongRejoin?.funnelThresholdDeg ?? 70.0).tofloat()
    comp.wtoffline_wingman__strongMaxBankDeg = (strongRejoin?.maxBankDeg ?? 72.0).tofloat()
    comp.wtoffline_wingman__strongMaxTurnG = (strongRejoin?.maxTurnG ?? 4.5).tofloat()
    comp.wtoffline_wingman__strongMinRejoinSpeedMps = (strongRejoin?.minRejoinSpeedMps ?? 220.0).tofloat()
    comp.wtoffline_wingman__strongMaxRejoinSpeedMps = (strongRejoin?.maxRejoinSpeedMps ?? 390.0).tofloat()
    comp.wtoffline_wingman__rallyEnableSafeTeleport = rally?.enableSafeTeleport ?? true
    comp.wtoffline_wingman__rallyTeleportThresholdM = (rally?.teleportThresholdM ?? 3500.0).tofloat()
    comp.wtoffline_wingman__rallyTeleportBackOffsetM = (rally?.teleportBackOffsetM ?? 650.0).tofloat()
    comp.wtoffline_wingman__rallyTeleportMinAglM = (rally?.teleportMinAglM ?? 300.0).tofloat()
    comp.wtoffline_wingman__rallyTeleportCooldownSec = (rally?.teleportCooldownSec ?? 20.0).tofloat()
    comp.wtoffline_wingman__rallyStalledRejoinSec = (rally?.stalledRejoinSec ?? 25.0).tofloat()
    comp.wtoffline_wingman__rallyStalledDistM = (rally?.stalledDistM ?? 1200.0).tofloat()
    comp.wtoffline_wingman__useFollowTarget = ff?.useFollowTarget ?? true
    comp.wtoffline_wingman__followAggressiveness = (ff?.followAggressiveness ?? 1.0).tofloat()
    comp.wtoffline_wingman__ctrlInterval = (ff?.controlIntervalSec ?? 0.05).tofloat()
    comp.wtoffline_wingman__enableLeaderSafety = ff?.enableLeaderSafety ?? false
    comp.wtoffline_wingman__leaderSafetyM = (ff?.leaderSafetyRadiusM ?? 18.0).tofloat()
    comp.wtoffline_wingman__wingmanSepM = (ff?.wingmanSeparationM ?? 20.0).tofloat()
    comp.wtoffline_wingman__enableEmergencyStallImpulse = ff?.enableEmergencyStallImpulse ?? true
    comp.wtoffline_wingman__diagEnabled = diag?.enabled ?? true
    comp.wtoffline_wingman__diagInterval = (diag?.intervalSec ?? 1.0).tofloat()

    let st = states?[key]
    let boundaryReturning = boundaryTracks?[key]?.returning ?? false
    if (st == null || !(st?.airborne ?? false) || (st?.returning ?? false) || boundaryReturning) {
      let skipReason = st == null ? "no_state" : !(st?.airborne ?? false) ? "ground" : (st?.returning ?? false) ? "rtb" : "boundary"
      skippedActors.append($"{missionName}:{skipReason}")
      return
    }

    local casStrike = false
    if (activeCommand == CMD_CAS && casTarget != null) {
      let safety = (comp?.wtoffline_air_ai__notchActive ?? false) || (comp?.wtoffline_air_ai__airportAvoid ?? false)
        || (comp?.wtoffline_air_ai__avoiding ?? false) || (comp?.wtoffline_air_ai__altitudeRecovery ?? false)
        || comp.wtoffline_air_ai__cmHeld || comp.wtoffline_air_ai__cmRollForced || (comp?.wtoffline_wingman__terrainYieldSec ?? 0) > 0
      if (safety) {
        skippedActors.append($"{missionName}:native_safety")
        return
      }
      let ownPos = w.row?.nativePos
      let within = cachedPlayerPos != null && ownPos != null && (casTarget.pos - cachedPlayerPos).lengthSq() <= 6000.0*6000.0
        && (casTarget.pos - ownPos).lengthSq() <= 6000.0*6000.0
      let stores = comp.wtoffline_wingman__casStores
      let guns = comp.wtoffline_air_ai__gunRounds
      let mode = holdFire ? "hold" : !within ? "approach" : allowSpWeapon && stores > 0 ? "stores"
        : guns > 0 ? "guns" : stores < 0 || guns < 0 ? "waiting" : "rejoin"
      casStrike = mode == "stores" || mode == "guns"
      if (casModes?[eid] != mode) {
        casModes[eid] <- mode
        log($"WTOFFLINE wingman cas actor={missionName} mode={mode} target={casTarget.actor} stores={stores} guns={guns}")
        if (mode == "guns" || mode == "rejoin")
          emitSquadChat(w.name, mode == "guns" ? "可用对地挂载不足或受限，改用机炮。" : "没有获准使用的对地弹药，回编队。")
      }
    }
    let pursuerActor = pursuer?.actorName ?? ""
    if (casStrike || (activeCommand == CMD_ATTACK_TARGET && targetActor != "")) {
      comp.wtoffline_air_ai__phase = casStrike || targetIsGround ? 3 : 2
      comp.wtoffline_air_ai__target = targetActor
      comp.wtoffline_air_ai__keepCruise = false
      commandWrittenCount++
      taskedActors.append($"{missionName}:attack:{targetActor}")
    }
    else if (activeCommand == CMD_COVER_ME && pursuerActor != "") {
      comp.wtoffline_air_ai__phase = 2
      comp.wtoffline_air_ai__target = pursuerActor
      comp.wtoffline_air_ai__keepCruise = false
      commandWrittenCount++
      taskedActors.append($"{missionName}:intercept:{pursuerActor}")
    }
    else if (activeCommand == CMD_RTB && ((w.actor in rtbRequestedActors) || (w.actor in rtbInProgressActors)))
      skippedActors.append($"{missionName}:rtb_wait")
    else if (activeCommand == CMD_FORM_UP || activeCommand == CMD_CAS || activeCommand == CMD_ATTACK_TARGET
        || activeCommand == CMD_COVER_ME || activeCommand == CMD_RTB) {
      // Let native countermeasures release forced input before taking phase 9.
      let delay = joinDelay + stagger * w.slot
      let skipReason = !(ff?.useFollowTarget ?? true) ? "follow_off"
        : playerRow == null ? "no_player"
        : comp.wtoffline_air_ai__cmHeld ? "cm_held"
        : comp.wtoffline_air_ai__cmRollForced ? "cm_roll"
        : (comp?.wtoffline_wingman__terrainYieldSec ?? 0.0) > 0.0 ? "terrain"
        : delay > 0.0 && playerAirborneAt == null ? "leader_ground"
        : delay > 0.0 && now < playerAirborneAt + delay ? "join_delay" : null
      if (skipReason != null) {
        skippedActors.append($"{missionName}:{skipReason}")
        return
      }
      comp.wtoffline_air_ai__phase = 9
      comp.wtoffline_air_ai__target = cachedPlayerActor
      comp.wtoffline_air_ai__keepCruise = false
      commandWrittenCount++
      appliedPhase9Count++
      phase9Actors.append($"{w.slot}:{missionName}")
    }
    else if (activeCommand == CMD_DISPERSE) {
      if (comp.wtoffline_air_ai__phase == 9) {
        comp.wtoffline_air_ai__phase = 1
        comp.wtoffline_air_ai__target = "battle_center"
      }
      if (comp.wtoffline_air_ai__phase == 1 || comp.wtoffline_air_ai__phase == 2)
        comp.wtoffline_air_ai__keepCruise = false
      taskedActors.append($"{missionName}:native")
    }
  })

  let syncedSig = ", ".join(syncedActors, true)
  let phase9Sig = ", ".join(phase9Actors, true)
  let taskedSig = ", ".join(taskedActors, true)
  let skippedSig = ", ".join(skippedActors, true)
  let coverMode = activeCommand != CMD_COVER_ME ? "none" : pursuer == null ? "escort" : "intercept"
  let syncSig = $"{commandSeq}:{activeCommand}:{activeFormation}:{syncedCount}:{commandWrittenCount}:{appliedPhase9Count}:{syncedSig}:{phase9Sig}:{taskedSig}:{skippedSig}:{coverMode}"
  if (syncSig != lastEcsSyncSig) {
    lastEcsSyncSig = syncSig
    log($"WTOFFLINE wingman ecs sync synced={syncedCount} commandWritten={commandWrittenCount} appliedPhase9={appliedPhase9Count} cmd={activeCommand} form={activeFormation} syncedActors=[{syncedSig}] phase9Actors=[{phase9Sig}] skipped=[{skippedSig}] seq={commandSeq} cover={coverMode} holdFire={holdFire} allowSpWeapon={allowSpWeapon} tasks=[{taskedSig}]")
  }
  applyEnemyPlayerAggro(active, playerRow, eidMap, states, boundaryTracks, cfg)
}

function tickRadio() {
  // Reserved hook for future timed HUD status updates.
}

eventbus_subscribe("WTOFFLINE.wingmanOrder", function(msg) {
  let orderId = msg?.order ?? msg?.id ?? ""
  if (orderId != "")
    issueOrder(orderId)
})

return {
  isEnabled,
  isWheelAvailable,
  getWheelMenuItems,
  issueOrder,
  onNativeQuickMessage,
  tryHandleChatCommand,
  prepareSquadRoster,
  syncSquadRoster,
  preAirUpdate,
  isWingmanOwned,
  postAirUpdate,
  tickRadio,
  reset
}
