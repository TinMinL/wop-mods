module mod_naval_ai_policy_common shared

require math
require math.base

let NAVAL_TIER_BOAT = 1
let NAVAL_TIER_DESTROYER = 2
let NAVAL_TIER_CRUISER_AA = 3
let NAVAL_TIER_CRUISER = 4
let NAVAL_TIER_BATTLESHIP = 5

let NAVAL_DC_NONE = -1
let NAVAL_DC_REPAIR = 0
let NAVAL_DC_EXTINGUISH = 1
let NAVAL_DC_UNWATERING = 2

let NAVAL_STUCK_NONE = 0
let NAVAL_STUCK_TERRAIN = 1
let NAVAL_STUCK_DEEP_STALL = 2

// Default order code 0 resolves to unwatering(2) -> extinguish(1) -> repair(0).
let NAVAL_DC_DEFAULT_ORDER = 7

struct NavalDcState
  needUnwatering : bool = false
  needExtinguish : bool = false
  needRepair : bool = false
  unwateringActive : bool = false
  extinguishActive : bool = false
  repairActive : bool = false
  avoidTriplePenaltyOverlap : bool = true
  orderCode : int = 0

struct NavalDcDecision
  chosenProcess : int = -1
  startUnwatering : bool = false
  stopUnwatering : bool = false
  startExtinguish : bool = false
  stopExtinguish : bool = false
  startRepair : bool = false
  stopRepair : bool = false

struct NavalStuckCheck
  triggered : bool = false
  resetOrigin : bool = false
  nextTime : float = 0.0

struct NavalStallDecision
  kind : int = 0
  resetOrigin : bool = false
  nextTime : float = 0.0
  cooldownSec : float = 15.0
  evadeDist : float = 160.0
  evadeDuration : float = 7.0

struct NavalShallowDecision
  needEvade : bool = false
  dir : float3 = float3(1.0, 0.0, 0.0)

def naval_dc_pack_order(p0 : int; p1 : int; p2 : int) : int
  if p0 < 0 || p0 > 2 || p1 < 0 || p1 > 2 || p2 < 0 || p2 > 2 || p0 == p1 || p0 == p2 || p1 == p2
    return NAVAL_DC_DEFAULT_ORDER
  return ((p0 & 3) | ((p1 & 3) << 2) | ((p2 & 3) << 4)) + 1

def naval_dc_unpack_slot(orderCode : int; slot : int) : int
  let effective = orderCode > 0 ? orderCode - 1 : (NAVAL_DC_DEFAULT_ORDER - 1)
  let p0 = effective & 3
  let p1 = (effective >> 2) & 3
  let p2 = (effective >> 4) & 3
  let valid = p0 <= 2 && p1 <= 2 && p2 <= 2 && p0 != p1 && p0 != p2 && p1 != p2
  if !valid
    return slot == 0 ? NAVAL_DC_UNWATERING : slot == 1 ? NAVAL_DC_EXTINGUISH : NAVAL_DC_REPAIR
  return slot == 0 ? p0 : slot == 1 ? p1 : p2

def private naval_dc_needs(state : NavalDcState; proc : int) : bool
  if proc == NAVAL_DC_UNWATERING
    return state.needUnwatering
  if proc == NAVAL_DC_EXTINGUISH
    return state.needExtinguish
  if proc == NAVAL_DC_REPAIR
    return state.needRepair
  return false

def naval_dc_arbitrate(state : NavalDcState) : NavalDcDecision
  var decision = NavalDcDecision()
  if !state.needUnwatering && !state.needExtinguish && !state.needRepair
    return decision

  if !state.avoidTriplePenaltyOverlap
    decision.startUnwatering = state.needUnwatering && !state.unwateringActive
    decision.startExtinguish = state.needExtinguish && !state.extinguishActive
    decision.startRepair = state.needRepair && !state.repairActive
    for slot in range(0, 3)
      let proc = naval_dc_unpack_slot(state.orderCode, slot)
      if naval_dc_needs(state, proc)
        decision.chosenProcess = proc
        break
    return decision

  // Avoid multi-process shipboardDamageControlWeight & crew_survive_effort penalties:
  // focus 100% of damage-control crew on the highest-priority survival threat.
  var winner = NAVAL_DC_NONE
  for slot in range(0, 3)
    let proc = naval_dc_unpack_slot(state.orderCode, slot)
    if naval_dc_needs(state, proc)
      winner = proc
      break

  decision.chosenProcess = winner
  if winner == NAVAL_DC_UNWATERING
    decision.startUnwatering = !state.unwateringActive
    decision.stopExtinguish = state.extinguishActive
    decision.stopRepair = state.repairActive
  elif winner == NAVAL_DC_EXTINGUISH
    decision.startExtinguish = !state.extinguishActive
    decision.stopUnwatering = state.unwateringActive
    decision.stopRepair = state.repairActive
  elif winner == NAVAL_DC_REPAIR
    decision.startRepair = !state.repairActive
    decision.stopUnwatering = state.unwateringActive
    decision.stopExtinguish = state.extinguishActive
  return decision

def naval_cruise_speed_kmh(tier : int) : float
  if tier == NAVAL_TIER_BOAT
    return 68.0
  if tier == NAVAL_TIER_DESTROYER
    return 60.0
  if tier == NAVAL_TIER_CRUISER_AA
    return 52.0
  if tier == NAVAL_TIER_CRUISER
    return 52.0
  if tier == NAVAL_TIER_BATTLESHIP
    return 42.0
  return 52.0

def naval_min_safe_depth(tier : int; configuredMinDepth : float) : float
  if tier <= NAVAL_TIER_BOAT
    return min(2.0, max(0.5, configuredMinDepth))
  if tier == NAVAL_TIER_DESTROYER
    return max(3.0, configuredMinDepth * 0.8)
  return max(4.0, configuredMinDepth)

def naval_arrival_radius(tier : int; capitalRadius : float; smallRadius : float) : float
  if tier >= NAVAL_TIER_CRUISER_AA
    return max(150.0, capitalRadius)
  return max(80.0, smallRadius)

def naval_gunnery_hold_range(tier : int) : float
  if tier >= NAVAL_TIER_BATTLESHIP
    return 11500.0
  if tier >= NAVAL_TIER_CRUISER_AA
    return 8000.0
  if tier == NAVAL_TIER_DESTROYER
    return 5500.0
  return 2200.0

def naval_select_objective_index(tier : int;
                                 slot : int;
                                 team : int;
                                 shipPos : float3;
                                 capCount : int;
                                 capPos0 : float3;
                                 capPos1 : float3;
                                 capPos2 : float3;
                                 owner0 : int;
                                 owner1 : int;
                                 owner2 : int;
                                 assigned0 : int;
                                 assigned1 : int;
                                 assigned2 : int;
                                 boatsPreferNearestCap : bool;
                                 destroyersSupportCaps : bool;
                                 capitalShipsPreferDeepWaterFlank : bool) : int
  if capCount <= 0
    return -1
  let count = clamp(capCount, 1, 3)
  let safeSlot = max(0, slot)
  var hasUncaptured = false
  for i in range(0, count)
    let owner = i == 0 ? owner0 : i == 1 ? owner1 : owner2
    if owner != team
      hasUncaptured = true

  var crowdPenalty = 600.0
  if tier <= NAVAL_TIER_BOAT && boatsPreferNearestCap
    crowdPenalty = 950.0
  elif tier == NAVAL_TIER_DESTROYER && destroyersSupportCaps
    crowdPenalty = 1400.0
  elif tier >= NAVAL_TIER_CRUISER_AA && capitalShipsPreferDeepWaterFlank
    crowdPenalty = 1800.0

  var bestIdx = 0
  var bestScore = FLT_MAX
  for i in range(0, count)
    let owner = i == 0 ? owner0 : i == 1 ? owner1 : owner2
    if hasUncaptured && owner == team
      continue
    let pos = i == 0 ? capPos0 : i == 1 ? capPos1 : capPos2
    let assigned = i == 0 ? assigned0 : i == 1 ? assigned1 : assigned2
    let dx = pos.x - shipPos.x
    let dz = pos.z - shipPos.z
    let dist = sqrt(dx * dx + dz * dz)
    var score = dist + float(assigned) * crowdPenalty
    if tier == NAVAL_TIER_DESTROYER && destroyersSupportCaps && i == (safeSlot % count)
      score -= 250.0
    elif tier >= NAVAL_TIER_CRUISER_AA && capitalShipsPreferDeepWaterFlank && i == ((safeSlot + 1) % count)
      score -= 200.0
    if score < bestScore
      bestScore = score
      bestIdx = i
  return bestIdx

def naval_stuck_evaluate(curPos : float3;
                         progressOrigin : float3;
                         progressTime : float;
                         dt : float;
                         windowSec : float;
                         minMoveMeters : float) : NavalStuckCheck
  var out = NavalStuckCheck()
  let window = max(5.0, windowSec)
  let nextT = progressTime + max(0.0, dt)
  if nextT < window
    out.nextTime = nextT
    return out
  let dx = curPos.x - progressOrigin.x
  let dz = curPos.z - progressOrigin.z
  let minMove = max(1.0, minMoveMeters)
  out.triggered = (dx * dx + dz * dz) < (minMove * minMove)
  out.resetOrigin = true
  out.nextTime = 0.0
  return out

def naval_evaluate_stall(curPos : float3;
                         progressOrigin : float3;
                         progressTime : float;
                         dt : float;
                         terrainWindowSec : float;
                         deepWindowSec : float;
                         minMoveMeters : float;
                         minSurroundingDepth : float;
                         deepThreshold : float;
                         hasActiveGoal : bool;
                         distToGoal : float;
                         arrivalRadius : float;
                         speedMps : float;
                         terrainBlocked : bool;
                         isRepairing : bool;
                         inDeepCombat : bool;
                         consecutiveStucks : int) : NavalStallDecision
  var out = NavalStallDecision()
  let nearShallow = minSurroundingDepth < max(6.0, deepThreshold)
  let nearTerrain = nearShallow || terrainBlocked
  if !nearTerrain && !hasActiveGoal
    out.resetOrigin = true
    out.nextTime = 0.0
    return out
  if !nearTerrain && distToGoal >= 0.0 && distToGoal <= arrivalRadius
    out.resetOrigin = true
    out.nextTime = 0.0
    return out
  if !nearTerrain && inDeepCombat
    out.resetOrigin = true
    out.nextTime = 0.0
    return out
  if !nearTerrain && isRepairing
    out.nextTime = progressTime
    return out

  let window = nearTerrain ? max(8.0, terrainWindowSec) : max(45.0, deepWindowSec)
  let stepDt = (!nearTerrain && speedMps >= 0.8) ? max(0.0, dt) * 0.25 : max(0.0, dt)
  let nextT = progressTime + stepDt
  if nextT < window
    out.nextTime = nextT
    return out

  let dx = curPos.x - progressOrigin.x
  let dz = curPos.z - progressOrigin.z
  let minMove = max(1.0, minMoveMeters)
  out.resetOrigin = true
  out.nextTime = 0.0
  if (dx * dx + dz * dz) >= (minMove * minMove)
    return out
  if !nearTerrain && speedMps >= 0.8
    return out

  let streak = float(max(0, consecutiveStucks))
  if nearTerrain
    out.kind = NAVAL_STUCK_TERRAIN
    out.cooldownSec = clamp(15.0 + streak * 13.0, 15.0, 60.0)
    out.evadeDist = 180.0
    out.evadeDuration = 7.0
  else
    out.kind = NAVAL_STUCK_DEEP_STALL
    out.cooldownSec = clamp(45.0 + streak * 15.0, 45.0, 75.0)
    out.evadeDist = 220.0
    out.evadeDuration = 6.0
  return out

def naval_choose_unstuck_direction(fwd : float3;
                                   depthL60 : float;
                                   depthR60 : float;
                                   depthL120 : float;
                                   depthR120 : float;
                                   depthBack : float;
                                   preferredSide : float;
                                   isDeepStall : bool) : float3
  var baseFwd = float3(fwd.x, 0.0, fwd.z)
  let fwdLenSq = baseFwd.x * baseFwd.x + baseFwd.z * baseFwd.z
  if fwdLenSq < 0.0001
    baseFwd = float3(1.0, 0.0, 0.0)
  else
    let invLen = 1.0 / sqrt(fwdLenSq)
    baseFwd = float3(baseFwd.x * invLen, 0.0, baseFwd.z * invLen)

  let sideSign = preferredSide >= 0.0 ? 1.0 : -1.0
  var angle = 1.047198 * sideSign
  if isDeepStall
    if depthL60 > depthR60 + 1.0
      angle = 1.047198
    elif depthR60 > depthL60 + 1.0
      angle = -1.047198
  else
    var bestAngle = 2.094395 * sideSign
    var bestScore = sideSign >= 0.0 ? depthL120 : depthR120
    let cL60 = depthL60 - 0.5
    let cR60 = depthR60 - 0.5
    let cL120 = depthL120 + 0.5
    let cR120 = depthR120 + 0.5
    let cBack = depthBack - 0.25
    if cL120 > bestScore
      bestScore = cL120
      bestAngle = 2.094395
    if cR120 > bestScore
      bestScore = cR120
      bestAngle = -2.094395
    if cL60 > bestScore
      bestScore = cL60
      bestAngle = 1.047198
    if cR60 > bestScore
      bestScore = cR60
      bestAngle = -1.047198
    if cBack > bestScore
      bestAngle = 3.141593
    angle = bestAngle

  let c = cos(angle)
  let s = sin(angle)
  return float3(baseFwd.x * c - baseFwd.z * s, 0.0, baseFwd.z * c + baseFwd.x * s)

def naval_choose_evade_direction(fwd : float3;
                                 depthCenter : float;
                                 depthLeft : float;
                                 depthRight : float;
                                 minSafeDepth : float;
                                 preferredSide : float) : NavalShallowDecision
  var out = NavalShallowDecision()
  var baseFwd = float3(fwd.x, 0.0, fwd.z)
  let fwdLenSq = baseFwd.x * baseFwd.x + baseFwd.z * baseFwd.z
  if fwdLenSq < 0.0001
    baseFwd = float3(1.0, 0.0, 0.0)
  else
    let invLen = 1.0 / sqrt(fwdLenSq)
    baseFwd = float3(baseFwd.x * invLen, 0.0, baseFwd.z * invLen)
  out.dir = baseFwd

  if depthCenter >= minSafeDepth
    out.needEvade = false
    return out

  out.needEvade = true
  let sideSign = preferredSide >= 0.0 ? 1.0 : -1.0
  var angle = 0.785398 * sideSign
  if depthLeft < minSafeDepth && depthRight < minSafeDepth
    // Dead-end cove or wide island directly ahead: turn sharply toward the deeper flank.
    let deeperSign = depthLeft > depthRight + 0.5 ? 1.0 : depthRight > depthLeft + 0.5 ? -1.0 : sideSign
    angle = 2.356194 * deeperSign
  elif depthLeft > depthRight + 0.5
    angle = 0.785398
  elif depthRight > depthLeft + 0.5
    angle = -0.785398

  let c = cos(angle)
  let s = sin(angle)
  out.dir = float3(baseFwd.x * c - baseFwd.z * s, 0.0, baseFwd.z * c + baseFwd.x * s)
  return out

// Consume the first ready sample even if the player already moved. A later
// stop or reversal in the same life must never arm the action again.
def naval_player_spawn_should_boost(speedMps : float) : bool
  return speedMps >= 0.0 && speedMps < 1.5

// Weights are gameplay preferences. The mission score, damage and rewards are untouched.
def naval_decayed_threat(points : float; elapsed : float) : float
  return max(0.0, points) * clamp(1.0 - max(0.0, elapsed) / 28.0, 0.0, 1.0)

def naval_hit_threat(previous : float; damage : float) : float
  return min(180.0, previous + 24.0 + min(36.0, max(0.0, damage)))

def naval_target_score(tierDiff : int; bias : int; crossAggro : bool; focus : int;
                       player : bool; rangeRatio : float; visible : bool;
                       impaired : bool; locked : bool; threat : float) : float
  var score = 32.0 * (1.0 - min(rangeRatio, 2.0))
  if !visible
    score -= 130.0
  if rangeRatio > 1.0
    score -= 55.0
  if bias > 0
    score += float(bias) * (tierDiff == 0 ? 24.0 : tierDiff == 1 ? 10.0 : 0.0)
  if crossAggro && tierDiff >= 2
    score -= player && focus == 3 ? 8.0 : 54.0
  if player
    score += focus == 3 ? 88.0 : tierDiff > 1 ? 0.0 : focus == 2 ? 42.0 : focus == 1 ? 9.0 : 0.0
  if impaired
    score += 9.0
  if locked
    score += 12.0
  return score + (crossAggro ? threat : 0.0)

def naval_keep_lock(currentLegal : bool; sinceSwitch : float; newThreat : float) : bool
  return currentLegal && sinceSwitch < 5.0 && newThreat < 76.0

def naval_attract_player(isPlayer : bool; visible : bool; focus : int; tierDiff : int) : bool
  return isPlayer && visible && (focus == 3 || (focus == 2 && tierDiff <= 1))
