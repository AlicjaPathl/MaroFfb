import json
import os
import tempfile
import unittest
import zipfile

from build import build_mod, check_syntax, validate_mod
from connectEngine.discovery import GameEntry, GamePlatform
from connectEngine.installer import InstallStatus, ModInstaller
from connectEngine.protocol import MaroProtocol, MusicCmdPacket, PROTOCOL_VERSION, TelemetryPacket
from ffbEngine.engine import FFBPhysicsEngine
from osEngine.fs import FSBridge


class TestMaroFfbV1(unittest.TestCase):
    def test_protocol_roundtrip(self):
        proto = MaroProtocol()
        pkt = proto.make_telemetry(game="FS25", speed=42.5, rpm=1800, gear=12, physGear=4, splitter=6, mass=8.5, slip=0.12, steer=0.25)
        raw = proto.encode(pkt)
        decoded = proto.parse(raw)
        self.assertIsInstance(decoded, TelemetryPacket)
        self.assertEqual(decoded.proto, PROTOCOL_VERSION)
        self.assertEqual(decoded.game, "FS25")
        self.assertAlmostEqual(decoded.speed, 42.5)

        cmd = proto.make_music_cmd(channel="2.50", track="Test Track", url="https://music.youtube.com/watch?v=abc", pos=15.5, playing=True, isHost=True)
        parsed_cmd = proto.parse(proto.encode(cmd))
        self.assertIsInstance(parsed_cmd, MusicCmdPacket)
        self.assertEqual(parsed_cmd.channel, "2.50")
        self.assertTrue(parsed_cmd.playing)

    def test_physics_engine_bounds(self):
        eng = FFBPhysicsEngine()
        for terrain in ("grass", "field", "asphalt", "gravel"):
            eng.set_terrain(terrain)
            force = eng.compute({"speed": 35.0, "rpm": 1900, "slip": 0.4, "mass": 12.0, "steer": 0.5}, dt=0.02)
            self.assertGreaterEqual(force, -32767)
            self.assertLessEqual(force, 32767)

    def test_highway_straight_stability(self):
        eng = FFBPhysicsEngine()
        eng.set_terrain("asphalt")
        forces = [
            eng.compute({"speed": 85.0, "rpm": 1800, "slip": 0.0, "mass": 15.0, "steer": 0.0, "gear": 8}, dt=0.02)
            for _ in range(30)
        ]
        self.assertLess(max(abs(f) for f in forces), 800)

    def test_build_fs22_and_fs25_archives(self):
        self.assertTrue(check_syntax())
        for target, expected_name in (("fs22", "FS22_maroFfb.zip"), ("fs25", "FS25_maroFfb.zip")):
            out = build_mod(target)
            self.assertTrue(out.is_file())
            self.assertEqual(out.name, expected_name)
            self.assertTrue(validate_mod(target))

    def test_installer_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            mods_dir = os.path.join(tmp, "mods")
            entry = GameEntry(
                game_id="FS25",
                platform=GamePlatform.MANUAL,
                game_dir=tmp,
                mods_dir=mods_dir,
                label="Test FS25",
                found=True,
            )
            installer = ModInstaller()
            res = installer.install(entry)
            self.assertIn(res.status, (InstallStatus.OK, InstallStatus.UPDATED))
            self.assertTrue(installer.is_installed(entry))
            self.assertEqual(installer.get_installed_version(entry), "1.1.0.0")

            rem = installer.uninstall(entry)
            self.assertEqual(rem.status, InstallStatus.REMOVED)
            self.assertFalse(installer.is_installed(entry))

    def test_fs_bridge_telemetry_game_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            game_dir = os.path.join(tmp, "FarmingSimulator2025", "modSettings")
            os.makedirs(game_dir, exist_ok=True)
            tel_file = os.path.join(game_dir, "maroffb_telemetry.json")
            with open(tel_file, "w", encoding="utf-8") as f:
                json.dump({"speed": 18.0, "rpm": 1200}, f)

            bridge = FSBridge(udp_port=0)
            bridge.telemetry_paths = [tel_file]
            ok, data = bridge.poll_telemetry()
            bridge.close()
            self.assertTrue(ok)
            self.assertEqual(bridge.active_game, "FS25")
            self.assertEqual(data["speed"], 18.0)

    def test_updater_version_and_asset_selection(self):
        from connectEngine.updater import compute_sha256, parse_sha256sums, parse_version, select_best_asset

        self.assertGreater(parse_version("v2.0.1"), parse_version("2.0.0"))
        self.assertGreater(parse_version("2.1.0"), parse_version("v2.0.9"))
        self.assertEqual(parse_version("v2.0.0"), (2, 0, 0))

        assets = [
            {"name": "MaroFFB_Studio_Windows.exe", "browser_download_url": "https://ex/win.exe", "size": 10},
            {"name": "MaroFFB_Studio_Setup.exe", "browser_download_url": "https://ex/setup.exe", "size": 20},
            {"name": "maroffb-studio_2.0.0_amd64.deb", "browser_download_url": "https://ex/pkg.deb", "size": 30},
            {"name": "maroffb-studio-2.0.0-1.x86_64.rpm", "browser_download_url": "https://ex/pkg.rpm", "size": 40},
            {"name": "maroffb-studio-2.0.0-1-x86_64.pkg.tar.zst", "browser_download_url": "https://ex/pkg.zst", "size": 50},
            {"name": "MaroFFB_Studio-x86_64.AppImage", "browser_download_url": "https://ex/appimage", "size": 55},
            {"name": "MaroFFB_Studio_Linux", "browser_download_url": "https://ex/linux", "size": 60},
        ]
        self.assertEqual(select_best_asset(assets, "win_setup")[0], "MaroFFB_Studio_Setup.exe")
        self.assertEqual(select_best_asset(assets, "win_exe")[0], "MaroFFB_Studio_Windows.exe")
        self.assertEqual(select_best_asset(assets, "appimage")[0], "MaroFFB_Studio-x86_64.AppImage")
        self.assertEqual(select_best_asset(assets, "deb")[0], "maroffb-studio_2.0.0_amd64.deb")
        self.assertEqual(select_best_asset(assets, "rpm")[0], "maroffb-studio-2.0.0-1.x86_64.rpm")
        self.assertEqual(select_best_asset(assets, "arch")[0], "maroffb-studio-2.0.0-1-x86_64.pkg.tar.zst")
        self.assertEqual(select_best_asset(assets, "linux_bin")[0], "MaroFFB_Studio_Linux")

        with tempfile.NamedTemporaryFile(delete=False) as tf:
            tf.write(b"maroffb-test-payload")
            tmp_path = tf.name
        try:
            digest = compute_sha256(tmp_path)
            parsed = parse_sha256sums(f"{digest}  MaroFFB_Studio_Windows.exe\n")
            self.assertEqual(parsed.get("MaroFFB_Studio_Windows.exe"), digest)
        finally:
            os.remove(tmp_path)

    def test_gui_offscreen_lifecycle(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        import ffbGui

        app = QApplication.instance() or QApplication([])
        win = ffbGui.FFBMainWindow()
        self.assertEqual(win.tabs.count(), 8)
        self.assertTrue(hasattr(win, "slider_fs_centering"))
        self.assertTrue(hasattr(win, "btn_check_update"))
        self.assertTrue(hasattr(win, "chat_view"))
        win.close()


if __name__ == "__main__":
    unittest.main()
