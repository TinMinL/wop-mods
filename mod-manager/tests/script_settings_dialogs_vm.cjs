// Execute the game popup classes with a minimal game handler and settings API.
const fs = require("node:fs");
const path = require("node:path");
const [runner, ...files] = process.argv.slice(2);
const modules = files.map(file => fs.readFileSync(file, "utf8").replace(/^from .*$/gm, ""));
const lines = [
  "let Window = class {}",
  "local fills = 0",
  "local saves = 0",
  "local updates = 0",
  "local last = null",
  "let mocks = {fill=@(_self) ++fills, save=@(_self) ++saves, update=@(_self) ++updates}",
  "let register = @(_name,_handler) null",
  "let loader = function(Handler) { last = Handler(); last.initScreen() }",
  "let env = {BaseGuiHandlerWT=Window, handlerType={MODAL=2}, loadHandler=loader, register_gui_handler=register, require=@(_path) mocks}",
];
for (const [i, source] of modules.entries()) {
  lines.push("local dialog" + i + " = compilestring(" + JSON.stringify(source) + ", \"settings-window\", env)()");
  lines.push("dialog" + i + ".open()");
  lines.push("assert(last.wndType == 2 && last.sceneTplName.endswith(\"_settings_window.tpl\"))");
  lines.push(i === 0 ? "last.onOfflineSaveNavalDifficulty(); last.onOfflineNavalDifficulty()"
                     : "last.onOfflineSaveWingmanSettings()");
}
lines.push("assert(fills == 2 && saves == 2 && updates == 1); print(\"DIALOGS_OK\")");
(async () => {
  const chars = [];
  const logger = b => { if (b !== null) chars.push(b); };
  const vm = await require(path.resolve(runner))({ preRun: [m => m.FS.init(null, logger, logger)] });
  const rc = vm.ccall("quirrel_eval", "number", ["string", "number"], [lines.join("\n"), 5000]);
  const out = Buffer.from(chars).toString("utf8");
  if (rc || !out.includes("DIALOGS_OK")) throw new Error(out);
  console.log("DIALOGS_OK");
})().catch(err => { console.error(err); process.exitCode = 1; });
