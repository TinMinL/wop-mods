options indenting = 2
require math
require strings
require daslib/strings_boost

// @policy

struct Unit
  pos : float3
  isAlive : bool = true
  isHumanPlayer : bool
  delayed : bool
  ship : bool = true
  impaired : bool
  life : int

struct UnitRef
  unit : Unit?

struct EventUnitDamage
  offender : DamageSource
  damage : float

struct DamageSource
  eid : uint

struct UpdateStageInfoAct
  dt : float

var fixtureTime = 10.0
var selfUnit = Unit()
var rival = Unit()
var player = Unit()
var calls = 0
var recordedTarget = ""
var attracted = false
var randomFire = false
var blocked = false
var friendlyHit = false
var offCombat = 0.0
let ETF_LMESH = 1
let ETF_HEIGHTMAP = 2

def wtoffline_naval_app_time() : float
  return fixtureTime

def wtoffline_naval_is_delayed_unit(u : Unit?) : bool
  return u.delayed

def wtoffline_naval_is_human_unit(u : Unit?) : bool
  return u.isHumanPlayer

def wtoffline_naval_is_ship_unit(u : Unit?) : bool
  return u.ship

def wtoffline_naval_unit_uid(u : Unit?; id : uint) : int
  return u.life

def as_ship(u : Unit const?) : Unit const?
  return u

def wtoffline_naval_ship_incapacitated(u : Unit const?) : bool
  return u.impaired

def rayhit_normalized(eye, dir : float3; dist : float; mask, ignore : int) : bool
  return blocked && dir.z > 0.0

def wtoffline_naval_issue_attack(actor, target : string; attract, random : bool)
  assert(actor == "enemy_1")
  recordedTarget = target
  attracted = attract
  randomFire = random
  calls++

def candidates(callback : block<(id : uint; side : int; u : UnitRef; name : string; actor : string; tier : int):void>)
  unsafe
    invoke(callback, 2u, 1, UnitRef(unit=addr(rival)), "ally_1_0", "ally_1", 5)
    invoke(callback, 3u, 1, UnitRef(unit=addr(player)), "player_0", "", 1)

def offender(id : uint; callback : block<(side : int; enabled : bool; var clock : float&):void>)
  invoke(callback, friendlyHit ? 2 : 1, false, offCombat)

// @systems

var attacker = -1
var threat = 0.0
var hitAt = -1000.0
var lastCombat = -1000.0
var think = 0.0
var lockId = -2
var switched = -1000.0
var life = -1

def step(dt : float; focus : int = 1; bias : int = 1; crossAggro : bool = true; enabled : bool = true)
  fixtureTime += dt
  unsafe
    wtoffline_naval_target_es(UpdateStageInfoAct(dt=dt), 1u, 2, UnitRef(unit=addr(selfUnit)), "enemy_1", true,
      enabled, 5, bias, crossAggro, focus, attacker, threat, hitAt, think, lockId, switched, life)

def hit(damage : float)
  wtoffline_naval_combat_es(EventUnitDamage(offender=DamageSource(eid=3u), damage=damage), 1u, 2, true, 1,
    attacker, threat, hitAt, think, true, lastCombat)

[export]
def main()
  let same = naval_target_score(0,1,true,1,false,0.5,true,false,false,0.0)
  let near = naval_target_score(1,1,true,1,false,0.5,true,false,false,0.0)
  let far = naval_target_score(3,1,true,1,false,0.5,true,false,false,0.0)
  assert(same > near && near > far)
  assert(naval_target_score(0,2,true,1,false,0.5,true,false,false,0.0) > same)
  assert(naval_target_score(3,0,false,0,false,0.5,true,false,false,120.0) == naval_target_score(0,0,false,0,false,0.5,true,false,false,0.0))
  assert(naval_target_score(0,1,true,1,false,1.5,true,false,false,0.0) < same)
  assert(naval_target_score(0,1,true,1,false,0.5,false,false,false,0.0) < far)
  assert(naval_target_score(0,1,true,1,false,0.5,true,true,false,0.0) > same)
  assert(naval_target_score(0,1,true,1,false,0.5,true,false,true,0.0) > same)
  var previous = -1.0
  for f in range(4)
    let score = naval_target_score(0,1,true,f,true,0.5,true,false,false,0.0)
    assert(score > previous)
    assert(naval_attract_player(true,true,f,0) == (f >= 2))
    assert(!naval_attract_player(false,true,f,0) && !naval_attract_player(true,false,f,0))
    previous = score
  assert(naval_decayed_threat(100.0,14.0)==50.0 && naval_decayed_threat(100.0,28.0)==0.0)
  assert(naval_hit_threat(170.0,100.0)==180.0)
  assert(naval_keep_lock(true,4.99,0.0) && !naval_keep_lock(true,5.0,0.0))
  assert(!naval_keep_lock(false,0.1,0.0) && !naval_keep_lock(true,1.0,80.0))

  rival.pos = float3(1000.0,0.0,0.0)
  player.pos = float3(0.0,0.0,1000.0)
  player.isHumanPlayer = true
  step(0.1)
  assert(recordedTarget == "ally_1" && calls == 1 && !randomFire)
  step(1.0)
  assert(calls == 1)
  friendlyHit = true
  hit(100.0)
  assert(attacker == -1)
  friendlyHit = false
  hit(40.0)
  hit(40.0)
  step(0.1)
  assert(recordedTarget == "player" && calls == 2 && !attracted)
  step(30.0)
  assert(recordedTarget == "ally_1" && calls == 3)
  step(5.1,3)
  assert(recordedTarget == "player" && attracted)
  blocked = true
  step(5.1,3)
  assert(recordedTarget == "ally_1")
  rival.isAlive = false
  player.delayed = true
  step(5.1,3)
  assert(recordedTarget == "bot_air_targets_ally" && randomFire)
  let lastCalls = calls
  step(5.1,3)
  assert(calls == lastCalls)
  player.delayed = false
  step(5.1,3)
  assert(recordedTarget == "player" && !attracted)
  step(0.1,1,-1)
  assert(randomFire && recordedTarget == "bot_air_targets_ally")
  let disabledCalls = calls
  step(5.1,1,-1)
  step(5.1,1,1,true,false)
  assert(calls == disabledCalls)
  step(0.1)
  assert(calls == disabledCalls + 1)
  print("NAVAL_TARGET_VM_OK\\n")
