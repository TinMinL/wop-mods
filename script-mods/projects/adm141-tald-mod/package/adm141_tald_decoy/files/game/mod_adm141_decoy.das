require ecs
require math
require math.base
require strings
require daslib/strings_boost
require app
require Unit
require MPlayer
require Plane
require FlightModelWrap
require Weapon
require Mission
require DagorDataBlock
require DagorMath
require Dacoll
require CollisionTraces
require %game.utils.utils_common
require %appGame.es.offline_air_inventory_common
require %appGame.es.mod_adm141_decoy_policy_common


def private wtoffline_adm141_ground_y(point : float3) : float
  let origin = point + float3(0.0, 12000.0, 0.0)
  var depth = 25000.0
  if !tracedown_normalized(origin, depth, ETF_LMESH | ETF_HEIGHTMAP)
    return -100000.0
  return origin.y - depth


def private wtoffline_adm141_is_known_carrier(className : string) : bool
  return find(className, "fa_18c_late") != -1 || find(className, "f_14b") != -1


def private wtoffline_adm141_scan_blk_for_adm141(blk : DataBlock const?; var mask : int&)
  if blk == null
    return
  datablock_for_each_block(*blk, "Weapon") <| $(weaponBlk)
    let path = datablock_getStr(weaponBlk, "blk", "")
    if find(path, "adm_141a") != -1
      mask |= 1
    if find(path, "adm_141c") != -1
      mask |= 2


def private wtoffline_adm141_detect_loadout(unit : Unit const?) : int
  if unit == null || unit.modBlk == null
    return 0
  var mask = 0
  let commonBlk = *unit.modBlk |> datablock_get_block_by_name("commonWeapons")
  wtoffline_adm141_scan_blk_for_adm141(commonBlk, mask)
  wtoffline_adm141_scan_blk_for_adm141(unit.modBlk, mask)
  return mask


def private wtoffline_adm141_count_active() : int
  var count = 0
  query() <| $ [es] (wtoffline_adm141_decoy__active : bool; unit__ref : UnitRef)
    if wtoffline_adm141_decoy__active && unit__ref.unit != null && unit__ref.unit.isAlive
      count += 1
  return count


def private wtoffline_adm141_clear_all() : int
  var cleared = 0
  query() <| $ [es] (eid : EntityId; wtoffline_adm141_decoy__active : bool)
    if wtoffline_adm141_decoy__active
      destroyEntity(eid)
      cleared += 1
  return cleared


def private wtoffline_adm141_spawn_decoy(player : Unit const?;
                                         decoyKind : int;
                                         seq : int;
                                         className : string;
                                         targetSpeedMps : float;
                                         maxLifeSec : float;
                                         glideDescent : float;
                                         aglFloor : float;
                                         forwardDist : float;
                                         fwdOffset : float;
                                         downOffset : float;
                                         loadoutMask : int;
                                         diagEnabled : bool;
                                         now : float) : EntityId
  if player == null
    return INVALID_ENTITY_ID
  let srcTm = player.unitTm
  let fwd = srcTm[0]
  let up = srcTm[1]
  let spawnPos = adm141_compute_spawn_pos(player.pos, fwd, up, fwdOffset, downOffset)
  let groundY = wtoffline_adm141_ground_y(spawnPos)
  let cruiseAlt = max(spawnPos.y, (groundY > -50000.0 ? groundY : 0.0) + max(50.0, aglFloor))
  var horiz = float3(fwd.x, 0.0, fwd.z)
  if length_sq(horiz) <= 1.0e-4
    horiz = float3(1.0, 0.0, 0.0)
  else
    horiz = normalize(horiz)
  var tm = IDENT_TM
  tm[1] = float3(0.0, 1.0, 0.0)
  tm[2] = normalize(cross(horiz, tm[1]))
  tm[0] = normalize(cross(tm[1], tm[2]))
  tm[3] = spawnPos

  let actorName = "adm141_decoy_{seq}"
  let resolvedClass = !empty(className) ? className : (decoyKind == 1 ? "mod_adm141_decoy_c" : "mod_adm141_decoy_a")
  let launchSpeed = clamp(max(length(player.vel), targetSpeedMps), 175.0, 320.0)
  let initVel = decoyKind == 0 ? normalize(horiz + float3(0.0, -0.078, 0.0)) * launchSpeed : horiz * launchSpeed
  let eid = createEntity("aircraft+unit_init_params+wtoffline_adm141_decoy") <| $(init)
    init |> set("unit__className", resolvedClass)
    init |> set("unit__missionName", actorName)
    init |> set("setting__name", actorName)
    init |> set("unit__ownsUnitId", true)
    init |> set("team", int(player.army))
    init |> set("transform", tm)
    init |> set("setting__isDelayed", false)
    init |> set("setting__applyAllMods", true)
    init |> set("setting__aiEnabled", true)
    init |> set("setting__ignoreCollisions", false)
    init |> set("setting__targetableByAi", true)
    init |> set("setting__attack_type", "dont_aim")
    init |> set("setting__speed", launchSpeed)
    init |> set("on_death_substract_team_tickets_num", 0)
    init |> set("wtoffline_adm141_decoy__active", true)
    init |> set("wtoffline_adm141_decoy__variant", decoyKind)
    init |> set("wtoffline_adm141_decoy__owner", player.eid)
    init |> set("wtoffline_adm141_decoy__heading", horiz)
    init |> set("wtoffline_adm141_decoy__initVel", initVel)
    init |> set("wtoffline_adm141_decoy__velApplied", false)
    init |> set("wtoffline_adm141_decoy__targetSpeedMps", targetSpeedMps)
    init |> set("wtoffline_adm141_decoy__maxLifeSec", maxLifeSec)
    init |> set("wtoffline_adm141_decoy__glideDescentMps", glideDescent)
    init |> set("wtoffline_adm141_decoy__cruiseAltM", cruiseAlt)
    init |> set("wtoffline_adm141_decoy__aglFloorM", aglFloor)
    init |> set("wtoffline_adm141_decoy__forwardDistM", forwardDist)
    init |> set("wtoffline_adm141_decoy__bornAt", now)
    init |> set("wtoffline_adm141_decoy__lastNavAt", -100.0)
    init |> set("wtoffline_adm141_decoy__behInitialized", false)
  if diagEnabled && eid != INVALID_ENTITY_ID
    print("WTOFFLINE adm141 spawn actor={actorName} variant={decoyKind} class={resolvedClass} loadoutMask={loadoutMask} pos={spawnPos} speed={launchSpeed}\n")
  return eid


[es(tag=server, on_appear)]
def wtoffline_adm141_decoy_init_vel_es(evt : Event;
                                       wtoffline_adm141_decoy__active : bool;
                                       wtoffline_adm141_decoy__initVel : float3;
                                       var wtoffline_adm141_decoy__velApplied : bool&;
                                       var plane_net_phys : PlaneActor)
  if wtoffline_adm141_decoy__active && length_sq(wtoffline_adm141_decoy__initVel) > 100.0
    plane_net_phys.phys |> flight_model_setVelocityRough(wtoffline_adm141_decoy__initVel)
    wtoffline_adm141_decoy__velApplied = true


[es(tag=server, no_order)]
def wtoffline_adm141_player_monitor_es(act : UpdateStageInfoAct;
                                       eid : EntityId;
                                       unit__ref : UnitRef;
                                       unit__className : string;
                                       wtoffline_adm141__modEnabled : bool;
                                       wtoffline_adm141__autoSpawn : bool;
                                       wtoffline_adm141__triggerBombs : bool;
                                       wtoffline_adm141__triggerAtgm : bool;
                                       wtoffline_adm141__restrictCarriers : bool;
                                       wtoffline_adm141__defaultAtgmVariant : int;
                                       wtoffline_adm141__requireLoadout : bool;
                                       wtoffline_adm141__modeOverride : int;
                                       wtoffline_adm141__classA : string;
                                       wtoffline_adm141__classC : string;
                                       wtoffline_adm141__speedA : float;
                                       wtoffline_adm141__speedC : float;
                                       wtoffline_adm141__glideDescentA : float;
                                       wtoffline_adm141__aglFloorM : float;
                                       wtoffline_adm141__forwardDistM : float;
                                       wtoffline_adm141__lifeA : float;
                                       wtoffline_adm141__lifeC : float;
                                       wtoffline_adm141__maxActive : int;
                                       wtoffline_adm141__cooldownSec : float;
                                       wtoffline_adm141__spawnFwdOffsetM : float;
                                       wtoffline_adm141__spawnDownOffsetM : float;
                                       wtoffline_adm141__manualReqSeq : int;
                                       wtoffline_adm141__manualVariant : int;
                                       wtoffline_adm141__clearReqSeq : int;
                                       wtoffline_adm141__diagEnabled : bool;
                                       var wtoffline_adm141__poll : float&;
                                       var wtoffline_adm141__lastBombAmmo : int&;
                                       var wtoffline_adm141__lastAtgmAmmo : int&;
                                       var wtoffline_adm141__lastSpawnAt : float&;
                                       var wtoffline_adm141__spawnSeq : int&;
                                       var wtoffline_adm141__manualDoneSeq : int&;
                                       var wtoffline_adm141__clearDoneSeq : int&;
                                       var wtoffline_adm141__activeCount : int&;
                                       var wtoffline_adm141__loadoutMask : int&)
  let unit = unit__ref.unit
  if unit == null || unit.isLoading || unit.isDelayed || !unit.isAlive || as_fmw(unit) == null
    return
  let human = player_get_local()
  let own = human != null ? getOwnedUnit(*human) : null
  if own == null || own.eid != unit.eid
    return
  wtoffline_adm141__poll -= act.dt
  if wtoffline_adm141__poll > 0.0
    return
  wtoffline_adm141__poll = 0.2

  if wtoffline_adm141__clearReqSeq != wtoffline_adm141__clearDoneSeq
    wtoffline_adm141__clearDoneSeq = wtoffline_adm141__clearReqSeq
    let cleared = wtoffline_adm141_clear_all()
    if wtoffline_adm141__diagEnabled
      print("WTOFFLINE adm141 cleared={cleared}\n")

  wtoffline_adm141__activeCount = wtoffline_adm141_count_active()
  wtoffline_adm141__loadoutMask = wtoffline_adm141_detect_loadout(unit)
  if !wtoffline_adm141__modEnabled
    wtoffline_adm141__lastBombAmmo = -1
    wtoffline_adm141__lastAtgmAmmo = -1
    return

  let now = float(get_app().usefulTotalTime)
  let bombAmmo = wtoffline_air_group_ammo(unit, WeaponTriggerGroups.TRIGGER_GROUP_BOMBS)
  let atgmAmmo = wtoffline_air_group_ammo(unit, WeaponTriggerGroups.TRIGGER_GROUP_ROCKETS_TERTIARY)

  var spawnVariant = -1
  var manualTrigger = false
  if wtoffline_adm141__manualReqSeq != wtoffline_adm141__manualDoneSeq
    wtoffline_adm141__manualDoneSeq = wtoffline_adm141__manualReqSeq
    spawnVariant = wtoffline_adm141__manualVariant == 1 ? 1 : 0
    manualTrigger = true

  let groundY = wtoffline_adm141_ground_y(unit.pos)
  let agl = groundY > -50000.0 ? unit.pos.y - groundY : 500.0
  let airborne = agl > 15.0 && length(unit.vel) > 45.0
  let carrierOk = !wtoffline_adm141__restrictCarriers || wtoffline_adm141_is_known_carrier(unit__className)

  if !manualTrigger && wtoffline_adm141__autoSpawn && airborne && carrierOk
    if wtoffline_adm141__triggerBombs && wtoffline_adm141__lastBombAmmo >= 0 && bombAmmo < wtoffline_adm141__lastBombAmmo
      spawnVariant = 0
    elif wtoffline_adm141__triggerAtgm && wtoffline_adm141__lastAtgmAmmo >= 0 && atgmAmmo < wtoffline_adm141__lastAtgmAmmo
      spawnVariant = adm141_resolve_atgm_variant(
        wtoffline_adm141__loadoutMask,
        wtoffline_adm141__modeOverride,
        wtoffline_adm141__defaultAtgmVariant,
        wtoffline_adm141__requireLoadout
      )

  wtoffline_adm141__lastBombAmmo = bombAmmo
  wtoffline_adm141__lastAtgmAmmo = atgmAmmo

  if spawnVariant >= 0
    let canSpawn = adm141_can_spawn(wtoffline_adm141__activeCount, wtoffline_adm141__maxActive, now,
                                    manualTrigger ? -100.0 : wtoffline_adm141__lastSpawnAt, wtoffline_adm141__cooldownSec)
    if canSpawn
      wtoffline_adm141__spawnSeq += 1
      wtoffline_adm141__lastSpawnAt = now
      let isC = spawnVariant == 1
      let spawned = wtoffline_adm141_spawn_decoy(
        unit,
        spawnVariant,
        wtoffline_adm141__spawnSeq,
        isC ? wtoffline_adm141__classC : wtoffline_adm141__classA,
        isC ? wtoffline_adm141__speedC : wtoffline_adm141__speedA,
        isC ? wtoffline_adm141__lifeC : wtoffline_adm141__lifeA,
        wtoffline_adm141__glideDescentA,
        wtoffline_adm141__aglFloorM,
        wtoffline_adm141__forwardDistM,
        wtoffline_adm141__spawnFwdOffsetM,
        wtoffline_adm141__spawnDownOffsetM,
        wtoffline_adm141__loadoutMask,
        wtoffline_adm141__diagEnabled,
        now
      )
      if spawned != INVALID_ENTITY_ID
        wtoffline_adm141__activeCount += 1


[es(tag=server, no_order)]
def wtoffline_adm141_decoy_tick_es(act : UpdateStageInfoAct;
                                   eid : EntityId;
                                   var unit__ref : UnitRef&;
                                   unit__missionName : string;
                                   wtoffline_adm141_decoy__active : bool;
                                   wtoffline_adm141_decoy__variant : int;
                                   wtoffline_adm141_decoy__heading : float3;
                                   wtoffline_adm141_decoy__initVel : float3;
                                   wtoffline_adm141_decoy__targetSpeedMps : float;
                                   wtoffline_adm141_decoy__maxLifeSec : float;
                                   wtoffline_adm141_decoy__glideDescentMps : float;
                                   wtoffline_adm141_decoy__cruiseAltM : float;
                                   wtoffline_adm141_decoy__aglFloorM : float;
                                   wtoffline_adm141_decoy__forwardDistM : float;
                                   wtoffline_adm141_decoy__bornAt : float;
                                   var wtoffline_adm141_decoy__velApplied : bool&;
                                   var wtoffline_adm141_decoy__poll : float&;
                                   var wtoffline_adm141_decoy__lastNavAt : float&;
                                   var wtoffline_adm141_decoy__behInitialized : bool&)
  if !wtoffline_adm141_decoy__active
    return
  wtoffline_adm141_decoy__poll -= act.dt
  if wtoffline_adm141_decoy__poll > 0.0
    return
  wtoffline_adm141_decoy__poll = 0.25

  let decoy = unit__ref.unit
  if decoy == null || decoy.isLoading || decoy.isDelayed
    return

  let now = float(get_app().usefulTotalTime)
  let age = max(0.0, now - wtoffline_adm141_decoy__bornAt)
  if !decoy.isAlive
    if age > 2.0
      print("WTOFFLINE adm141 decoy destroyed actor={unit__missionName} age={age}\n")
      destroyEntity(eid)
    return

  let groundY = wtoffline_adm141_ground_y(decoy.pos)
  let agl = groundY > -50000.0 ? decoy.pos.y - groundY : 500.0
  if adm141_should_expire(age, wtoffline_adm141_decoy__maxLifeSec, agl, 25.0)
    print("WTOFFLINE adm141 decoy expired actor={unit__missionName} age={age} agl={agl}\n")
    destroyEntity(eid)
    return

  if !wtoffline_adm141_decoy__behInitialized
    wtoffline_adm141_decoy__behInitialized = true
    if (!wtoffline_adm141_decoy__velApplied || length(decoy.vel) < 60.0) && length_sq(wtoffline_adm141_decoy__initVel) > 100.0
      query(eid) <| $ [es] (var plane_net_phys : PlaneActor)
        plane_net_phys.phys |> flight_model_setVelocityRough(wtoffline_adm141_decoy__initVel)
        wtoffline_adm141_decoy__velApplied = true
    print("WTOFFLINE adm141 decoy alive actor={unit__missionName} variant={wtoffline_adm141_decoy__variant} pos={decoy.pos} speed={length(decoy.vel)} agl={agl}\n")
    using() <| $(var beh : DataBlock)
      add(beh, "objects", unit__missionName)
      add(beh, "name", "offlineAdm141Decoy")
      call_mission_action("unitLoadBehTree", beh)
    using() <| $(var props : DataBlock)
      add(props, "object", unit__missionName)
      add(props, "attack_type", "dont_aim")
      add(props, "useSearchRadar", false)
      add(props, "isImmortal", false)
      call_mission_action("unitSetProperties", props)

  if now - wtoffline_adm141_decoy__lastNavAt >= 1.5
    wtoffline_adm141_decoy__lastNavAt = now
    let dest = adm141_compute_cruise_dest(
      decoy.pos,
      wtoffline_adm141_decoy__heading,
      wtoffline_adm141_decoy__variant,
      wtoffline_adm141_decoy__targetSpeedMps,
      wtoffline_adm141_decoy__forwardDistM,
      wtoffline_adm141_decoy__glideDescentMps,
      wtoffline_adm141_decoy__cruiseAltM,
      wtoffline_adm141_decoy__aglFloorM,
      groundY
    )
    using() <| $(var moveBlk : DataBlock)
      add(moveBlk, "object", unit__missionName)
      add(moveBlk, "target", "battle_center")
      add(moveBlk, "follow_target", false)
      add(moveBlk, "shouldKeepFormation", false)
      add(moveBlk, "afterburner", false)
      add(moveBlk, "speed", wtoffline_adm141_decoy__targetSpeedMps * 3.6)
      add(moveBlk, "tas", true)
      add(moveBlk, "altRange", float2(dest.y, dest.y + 80.0))
      call_mission_action("unitMoveTo", moveBlk)
    var nav = decoy.unitTm
    nav[3] = dest
    set_destination_way_point(unit__ref.unit, "MOVE_TO", nav, wtoffline_adm141_decoy__targetSpeedMps)
