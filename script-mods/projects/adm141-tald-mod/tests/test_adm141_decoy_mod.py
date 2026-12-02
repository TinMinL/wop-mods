"""Automated validation, compatibility, and co-existence tests for adm141_tald_decoy."""
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

PROJECT_DIR = Path(__file__).resolve().parents[1]
LOADER_DIR = PROJECT_DIR.parents[1]
PKG_DIR = PROJECT_DIR / "package/adm141_tald_decoy"
WINGMAN_PKG_DIR = LOADER_DIR / "projects/air-wingman-ac8-mod/package/air_wingman_ac8"
REAL_GAME_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")

sys.path.insert(0, str(LOADER_DIR))
import scriptmod  # noqa: E402
sys.path.insert(0, str(PROJECT_DIR / "tools"))
from generate_decoy_flightmodels import generate_all  # noqa: E402


FREE_NOTICE_TPL = """textareaNoTab{
  id:t='offline_free_notice'
  position:t='absolute'
  pos:t='pw-w-2@blockInterval, ph-h-1@buttonHeight-3@blockInterval'
  width:t='0.72pw'
  text-align:t='right'
  text:t='本游戏完全免费，如果你付费了，那么就是你被骗了。'
}
"""

SETTINGS_NUT = """let tpl = "%gui/offline/free_notice.tpl"
let obj = findObject("wnd_frame")
notice.show(true)
"""

CHAT_NUT = """let profile = require("%scripts/offline/profile.nut")
let radioAudio = require("%scripts/offline/radioaudio.nut")
function reset() {
  radioAudio.reset()
}
function send(text, mode = CHAT_MODE_TEAM) {
  if (text == "")
    return
}
function quick(id, squad = false) {
}
function tick() {
  reset()
  radioAudio.tick()
}
"""

AIRPARTICIPANTS_NUT = """let profile = require("%scripts/offline/profile.nut")
let aircraft = ecs.SqQuery("wtoffline_air_participant_intent", {
  comps_ro = [
    ["wtoffline_air_ai__contact", ecs.TYPE_EID]
  ]
})
function update(active, nativeRows, now, boundaryTracks) {
  let zoneClaims = [{}, {}, {}]
  objectives(function(_eid, comp) {
    if (name.contains("airfield") || inAirfieldDefense(comp.wtoffline_life__pos, defendedFields))
      return
  })
  aircraft(function(eid, comp) {
    local phase = 1
    local target = "battle_center"
  })
}

return {update, landing = @(eid) [5, 7].contains(states?[eid.tostring()].phase)}
"""

VOICEMESSAGES_NUT = """let { handlersManager } = require("%scripts/baseGuiHandlerManagerWT.nut")
let getCategoryLoc = @(category) loc($"voice_message_category/{category}")
function buildMenu(category, squad, targetName) {
  if (category == "") {
    for (local i = 0; i < NUM_FAVORITE_VOICE_MESSAGES; i++) {
    }
  }
  foreach (idx, record in voiceMessageNames) {
  }
  let callback = require("%scripts/offline/chat.nut").active() ? function(index) {
    let item = menu?[index]
  } : null
}
"""

TWSSTATE_NUT = """import "%rGui/interopGen.nut" as interopGen
interop.updateMlwsTarget <- function(index, x, y, _age0, age, enemy, _track, _launch, sector, _group_id, range_rel, _priority = null, _elev = null) {
}
interop.updateRwrTarget <- function(index, x, y, age0, age, enemy, track, launch, sector, group_id = null, range_rel = null, priority = null, elev = 0.0) {
}
interop.clearMlwsTargets <- function() {
}
"""

MISSIONBUILDER_NUT = """function build() {
  let player = sources.player
}
"""

PROFILE_NUT = """function publish(action, previous = null) {
}
"""

OFFLINE_AIR_PARTICIPANTS_DAS = """def wtoffline_air_participant_es(
                                var wtoffline_air_ai__diagnosticAge : float&)
  let cruise = phase == 1 || phase == 4 || wtoffline_air_ai__keepCruise
        if searching || (phase == 2 && wtoffline_air_ai__keepCruise)
          return
def wtoffline_air_cm_es(
  var wtoffline_air_ai__cmRadarCooldown : float&; var wtoffline_air_ai__cmRadarEpoch : int&)
  return
"""

UNIT_SPAWN_AND_ROUTE_DAS = """def terrain_es(
                                  var wtoffline_ai__airAvoiding : bool&)
  return
def cas_es(
                           var wtoffline_ai__casTargetIsAir : bool&;
                           var wtoffline_ai__airAttackTarget : das_string&)
  return
"""

UNITS_BLK = """import:t="%wtlibs/templates/essentials.blk"
base_unit{
  wtoffline_air_ai__avoiding:b=no
  wtoffline_air_ai__orderAge:r=0.0
  wtoffline_air_ai__diagnosticAge:r=0.0
  wtoffline_air_resource__enabled:b=no
}
"""


def _build_vromfs(root: Path, files: dict[str, bytes], out_path: Path, trailer: bytes, version=(2, 61, 0, 11)):
    BinFile, PlatformType, VromfsFile = scriptmod._load_codecs(root)
    with tempfile.TemporaryDirectory(prefix="adm141-vrom-") as tmp:
        src = Path(tmp) / "src"
        src.mkdir()
        for rel, data in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        raw = io.BytesIO()
        VromfsFile.pack_into(src, raw)
        size = raw.tell()
        raw.seek(0)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("wb") as stream:
            BinFile.pack_into(raw, stream, PlatformType.PC, version, True, True, size)
            stream.write(trailer)


def _unpack_member(root: Path, archive_path: Path, member_posix: str) -> bytes | None:
    BinFile, _, VromfsFile = scriptmod._load_codecs(root)
    with BinFile(archive_path) as packed:
        with VromfsFile(packed) as arc:
            for m in arc.meta.names_data:
                if m.as_posix() == member_posix:
                    buf = io.BytesIO()
                    arc.unpack_into(m, buf)
                    return buf.getvalue()
    return None


class Adm141DecoyModTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="adm141_sm_test_"))
        self.game_root = self.tmp / "game_root"
        (self.game_root / "client").mkdir(parents=True)
        (self.game_root / "data/client-base/2.61.0.11").mkdir(parents=True)
        (self.game_root / "tools").mkdir(parents=True)
        shutil.copyfile(
            REAL_GAME_ROOT / "tools/free_notice_policy.py",
            self.game_root / "tools/free_notice_policy.py",
        )

        ailist_text = """
selector{
  name:t="missionFighter"
  selectStrategy:t="ordered"
  flyToPos{
    speed:r=350.0
  }
}
"""
        ailist_bytes = scriptmod.serialize_ordered_blk(scriptmod.parse_blk_text(ailist_text), 1, REAL_GAME_ROOT)

        _build_vromfs(
            REAL_GAME_ROOT,
            {
                "game/wt_init.das": b"options no_aot\n",
                "game/es/offline_air_participants.das": OFFLINE_AIR_PARTICIPANTS_DAS.encode("utf-8"),
                "game/es/unit_spawn_and_route.das": UNIT_SPAWN_AND_ROUTE_DAS.encode("utf-8"),
            },
            self.game_root / "client/game.vromfs.bin",
            b"GAME_TR_" + bytes(range(248)),
        )
        _build_vromfs(
            REAL_GAME_ROOT,
            {
                "gui/offline/free_notice.tpl": FREE_NOTICE_TPL.encode("utf-8"),
                "scripts/offline/settings.nut": SETTINGS_NUT.encode("utf-8"),
                "scripts/offline/chat.nut": CHAT_NUT.encode("utf-8"),
                "scripts/offline/airparticipants.nut": AIRPARTICIPANTS_NUT.encode("utf-8"),
                "scripts/wheelmenu/voicemessages.nut": VOICEMESSAGES_NUT.encode("utf-8"),
                "reactivegui/twsstate.nut": TWSSTATE_NUT.encode("utf-8"),
                "scripts/offline/missionbuilder.nut": MISSIONBUILDER_NUT.encode("utf-8"),
                "scripts/offline/profile.nut": PROFILE_NUT.encode("utf-8"),
            },
            self.game_root / "client/gui.vromfs.bin",
            b"GUI_TR__" + bytes(range(248)),
        )
        _build_vromfs(
            REAL_GAME_ROOT,
            {
                "wtlibs/templates/units.blk": UNITS_BLK.encode("utf-8"),
                "gamedata/ai/ailist.blk": ailist_bytes,
            },
            self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            b"ACES_TR_" + bytes(range(248)),
        )
        shutil.copyfile(
            self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin",
            self.game_root / "client/aces.vromfs.bin",
        )

        self.orig_game_sha = scriptmod.sha256_file(self.game_root / "client/game.vromfs.bin")
        self.orig_gui_sha = scriptmod.sha256_file(self.game_root / "client/gui.vromfs.bin")
        self.orig_aces_sha = scriptmod.sha256_file(self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin")
        cb = {
            "clientVersion": "2.61.0.11",
            "gameSHA256": self.orig_game_sha,
            "guiSHA256": self.orig_gui_sha,
            "acesSHA256": self.orig_aces_sha,
            "modsFingerprint": "clean-test",
            "resourceBuild": {
                "schemaVersion": 1,
                "clientVersion": "2.61.0.11",
                "baseAcesArchive": "data/client-base/2.61.0.11/aces.vromfs.bin",
                "baseAcesSHA256": self.orig_aces_sha,
            },
        }
        scriptmod.atomic_write_json(self.game_root / "data/client-build.json", cb)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_static_rules_and_syntax(self):
        generate_all()
        manifest = json.loads((PKG_DIR / "script_mod.json").read_text(encoding="utf-8-sig"))
        defaults = json.loads((PKG_DIR / "config/defaults.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(manifest["id"], "adm141_tald_decoy")
        self.assertEqual(manifest["version"], "0.3.2-mvp")
        self.assertEqual(defaults["configVersion"], 2)
        self.assertEqual(defaults["decoyClassA"], "mod_adm141_decoy_a")
        self.assertEqual(defaults["decoyClassC"], "mod_adm141_decoy_c")
        self.assertIn("enabled", defaults)
        self.assertIn("defaultAtgmVariant", defaults)
        self.assertIn("requireAdm141Loadout", defaults)
        self.assertGreater(defaults["maxActiveDecoys"], 0)

        for das_path in (PKG_DIR / "files/game").glob("*.das"):
            txt = das_path.read_text(encoding="utf-8")
            self.assertNotIn("reinterpret<", txt, f"Forbidden raw pointer cast in {das_path.name}")
            self.assertNotIn("0x", txt, f"Forbidden hardcoded hex offset in {das_path.name}")
            self.assertIsNone(re.search(r"\bvariant\s*:", txt), f"Reserved keyword 'variant' in {das_path.name}")
            if das_path.name == "mod_adm141_decoy.das":
                self.assertIn("own.eid != unit.eid", txt)
                self.assertIn("var unit__ref : UnitRef&", txt)
                self.assertIn("flight_model_setVelocityRough", txt)

        nut_txt = (PKG_DIR / "files/gui/mod_adm141_decoy.nut").read_text(encoding="utf-8")
        self.assertEqual(nut_txt.count("{"), nut_txt.count("}"))
        self.assertEqual(nut_txt.count("("), nut_txt.count(")"))
        self.assertIn("tryHandleChatCommand", nut_txt)
        self.assertIn("mode auto", nut_txt)
        self.assertIn("wtoffline_adm141__modeOverride", nut_txt)
        self.assertIn("if (playerSyncQuery != null)", nut_txt)
        self.assertIn('comp.unit__missionName.startswith("adm141_decoy_")', nut_txt)

        fm_a = (PKG_DIR / "files/aces/mod_adm141_decoy_a.blk").read_text(encoding="utf-8")
        fm_c = (PKG_DIR / "files/aces/mod_adm141_decoy_c.blk").read_text(encoding="utf-8")
        self.assertIn('"model":t = "adm141a_deployed"', fm_a)
        self.assertIn('"model":t = "adm141c_deployed"', fm_c)
        self.assertNotIn("commonWeapons", fm_a)
        self.assertNotIn("commonWeapons", fm_c)
        for fm_txt in (fm_a, fm_c):
            self.assertNotIn("thisIsFakeDM", fm_txt)
            self.assertIn('"radarCrossSectionAspectMultFront":r =', fm_txt)
            for req_dm in ('"fuse_dm"', '"wing_l_dm"', '"engine1_dm"', '"pilot_dm"'):
                self.assertIn(req_dm, fm_txt)

        behtree_txt = (PKG_DIR / "files/aces/offline_adm141_decoy.blk").read_text(encoding="utf-8")
        parsed = scriptmod.parse_blk_text(behtree_txt)
        self.assertTrue(any(child.block_type == "selector" for child in parsed.children))

    def test_standalone_and_coexistence_with_wingman_and_restore(self):
        # 1. Check real-client compatibility read-only first
        compat = scriptmod.check_compat(REAL_GAME_ROOT, PKG_DIR)
        self.assertTrue(compat["compatible"], f"Real client compat check failed: {compat}")

        # 2. Standalone install + enable + verify + runtimeConfig check
        inst = scriptmod.install_mod(self.game_root, PKG_DIR)
        self.assertEqual(inst["id"], "adm141_tald_decoy")
        en = scriptmod.enable_mod(self.game_root, "adm141_tald_decoy", no_process_check=True, skip_v16_rebuild=True)
        self.assertEqual(en["enabled"], ["adm141_tald_decoy"])
        ver = scriptmod.verify_installation(self.game_root)
        self.assertTrue(ver["verified"])
        self.assertEqual(ver["enabled"], ["adm141_tald_decoy"])

        cfg_path = self.game_root / "work/mod-runtime/script-mods/adm141_tald_decoy.json"
        self.assertTrue(cfg_path.is_file())
        self.assertTrue(json.loads(cfg_path.read_text(encoding="utf-8"))["enabled"])

        # 3. Co-exist with air_wingman_ac8 on the same synthetic client
        if WINGMAN_PKG_DIR.is_dir():
            inst2 = scriptmod.install_mod(self.game_root, WINGMAN_PKG_DIR)
            self.assertEqual(inst2["id"], "air_wingman_ac8")
            en2 = scriptmod.enable_mod(self.game_root, "air_wingman_ac8", no_process_check=True, skip_v16_rebuild=True)
            self.assertEqual(set(en2["enabled"]), {"adm141_tald_decoy", "air_wingman_ac8"})
            ver2 = scriptmod.verify_installation(self.game_root)
            self.assertTrue(ver2["verified"])
            self.assertEqual(set(ver2["enabled"]), {"adm141_tald_decoy", "air_wingman_ac8"})

            chat_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/chat.nut")
            chat_txt = chat_bytes.decode("utf-8")
            self.assertIn("mod_adm141_decoy.nut", chat_txt)
            self.assertIn("mod_air_wingman_orders.nut", chat_txt)

            airp_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "client/gui.vromfs.bin", "scripts/offline/airparticipants.nut")
            airp_txt = airp_bytes.decode("utf-8")
            self.assertIn("mod_adm141_decoy.nut", airp_txt)
            self.assertIn("mod_air_wingman_orders.nut", airp_txt)

            units_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin", "wtlibs/templates/units.blk")
            units_txt = units_bytes.decode("utf-8")
            self.assertIn("wtoffline_adm141__modEnabled:b=yes", units_txt)
            self.assertIn("wtoffline_adm141__modeOverride:i=-1", units_txt)
            self.assertIn("wtoffline_adm141_decoy{", units_txt)
            self.assertIn("wtoffline_adm141_decoy__cruiseAltM:r=-100000.0", units_txt)
            self.assertIn("wtoffline_wingman__modEnabled:b=yes", units_txt)

            ailist_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin", "gamedata/ai/ailist.blk")
            _, ailist_root = scriptmod.parse_ordered_blk(ailist_bytes, REAL_GAME_ROOT)
            ailist_labels = {child.label() for child in ailist_root.children}
            self.assertIn("selector:offlineAdm141Decoy", ailist_labels)
            self.assertIn("selector:offlineAirWingman_f0_s0", ailist_labels)

            fm_a_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin", "gamedata/flightmodels/mod_adm141_decoy_a.blk")
            fm_c_bytes = _unpack_member(REAL_GAME_ROOT, self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin", "gamedata/flightmodels/mod_adm141_decoy_c.blk")
            self.assertIn(b'adm141a_deployed', fm_a_bytes)
            self.assertIn(b'adm141c_deployed', fm_c_bytes)

        # 4. Disable & restore-all must bring all archives back byte-for-byte
        scriptmod.restore_all(self.game_root, no_process_check=True, skip_v16_rebuild=True)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/game.vromfs.bin"), self.orig_game_sha)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "client/gui.vromfs.bin"), self.orig_gui_sha)
        self.assertEqual(scriptmod.sha256_file(self.game_root / "data/client-base/2.61.0.11/aces.vromfs.bin"), self.orig_aces_sha)


if __name__ == "__main__":
    unittest.main()
