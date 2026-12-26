"""The Windows side: device access, input, screen, startup. Runs on Windows only."""

import os
import sys
import time

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

from winmouse import Receiver  # noqa: E402

from g502hub import backup, context_win, device, hidpp, keys, onboard, winhid  # noqa: E402
from g502hub.effects import screen, sendinput, spy  # noqa: E402
from g502hub.gui import system  # noqa: E402


@pytest.fixture
def receiver(monkeypatch):
    r = Receiver()
    r.patch(monkeypatch)
    yield r
    r.close()


@pytest.fixture
def plus(receiver):
    with device.G502() as dev:
        yield dev


def test_finds_an_x_plus_behind_its_receiver(plus):
    assert (plus.model, plus.index, plus.connection) == ("G502 X PLUS", 1, "receiver")
    assert plus.battery() == (71, False)
    assert device.is_rgb(plus.led_zones()) and plus.name() == "G502 X PLUS"
    assert plus.dpi_range() == (100, 25600, 50)


def test_reads_and_saves_its_real_profile(plus, receiver):
    profile = plus.read_profile(1)
    assert profile.dpi == [800, 1200, 1600, 2400, 3200]
    profile.buttons[4] = onboard.Key(0x01, keys.KEYS["c"])
    profile.set_led(1, onboard.LedEffect.breathing((255, 0, 0), 3000, 80), rgb=True)
    receiver.mouse.damage_next_write = True  # over the air a sector can arrive damaged; it's sent again
    plus.write_profile(1, profile)
    assert onboard.crc_ok(receiver.mouse.memory[1])
    again = plus.read_profile(1)
    assert again.buttons[4] == onboard.Key(0x01, keys.KEYS["c"]) and again.leds[1].color == (255, 0, 0)
    plus.reload_current_profile()
    assert receiver.mouse.profile == 1


def test_live_lights_reach_the_mouse_and_go_back(plus, receiver):
    plus.set_led(0, onboard.LedEffect.fixed((1, 2, 3)))
    assert receiver.mouse.claimed and receiver.mouse.lights[-1][:5] == bytes([0, 1, 1, 2, 3])
    plus.set_led_software_control(False)
    assert not receiver.mouse.claimed


def test_a_sleeping_mouse_is_said_to_sleep(plus, receiver):
    receiver.mouse.asleep = True
    started = time.monotonic()
    with pytest.raises(hidpp.HidppError) as e:
        plus.hidpp.request(0, 1, b"\0\0\x5a")
    assert e.value.unreachable and time.monotonic() - started < 0.9  # the receiver says so on the short collection


def test_a_mouse_asleep_behind_its_receiver_isnt_gone(plus, receiver):
    receiver.mouse.asleep = True
    with pytest.raises(device.DeviceAsleep) as e:
        device.find_mouse()
    assert e.value.model == "G502 X PLUS"
    receiver.mouse.asleep = False
    assert device.find_mouse()[2] == 1


def test_sound_starts():
    from g502hub.effects.audio import AudioMonitor
    for _ in range(2):  # the second time the library is loaded already
        audio = AudioMonitor()
        audio.start()
        time.sleep(1)
        assert audio.state == "running" or "speaker" in audio.error.lower() or "0x80070490" in audio.error, audio.error
        audio.stop()


def test_button_presses_arrive_beside_the_apps_requests(plus, receiver):
    listener = spy.ButtonSpy(plus.path, plus.hidpp.feature_index(device.BUTTON_SPY), 1)
    listener.start()
    try:
        plus.spy_start()
        receiver.press(0x10)
        assert plus.get_mode() == 1  # its own requests still get their replies
        receiver.press(0)
        deadline, seen = time.monotonic() + 3, []
        while len(seen) < 2 and time.monotonic() < deadline:
            seen += listener.changes()
            time.sleep(0.02)
        assert seen == [(0, 0x10), (0x10, 0)]
    finally:
        listener.stop()


def test_backup_reads_everything(plus):
    dump = backup.dump(plus)
    assert dump and str(backup.BACKUP_DIR).endswith("backups")


def test_only_one_program_at_a_time_writes(plus):
    with plus.exclusive():
        with device.G502() as other, pytest.raises(IOError):
            with other.exclusive(timeout=0.1):
                pass
    with plus.exclusive():
        pass


def test_no_mouse_is_not_an_error():
    assert isinstance(winhid.hidpp_nodes(0x046D), list)


def test_collections_of_one_interface_share_a_key():
    long = r"\\?\HID#VID_046D&PID_C547&MI_02&Col02#9&26fbe7a5&0&0001#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    short = r"\\?\hid#vid_046d&pid_c547&mi_02&col01#9&26fbe7a5&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    other = r"\\?\hid#vid_046d&pid_c547&mi_01&col01#9&11111111&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    assert winhid.interface_key(long) == winhid.interface_key(short) != winhid.interface_key(other)


def test_keys_become_windows_input():
    a = sendinput.to_inputs(sendinput.EV_KEY, 30, 1)[0]
    assert (a.ki.wScan, a.ki.dwFlags) == (30, sendinput.KEYEVENTF_SCANCODE)
    home = sendinput.to_inputs(sendinput.EV_KEY, 102, 0)[0]
    assert home.ki.wScan == 0x47 and home.ki.dwFlags & sendinput.KEYEVENTF_EXTENDEDKEY and home.ki.dwFlags & sendinput.KEYEVENTF_KEYUP
    assert keys.evdev_from_native(0x147) == 102 and keys.evdev_from_native(30) == 30


def test_every_macro_key_has_a_windows_input():
    from g502hub.effects.macroplayer import device_keys
    missing = [c for c in device_keys() if not sendinput.to_inputs(sendinput.EV_KEY, c, 1)]
    assert set(missing) <= {224, 225, 86}, missing  # Windows has no keys for screen brightness


def test_screen_frames():
    capture = screen.ScreenCapture()
    capture.start()
    try:
        deadline = time.monotonic() + 3
        while capture.frame() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert capture.state == "running", capture.error
        assert capture.frame().shape == (36, 64, 3)
    finally:
        capture.stop()
    assert capture.state == "idle"


def test_start_at_login_round_trip():
    system.set_autostart(True)
    assert system.autostart_enabled()
    system.set_autostart(False)
    system.set_autostart(False)
    assert not system.autostart_enabled()


def test_running_programs():
    me = os.path.basename(sys.executable).lower().removesuffix(".exe")
    assert system.process_running(me) and not system.process_running("lghub_agent")
    assert len(context_win.foreground_window()) == 3
