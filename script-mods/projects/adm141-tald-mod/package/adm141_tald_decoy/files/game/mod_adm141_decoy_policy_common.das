module mod_adm141_decoy_policy_common shared

require math


def public adm141_can_spawn(activeCount : int; maxActive : int; now : float; lastSpawnAt : float; cooldown : float) : bool
  if maxActive <= 0 || activeCount >= maxActive
    return false
  if lastSpawnAt >= 0.0 && now - lastSpawnAt < max(0.0, cooldown)
    return false
  return true


def public adm141_resolve_atgm_variant(loadoutMask : int; modeOverride : int; defaultVariant : int; requireLoadout : bool) : int
  if modeOverride == 0 || modeOverride == 1
    return modeOverride
  if loadoutMask == 1
    return 0
  if loadoutMask == 2
    return 1
  if loadoutMask == 3
    return defaultVariant == 0 ? 0 : 1
  if requireLoadout
    return -1
  return defaultVariant == 0 ? 0 : 1


def public adm141_compute_spawn_pos(pos : float3; fwd : float3; up : float3; fwdOffset : float; downOffset : float) : float3
  let fwdLenSq = dot(fwd, fwd)
  let dir = fwdLenSq > 1.0e-4 ? fwd / sqrt(fwdLenSq) : float3(1.0, 0.0, 0.0)
  let upLenSq = dot(up, up)
  let upVec = upLenSq > 1.0e-4 ? up / sqrt(upLenSq) : float3(0.0, 1.0, 0.0)
  return pos + dir * fwdOffset - upVec * downOffset


def public adm141_compute_cruise_dest(pos : float3; heading : float3; decoyKind : int; speedMps : float; forwardDist : float;
                                      glideDescent : float; cruiseAlt : float; aglFloor : float; groundY : float) : float3
  let horiz = float3(heading.x, 0.0, heading.z)
  let hLen = length(horiz)
  let dir = hLen > 1.0e-4 ? horiz / hLen : float3(1.0, 0.0, 0.0)
  let safeFloor = (groundY > -50000.0 ? groundY : 0.0) + max(50.0, aglFloor)
  if decoyKind == 0
    // ADM-141A TALD: steady -4.5 deg glide slope over a bounded lookahead segment.
    let safeSpeed = max(80.0, speedMps)
    let segDist = min(max(1000.0, forwardDist), max(2500.0, safeSpeed * 18.0))
    let drop = max(0.0, glideDescent) * (segDist / safeSpeed)
    let targetAlt = max(safeFloor, pos.y - drop)
    return float3(pos.x + dir.x * segDist, targetAlt, pos.z + dir.z * segDist)
  let steadyAlt = cruiseAlt > -50000.0 ? cruiseAlt : pos.y
  let targetAlt = max(safeFloor, steadyAlt)
  return float3(pos.x + dir.x * forwardDist, targetAlt, pos.z + dir.z * forwardDist)


def public adm141_should_expire(age : float; maxLife : float; agl : float; minAliveAgl : float) : bool
  if maxLife > 0.0 && age >= maxLife
    return true
  if age > 3.0 && agl >= -5000.0 && agl < minAliveAgl
    return true
  return false
