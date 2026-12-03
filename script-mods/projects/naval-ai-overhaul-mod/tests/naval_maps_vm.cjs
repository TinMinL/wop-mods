// Run the production berth allocator with both native sides of each fleet map.
const fs = require("node:fs");
const path = require("node:path");
const [runner, dataDir] = process.argv.slice(2);
const load = name => JSON.parse(fs.readFileSync(path.join(dataDir, name), "utf8"));
const layouts = Object.entries(load("arcade-naval-spawns.json"))
  .filter(([, teams]) => teams["1"].ships || teams["1"].boats);
if (layouts.length !== 152) throw Error("Unexpected fleet map count " + layouts.length);
const worlds = new Map(load("mode-worlds/catalog.json").maps.map(m => [m.id,m]));
const pkg = path.resolve(__dirname, "../package/naval_ai_overhaul");
const ratios = JSON.parse(fs.readFileSync(path.join(pkg, "config/defaults.json"))).mixedRoster.ratios;
const source = fs.readFileSync(path.join(pkg, "files/gui/mod_naval_ai.nut"), "utf8")
  .replace("  isEnabled,", "  isEnabled, planTeamBerths, computeBucketQuotas,");
const literal = value => Array.isArray(value) ? "[" + value.map(literal).join(",") + "]"
  : value && typeof value === "object" ? "{" + Object.entries(value).map(([k,v]) =>
    "[" + JSON.stringify(k) + "]=" + literal(v)).join(",") + "}" : JSON.stringify(value);

// Keep the original horizontal coordinates and heading. Capacity is computed independently
// of the mod. One player berth per selectable group is reserved on the allied side.
const key = tm => tm[3][0].toFixed(2) + ":" + tm[3][2].toFixed(2);
let truncated = 0;
function fixture([name, native]) {
  const sides = {};
  let teamLimit = 28;
  for (const army of ["1", "2"]) {
    const points = native[army];
    const reserved = {};
    const keys = new Set();
    for (const [group, rows] of Object.entries(points)) {
      if (army === "1") {
        const chosen = rows.find(p => !keys.has(key(p.tm)));
        if (chosen) { reserved[group] = [chosen]; keys.add(key(chosen.tm)); }
      }
    }
    const available = new Set(Object.values(points).flat().filter(p =>
      !keys.has(key(p.tm)) && Math.hypot(p.tm[0][0],p.tm[0][2]) > 0.000001).map(p => key(p.tm)));
    teamLimit = Math.min(teamLimit, available.size + (army === "1" ? 1 : 0));
    sides[army] = { reserved, capacity: available.size };
  }
  truncated += [16,20,24,28].filter(n => n > teamLimit).length;
  const {captures, blueSpawn, redSpawn} = worlds.get(name);
  return {name, native, sides, teamLimit, captures, blueSpawn, redSpawn};
}

const code = (rows) => `
let math = require("math")
let imports = {
  require = @(name) name.endswith("mod_naval_settings.nut") ? {rules = @(_c,_s) {}} : {}
  ecs = { SqQuery = @(_n,_q) null, TYPE_STRING=0, TYPE_BOOL=0, TYPE_INT=0, TYPE_FLOAT=0 }
  DataBlock = @() null, Point3 = @(x,y,z) {x,y,z}, get_arg_value_by_name = @(_n) null
  get_mission_time = @() 0, CHAT_MODE_SQUAD=0, loadJson=@(_p,_o) null, log=@(_s) null
  floor=math.floor, sqrt=math.sqrt, min=math.min, max=math.max
}
let mod = compilestring(${JSON.stringify(source)}, "mod_naval_ai.nut", imports)()
let kinds = ["boat","destroyer","cruiser","battleship"]
let ratios = ${literal(ratios)}
local deltaSum = 0.0
local comparisons = 0
local deeper = 0
let adjacent = [[0,0,0.0],[0,0,0.0],[0,0,0.0]]
function nearDistance(point, map) {
  let p = point.tm[3]
  let center = [(map.blueSpawn[3][0]+map.redSpawn[3][0])*0.5,0,
    (map.blueSpawn[3][2]+map.redSpawn[3][2])*0.5]
  let centers = map.captures.len() == 0 ? [center] : map.captures.map(@(c) c.tm[3])
  return centers.reduce(@(d,c) math.min(d,math.sqrt((p[0]-c[0])*(p[0]-c[0])+(p[2]-c[2])*(p[2]-c[2]))),1.0e20)
}
foreach (map in ${literal(rows)}) {
  foreach (army in [1,2]) {
    let info = map.sides[army.tostring()]
    let original = map.native[army.tostring()]
    let reserved = {}
    let pointKey = @(p) $"{p.tm[3][0]},{p.tm[3][2]}"
    foreach (points in info.reserved) foreach (p in points) reserved[pointKey(p)] <- true
    let ships = {}
    foreach (p in original?.ships ?? []) if (!(pointKey(p) in reserved)) ships[pointKey(p)] <- true
    let authored = {}
    foreach (points in original) foreach (p in points) authored[pointKey(p)] <- true
    foreach (requested in [16,20,24,28]) {
      let count = math.min(requested,map.teamLimit) - (army == 1 ? 1 : 0)
      let boats = array(count,{})
      let quotas = mod.computeBucketQuotas(count,kinds,ratios)
      let allocated = mod.planTeamBerths(map.native,map.__merge({ playerNativeSpawnPoints=info.reserved }),
        army,boats,quotas,false,true)
      assert(allocated != null && allocated.len()==count, map.name)
      let used = clone reserved
      let seen = {boat=0,battleship=0}
      let distances = {battleship=[],cruiser=[],destroyer=[],boat=[]}
      foreach (berth in allocated) {
        let all = [berth.opening]
        all.extend(berth.alternates.values())
        foreach (p in all) {
          let k = pointKey(p)
          assert(k in authored && !(k in used), map.name)
          used[k] <- true
        }
        assert(berth.bucket == "boat" || pointKey(berth.opening) in ships, map.name)
        if (berth.bucket in seen) seen[berth.bucket]++
        if (berth.bucket in distances) distances[berth.bucket].append(nearDistance(berth.opening,map))
      }
      if (requested == 24) {
        let avg = @(arr) arr.reduce(@(total,d) total+d,0.0)/arr.len()
        foreach (idx, near in ["cruiser","destroyer","boat"]) {
          let far = ["battleship","cruiser","destroyer"][idx]
          if (distances[near].len()==0 || distances[far].len()==0)
            continue
          let gap = avg(distances[far])-avg(distances[near])
          adjacent[idx][0]++
          if (gap > 0.0) adjacent[idx][1]++
          else print($"LAYER_ORDER {map.name} army={army} {far}>{near} gap={gap};")
          adjacent[idx][2] += gap
        }
      }
      if (requested == 24 && distances.battleship.len()>0 && distances.destroyer.len()>0) {
        let avg = @(arr) arr.reduce(@(total,d) total+d,0.0)/arr.len()
        let delta = avg(distances.battleship)-avg(distances.destroyer)
        comparisons++
        if (delta>0) deeper++
        deltaSum += delta
      }
      assert(seen.boat >= (count+3)/4, map.name)
      assert(seen.battleship >= math.min(ships.len(),(count+2)/3), map.name)
    }
    let excess = array(info.capacity+1,{})
    assert(mod.planTeamBerths(map.native,{playerNativeSpawnPoints=info.reserved},
      army,excess,array(excess.len(),"boat"),false,false)==null,map.name)
  }
}
foreach (i, layer in adjacent)
  print($"LAYER_STAT {i} {layer[0]} {layer[1]} {layer[2]};")
print($"MAP_BATCH_OK {comparisons} {deeper} {deltaSum}")
`;

(async () => {
  let bytes = [];
  const sink = b => { if (b !== null) bytes.push(b); };
  const vm = await require(path.resolve(runner))({preRun:[m => m.FS.init(null,sink,sink)]});
  let comparisons=0, deeper=0, total=0;
  const layers = [[0,0,0],[0,0,0],[0,0,0]];
  for (let start = 0; start < layouts.length; start += 4) {
    bytes = [];
    const program = code(layouts.slice(start,start+4).map(fixture));
    const result = vm.ccall("quirrel_eval","number",["string","number"],[program,30000]);
    const output = Buffer.from(bytes).toString("utf8");
    const match = output.match(/MAP_BATCH_OK (\d+) (\d+) ([\d.Ee+-]+)/);
    if (result || !match) throw Error(layouts[start][0]+" "+output);
    for (const m of output.matchAll(/LAYER_STAT (\d) (\d+) (\d+) ([\d.Ee+-]+);/g)) {
      for (let i=0; i<3; i++) layers[Number(m[1])][i] += Number(m[i+2]);
    }
    if (output.includes("LAYER_ORDER")) console.log(output.match(/LAYER_ORDER [^;]+;/g).join("\n"));
    comparisons += Number(match[1]); deeper += Number(match[2]); total += Number(match[3]);
  }
  if (total/comparisons < 100 || comparisons !== deeper) throw Error("Separation failed: "+[comparisons,deeper,total]);
  for (const [count, passed] of layers)
    if (count < 250 || count !== passed) throw Error("Adjacent layers out of order: "+JSON.stringify(layers));
  console.log("24v24 measured side comparisons="+comparisons+" farther="+deeper+" meanDifferenceM="+(total/comparisons).toFixed(1));
  console.log("ADJACENT_LAYERS "+JSON.stringify(layers.map(([count,passed,gap])=>[count,passed, +(gap/count).toFixed(1)])));
  if (!truncated) throw Error("Small maps never exercised");
  console.log("MAPS_OK maps=152 teamPlans=1216 overCapacityRejected=304 truncatedScenarios="+truncated);
})().catch(e=>{ console.error(e); process.exitCode=1; });
