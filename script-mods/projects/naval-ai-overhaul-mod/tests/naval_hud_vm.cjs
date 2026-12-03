// Execute addScore from the patched game archive with a synchronous ledger reply.
const fs = require("node:fs");
const path = require("node:path");
const [runner, source] = process.argv.slice(2);
const fn = fs.readFileSync(source, "utf8");
const program = `
local enabled = true
let battle = {id="one", modeRules={group="fleet"}, useActionRewards=true, hudRewardQuotes={}}
let messages = []
let sent = []
let pay = {silver=2400,experience=200}
let profile = {getProfile=@() {activeBattle=battle},getUnitGroup=@(name) name,
  applyCommand=function(_op,action,callback) {
    sent.append(action)
    callback(true,{profile={activeBattle={actionRewards={ [action.eventId]=pay }}}})
  }}
let bindings = {profile, isStandardAirMode=@(a) a.modeRules.group=="aviation", airMissionScore=@(_a,_s,_k,n,_c) n, countersFor=@(row) row,
  worldTargets={get=@(_k) null},unitGroup=@(name) name,unitClass=@(name) name,
  scoutingCodes={},fatalFeedback={},SUPPORT_ACTOR="support",get_mission_time=@() 1,
  require=@(_path) {isEnabled=@(_active) enabled},sourceLife=@(_a,_r) null,sourceEid=@(_r) 0,
  isActive=@() true,eventbus_send=@(_name,msg) messages.append(msg),log=@(_s) null}
foreach (i,k in ["KILL","KILL_GROUND","KILL_HUMAN","ASSIST","SEVERE_DAMAGE","CAPTURE_ZONE","DEATH",
  "UNIT_DAMAGE","CRITICAL_HIT","OBJECTIVE"])
  bindings["EXP_EVENT_"+k] <- i+1
let add = compilestring(${JSON.stringify(fn + "\nreturn addScore")},"archive:addScore",bindings)()
foreach (mode in ["fleet","aviation","army"])
  foreach (on in [true,false])
    foreach (group in ["ships","boats","army","aviation"])
      foreach (cached in [true,false]) {
        enabled = on
        battle.modeRules.group = mode
        battle.hudRewardQuotes = cached ? {source={kill={ [group]=pay }}} : {}
        let row = {aircraftName="source",actorName="player",uid="p",isLocal=true,score=0,
          scoreForExpEvents={},assists=0,captures=0}
        let points = group=="army" ? 180 : group=="aviation" ? 450 : 30
        let nativeCode = group=="army" ? bindings.EXP_EVENT_KILL_GROUND : bindings.EXP_EVENT_KILL
        let expected = mode=="fleet" && on && ["boats","ships"].contains(group) ? bindings.EXP_EVENT_KILL_GROUND : nativeCode
        messages.clear()
        sent.clear()
        add(row,"kill",points,group,{id="1",target=group})
        assert(messages.len()==1 && messages[0].messageCode==expected && messages[0].experience==pay.experience)
        assert(row.score==points && row.scoreForExpEvents[$"event{nativeCode}"]==points)
        assert(sent.len()==1 && sent[0].score==points)
      }
print("NAVAL_HUD_OK")
`;
(async () => {
  const output = [];
  const sink = byte => { if (byte !== null) output.push(byte); };
  const vm = await require(path.resolve(runner))({preRun: [m => m.FS.init(null, sink, sink)]});
  const result = vm.ccall("quirrel_eval","number",["string","number"],[program,5000]);
  const message = Buffer.from(output).toString("utf8");
  if (result || !message.includes("NAVAL_HUD_OK")) throw Error(message);
  console.log("NAVAL_HUD_OK");
})().catch(error => { console.error(error); process.exitCode = 1; });
