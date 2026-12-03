import "%sqstd/ecs.nut" as ecs
import "DataBlock" as DataBlock
from "dagor.math" import Point3
from "dagor.system" import get_arg_value_by_name
from "mission" import get_mission_time
from "chat" import CHAT_MODE_SQUAD
from "%sqstd/json.nut" import loadJson
from "%globalScripts/logs.nut" import log
from "math" import floor, sqrt, max, min

function safeRequire(path) {
  try {
    return require(path)
  }
  catch (err) {
    return null
  }
}

let difficultySettings = require("%scripts/offline/mod_naval_settings.nut")
let profile = require("%scripts/offline/profile.nut")

const TIER_BOAT = 1
const TIER_DESTROYER = 2
const TIER_CRUISER_AA = 3
const TIER_CRUISER = 4
const TIER_BATTLESHIP = 5

let DEFAULT_CFG = {
  enabled = true
  useShipBotBehTree = true
  behTreeName = "offlineShipBot"
  fixRespawnOrders = true
  enableAutoDamageControl = true
  damageControlPolicy = {
    priorityOrder = ["unwatering", "extinguish", "repair"]
    avoidTriplePenaltyOverlap = true
    checkIntervalSec = 1.0
  }
  classRoleSplit = {
    boatsPreferNearestCap = true
    destroyersSupportCaps = true
    capitalShipsPreferDeepWaterFlank = true
    aaCruisersKeepAirDefense = true
  }
  ammoPolicy = {
    enabled = true
    battleshipPrimary = "ap_first"
    cruiserPrimary = "ap_or_sap"
    aaCruiserPrimary = "sap_or_he_vt"
    destroyerPrimary = "sap_or_he"
    boatPrimary = "he_or_aphe"
    secondaryMode = "sap_or_he_vt"
    aaBeltMode = "he_or_universal"
  }
  navigationSafety = {
    stuckWindowSec = 20.0
    deepWaterStuckWindowSec = 60.0
    combatHoldSec = 35.0
    deepWaterThresholdMeters = 20.0
    stuckMinMoveMeters = 25.0
    capitalArrivalRadiusMeters = 450.0
    smallArrivalRadiusMeters = 220.0
    shallowProbeLookAheadMeters = 250.0
    minSafeWaterDepthMeters = 5.0
    fleetColumnFormation = true
  }
  mixedRoster = {
    enabled = true
    applyToRespawns = true
    keepSameCountry = true
    ignoreBattleRatingLimit = true
    matchBattleRatingBand = false
    respectBoatOnlySpawn = false
    ratios = {
      boat = 0.30
      destroyer = 0.15
      cruiser = 0.17
      battleship = 0.38
    }
  }
  diagnostics = {
    inGameChatReport = false
    minReportIntervalSec = 6.0
    reportRoster = true
    reportDamageControl = true
    reportNavigation = true
    reportRespawn = true
  }
}

let projectDir = get_arg_value_by_name("offlineProjectDir")
let diagState = {
  battleId = null
  lastChatAt = -100.0
  categoryAt = {}
  pendingRosterSummary = null
  byActor = {}
}

let catalogCache = {
  loaded = false
  units = {}
  byCountryBucket = {}
  byBucket = {}
}

let NAVAL_BUCKETS = ["boat", "destroyer", "cruiser", "battleship"]
let rosterState = {
  battleId = null
  planned = false
  config = null
  summaryText = ""
  announced = false
  playerSpawnBoost = false
  confirmedPlayerSpawn = null
  assigned = {}
  respawnTargets = {}
}

let navalAmmoCache = {}
let battleRules = { ally = difficultySettings.rules(null, "ally"), enemy = difficultySettings.rules(null, "enemy") }
let rulesFor = @(army) army == 1 ? battleRules.ally : battleRules.enemy
function readBattleConfig() {
  let loaded = projectDir != null ? difficultySettings.readConfig() : null
  return typeof loaded == "table" ? DEFAULT_CFG.__merge(loaded) : DEFAULT_CFG
}

function battleConfig(active = null) {
  let match = active ?? profile?.getProfile?()?.activeBattle
  if (rosterState.config != null && (match == null || rosterState.battleId == $"{match?.id ?? "offline"}"))
    return rosterState.config
  return readBattleConfig()
}

function isEnabled(active = null) {
  return battleConfig(active)?.enabled == true
}

function shootingRate(rules, tier) {
  let coverAir = tier == TIER_CRUISER_AA && (rosterState.config?.classRoleSplit.aaCruisersKeepAirDefense ?? true)
  return coverAir ? rules.rate + rules.rate * 0.15 * (1.0 - rules.rate) : rules.rate
}
let flankFor = @(rules, split, tier) (split?.capitalShipsPreferDeepWaterFlank ?? true)
  && (tier == TIER_BATTLESHIP || (rules.aggression >= 35 && rules.aggression < 90))

let navalUnits = ecs.SqQuery("wtoffline_naval_ai_configure", {
  comps_ro = [
    ["unit__missionName", ecs.TYPE_STRING],
    ["unit__className", ecs.TYPE_STRING],
    ["wtoffline_naval_ai__lastDcAction", ecs.TYPE_INT, -1],
    ["wtoffline_naval_ai__unstuckCount", ecs.TYPE_INT, 0],
    ["wtoffline_naval_ai__shallowCount", ecs.TYPE_INT, 0],
    ["wtoffline_naval_ai__lastGoal", ecs.TYPE_STRING, ""],
    ["wtoffline_naval_ai__treeLoaded", ecs.TYPE_BOOL, false]
  ],
  comps_rw = [
    ["wtoffline_naval_ai__targetBias", ecs.TYPE_INT],
    ["wtoffline_naval_ai__playerFocus", ecs.TYPE_INT],
    ["wtoffline_naval_ai__crossAggro", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__navigate", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__skill", ecs.TYPE_INT],
    ["wtoffline_naval_ai__crewSkillK", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__enabled", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__classTier", ecs.TYPE_INT],
    ["wtoffline_naval_ai__actor", ecs.TYPE_STRING],
    ["wtoffline_naval_ai__accuracy", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__rate", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__formationSlot", ecs.TYPE_INT],
    ["wtoffline_naval_ai__useShipBot", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__treeName", ecs.TYPE_STRING],
    ["wtoffline_naval_ai__fixRespawn", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__autoDamageControl", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__avoidTriplePenalty", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__dcInterval", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__dcOrder", ecs.TYPE_INT],
    ["wtoffline_naval_ai__stuckWindow", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__deepStuckWindow", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__combatHoldSec", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__deepThreshold", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__stuckMinMove", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__capitalArrival", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__smallArrival", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__lookAhead", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__minDepth", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__cruiseSpeedKmh", ecs.TYPE_FLOAT],
    ["wtoffline_naval_ai__boatsNearest", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__destroyersSupport", ecs.TYPE_BOOL],
    ["wtoffline_naval_ai__capitalsFlank", ecs.TYPE_BOOL]
  ]
})

let playerSpawnUnits = ecs.SqQuery("wtoffline_naval_player_spawn_config", {
  comps_ro = [["unit__missionName", ecs.TYPE_STRING], ["unit__className", ecs.TYPE_STRING]]
  comps_rw = [
    ["wtoffline_naval_player__battleKey", ecs.TYPE_INT],
    ["wtoffline_naval_player__spawnIndex", ecs.TYPE_INT],
    ["wtoffline_naval_player__targetKmh", ecs.TYPE_FLOAT]
  ]
})

function isNavalUnit(unitName) {
  let group = profile?.getUnitGroup?(unitName) ?? ""
  return group == "boats" || group == "ships"
}

function classifyTier(unitName) {
  let group = profile?.getUnitGroup?(unitName) ?? ""
  if (group == "boats")
    return TIER_BOAT
  let unitClass = profile?.getUnitClass?(unitName) ?? ""
  if (unitClass == "exp_destroyer")
    return TIER_DESTROYER
  let lower = unitName.tolower()
  if (lower.contains("_battleship_") || lower.contains("_battlecruiser_"))
    return TIER_BATTLESHIP
  if (lower.contains("atlanta") || lower.contains("dido") || lower.contains("scilla")
      || lower.contains("charybdis") || lower.contains("oakland") || lower.contains("juneau")
      || lower.contains("akizuki"))
    return TIER_CRUISER_AA
  return TIER_CRUISER
}

function tierShortLabel(tier) {
  if (tier == TIER_BOAT) return "快艇"
  if (tier == TIER_DESTROYER) return "驱逐"
  if (tier == TIER_CRUISER_AA) return "防空巡"
  if (tier == TIER_CRUISER) return "巡洋"
  if (tier == TIER_BATTLESHIP) return "主力"
  return "舰艇"
}

function cruiseSpeedKmh(tier) {
  if (tier == TIER_BOAT) return 68.0
  if (tier == TIER_DESTROYER) return 60.0
  if (tier == TIER_CRUISER_AA || tier == TIER_CRUISER) return 52.0
  if (tier == TIER_BATTLESHIP) return 42.0
  return 52.0
}

function classifyBulletTypes(types) {
  if (typeof types != "array" || types.len() == 0)
    return { category = "skip", heRatio = 0.0, apRatio = 0.0, skip = true }
  local n = 0
  local apCount = 0
  local sapCount = 0
  local heVtCount = 0
  local heCount = 0
  foreach (rawT in types) {
    if (typeof rawT != "string" || rawT == "")
      continue
    let t = rawT.tolower().split("@")[0]
    if (t.contains("smoke") || t.contains("torpedo") || t.contains("depth_charge")
        || t.contains("mine") || t.contains("rocket") || t.startswith("atgm")
        || t == "sam_tank" || t == "aam" || t.contains("flare") || t.contains("chaff"))
      return { category = "skip", heRatio = 0.0, apRatio = 0.0, skip = true }
    n++
    if (t.contains("radio_fuse") || t.contains("dist_fuse") || t.contains("_vt")) {
      heVtCount++
      heCount++
    }
    else if (t.contains("sap") || t == "common_tank" || t == "special_common_tank") {
      sapCount++
    }
    else if (t.startswith("aphe")) {
      apCount++
    }
    else if (t.startswith("ap")) {
      apCount++
    }
    else if (t.startswith("he_") || t == "he_tank" || t.contains("shrapnel")) {
      heCount++
    }
  }
  if (n == 0)
    return { category = "skip", heRatio = 0.0, apRatio = 0.0, skip = true }
  let heRatio = heCount.tofloat() / n.tofloat()
  let apRatio = apCount.tofloat() / n.tofloat()
  local category = "other"
  if (sapCount > 0 && sapCount >= apCount && sapCount >= heCount)
    category = "sap"
  else if (apCount > 0 && apCount >= heCount)
    category = "ap"
  else if (heVtCount > 0)
    category = "he_aa"
  else if (heCount > 0)
    category = "he"
  return { category = category, heRatio = heRatio, apRatio = apRatio, skip = false }
}

function scoreNavalShellCandidate(mode, category, heRatio, apRatio, penetration, filler, isBelt) {
  if (mode == "default")
    return 0.0
  let effectiveMode = isBelt && mode != "he_or_universal" ? "he_or_universal" : mode
  let tbPen = min(penetration, 1000.0) * 0.05
  let tbFil = min(filler, 500.0) * 0.05
  if (effectiveMode == "he_or_universal") {
    let mixBonus = (heRatio > 0.25 && apRatio > 0.20) ? 40.0 : 0.0
    return heRatio * 300.0 + mixBonus + min(filler, 50.0) * 5.0 + tbPen
  }
  local rank = 500.0
  if (effectiveMode == "ap_first") {
    rank = category == "ap" ? 5000.0 : category == "sap" ? 4000.0 : category == "he" ? 2000.0 : category == "he_aa" ? 1000.0 : 500.0
    return rank + tbPen * 2.0 + tbFil * 0.5
  }
  else if (effectiveMode == "ap_or_sap") {
    rank = category == "ap" ? 5000.0 : category == "sap" ? 4900.0 : category == "he" ? 2000.0 : category == "he_aa" ? 1000.0 : 500.0
    return rank + tbPen * 1.5 + tbFil
  }
  else if (effectiveMode == "sap_or_he_vt") {
    rank = category == "sap" ? 5000.0 : category == "he_aa" ? 4000.0 : category == "he" ? 3000.0 : category == "ap" ? 2000.0 : 500.0
    return rank + tbFil * 2.0 + tbPen * 0.5
  }
  else if (effectiveMode == "he_vt_first") {
    rank = category == "he_aa" ? 5000.0 : category == "sap" ? 4000.0 : category == "he" ? 3000.0 : category == "ap" ? 1000.0 : 500.0
    return rank + tbFil * 2.0 + tbPen * 0.5
  }
  else if (effectiveMode == "sap_or_he") {
    rank = category == "sap" ? 5000.0 : category == "he" ? 4000.0 : category == "he_aa" ? 2000.0 : category == "ap" ? 1000.0 : 500.0
    return rank + tbFil * 2.0 + tbPen * 0.5
  }
  else if (effectiveMode == "he_or_aphe") {
    rank = category == "he" ? 5000.0 : category == "sap" ? 4000.0 : (category == "ap" && filler > 0.01) ? 3000.0 : category == "ap" ? 2000.0 : category == "he_aa" ? 1000.0 : 500.0
    return rank + tbFil * 2.0 + tbPen * 0.5
  }
  return rank + tbFil + tbPen
}

function primaryAmmoModeForTier(tier, ammoCfg) {
  if (tier == TIER_BATTLESHIP)
    return ammoCfg?.battleshipPrimary ?? "ap_first"
  if (tier == TIER_CRUISER)
    return ammoCfg?.cruiserPrimary ?? "ap_or_sap"
  if (tier == TIER_CRUISER_AA)
    return ammoCfg?.aaCruiserPrimary ?? "sap_or_he_vt"
  if (tier == TIER_DESTROYER)
    return ammoCfg?.destroyerPrimary ?? "sap_or_he"
  return ammoCfg?.boatPrimary ?? "he_or_aphe"
}

function chooseNavalAmmo(unitName, tier, ammoCfg, useBasic) {
  let primaryMode = useBasic ? "he_or_aphe" : primaryAmmoModeForTier(tier, ammoCfg)
  let secondaryMode = useBasic ? "he_or_aphe" : (ammoCfg?.secondaryMode ?? "sap_or_he_vt")
  let aaBeltMode = ammoCfg?.aaBeltMode ?? "he_or_universal"
  let cacheKey = $"{unitName}:{tier}:{primaryMode}:{secondaryMode}:{aaBeltMode}"
  if (cacheKey in navalAmmoCache)
    return navalAmmoCache[cacheKey]

  let result = []
  try {
    let daLib = safeRequire("%scripts/dagui_library.nut")
    let bulletsInfo = safeRequire("%scripts/weaponry/bulletsInfo.nut")
    let unitCalc = safeRequire("unitCalculcation")
    let unit = daLib?.getAircraftByName?(unitName)
    if (unit == null || bulletsInfo == null)
      return result

    let guns = bulletsInfo?.getBulletsInfoForPrimaryGuns?(unit) ?? []
    let maxSlot = min(12, max(4, (bulletsInfo?.getLastFakeBulletsIndex?(unit) ?? 4).tointeger()))
    let seenWeapons = {}
    let slotEntries = []
    local maxCalMm = 0.0

    for (local slot = 0; slot < maxSlot; slot++) {
      let list = bulletsInfo.getBulletsList(unitName, slot, {
        needTexts = false,
        needCheckUnitPurchase = false,
        needOnlyAvailable = false,
        isForcedAvailable = true
      })
      if (list == null || (list?.duplicate ?? false) || (list?.values ?? []).len() == 0)
        continue
      let weaponName = bulletsInfo?.getWeaponBlkNameByGroupIdx?(unit, slot) ?? ""
      if (weaponName == "" || (weaponName in seenWeapons))
        continue
      seenWeapons[weaponName] <- true
      let rawCal = (list?.caliber ?? 0.0).tofloat()
      let calMm = rawCal > 2.0 ? rawCal : rawCal * 1000.0
      if (calMm > maxCalMm)
        maxCalMm = calMm
      slotEntries.append({ slot = slot, list = list, weaponName = weaponName, calMm = calMm })
    }

    foreach (entry in slotEntries) {
      let list = entry.list
      let isBelt = !(list?.isBulletBelt ?? true) ? false : ((entry.calMm > 0.0 && entry.calMm < 58.0) || list.isBulletBelt)
      let isPrimary = maxCalMm > 0.0 && entry.calMm >= maxCalMm * 0.92 && !isBelt
      let mode = isBelt ? aaBeltMode : isPrimary ? primaryMode : secondaryMode

      local bestSave = null
      local bestScore = -1.0e12
      local bestCat = "default"
      foreach (index, modification in list.values) {
        let setData = bulletsInfo.getBulletsSetData(unit, modification)
        if (setData == null || setData?.supportUnitName != null)
          continue
        let types = setData?.bullets ?? []
        let cls = classifyBulletTypes(types)
        if (cls.skip)
          continue

        local penetration = (setData?.cumulativeDamage ?? 0.0).tofloat()
        local filler = (setData?.explosiveMass ?? 0.0).tofloat()
        if (unitCalc?.calculate_tank_bullet_parameters != null) {
          try {
            let search = bulletsInfo.getBulletsSearchName(unit, modification)
            let isDefault = search != modification
            let weaponOrEff = isDefault ? setData?.weaponBlkName : bulletsInfo.getModificationBulletsEffect(search)
            if (weaponOrEff != null && weaponOrEff != "") {
              let parameters = unitCalc.calculate_tank_bullet_parameters(unitName, weaponOrEff, isDefault, false)
              foreach (bullet in parameters ?? []) {
                if (bullet == null)
                  continue
                let values = bullet?.armorPiercing ?? []
                let distances = bullet?.armorPiercingDist ?? []
                local distanceIndex = 0
                foreach (i, distance in distances)
                  if (distance <= 500)
                    distanceIndex = i
                let row = values?[distanceIndex]
                penetration = max(penetration, (row?[0] ?? row?["0"] ?? 0.0).tofloat())
                filler = max(filler, (bullet?.explosiveMass ?? 0.0).tofloat())
              }
            }
          }
          catch (_calcErr) {}
        }

        let sc = scoreNavalShellCandidate(mode, cls.category, cls.heRatio, cls.apRatio, penetration, filler, isBelt)
        if (sc > bestScore) {
          bestScore = sc
          bestSave = list.saveValues?[index] ?? ""
          bestCat = cls.category
        }
      }

      if (bestSave != null) {
        let gun = guns.findvalue(@(g) g?.weapName == entry.weaponName)
        let capTotal = ((gun?.total ?? 0) * max(1, (gun?.guns ?? 1).tointeger()) * max(1, (gun?.cartridgesPerStep ?? 1).tointeger())).tointeger()
        result.append({
          name = bestSave
          weapon = entry.weaponName
          count = capTotal > 0 ? max(1000, capTotal) : 10000
          role = isPrimary ? "primary" : isBelt ? "aa" : "secondary"
          cat = bestCat
        })
      }
    }
  }
  catch (err) {
    log($"WTOFFLINE naval ammo fallback unit={unitName}: {err}")
  }
  navalAmmoCache[cacheKey] <- result
  return result
}

function hashString31(text) {
  local h = 2166136261
  if (typeof text != "string")
    return 0
  foreach (ch in text) {
    h = ((h ^ (ch & 0xff)) * 16777619) & 0x7fffffff
  }
  return h & 0x7fffffff
}

function applyNavalAmmo(block, unitName, actorName, army) {
  if (block == null || !isNavalUnit(unitName))
    return false
  let cfg = battleConfig()
  let ammoCfg = cfg?.ammoPolicy ?? DEFAULT_CFG.ammoPolicy
  if (!(cfg?.enabled ?? true) || !(ammoCfg?.enabled ?? true))
    return false
  let tier = classifyTier(unitName)
  let rules = rulesFor(army)
  // Stable per actor and hull, including repeated profile snapshots and respawns.
  let useBasic = (hashString31($"{actorName}:{unitName}") % 80) >= rules.ammo
  let chosen = chooseNavalAmmo(unitName, tier, ammoCfg, useBasic)
  if (chosen.len() == 0) {
    log($"WTOFFLINE naval ammo actor={actorName} side={rules.side} unit={unitName} ammo={rules.ammo} primary=stock slots=0")
    return false
  }

  for (local i = 0; i < 8; i++) {
    let bName = $"bullets{i}"
    let cName = $"bulletsCount{i}"
    let wName = $"bulletsWeapon{i}"
    while (bName in block)
      block.removeParam(bName)
    while (cName in block)
      block.removeParam(cName)
    while (wName in block)
      block.removeParam(wName)
  }

  local primaryDesc = "stock"
  foreach (idx, entry in chosen) {
    block[$"bullets{idx}"] <- entry.name
    block[$"bulletsCount{idx}"] <- entry.count
    block[$"bulletsWeapon{idx}"] <- entry.weapon
    if (entry.role == "primary")
      primaryDesc = $"{entry.cat}:{(entry.name == "" ? "default" : entry.name)}"
  }
  log($"WTOFFLINE naval ammo actor={actorName} unit={unitName} tier={tier} side={rules.side} ammo={rules.ammo} basic={useBasic} primary={primaryDesc} slots={chosen.len()}")
  return true
}

function opposingTargetSquad(army) {
  return army == 1 ? "bot_air_targets_enemy" : "bot_air_targets_ally"
}

function emitDiagChat(cfg, category, text) {
  let diag = cfg?.diagnostics ?? DEFAULT_CFG.diagnostics
  if (!(diag?.inGameChatReport ?? false))
    return false
  let chat = safeRequire("%scripts/offline/chat.nut")
  if (!(chat?.active?() ?? false))
    return false
  let now = get_mission_time()
  let globalCooldown = max(2.0, (diag?.minReportIntervalSec ?? 6.0).tofloat())
  if (now - diagState.lastChatAt < globalCooldown)
    return false
  let catCooldown = category == "roster" ? 12.0 : category == "dc" ? 8.0 : category == "respawn" ? 4.0 : 6.0
  let prevCatAt = diagState.categoryAt?[category] ?? -100.0
  if (now - prevCatAt < catCooldown)
    return false
  diagState.lastChatAt = now
  diagState.categoryAt[category] <- now
  safeRequire("%scripts/chat/mpChatModel.nut")?.onOfflineMessage?(
    "[海战AI诊断]", text, CHAT_MODE_SQUAD, true, { team = 1, time = now }
  )
  return true
}

function behTreeName(cfg) {
  let name = cfg?.behTreeName ?? "offlineShipBot"
  return name == "shipBot" || name == "offlineShipBot" ? name : "offlineShipBot"
}

function encodeDcOrder(orderList) {
  let map = { repair = 0, extinguish = 1, unwatering = 2 }
  if (typeof orderList != "array" || orderList.len() != 3)
    return 7
  let p0 = map?[orderList[0]] ?? -1
  let p1 = map?[orderList[1]] ?? -1
  let p2 = map?[orderList[2]] ?? -1
  if (p0 < 0 || p1 < 0 || p2 < 0 || p0 == p1 || p0 == p2 || p1 == p2)
    return 7
  return ((p0 & 3) | ((p1 & 3) << 2) | ((p2 & 3) << 4)) + 1
}

function pointFromMatrix(matrix) {
  return matrix == null ? Point3(0.0, 0.0, 0.0) : Point3(matrix[3][0], matrix[3][1], matrix[3][2])
}

function parseActorSlot(actor, fallback = 0) {
  if (typeof actor != "string" || actor.len() == 0)
    return fallback
  local raw = actor
  if (raw.startswith("enemy_"))
    raw = raw.slice(6)
  else if (raw.startswith("ally_"))
    raw = raw.slice(5)
  local digits = ""
  foreach (ch in raw) {
    if (ch >= '0' && ch <= '9')
      digits += ch.tochar()
    else
      break
  }
  return digits.len() > 0 ? digits.tointeger() : fallback
}

function stepSeed(seed) {
  return ((seed * 1103515245) + 12345) & 0x7fffffff
}

function unitBrForDifficulty(info, difficulty) {
  return (info?.battleRatingsByMode?.fleet?[difficulty]
    ?? info?.battleRatings?[difficulty]
    ?? info?.battleRating
    ?? 1.0).tofloat()
}

function bucketForNavalCatalogUnit(unitName, info, crateSet, wpcostBlk) {
  if (typeof info != "table")
    return ""
  if (!(info?.inShop ?? false))
    return ""
  if ((info?.masterUnit ?? "") != "")
    return ""
  if ((info?.slaveUnits ?? []).len() > 0)
    return ""
  if (unitName in crateSet)
    return ""
  let grp = info?.shopGroup ?? ""
  if (grp != "boats" && grp != "ships")
    return ""
  let cls = info?["class"] ?? ""
  let lower = unitName.tolower()
  if (cls == "exp_naval_ferry_barge" || lower.contains("ferry_barge")
      || lower.contains("dummy") || lower.contains("test") || lower.contains("tutorial"))
    return ""
  if (wpcostBlk != null && wpcostBlk?[unitName] == null)
    return ""
  if (grp == "boats")
    return "boat"
  if (cls == "exp_destroyer")
    return "destroyer"
  if (lower.contains("_battleship_") || lower.contains("_battlecruiser_"))
    return "battleship"
  return "cruiser"
}

function ensureNavalCatalog() {
  if (catalogCache.loaded)
    return catalogCache
  catalogCache.loaded = true
  if (projectDir == null)
    return catalogCache
  let rawCatalog = loadJson($"{projectDir}/data/unit-catalog.json", { logger = null })
  let units = rawCatalog?.units ?? {}
  let rawHidden = loadJson($"{projectDir}/data/hidden-vehicle-pool.json", { logger = null })
  let crateSet = {}
  foreach (name in (rawHidden?.crateExclusiveUnits ?? []))
    crateSet[name] <- true
  let wpcostBlk = safeRequire("%scripts/offline/blkgetters.nut")?.get_wpcost_blk?()

  catalogCache.units = units

  let byCountryBucket = {}
  let byBucket = {}
  foreach (unitName, info in units) {
    let bucket = bucketForNavalCatalogUnit(unitName, info, crateSet, wpcostBlk)
    if (bucket == "")
      continue
    let country = info?.country ?? ""
    let entry = {
      name = unitName
      country = country
      bucket = bucket
      brArcade = unitBrForDifficulty(info, "arcade")
      brRealistic = unitBrForDifficulty(info, "realistic")
      normal = info?.normalResearch != false
    }
    let key = $"{country}:{bucket}"
    if (!(key in byCountryBucket))
      byCountryBucket[key] <- []
    byCountryBucket[key].append(entry)
    if (!(bucket in byBucket))
      byBucket[bucket] <- []
    byBucket[bucket].append(entry)
  }
  foreach (_key, arr in byCountryBucket) {
    arr.sort(@(a, b) a.name <=> b.name)
  }
  foreach (_bucket, arr in byBucket) {
    arr.sort(@(a, b) a.name <=> b.name)
  }
  catalogCache.byCountryBucket = byCountryBucket
  catalogCache.byBucket = byBucket
  return catalogCache
}

function computeBucketQuotas(nBots, activeBuckets, ratiosCfg) {
  let quotas = []
  if (nBots <= 0 || activeBuckets.len() == 0)
    return quotas
  local totalWeight = 0.0
  let weights = []
  foreach (b in activeBuckets) {
    let w = max(0.0, (ratiosCfg?[b] ?? 0.25).tofloat())
    weights.append(w)
    totalWeight += w
  }
  if (totalWeight <= 0.001) {
    for (local i = 0; i < nBots; i++)
      quotas.append(activeBuckets[i % activeBuckets.len()])
    return quotas
  }
  let counts = []
  let remainders = []
  local assignedSum = 0
  foreach (idx, b in activeBuckets) {
    let exact = nBots.tofloat() * (weights[idx] / totalWeight)
    let floored = exact.tointeger()
    counts.append(floored)
    assignedSum += floored
    remainders.append({ idx = idx, rem = exact - floored.tofloat() })
  }
  remainders.sort(@(a, b) b.rem <=> a.rem || a.idx <=> b.idx)
  local left = nBots - assignedSum
  foreach (item in remainders) {
    if (left <= 0)
      break
    counts[item.idx] = counts[item.idx] + 1
    left--
  }
  if (nBots >= 4) {
    let floors = activeBuckets.map(@(b) b == "boat" ? ((nBots + 3) / 4)
      : b == "battleship" ? ((nBots + 2) / 3) : 0)
    foreach (idx, minimum in floors) {
      if (weights[idx] == 0)
        continue
      while (counts[idx] < minimum) {
        local donor = -1
        foreach (j, count in counts)
          if (count > floors[j] && (donor < 0 || count - floors[j] > counts[donor] - floors[donor]))
            donor = j
        if (donor < 0)
          break
        counts[donor]--
        counts[idx]++
      }
    }
  }
  foreach (idx, b in activeBuckets) {
    for (local k = 0; k < counts[idx]; k++)
      quotas.append(b)
  }
  return quotas
}

function uniformIndex(seed, size) {
  let limit = 0x7fffffff - (0x7fffffff % size)
  while (seed >= limit)
    seed = stepSeed(seed)
  return seed % size
}

function pickCandidateFromBucket(cache, country, bucket, selection, slotSeed, usedMap) {
  local pool = selection.keepCountry && country != ""
    ? (cache.byCountryBucket?[$"{country}:{bucket}"] ?? []) : []
  if (pool.len() == 0)
    pool = cache.byBucket?[bucket] ?? []
  if (pool.len() == 0)
    return null

  local unused = pool.filter(@(e) !(e.name in usedMap))
  if (selection.ignoreBr) {
    let eligible = unused.len() > 0 ? unused : pool
    return eligible[uniformIndex(slotSeed, eligible.len())].name
  }

  let sessionBr = selection.sessionBr
  let getBr = @(e) selection.difficulty == "realistic" ? e.brRealistic : e.brArcade
  let floorBr = selection?.minBr ?? max(0.0, sessionBr - 1.0)
  let legal = pool.filter(@(e) getBr(e) >= floorBr - 0.01 && getBr(e) <= sessionBr + 0.01)
  if (legal.len() == 0)
    return null
  unused = legal.filter(@(e) !(e.name in usedMap))
  local filtered = unused.len() == 0 ? legal : unused

  local maxPoolBr = 1.0
  foreach (e in filtered) {
    let b = getBr(e)
    if (b > maxPoolBr)
      maxPoolBr = b
  }
  let targetBr = min(sessionBr, maxPoolBr)
  filtered.sort(function(a, b) {
    let da = targetBr - getBr(a)
    let db = targetBr - getBr(b)
    let penA = da >= -0.05 ? da : (-da + 1.5)
    let penB = db >= -0.05 ? db : (-db + 1.5)
    let researchA = a.normal ? 0.0 : 0.4
    let researchB = b.normal ? 0.0 : 0.4
    return (penA + researchA) <=> (penB + researchB) || a.name <=> b.name
  })
  let topWindow = min(filtered.len(), 6)
  return filtered[slotSeed % topWindow].name
}

function berthKey(tm) {
  if (tm?[3] == null)
    return null
  let x = floor(tm[3][0] * 100.0 + 0.5).tointeger()
  let z = floor(tm[3][2] * 100.0 + 0.5).tointeger()
  return $"{x}:{z}"
}

function takeBerth(points, occupied, preferredTm = null, avoid = null, score = null) {
  let preferred = berthKey(preferredTm)
  local best = null
  local bestCost = 1.0e30
  foreach (point in points) {
    let key = berthKey(point?.tm)
    if (key == null || key in occupied)
      continue
    let forward = point.tm[0]
    let length = sqrt(forward[0] * forward[0] + forward[2] * forward[2])
    if (length < 0.000001)
      continue
    let cost = ((avoid?[key] ?? false) ? 100000000.0 : 0.0)
      + (score == null ? (key == preferred ? 0 : 1) : score(point))
    if (cost >= bestCost)
      continue
    let x = forward[0] / length
    let z = forward[2] / length
    best = { name = point.name, tm = [[x, 0.0, z], [0.0, 1.0, 0.0], [-z, 0.0, x], clone point.tm[3]] }
    bestCost = cost
  }
  if (best != null)
    occupied[berthKey(best.tm)] <- true
  return best
}

let shipBuckets = ["battleship", "cruiser", "destroyer"]

function bucketForTier(tier) {
  if (tier == TIER_BOAT) return "boat"
  if (tier == TIER_DESTROYER) return "destroyer"
  return tier == TIER_BATTLESHIP ? "battleship" : "cruiser"
}

function distanceFromFront(map, native) {
  // Use the mission's original captures. In maps without captures, use the
  // center between the side spawns (or the mean of the authored berth positions).
  let centers = (map?.captures ?? []).filter(@(cap) cap?.tm?[3] != null).map(@(cap) cap.tm[3])
  if (centers.len() == 0) {
    let fallback = [0.0, 0.0, 0.0]
    local count = 0
    foreach (side in ["1", "2"])
      foreach (points in (native?[side] ?? {}))
        foreach (p in points) {
          fallback[0] += p.tm[3][0]
          fallback[2] += p.tm[3][2]
          count++
        }
    centers.append(map?.blueSpawn?[3] != null && map?.redSpawn?[3] != null
      ? [(map.blueSpawn[3][0] + map.redSpawn[3][0]) * 0.5, 0.0, (map.blueSpawn[3][2] + map.redSpawn[3][2]) * 0.5]
      : [fallback[0] / max(1, count), 0.0, fallback[2] / max(1, count)])
  }
  return @(point) centers.reduce(function(best, center) {
    let pos = point.tm[3]
    let dx = pos[0] - center[0]
    let dz = pos[2] - center[2]
    return min(best, sqrt(dx * dx + dz * dz))
  }, 1.0e20)
}

function berthLabel(point) {
  let name = point.name.tolower()
  return name.contains("heavy") || name.contains("battleship") ? 3
    : name.contains("cruiser") ? 2 : name.contains("destroyer") || name.contains("ship") ? 1 : 0
}

function usableByPosition(points, occupied) {
  let unique = {}
  foreach (point in points) {
    let key = berthKey(point?.tm)
    let forward = point?.tm?[0]
    if (key == null || key in occupied || forward == null
        || forward[0] * forward[0] + forward[2] * forward[2] < 1.0e-12)
      continue
    // Native records may give one coordinate two different role labels.
    if (!(key in unique) || berthLabel(point) > berthLabel(unique[key]))
      unique[key] <- point
  }
  return unique
}

function planTeamBerths(native, map, army, players, quotas, respectBoatOnly, applyRespawns) {
  let points = native?[army.tostring()]
  if (points == null)
    return null
  let occupied = {}
  if (army == 1)
    foreach (groupPoints in (map?.playerNativeSpawnPoints ?? {}))
      foreach (point in groupPoints)
        occupied[berthKey(point.tm)] <- true

  let boatPoints = usableByPosition(points?.boats ?? [], occupied)
  let shipPoints = usableByPosition(points?.ships ?? [], occupied)
  let boats = boatPoints.values()
  let ships = shipPoints.values()
  let distanceOf = distanceFromFront(map, native)
  let byDepth = @(a, b) distanceOf(a) <=> distanceOf(b) || berthLabel(a) <=> berthLabel(b)
    || berthKey(a.tm) <=> berthKey(b.tm)
  ships.sort(byDepth)
  boats.sort(byDepth)
  let berths = players.map(function(bot, idx) {
    let originalKey = berthKey(bot?.spawnTm)
    let boatOnly = respectBoatOnly && originalKey != null && originalKey in boatPoints && !(originalKey in shipPoints)
    return { bucket = boatOnly ? "boat" : quotas[idx], boatOnly, opening = null, alternates = {} }
  })

  let counts = { battleship = 0, cruiser = 0, destroyer = 0 }
  local shipOpenings = 0
  foreach (bucket in shipBuckets)
    foreach (berth in berths) {
      if (berth.bucket != bucket)
        continue
      if (shipOpenings == ships.len())
        berth.bucket = "boat"
      else {
        counts[bucket]++
        shipOpenings++
      }
    }

  // Boats take the inshore positions first. When groups share coordinates,
  // keep enough shared positions for the actual ship demand.
  local freeShipCount = ships.len()
  local boatDistanceTotal = 0.0
  local boatCount = 0
  foreach (berth in berths) {
    if (berth.bucket != "boat")
      continue
    let availableBoats = freeShipCount > shipOpenings ? boats
      : boats.filter(@(p) !(berthKey(p.tm) in shipPoints))
    let boat = takeBerth(availableBoats, occupied, null, null, distanceOf)
    let ship = boat == null && !berth.boatOnly && freeShipCount > shipOpenings
      ? takeBerth(ships, occupied, null, null, distanceOf) : null
    if (boat == null && ship == null)
      return null
    berth.opening = boat != null ? boat.__merge({ group = "boats" }) : ship.__merge({ group = "ships" })
    if (berthKey(berth.opening.tm) in shipPoints)
      freeShipCount--
    boatDistanceTotal += distanceOf(berth.opening)
    boatCount++
  }

  let available = ships.filter(@(point) !(berthKey(point.tm) in occupied))
  // Some native layouts (e.g. Fuego Islands) put a few ship berths ahead
  // of the boat row. Leave those free if another native boat berth can
  // keep the fleet full while preserving at least one cruiser and destroyer.
  let extraBoatStands = boats.filter(@(p) !(berthKey(p.tm) in shipPoints))
  let battleshipFloor = (players.len() + 2) / 3
  while (boatCount > 0 && counts.destroyer > 0) {
    let boatMean = boatDistanceTotal / boatCount
    if (available.filter(@(p) distanceOf(p) > boatMean).len() >= shipOpenings)
      break
    let bucket = counts.destroyer > 1 ? "destroyer" : counts.cruiser > 1 ? "cruiser"
      : counts.battleship > battleshipFloor ? "battleship" : null
    if (bucket == null)
      break
    let boat = takeBerth(extraBoatStands, occupied, null, null, distanceOf)
    if (boat == null)
      break
    let berth = berths.findvalue(@(b) b.bucket == bucket)
    berth.bucket = "boat"
    berth.opening = boat.__merge({ group = "boats" })
    counts[bucket]--
    shipOpenings--
    boatDistanceTotal += distanceOf(boat)
    boatCount++
  }
  // Slice a single front-to-rear list into disjoint layers. Labels refine
  // selection within a layer and cannot pull a destroyer into the cruiser row.
  // Leave room for additional first-line berths past the average boat depth,
  // when the authored layout offers that separation.
  let surplus = available.len() - shipOpenings
  let frontExtra = surplus / 3
  let middleExtra = surplus / 3
  let layers = {}
  local start = 0
  local last = 0
  let avgBoat = boatCount > 0 ? boatDistanceTotal / boatCount : 0.0
  foreach (point in available) {
    if (distanceOf(point) > avgBoat || last == surplus)
      break
    last++
  }
  let frontEnd = counts.destroyer + max(frontExtra, last)
  let midEnd = min(available.len() - counts.battleship,
    frontEnd + counts.cruiser + middleExtra)
  layers.destroyer <- available.slice(start, frontEnd)
  start = frontEnd
  layers.cruiser <- available.slice(start, midEnd)
  layers.battleship <- available.slice(midEnd)

  function takeShip(bucket) {
    let layer = layers[bucket]
    if (layer.len() == 0)
      return null
    let center = distanceOf(layer[layer.len() / 2])
    let tag = bucket == "battleship" ? 3 : bucket == "cruiser" ? 2 : 1
    let score = function(point) {
      let depth = distanceOf(point)
      let labelCost = berthLabel(point) == tag ? 0.0 : 45.0
      if (bucket == "destroyer")
        return (depth <= avgBoat ? 1.0e7 : 0.0) + labelCost + depth
      return labelCost + (bucket == "battleship" ? -depth : max(depth - center, center - depth))
    }
    let point = takeBerth(layer, occupied, null, null, score)
    return point == null ? null : point.__merge({ group = "ships" })
  }

  foreach (berth in berths)
    if (berth.bucket != "boat")
      berth.opening = takeShip(berth.bucket)

  if (applyRespawns) {
    foreach (berth in berths) {
      if (berth.boatOnly || berth.bucket == "boat")
        continue
      let point = takeBerth(boats, occupied, null, null, distanceOf)
      if (point != null)
        berth.alternates.boat <- point.__merge({ group = "boats" })
    }
    local nextShip = 0
    foreach (berth in berths) {
      if (berth.boatOnly || berth.bucket != "boat")
        continue
      let bucket = shipBuckets[nextShip++ % shipBuckets.len()]
      let point = takeShip(bucket)
      if (point != null)
        berth.alternates[bucket] <- point
    }
    foreach (bucket in shipBuckets)
      foreach (berth in berths) {
        if (berth.boatOnly || berth.bucket == bucket || bucket in berth.alternates)
          continue
        let point = takeShip(bucket)
        if (point != null)
          berth.alternates[bucket] <- point
      }
  }
  return berths
}

function planRoster(active, teams, cache, cfg, battleId) {
  let mr = cfg?.mixedRoster ?? DEFAULT_CFG.mixedRoster
  let difficulty = active?.difficulty ?? active?.modeRules?.difficulty ?? "arcade"
  let ignoreBr = mr?.ignoreBattleRatingLimit ?? DEFAULT_CFG.mixedRoster.ignoreBattleRatingLimit
  local sessionBr = (active?.modeRules?.maxBattleRating ?? active?.modeRules?.battleRating ?? 0.0).tofloat()
  if (!ignoreBr && sessionBr <= 0.1) {
    foreach (team in teams)
      foreach (bot in (team?.players ?? [])) {
        let info = cache.units?[bot.unit]
        if (info != null && !(bot?.isHuman ?? false))
          sessionBr = max(sessionBr, unitBrForDifficulty(info, difficulty))
      }
    if (sessionBr <= 0.1)
      sessionBr = 5.0
  }

  local activeBuckets = NAVAL_BUCKETS
  if (!ignoreBr && (mr?.matchBattleRatingBand ?? DEFAULT_CFG.mixedRoster.matchBattleRatingBand)) {
    if (sessionBr < 3.3)
      activeBuckets = ["boat"]
    else if (sessionBr < 4.7)
      activeBuckets = ["boat", "destroyer"]
    else if (sessionBr < 6.0)
      activeBuckets = ["boat", "destroyer", "cruiser"]
  }

  let map = active.modeRules?.map
  let layouts = projectDir != null && map?.id != null
    ? loadJson($"{projectDir}/data/arcade-naval-spawns.json", { logger = null }) : null
  let native = map?.id != null ? layouts?[map.id] : null
  let ratios = mr?.ratios ?? DEFAULT_CFG.mixedRoster.ratios
  let applyRespawns = mr?.applyToRespawns ?? true
  let respectBoatOnly = mr?.respectBoatOnlySpawn ?? DEFAULT_CFG.mixedRoster.respectBoatOnlySpawn
  let selection = { ignoreBr, sessionBr, minBr = active?.modeRules?.minBattleRating ?? max(0.0, sessionBr - 1.0), difficulty, keepCountry = mr?.keepSameCountry ?? true }
  let totalCounts = { boat = 0, destroyer = 0, cruiser = 0, battleship = 0 }
  let usedOpeners = {}
  local changedUnits = 0

  foreach (team in teams) {
    let aiPlayers = (team?.players ?? []).filter(@(p) !(p?.isHuman ?? false))
    if (aiPlayers.len() == 0)
      continue

    let army = team?.army ?? aiPlayers[0].army
    let quotas = computeBucketQuotas(aiPlayers.len(), activeBuckets, ratios)
    local rngSeed = hashString31($"{battleId}:{army}")
    for (local i = quotas.len() - 1; i > 0; i--) {
      rngSeed = stepSeed(rngSeed)
      let j = uniformIndex(rngSeed, i + 1)
      let tmp = quotas[i]
      quotas[i] = quotas[j]
      quotas[j] = tmp
    }
    let separate = cfg?.berthSeparation.enabled ?? true
    let berths = separate ? planTeamBerths(native, map, army, aiPlayers, quotas, respectBoatOnly, applyRespawns) : null
    if (separate && berths == null)
      log($"WTOFFLINE naval no verified berth plan battle={battleId} army={army}; keeping each AI in its original surface group")

    let teamAssignments = {}
    let sideCounts = {boat = 0, destroyer = 0, cruiser = 0, battleship = 0}
    foreach (idx, bot in aiPlayers) {
      let origInfo = cache.units?[bot.unit]
      let origGroup = origInfo?.shopGroup ?? ""
      if (!["boats", "ships"].contains(origGroup))
        continue
      let berth = berths?[idx]
      let opening = berth?.opening
      let alternates = berth?.alternates ?? {}
      local rotation = activeBuckets.filter(@(b) berth != null
        ? b == berth.bucket || b in alternates
        : (b == "boat") == (origGroup == "boats"))
      if (rotation.len() == 0 && berth?.bucket == "boat")
        rotation = ["boat"]
      if (rotation.len() == 0)
        continue
      let preferred = berth?.bucket ?? quotas[idx]
      let bucket = rotation.contains(preferred) ? preferred : rotation[idx % rotation.len()]
      let botKey = $"{bot?.id ?? bot.actor}"
      let country = bot?.country ?? origInfo?.country ?? ""
      let seedKey = $"{battleId}:{botKey}:{bot.actor}"
      let primary = pickCandidateFromBucket(cache, country, bucket, selection, hashString31($"{seedKey}:0"), usedOpeners)
      if (primary == null)
        continue
      usedOpeners[primary] <- true
      let lineup = [primary]
      let used = { [primary] = true }
      let targetLen = max(3, (bot?.lineup ?? []).len())
      let bIdx = rotation.indexof(bucket) ?? 0
      for (local life = 1; life < targetLen; life++) {
        let nextBucket = applyRespawns ? rotation[(bIdx + life) % rotation.len()] : bucket
        let candidate = pickCandidateFromBucket(cache, country, nextBucket, selection, hashString31($"{seedKey}:{life}"), used)
        if (candidate != null) {
          lineup.append(candidate)
          used[candidate] <- true
        }
      }
      teamAssignments[bot.actor] <- { lineup, opening, alternates }
      sideCounts[bucket]++

      if (bot.unit != primary)
        changedUnits++
    }
    // A partially moved team could occupy the original berth of a skipped bot.
    if (berths != null && teamAssignments.len() != aiPlayers.len())
      continue
    foreach (actor, assignment in teamAssignments)
      rosterState.assigned[actor] <- assignment
    foreach (bucket, count in sideCounts)
      totalCounts[bucket] += count
    log($"WTOFFLINE naval roster army={army} count={aiPlayers.len()} boat={sideCounts.boat} battleship={sideCounts.battleship} destroyer={sideCounts.destroyer} cruiser={sideCounts.cruiser}")
  }
  let brRule = ignoreBr ? "full" : "banded"
  rosterState.summaryText = $"BR={sessionBr} ({brRule}) 快艇={totalCounts.boat} 驱逐={totalCounts.destroyer} 巡洋={totalCounts.cruiser} 主力={totalCounts.battleship}"
  log($"WTOFFLINE naval mixedRoster applied battle={battleId} diff={difficulty} {rosterState.summaryText} changed={changedUnits}")
}

// With stock rosters, permute only the actual berths already allocated to
// this team and surface group. The backend still owns every unit and lineup.
function separateStockBerths(active, teams) {
  let distance = distanceFromFront(active.modeRules.map, null)
  foreach (team in teams)
    foreach (group in ["boats", "ships"]) {
      let bots = (team?.players ?? []).filter(@(p) !(p?.isHuman ?? false)
        && p?.spawnTm != null && p?.spawnArea != null && profile.getUnitGroup(p.unit) == group)
      let points = bots.map(@(p) {name = p.spawnArea, tm = p.spawnTm, group})
      points.sort(@(a,b) distance(a) <=> distance(b) || a.name <=> b.name)
      bots.sort(@(a,b) classifyTier(a.unit) <=> classifyTier(b.unit) || a.actor <=> b.actor)
      foreach (i, bot in bots)
        rosterState.assigned[bot.actor] <- {lineup = null, opening = points[i], alternates = {}}
    }
}

function syncActiveBattle(active) {
  if (active?.modeRules?.group != "fleet")
    return false
  let teams = active?.botPlan?.teams ?? []
  if (teams.len() == 0)
    return false
  let battleId = $"{active?.id ?? "offline"}"
  if (rosterState.battleId != battleId) {
    rosterState.battleId = battleId
    rosterState.config = readBattleConfig()
    rosterState.planned = false
    rosterState.summaryText = ""
    rosterState.announced = false
    rosterState.confirmedPlayerSpawn = null
    rosterState.assigned.clear()
    rosterState.respawnTargets.clear()
  }

  if (!rosterState.config.enabled) {
    rosterState.playerSpawnBoost = false
    return false
  }

  // A hot edit is picked up for the next battle. Lives already announced to the
  // engine keep the same lineup and berth aliases across backend snapshots.
  if (!rosterState.planned) {
    rosterState.planned = true
    let cfg = rosterState.config
    rosterState.playerSpawnBoost = (cfg?.enabled ?? true) && (cfg?.playerSpawnBoost.enabled ?? true) == true
    foreach (side in ["ally", "enemy"]) {
      let rules = difficultySettings.rules(cfg, side)
      battleRules[side] = rules
      log($"WTOFFLINE naval difficulty battle={battleId} side={side} preset={rules.preset} accuracy={rules.accuracy} rate={rules.rate} skill={rules.skill} crewSkillK={rules.crewSkillK} dcFactor={rules.dcFactor} avoidTriple={rules.avoidTriple} aggression={rules.aggression} ammo={rules.ammo}")
    }
    if ((cfg?.enabled ?? true) && (cfg?.mixedRoster?.enabled ?? true)) {
      let cache = ensureNavalCatalog()
      if (cache.units.len() > 0)
        planRoster(active, teams, cache, cfg, battleId)
    }
    else if ((cfg?.berthSeparation.enabled ?? true) && active?.modeRules?.map != null)
      separateStockBerths(active, teams)
  }

  foreach (team in teams)
    foreach (bot in (team?.players ?? [])) {
      if (bot?.isHuman ?? false)
        continue
      let assignment = rosterState.assigned?[bot.actor]
      if (assignment == null)
        continue
      let lineup = assignment.lineup
      if (lineup == null) {
        let point = assignment.opening
        if (!(bot?.departed ?? false) && profile.getUnitGroup(bot.unit) == point.group) {
          bot.spawnArea <- point.name
          bot.spawnTm <- point.tm
        }
        continue
      }
      bot.lineup = clone lineup
      if (bot?.departed ?? false)
        continue
      let life = max(0, (bot?.lifeIndex ?? 0).tointeger())
      let desired = lineup[min(life, lineup.len() - 1)]
      if (bot.unit != desired) {
        bot.unit = desired
        if ("weapon" in bot)
          bot.$rawdelete("weapon")
        if ("customMounts" in bot)
          bot.$rawdelete("customMounts")
      }
      let bucket = bucketForTier(classifyTier(desired))
      let point = assignment.alternates?[bucket] ?? assignment.opening
      if (point != null) {
        bot.spawnArea <- point.name
        bot.spawnTm <- point.tm
      }
    }
  return rosterState.assigned.len() > 0
}

function buildFlankPosition(capPos, spawnPos, tier, slot) {
  let dx = spawnPos.x - capPos.x
  let dz = spawnPos.z - capPos.z
  let len = sqrt(dx * dx + dz * dz)
  let dirX = len > 1.0 ? dx / len : 0.0
  let dirZ = len > 1.0 ? dz / len : -1.0
  let rightX = -dirZ
  let rightZ = dirX
  let standoff = tier == TIER_BATTLESHIP ? min(4700.0, max(1800.0, len * 0.76))
    : min(2400.0, max(900.0, len * 0.48))
  let lateralBucket = tier == TIER_BATTLESHIP ? ((slot % 5) - 2) : ((slot % 3) - 1)
  let lateralStep = tier == TIER_BATTLESHIP ? 900.0 : tier == TIER_CRUISER_AA ? 850.0 : 750.0
  let lateral = lateralBucket * lateralStep
  return Point3(capPos.x + dirX * standoff + rightX * lateral, capPos.y, capPos.z + dirZ * standoff + rightZ * lateral)
}

function copyAreaTm(area) {
  let copy = DataBlock()
  copy.setFrom(area)
  return copy.tm
}

function addRespawnBerth(full, bot) {
  let alternates = rosterState.assigned?[bot.actor].alternates ?? {}
  let opening = full.areas?[$"bot_spawn_{bot.actor}"]
  if (opening?.tm == null)
    return
  let targets = {}
  foreach (bucket, point in alternates) {
    let target = $"bot_naval_spawn_{bot.actor}_{bucket}"
    let tm = copyAreaTm(opening)
    for (local axis = 0; axis < 4; axis++)
      tm[axis] = Point3(point.tm[axis][0], point.tm[axis][1], point.tm[axis][2])
    let area = full.areas.addBlock(target)
    area.type = "Sphere"
    area.tm = tm
    area.addBlock("props")
    targets[bucket] <- target
  }
  rosterState.respawnTargets[bot.actor] <- targets
}

function resolveBotRespawnTarget(bot, group) {
  if (!isEnabled() || bot?.unit == null || !["ships", "boats"].contains(group))
    return null
  return rosterState.respawnTargets?[bot.actor]?[bucketForTier(classifyTier(bot.unit))]
}

let flankNameFor = @(bot, tier, capIdx) $"naval_flank_{bot.actor}_{tier}_{capIdx}"

function addFlankAreas(full, active, bot, index) {
  let captures = active?.modeRules?.map?.captures ?? []
  if (captures.len() == 0 || full?.areas?.battle_center?.tm == null)
    return
  let assignment = rosterState.assigned?[bot.actor]
  let fallbackTm = bot.army == 1 ? active?.modeRules?.map?.blueSpawn : active?.modeRules?.map?.redSpawn
  let tiers = {}
  let lineup = [bot.unit]
  lineup.extend(bot?.lineup ?? [])
  foreach (name in lineup) {
    let tier = classifyTier(name)
    if (tier >= TIER_CRUISER_AA)
      tiers[tier] <- true
  }
  foreach (tier, _ in tiers) {
    let berth = assignment?.alternates?[bucketForTier(tier)]
    let spawnPos = pointFromMatrix(berth?.tm ?? bot?.spawnTm ?? fallbackTm)
    foreach (capIdx, cap in captures) {
      if (cap?.tm == null)
        continue
      let area = full.areas.addBlock(flankNameFor(bot, tier, capIdx))
      area.type = "Sphere"
      let tm = copyAreaTm(full.areas.battle_center)
      tm[3] = buildFlankPosition(pointFromMatrix(cap.tm), spawnPos, tier, index)
      area.tm = tm
      area.addBlock("props")
    }
  }
}

function pickStartArea(full, active, bot, index, tier, cfg) {
  let captures = active?.modeRules?.map?.captures ?? []
  if (captures.len() == 0)
    return "battle_center"
  let split = cfg?.classRoleSplit ?? DEFAULT_CFG.classRoleSplit
  let fallbackTm = bot.army == 1 ? active?.modeRules?.map?.blueSpawn : active?.modeRules?.map?.redSpawn
  let spawnPos = pointFromMatrix(bot?.spawnTm ?? fallbackTm)

  local bestIdx = index % captures.len()
  let rules = rulesFor(bot.army)
  if (tier == TIER_DESTROYER
      || (tier == TIER_BOAT && rules.aggression >= 35 && (split?.boatsPreferNearestCap ?? true))) {
    local bestScore = 1.0e30
    foreach (capIdx, cap in captures) {
      if (cap?.tm == null)
        continue
      let pos = pointFromMatrix(cap.tm)
      let dx = pos.x - spawnPos.x
      let dz = pos.z - spawnPos.z
      let dist = sqrt(dx * dx + dz * dz) + (capIdx == (index % captures.len()) ? -400.0 : 0.0)
      if (dist < bestScore) {
        bestScore = dist
        bestIdx = capIdx
      }
    }
  }

  if (tier >= TIER_CRUISER_AA && flankFor(rules, split, tier)) {
    let flankName = flankNameFor(bot, tier, bestIdx)
    if (full.areas?[flankName] != null)
      return flankName
  }
  let goalName = $"bot_goal_{bot.actor}_{bestIdx}"
  if (full.areas?[goalName] != null)
    return goalName
  return captures[bestIdx].name
}

function applyCrewTraining(block, rules) {
  block.props.skill = rules.skill
  block.crewSkillK = rules.crewSkillK
}

function applyStartProperties(properties, actor, bot, mode) {
  let rules = rulesFor(bot.army)
  applyCrewTraining(actor, rules)
  let tier = classifyTier(bot.unit)
  let speed = cruiseSpeedKmh(tier) * rules.speedFactor
  properties.startFullSpeed = true
  properties.speed = speed
  properties.targetAir = true
  properties.targetGnd = true
  properties.useAuxWeapon = true
  properties.attack_type = "fire_at_will"
  properties.accuracy = rules.accuracy
  properties.effShootingRate = shootingRate(rules, tier)
  log($"WTOFFLINE naval start props actor={bot.actor} unit={bot.unit} tier={tier} side={rules.side} accuracy={properties.accuracy} rate={properties.effShootingRate} skill={rules.skill} crewSkillK={rules.crewSkillK} speed={speed} mode={mode.id}")
}

function addSquadAttack(actions, bot) {
  let attack = actions.addNewBlock("unitAttackTarget")
  attack.object = bot.actor
  attack.target = opposingTargetSquad(bot.army)
  attack.playerAttracted = false
  attack.fireRandom = true
}

function addStartOrders(actions, full, active, bot, index, _team) {
  let cfg = battleConfig(active)
  if (!isNavalUnit(bot.unit)) {
    let move = actions.addNewBlock("unitMoveTo")
    move.object = bot.actor
    move.target = "battle_center"
    move.shouldKeepFormation = false
    return
  }
  addRespawnBerth(full, bot)
  if (cfg?.navigationSafety.enabled ?? true)
    addFlankAreas(full, active, bot, index)
  let tier = classifyTier(bot.unit)
  if (cfg?.useShipBotBehTree ?? true) {
    let beh = actions.addNewBlock("unitLoadBehTree")
    beh.objects = bot.actor
    beh.name = behTreeName(cfg)
  }
  let targetArea = (cfg?.navigationSafety.enabled ?? true) ? pickStartArea(full, active, bot, index, tier, cfg) : "battle_center"
  let move = actions.addNewBlock("unitMoveTo")
  move.object = bot.actor
  move.target = targetArea
  move.shouldKeepFormation = false
  if (!(cfg?.targeting.enabled ?? true))
    addSquadAttack(actions, bot)
  log($"WTOFFLINE naval start order actor={bot.actor} tier={tier} tree={behTreeName(cfg)} target={targetArea}")
}

function applyRespawnRequest(request, bot, active) {
  if (request?.props == null)
    return
  let rules = rulesFor(bot.army)
  applyCrewTraining(request, rules)
  request.props.attack_type = "fire_at_will"
  let identity = safeRequire("%scripts/offline/botidentity.nut")
  let displayName = identity?.markerName?(bot, active?.modeRules) ?? $"{bot?.clanTag ?? ""}{bot?.name ?? ""}"
  if (displayName != "")
    request.props.uniqueName = displayName
  log($"WTOFFLINE naval respawn identity actor={bot.actor} uniqueName={displayName} skill={rules.skill} crewSkillK={rules.crewSkillK}")
}

function buildRespawnActions(bot, active) {
  let rules = rulesFor(bot.army)
  let cfg = battleConfig(active)
  let actions = DataBlock()
  if (!(cfg?.enabled ?? true) || !(cfg?.fixRespawnOrders ?? true))
    return actions
  let tier = classifyTier(bot.unit)
  let properties = actions.addNewBlock("unitSetProperties")
  properties.object = bot.actor
  properties.aiEnabled = true
  properties.checkVisibilityTarget = true
  properties.avoidFriendlyFire = true
  properties.avoidObstacles = true
  properties.advancedCollisionAvoidance = true
  properties.ignoreCollisions = false
  properties.movementTraceRI = true
  properties.lockSpeed = false
  properties.startFullSpeed = true
  properties.speed = cruiseSpeedKmh(tier) * rules.speedFactor
  properties.targetAir = true
  properties.targetGnd = true
  properties.useAuxWeapon = true
  properties.attack_type = "fire_at_will"
  properties.accuracy = rules.accuracy
  properties.effShootingRate = shootingRate(rules, tier)

  let captures = active?.modeRules.map?.captures ?? []
  local targetArea = "battle_center"
  if ((cfg?.navigationSafety.enabled ?? true) && captures.len() > 0) {
    let slot = parseActorSlot(bot.actor, 0)
    let capIdx = (slot + (bot?.lifeIndex ?? 0)) % captures.len()
    let split = cfg?.classRoleSplit ?? DEFAULT_CFG.classRoleSplit
    if (tier >= TIER_CRUISER_AA && flankFor(rules, split, tier)
        && captures[capIdx]?.tm != null)
      targetArea = flankNameFor(bot, tier, capIdx)
    else
      targetArea = $"bot_goal_{bot.actor}_{capIdx}"
  }
  let move = actions.addNewBlock("unitMoveTo")
  move.object = bot.actor
  move.target = targetArea
  move.shouldKeepFormation = false
  if (!(cfg?.targeting.enabled ?? true))
    addSquadAttack(actions, bot)
  log($"WTOFFLINE naval respawn payload actor={bot.actor} unit={bot.unit} tier={tier} side={rules.side} accuracy={properties.accuracy} rate={properties.effShootingRate} target={targetArea}")
  if (cfg?.diagnostics?.reportRespawn ?? true)
    emitDiagChat(cfg, "respawn", $"[{tierShortLabel(tier)}]{bot?.name ?? bot.actor} 重生接管 -> {targetArea}")
  return actions
}

function confirmPlayerSpawn(active, unitName) {
  if (!isEnabled(active) || !rosterState.playerSpawnBoost || active?.modeRules?.group != "fleet"
      || active.id != rosterState.battleId || active.unit != unitName
      || !isNavalUnit(unitName))
    return false
  let index = (active?.lives ?? []).len() - 1
  if (index < 0 || (rosterState.confirmedPlayerSpawn?.index ?? -1) >= index)
    return false

  // Use the stock ship card's unmodified top speed for the current ruleset.
  let unit = safeRequire("%scripts/dagui_library.nut")?.getAircraftByName?(unitName)
  let mode = active.difficulty == "arcade" ? "arcade" : "historical"
  let stock = unit?.shop?.maxSpeed ?? 0.0
  let correction = unit?.minChars?[mode]?.maxSpeed ?? unit?.modificatorsBase?[mode]?.maxSpeed ?? 0.0
  let limit = stock + correction
  if (limit <= 0.0) {
    log($"WTOFFLINE naval player spawn boost skipped unit={unitName} life={index} reason=no_stock_speed")
    return false
  }
  rosterState.confirmedPlayerSpawn = { index, unitName, targetKmh = limit * 0.60 }
  return true
}

function tick(active) {
  let cfg = battleConfig(active)
  let enabled = cfg?.enabled == true
  let dc = cfg?.damageControlPolicy ?? DEFAULT_CFG.damageControlPolicy
  let split = cfg?.classRoleSplit ?? DEFAULT_CFG.classRoleSplit
  let nav = cfg?.navigationSafety ?? DEFAULT_CFG.navigationSafety
  let diag = cfg?.diagnostics ?? DEFAULT_CFG.diagnostics
  let dcOrder = encodeDcOrder(dc?.priorityOrder)
  let tree = behTreeName(cfg)

  let battleId = active?.id ?? null
  if (diagState.battleId != battleId) {
    diagState.battleId = battleId
    diagState.lastChatAt = -100.0
    diagState.categoryAt.clear()
    diagState.byActor.clear()
  }

  if (enabled && !rosterState.announced && rosterState.summaryText != ""
      && (diag?.inGameChatReport ?? false) && (diag?.reportRoster ?? true)) {
    if (emitDiagChat(cfg, "roster", $"混编出击已生效（{rosterState.summaryText}）"))
      rosterState.announced = true
  }

  let teams = active?.botPlan?.teams ?? []
  let spawn = rosterState.confirmedPlayerSpawn
  let confirmed = enabled && (cfg?.playerSpawnBoost.enabled ?? true) && spawn != null && battleId == rosterState.battleId
    && spawn.index == (active?.lives ?? []).len() - 1
  let battleKey = confirmed ? hashString31(battleId) : 0
  playerSpawnUnits(function(_eid, comp) {
    if (comp.unit__missionName != "player" && comp.unit__missionName != "player_0")
      return
    let matches = confirmed && comp.unit__className.split("/").top() == spawn.unitName
    comp.wtoffline_naval_player__battleKey = matches ? battleKey : 0
    comp.wtoffline_naval_player__spawnIndex = matches ? spawn.index : -1
    comp.wtoffline_naval_player__targetKmh = matches ? spawn.targetKmh : 0.0
  })
  navalUnits(function(_eid, comp) {
    let bot = teams.reduce(@(found, team) found
      ?? (team?.players ?? []).findvalue(@(player) player.actor == comp.unit__missionName
        || $"{player.actor}_0" == comp.unit__missionName), null)
    // Publish the tier from the very same catalog classifier for human ships.
    let hull = comp.unit__className == "" ? "" : comp.unit__className.split("/").top()
    if (!enabled || bot == null || (bot?.isHuman ?? false) || !isNavalUnit(bot.unit)) {
      comp.wtoffline_naval_ai__actor = ""
      comp.wtoffline_naval_ai__classTier = enabled && isNavalUnit(hull) ? classifyTier(hull) : 0
      comp.wtoffline_naval_ai__enabled = false
      return
    }
    if (comp.unit__className != bot.unit && !comp.unit__className.endswith($"/{bot.unit}")) {
      comp.wtoffline_naval_ai__enabled = false
      return
    }
    let tier = classifyTier(bot.unit)
    let slot = parseActorSlot(bot.actor, 0)
    let rules = rulesFor(bot.army)
    comp.wtoffline_naval_ai__enabled = enabled
    let tg = cfg?.targeting
    let focus = ["low", "standard", "aggressive", "focus"].indexof(tg?.playerFocus)
      ?? (rules.preset == "nightmare" ? 3 : rules.preset == "hardcore" ? 2 : 1)
    comp.wtoffline_naval_ai__targetBias = (tg?.enabled ?? true)
      ? (["off", "standard", "strong"].indexof(tg?.sameClassBias) ?? 1) : -1
    comp.wtoffline_naval_ai__playerFocus = bot.army == 1 ? 0 : focus
    comp.wtoffline_naval_ai__crossAggro = tg?.crossClassAggro ?? true
    comp.wtoffline_naval_ai__navigate = nav?.enabled ?? true
    comp.wtoffline_naval_ai__actor = bot.actor
    comp.wtoffline_naval_ai__classTier = tier
    comp.wtoffline_naval_ai__skill = rules.skill
    comp.wtoffline_naval_ai__crewSkillK = rules.crewSkillK
    comp.wtoffline_naval_ai__accuracy = rules.accuracy
    comp.wtoffline_naval_ai__rate = shootingRate(rules, tier)
    comp.wtoffline_naval_ai__formationSlot = slot
    comp.wtoffline_naval_ai__useShipBot = cfg?.useShipBotBehTree ?? true
    comp.wtoffline_naval_ai__treeName = tree
    comp.wtoffline_naval_ai__fixRespawn = cfg?.fixRespawnOrders ?? true
    comp.wtoffline_naval_ai__autoDamageControl = cfg?.enableAutoDamageControl ?? true
    comp.wtoffline_naval_ai__avoidTriplePenalty = rules.avoidTriple && (dc?.avoidTriplePenaltyOverlap ?? true)
    comp.wtoffline_naval_ai__dcInterval = max(0.25, min(5.0, (dc?.checkIntervalSec ?? 1.0) * rules.dcFactor))
    comp.wtoffline_naval_ai__dcOrder = dcOrder
    comp.wtoffline_naval_ai__stuckWindow = (nav?.stuckWindowSec ?? 20.0) * rules.windowFactor
    comp.wtoffline_naval_ai__deepStuckWindow = (nav?.deepWaterStuckWindowSec ?? 60.0) * rules.windowFactor
    comp.wtoffline_naval_ai__combatHoldSec = (nav?.combatHoldSec ?? 35.0).tofloat()
    comp.wtoffline_naval_ai__deepThreshold = (nav?.deepWaterThresholdMeters ?? 20.0).tofloat()
    comp.wtoffline_naval_ai__stuckMinMove = (nav?.stuckMinMoveMeters ?? 25.0).tofloat()
    comp.wtoffline_naval_ai__capitalArrival = (nav?.capitalArrivalRadiusMeters ?? 450.0).tofloat()
    comp.wtoffline_naval_ai__smallArrival = (nav?.smallArrivalRadiusMeters ?? 220.0).tofloat()
    comp.wtoffline_naval_ai__lookAhead = (nav?.shallowProbeLookAheadMeters ?? 250.0).tofloat()
    comp.wtoffline_naval_ai__minDepth = (nav?.minSafeWaterDepthMeters ?? 5.0).tofloat()
    comp.wtoffline_naval_ai__cruiseSpeedKmh = cruiseSpeedKmh(tier) * rules.speedFactor
    comp.wtoffline_naval_ai__boatsNearest = rules.aggression >= 35 && (split?.boatsPreferNearestCap ?? true)
    comp.wtoffline_naval_ai__destroyersSupport = rules.aggression >= 35 && (split?.destroyersSupportCaps ?? true)
    comp.wtoffline_naval_ai__capitalsFlank = flankFor(rules, split, tier)

    if (enabled && (diag?.inGameChatReport ?? false)) {
      let actorKey = bot.actor
      let prev = diagState.byActor?[actorKey] ?? { dc = -1, unstuck = 0, shallow = 0, goal = "" }
      let curDc = comp.wtoffline_naval_ai__lastDcAction
      let curUnstuck = comp.wtoffline_naval_ai__unstuckCount
      let curShallow = comp.wtoffline_naval_ai__shallowCount
      let curGoal = comp.wtoffline_naval_ai__lastGoal
      let tag = tierShortLabel(tier)
      let name = bot?.name ?? actorKey
      if (curUnstuck > prev.unstuck && (diag?.reportNavigation ?? true))
        emitDiagChat(cfg, "nav", $"[{tag}]{name} 搁浅/停滞脱困 #{curUnstuck}")
      else if (curShallow > prev.shallow && (diag?.reportNavigation ?? true))
        emitDiagChat(cfg, "nav", $"[{tag}]{name} 前方避浅转向 #{curShallow}")
      else if (curDc != prev.dc && curDc >= 0 && (diag?.reportDamageControl ?? true)) {
        let dcName = curDc == 2 ? "堵漏抽水" : curDc == 1 ? "灭火" : "模块维修"
        emitDiagChat(cfg, "dc", $"[{tag}]{name} 损管优先->{dcName}")
      }
      diagState.byActor[actorKey] <- { dc = curDc, unstuck = curUnstuck, shallow = curShallow, goal = curGoal }
    }
  })
}

return {
  isEnabled,
  confirmPlayerSpawn,
  isNavalUnit,
  classifyTier,
  cruiseSpeedKmh,
  syncActiveBattle,
  resolveBotRespawnTarget,
  applyNavalAmmo,
  applyStartProperties,
  addStartOrders,
  applyRespawnRequest,
  buildRespawnActions,
  tick
}
