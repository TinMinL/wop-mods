// Run the shipped JSON helper and settings callbacks. Only the game JSON codec,
// scene objects and command-line argument binding are substituted in this VM.
const fs = require("node:fs");
const path = require("node:path");
const [runner, jsonModule, sessionConfig] = process.argv.slice(2);
const source = fs.readFileSync(path.join(__dirname, "../package/naval_ai_overhaul/files/gui/mod_naval_settings.nut"), "utf8");
const std = fs.readFileSync(jsonModule, "utf8");
const root = sessionConfig ? "/fixture/work/community-mod-sessions/session-0123456789abcdef0123456789abcdef" : "/fixture";
const target = root + "/work/mod-runtime/script-mods/naval_ai_overhaul.json";
const original = {enabled: true, customOther: {mode:"preserve"}, mixedRoster:{enabled:false}};
const program = `
let io = require("io")
let math = require("math")
let format = require("string").format
function read(file) {
  let f = io.file(file,"rt")
  let text = f.readblob(f.len()).as_string()
  f.close()
  return text
}
// Fixtures contain JSON tables, arrays, scalar values and simple identifier strings.
function encode(value) {
  if (typeof value == "array") return "[" + ",".join(value.map(encode)) + "]"
  if (typeof value == "table") {
    let parts = []
    foreach (k,v in value) parts.append(encode(k)+":"+encode(v))
    return "{"+",".join(parts)+"}"
  }
  return typeof value == "string" ? format("%c%s%c",34,value,34) : value.tostring()
}
let std = compilestring(${JSON.stringify(std)}, "std/json.nut", {io,
  String=require("types").String, read_text_from_file=read,
  parse_json=@(str) compilestring("return "+str,"fixture-json")(),
  object_to_json_string=@(v,_pretty) encode(v)
})()
let elements = {}
function element(id) {
  if (!(id in elements)) elements[id] <- {value=0,visible=true, isValid=@() true,
    setValue=function(v){this.value=v},getValue=function(){return this.value},show=function(v){this.visible=v}}
  return elements[id]
}
let scene = {findObject=element}
let mockGui = {replaceContentFromText=@(_p,_m,_len,_h) null}
let handler = {scene,guiScene=mockGui}
let markup = {renderCached=function(_name, view){
  assert(view.teams.len()==2 && view.teams[0].fields.len()==5)
  return "fixture"
}}
local fail = false
let api = compilestring(${JSON.stringify(source)},"mod_naval_settings.nut", {
  get_arg_value_by_name=@(_key) ${JSON.stringify(root)}, loadJson=std.loadJson,
  saveJson=@(file,data,opts) fail && !file.endswith(".prev") ? false : std.saveJson(file,data,opts),
  log=@(_s) null, min=math.min,max=math.max,require=@(_path) {handyman=markup}
})()
api.fill(handler)
if (${sessionConfig ? "true" : "false"}) {
  element("offline_naval_enemy_preset").setValue(6)
  element("offline_naval_ally_preset").setValue(0)
  element("offline_naval_fleet_size").setValue(3)
  element("offline_naval_fleet_count").setValue(28)
  api.save(handler)
  assert(element("offline_naval_status").value == "已保存，下场海战生效")
  elements.clear()
  api.fill(handler)
  assert(element("offline_naval_enemy_preset").value == 6 && element("offline_naval_ally_preset").value == 0)
  assert(element("offline_naval_fleet_count").value == 28)
} else {
  assert(element("offline_naval_fleet_size").value==2 && element("offline_naval_player_boost").value==1)
  assert(element("offline_naval_enemy_preset").value==1 && !element("offline_naval_ally_custom").visible)
  element("offline_naval_enemy_preset").setValue(5)
  element("offline_naval_enemy_gunnery").setValue(97)
  element("offline_naval_enemy_damageControl").setValue(0)
  element("offline_naval_ally_preset").setValue(4)
  element("offline_naval_fleet_size").setValue(3)
  element("offline_naval_fleet_count").setValue(27)
  element("offline_naval_player_boost").setValue(0)
  api.update(handler)
  assert(element("offline_naval_enemy_custom").visible && !element("offline_naval_ally_custom").visible)
  assert(element("offline_naval_enemy_gunnery_value").value=="97")
  api.save(handler)
  assert(element("offline_naval_status").value=="已保存，下场海战生效",element("offline_naval_status").value)
  elements.clear()
  api.fill(handler)
  assert(element("offline_naval_enemy_preset").value==5 && element("offline_naval_enemy_gunnery").value==97)
  assert(element("offline_naval_fleet_count").value==27 && element("offline_naval_player_boost").value==0)
  assert(element("offline_naval_ally_preset").value==4 && element("offline_naval_enemy_damageControl").value==0)
  element("offline_naval_mode").setValue(0)
  element("offline_naval_fleet_size").setValue(4)
  element("offline_naval_roster").setValue(1)
  element("offline_naval_bias").setValue(2)
  element("offline_naval_focus").setValue(3)
  foreach (key in ["berth","target","aggro","ammo","dc","nav","tree","respawn"])
    element($"offline_naval_{key}").setValue(0)
  element("offline_naval_ally_preset").setValue(6)
  api.save(handler)
  let off = api.readConfig()
  assert(!off.enabled && !off.fleetSize.enabled && !off.targeting.crossClassAggro)
  assert(off.targeting.playerFocus=="aggressive" && off.targeting.sameClassBias=="strong")
  assert(off.mixedRoster.enabled && !off.mixedRoster.ignoreBattleRatingLimit && off.mixedRoster.matchBattleRatingBand)
  assert(!off.navigationSafety.enabled && !off.ammoPolicy.enabled && !off.berthSeparation.enabled)
  assert(!off.targeting.enabled && !off.enableAutoDamageControl && !off.useShipBotBehTree && !off.fixRespawnOrders)
  assert(api.rules(off,"ally").preset=="nightmare" && api.rules(off,"ally").skill==4)
  elements.clear()
  api.fill(handler)
  assert(element("offline_naval_mode").value==0 && element("offline_naval_fleet_size").value==4)
  element("offline_naval_mode").setValue(1)
  element("offline_naval_roster").setValue(2)
  api.save(handler)
  assert(api.readConfig().mixedRoster.ignoreBattleRatingLimit && !api.readConfig().mixedRoster.matchBattleRatingBand)
  element("offline_naval_roster").setValue(0)
  element("offline_naval_ally_preset").setValue(4)
  api.save(handler)
  fail=true
  element("offline_naval_enemy_preset").setValue(0)
  api.save(handler)
  assert(element("offline_naval_status").value.contains("失败"))
}
print("SETTINGS_OK")
`;
(async()=>{
  const bytes=[];
  const sink=b=>{if(b!==null)bytes.push(b);};
  const vm=await require(path.resolve(runner))({preRun:[m=>m.FS.init(null,sink,sink)]});
  vm.FS.mkdirTree(path.posix.dirname(target));
  vm.FS.writeFile(target,sessionConfig ? fs.readFileSync(sessionConfig,"utf8") : JSON.stringify(original));
  const rc=vm.ccall("quirrel_eval","number",["string","number"],[program,5000]);
  const output=Buffer.from(bytes).toString("utf8");
  if(rc || !output.includes("SETTINGS_OK")) throw Error(output);
  const saved=JSON.parse(vm.FS.readFile(target,{encoding:"utf8"}));
  if(sessionConfig) {
    fs.writeFileSync(sessionConfig,vm.FS.readFile(target));
  } else if(saved.customOther.mode!=="preserve" || saved.mixedRoster.enabled!==false ||
     saved.navalAiDifficulty.enemy.preset!=="custom" || saved.navalAiDifficulty.ally.preset!=="hardcore" || saved.fleetSize.perTeam!==27 || saved.playerSpawnBoost.enabled!==false)
    throw Error("Runtime JSON round-trip mismatch");
  console.log("SETTINGS_OK");
})().catch(e=>{console.error(e);process.exitCode=1;});
