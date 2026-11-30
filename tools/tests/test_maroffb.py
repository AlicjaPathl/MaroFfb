import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from build import build_mod, check_syntax, validate_mod
from ffbOs.connect.discovery import GameEntry, GamePlatform
from ffbOs.connect.installer import InstallStatus, ModInstaller
from ffbOs.connect.protocol import MaroProtocol, MusicCmdPacket, PROTOCOL_VERSION, TelemetryPacket
from ffbEngine.core import FFBPhysicsEngine
from ffbOs.game.telemetry import FSBridge
from radioEngine.engine import RadioEngine
from radioEngine.sync import RadioPacket, RadioSyncState, PKT_RADIO_SYNC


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
            self.assertEqual(installer.get_installed_version(entry), "3.0.0.0")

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
        from ffbOs.connect.auto_updater import compute_sha256, parse_sha256sums, parse_version, select_best_asset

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
        self.assertEqual(win.tabs.count(), 9)
        self.assertTrue(hasattr(win, "tab_ql_compile"))
        self.assertTrue(hasattr(win, "btn_ql_good"))
        self.assertGreaterEqual(win.ql_test_list.count(), 3)
        self.assertTrue(hasattr(win, "slider_fs_centering"))
        self.assertTrue(hasattr(win, "btn_check_update"))
        self.assertTrue(hasattr(win, "_prompt_first_run_install"))
        self.assertTrue(hasattr(win, "chat_view"))
        win.close()

    def test_fs_bridge_radio_and_chat_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            game_dir = os.path.join(tmp, "FarmingSimulator2025")
            mod_settings = os.path.join(game_dir, "modSettings")
            os.makedirs(mod_settings, exist_ok=True)

            bridge = FSBridge(udp_port=0)
            bridge.telemetry_paths = [os.path.join(mod_settings, "maroffb_telemetry.json")]
            bridge.music_cmd_paths = [os.path.join(mod_settings, "maroffb_music_cmd.xml")]
            bridge.radio_cmd_paths = [os.path.join(mod_settings, "maroffb_radio_cmd.xml")]
            bridge.radio_state_paths = [os.path.join(mod_settings, "maroffb_radio_state.json")]
            bridge.chat_out_paths = [os.path.join(mod_settings, "maroffb_chat_out.xml")]
            bridge.chat_in_paths = [os.path.join(mod_settings, "maroffb_chat_in.json")]

            bridge.broadcast_music(
                track_name='Rock & Roll "Live"',
                yt_url="https://music.youtube.com/watch?v=abc&list=xyz",
                pos_sec=42.5,
                is_playing=True,
                channel="2.50",
                is_host=True,
            )
            music_root = ET.parse(bridge.music_cmd_paths[0]).getroot()
            self.assertEqual(music_root.tag, "maroMusicCmd")
            self.assertEqual(music_root.attrib["channel"], "2.50")
            self.assertEqual(music_root.attrib["track"], 'Rock & Roll "Live"')
            self.assertEqual(music_root.attrib["playing"], "true")

            bridge.send_radio_command("ad_start", channel="2.50", duration_ms=15000)
            radio_root = ET.parse(bridge.radio_cmd_paths[0]).getroot()
            self.assertEqual(radio_root.tag, "maroRadioCmd")
            self.assertEqual(radio_root.attrib["cmd"], "ad_start")
            self.assertEqual(radio_root.attrib["duration_ms"], "15000")

            with open(bridge.radio_state_paths[0], "w", encoding="utf-8") as f:
                json.dump({"type": "radio_sync", "channel": "2.50", "track": "Song A", "playing": True}, f)
            state = bridge.poll_radio_state()
            self.assertIsNotNone(state)
            self.assertEqual(state["channel"], "2.50")
            self.assertTrue(state["playing"])

            bridge.send_chat_message("group", "Cześć & hej!")
            chat_root = ET.parse(bridge.chat_out_paths[0]).getroot()
            self.assertEqual(chat_root.tag, "maroChatOut")
            self.assertEqual(chat_root.attrib["scope"], "group")
            self.assertEqual(chat_root.attrib["text"], "Cześć & hej!")

            with open(bridge.chat_in_paths[0], "w", encoding="utf-8") as f:
                json.dump([{"sender": "Maro", "text": "Siema"}], f)
            msgs = bridge.poll_chat_messages()
            self.assertEqual(len(msgs), 1)
            self.assertEqual(msgs[0]["sender"], "Maro")
            bridge.close()

    def test_radio_engine_slots_and_sync(self):
        eng = RadioEngine()
        self.assertEqual(len(eng.slots), 1)
        self.assertTrue(eng.can_host("1.00"))
        eng.add_account("Konto_2")
        self.assertEqual(len(eng.slots), 2)
        eng.cleanup_all()

        pkt = RadioPacket.decode(RadioPacket.encode(PKT_RADIO_SYNC, channel="1.50", track="Test", pos_ms=1200, playing=True))
        self.assertIsNotNone(pkt)
        self.assertEqual(pkt["type"], PKT_RADIO_SYNC)
        sync_state = RadioSyncState()
        sync_state.update_from_sync(url="https://music.youtube.com/watch?v=1", track_name="Test", pos_ms=1200, is_playing=True, host_name="Host", channel="1.50")
        self.assertGreaterEqual(sync_state.get_current_pos_ms(), 1200.0)

    def test_radio_audio_manager_and_auto_mute(self):
        from radioEngine.audio_manager import RadioAudioManager, VOICE_APP_PROCESSES
        am = RadioAudioManager()
        self.assertFalse(am.browser_muted)
        self.assertFalse(am.auto_mute_enabled)

        mute_log = []
        am.set_mute_callback(lambda val: mute_log.append(val))

        # Toggle mute manually
        res = am.toggle_browser_muted()
        self.assertTrue(res)
        self.assertTrue(am.browser_muted)
        self.assertEqual(mute_log, [True])

        res2 = am.toggle_browser_muted()
        self.assertFalse(res2)
        self.assertFalse(am.browser_muted)
        self.assertEqual(mute_log, [True, False])

        # ensure_single_active_audio keeps active page unmuted and mutes background pages
        class _FakePage:
            def __init__(self):
                self.muted = None
            def setAudioMuted(self, val):
                self.muted = val

        p1, p2 = _FakePage(), _FakePage()
        RadioAudioManager.ensure_single_active_audio(p1, [p1, p2], muted=False)
        self.assertFalse(p1.muted)
        self.assertTrue(p2.muted)

        # Voice apps detection method test (should execute without error)
        detected = RadioAudioManager.detect_active_voice_apps()
        self.assertIsInstance(detected, list)
        self.assertIn("discord", VOICE_APP_PROCESSES)
        self.assertIn("signal", VOICE_APP_PROCESSES)

    def test_radio_js_injector_scripts(self):
        from radioEngine.js_injector import RadioJSInjector
        sync_js = RadioJSInjector.build_sync_js(target_sec=45.2, playing=True, max_drift_sec=0.5)
        self.assertIn("45.200", sync_js)
        anti_echo_js = RadioJSInjector.build_anti_echo_js()
        self.assertIn("querySelectorAll('video, audio')", anti_echo_js)
        self.assertIn("0.500", sync_js)
        self.assertIn("v.play()", sync_js)

        pause_js = RadioJSInjector.build_sync_js(target_sec=10.0, playing=False)
        self.assertIn("v.pause()", pause_js)

        ad_skip_js = RadioJSInjector.build_ad_skip_js()
        self.assertIn(".ytp-ad-skip-button", ad_skip_js)

        anti_pause_js = RadioJSInjector.build_anti_pause_js()
        self.assertIn("confirmBtn", anti_pause_js)

    def test_ffb_modular_effects_and_filters(self):
        from ffbEngine.effects.engine import EngineVibrationEffect
        from ffbEngine.effects.damper import DamperEffect
        from ffbEngine.effects.centering import CenteringEffect
        from ffbEngine.effects.shift import GearShiftEffect
        from ffbEngine.effects.slip import WheelSlipEffect
        from ffbEngine.effects.collision import CollisionImpactEffect
        from ffbEngine.filters.low_pass import LowPassFilter
        from ffbEngine.filters.deadzone import DeadzoneFilter
        from ffbEngine.filters.soft_lock import SoftLockFilter

        # Engine vibration
        vibe = EngineVibrationEffect(gain=1.0)
        self.assertEqual(vibe.calculate(0.0, rpm=300, speed=0.0, gear=1), 0.0)
        vibe_val = vibe.calculate(1.0, rpm=1800, speed=20.0, gear=3)
        self.assertNotEqual(vibe_val, 0.0)

        # Damper & scrub
        damper = DamperEffect(gain=1.0)
        d_val = damper.calculate(speed=0.0, steer_vel=1.5, mass_norm=1.0)
        self.assertLess(d_val, 0.0)  # Resists rotation

        # Centering SAT
        centering = CenteringEffect(gain=1.0, deadzone=0.025)
        c_val = centering.calculate(steer=0.5, speed=30.0, mass_norm=1.0, brake_load=1.0, grip_factor=1.0)
        self.assertLess(c_val, 0.0)  # Pulls toward center

        # Gear shift impulse (between gears 1 -> 2)
        shift = GearShiftEffect(gain=1.0)
        shift.update_gear(gear=1, speed=10.0)
        shift.update_gear(gear=2, speed=10.0)
        shift_val = shift.calculate(dt=0.02)
        self.assertGreater(shift_val, 0.0)

        # Slip rumble
        slip = WheelSlipEffect(gain=1.0)
        self.assertEqual(slip.calculate(0.0, slip=0.10), 0.0)
        self.assertNotEqual(slip.calculate(1.0, slip=0.50), 0.0)

        # Collision impact
        col = CollisionImpactEffect(gain=1.0, threshold=85.0)
        col.check_impact(-120.0)
        self.assertNotEqual(col.calculate(0.02), 0.0)

        # Filters
        lp = LowPassFilter(time_constant=0.035, initial_value=0.0)
        out = lp.apply(100.0, dt=0.02)
        self.assertGreater(out, 0.0)
        self.assertLess(out, 100.0)

        dz = DeadzoneFilter.apply_deadzone(0.01, deadzone=0.025)
        self.assertEqual(dz, 0.0)
        dz2 = DeadzoneFilter.apply_deadzone(0.10, deadzone=0.025)
        self.assertAlmostEqual(dz2, 0.075)

        sl = SoftLockFilter(max_angle_deg=900.0, enabled=True)
        self.assertEqual(sl.calculate_barrier_force(0.8), 0.0)
        self.assertLess(sl.calculate_barrier_force(1.2), 0.0)

    def test_ffb_terrain_surfaces_and_mud(self):
        from ffbEngine.terrain import TerrainRegistry, MudTerrain, AsphaltTerrain, FieldTerrain
        reg = TerrainRegistry()
        terrains = reg.get_available()
        self.assertIn("asphalt", terrains)
        self.assertIn("mud", terrains)
        self.assertIn("field", terrains)
        self.assertIn("grass", terrains)
        self.assertIn("gravel", terrains)

        mud = reg.get("mud")
        self.assertIsInstance(mud, MudTerrain)
        f_mud = mud.calculate_force(sim_step=1.0, speed=15.0, slip=0.2, mass=6.0)
        self.assertIsInstance(f_mud, float)

    def test_ffb_os_device_manager(self):
        from ffbOs import get_device_manager, BaseDeviceManager
        mgr = get_device_manager()
        self.assertIsInstance(mgr, BaseDeviceManager)
        devs = mgr.list_ffb_devices()
        self.assertIsInstance(devs, list)


    def test_ql_manager_and_100_surfaces_100_vehicles(self):
        from ffbEngine.ql import QLManager
        ql_mgr = QLManager()
        self.assertEqual(len(ql_mgr.surfaces), 100, f"Oczekiwano 100 nawierzchni .ql, znaleziono {len(ql_mgr.surfaces)}")
        self.assertEqual(len(ql_mgr.vehicles), 100, f"Oczekiwano 100 pojazdów .ql, znaleziono {len(ql_mgr.vehicles)}")

        # Sprawdzenie przykładowych powierzchni (nowe ID z qlDatabase v3.0)
        surf_gravel = ql_mgr.get_surface("gravel_loose_deep")
        self.assertIsNotNone(surf_gravel)
        self.assertEqual(surf_gravel.category, "gravel")
        self.assertGreater(surf_gravel.low_torque_boost, 1.0)

        surf_ice = ql_mgr.get_surface("ice_black")
        self.assertIsNotNone(surf_ice)
        self.assertEqual(surf_ice.category, "ice")

        # Sprawdzenie przykładowych pojazdów (nowe ID z qlDatabase v3.0)
        veh_fendt = ql_mgr.get_vehicle("fendt_942_vario")
        self.assertIsNotNone(veh_fendt)
        self.assertEqual(veh_fendt.category, "tractor_xl")
        self.assertGreater(veh_fendt.mass_tonnes, 10.0)

        veh_ursus = ql_mgr.get_vehicle("ursus_c330")
        self.assertIsNotNone(veh_ursus)
        self.assertEqual(veh_ursus.category, "tractor_utility")

    def test_ql_integration_and_low_torque_booster(self):
        from ffbEngine.core import FFBPhysicsEngine
        eng = FFBPhysicsEngine()
        self.assertGreaterEqual(len(eng.get_available_ql_surfaces()), 100)
        self.assertGreaterEqual(len(eng.get_available_ql_vehicles()), 100)

        # Ustawienie profilu pojazdu (nowe ID z qlDatabase v3.0)
        eng.set_vehicle_profile("fendt_942_vario")
        self.assertEqual(eng.active_vehicle_profile.id, "fendt_942_vario")

        # Test na asfalcie na prostej — siła powinna być niska (mała tekstura, brak poślizgu)
        eng.set_terrain("asphalt_highway")
        t_straight = {"speed": 40.0, "rpm": 1800.0, "slip": 0.0, "steer": 0.0}
        f_straight = eng.compute(t_straight, dt=0.02)
        self.assertLess(abs(f_straight), 800.0, "Na prostej asfalcie siła powinna być niska (< 800) dla stabilności")

        # Test na żwirze w zakręcie z poślizgiem — booster + tekstura daje dużo siły
        eng.set_terrain("gravel_loose_deep")
        t_turn = {"speed": 25.0, "rpm": 2100.0, "slip": 0.25, "steer": 0.5}
        f_turn = eng.compute(t_turn, dt=0.02)
        self.assertGreater(abs(f_turn), 1500.0, "Dla 1.6-1.8 Nm booster powinien wygenerować mocną siłę oporu w zakręcie na żwirze")
        self.assertLessEqual(abs(f_turn), 32767, "Siła musi być w zakresie DirectInput")

    def test_ql_shader_vm_and_memory_addressing(self):
        from ffbEngine.ql import QLShaderVM

        shader_code = """
        // QL Shader Test Kernel
        in float speed_kmh   : @0x10;
        in float steer_angle : @0x14;
        in float4 wheel_slip : @0x20;

        uniform float bump_amp = 600.0;
        uniform float low_torque_boost = 1.45;

        void main() {
            float avg_slip = (wheel_slip[0] + wheel_slip[1]) * 0.5;
            float wave = sin(speed_kmh * 0.1) * bump_amp;
            float raw = wave * (1.0 + avg_slip * 2.0);

            if (abs(raw) > 200.0) {
                raw = raw * low_torque_boost;
            }
            out_force = clamp(raw, -32767.0, 32767.0);
        }
        """

        vm = QLShaderVM.from_source(shader_code)
        self.assertIn("main", vm.functions)
        self.assertEqual(vm.uniforms.get("bump_amp"), 600.0)

        # Ingest telemetry via registers
        vm.load_telemetry({"speed": 35.0, "steer": 0.2, "slip": 0.15})
        force = vm.execute_main()
        self.assertIsInstance(force, float)
        self.assertNotEqual(force, 0.0)
        self.assertLessEqual(abs(force), 32767.0)

    def test_ql_binary_compiler_and_target_wheel_ffb(self):
        from ffbEngine.ql.compiler import QLBinaryCompiler, QLBinaryPackage, KNOWN_WHEEL_PROFILES
        from ffbEngine.ql.vm import QLShaderVM

        script_path = "ffbEngine/qlDatabase/scripts/tractor_ffb.ql"
        self.assertTrue(os.path.isfile(script_path))

        with open(script_path, "r", encoding="utf-8") as f:
            source = f.read()

        # 1. Kompilacja pod kierownicę 1.6 - 1.8 Nm
        comp_1_8 = QLBinaryCompiler(target_wheel=KNOWN_WHEEL_PROFILES["generic_1_8nm"])
        pkg_1_8 = comp_1_8.compile_source(source, script_id="tractor_ffb")
        raw_1_8 = pkg_1_8.serialize()
        self.assertTrue(raw_1_8.startswith(b"MFFB"))

        deser_1_8 = QLBinaryPackage.deserialize(raw_1_8)
        self.assertEqual(deser_1_8.target_wheel.peak_torque_nm, 1.8)
        self.assertEqual(deser_1_8.target_wheel.power_curve_gamma, 0.72)
        self.assertTrue(deser_1_8.has_update)
        self.assertIn("gear_change", deser_1_8.event_names)
        self.assertIn("collision", deser_1_8.event_names)
        self.assertIn("slip_loss", deser_1_8.event_names)

        # 2. Kompilacja pod kierownicę Direct Drive (Simucube 25 Nm)
        comp_dd = QLBinaryCompiler(target_wheel=KNOWN_WHEEL_PROFILES["simucube_pro"])
        pkg_dd = comp_dd.compile_source(source, script_id="tractor_ffb_dd")
        raw_dd = pkg_dd.serialize()
        deser_dd = QLBinaryPackage.deserialize(raw_dd)
        self.assertEqual(deser_dd.target_wheel.peak_torque_nm, 25.0)
        self.assertEqual(deser_dd.target_wheel.power_curve_gamma, 1.0)

        # 3. Wykonanie cykliczne update() i zdarzenia on w VM
        vm = QLShaderVM.from_source(deser_1_8.source_code)
        vm.load_telemetry({"speed": 28.0, "steer": 0.4, "rpm": 1900.0, "slip": 0.08}, dt=0.001)

        f_update = vm.execute_update(dt=0.001)
        self.assertIsInstance(f_update, float)

        # Wywołanie zdarzenia on gear_change
        vm.dispatch_event("gear_change", 1, 2)
        f_gear = vm.read_memory(vm.REG_OUT_FORCE)
        self.assertEqual(f_gear, 2400.0)

        # Wywołanie zdarzenia on collision
        vm.dispatch_event("collision", 400.0)
        f_coll = vm.read_memory(vm.REG_OUT_FORCE)
        self.assertEqual(f_coll, 1400.0)


if __name__ == "__main__":
    unittest.main()
