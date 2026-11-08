from PIL import Image
import pytest
from uni_desktop.hotkey_settings import HotkeySettings, hotkey_spec
from uni_desktop.capture import (Monitor, bounding_box, selection_box, native_to_local,
                                 crop_selection, CaptureError)
from uni_desktop.windows_startup import WindowsStartup, StartupError, RunValue
from uni_desktop.single_instance import SingleInstance
from uni_desktop.tray_controller import application_icon


@pytest.mark.parametrize('sequence', ['Ctrl+F2','Ctrl+Shift+F3','Alt+F10'])
def test_shortcut_round_trip_and_settings_targeted_write(qapp, tmp_path, sequence):
    store = HotkeySettings(tmp_path / 'settings.ini')
    assert store.load() == ('Ctrl+F2', '') and not store.path.exists()
    settings = store.backend()
    settings.setValue('unrelated/future', 'keep')
    settings.sync()
    store.save(sequence)
    assert HotkeySettings(store.path).load() == (hotkey_spec(sequence).sequence, '')
    assert store.backend().value('unrelated/future') == 'keep'


@pytest.mark.parametrize('text', ['', 'Ctrl', 'Ctrl+F2, Ctrl+F3'])
def test_invalid_shortcut_does_not_create_preference(qapp, tmp_path, text):
    store = HotkeySettings(tmp_path / 'settings.ini')
    with pytest.raises(ValueError):
        store.save(text)
    assert not store.path.exists()


def test_capture_native_pixels_across_negative_origin_and_dpi(qapp):
    monitors = [Monitor('left', (-100, 0, 0, 100)), Monitor('main', (0, 0, 200, 100))]
    bounds = bounding_box(monitors)
    box = selection_box((25, 40), (-25, 10), bounds)
    assert box == (-25, 10, 25, 40)
    image = Image.new('RGB', (300, 100), 'white')
    image.putpixel((75, 10), (1, 2, 3))
    crop = crop_selection(image, bounds, box)
    assert crop.size == (50, 30) and crop.getpixel((0, 0)) == (1, 2, 3)
    logical = native_to_local((-100, 0, -50, 50), monitors[0], 50, 50)
    assert (logical.x(), logical.y(), logical.width(), logical.height()) == (0, 0, 25, 25)
    with pytest.raises(CaptureError):
        crop_selection(image, bounds, (-101, 0, 0, 10))
    with pytest.raises(CaptureError):
        bounding_box([])


class MemoryRun:
    def __init__(self): self.value = None
    def read(self): return self.value
    def write(self, value): self.value = value


def test_startup_explicit_backend_rollback_and_concurrent_change(tmp_path):
    import winreg
    executable = tmp_path / '합성 실행파일.exe'
    executable.write_bytes(b'not executed')
    backend = MemoryRun()
    manager = WindowsStartup(executable, backend)
    change = manager.apply(True, manager.load())
    assert manager.load().enabled
    manager.rollback(change)
    assert backend.value is None
    before = manager.load()
    backend.value = RunValue('unrelated application', winreg.REG_SZ)
    with pytest.raises(StartupError):
        manager.apply(True, before)
    assert backend.value.data == 'unrelated application'


class InstanceAPI:
    WAIT_OBJECT = 0
    WAIT_ABANDONED = 0x80
    WAIT_TIMEOUT = 0x102
    def __init__(self, secondary=False):
        self.secondary = secondary
        self.closed, self.released, self.signaled = [], [], []
    def user_sid(self): return 'SyntheticUser'
    def create_mutex(self, name): return 1
    def create_event(self, name, manual=False): return 2 if manual else 3
    def wait(self, handle): return self.WAIT_TIMEOUT if self.secondary and handle == 1 else self.WAIT_OBJECT
    def reset(self, handle): return True
    def signal(self, handle): self.signaled.append(handle); return True
    def allow_foreground(self, name): return True
    def close(self, handle): self.closed.append(handle)
    def release(self, handle): self.released.append(handle)


@pytest.mark.parametrize('secondary', [False, True])
def test_instance_resources_are_scoped_and_released_once(secondary):
    api = InstanceAPI(secondary)
    instance = SingleInstance('IndependentLibrary', api)
    assert instance.enter() is not secondary
    if secondary:
        assert api.signaled == [3]
    instance.close()
    instance.close()
    assert sorted(api.closed) == [1, 2, 3]
    assert api.released == ([] if secondary else [1])


def test_bundled_icon_is_available_without_application(qapp):
    assert not application_icon().isNull()


def test_tray_notice_accepts_shared_font_without_application_dependency(qapp):
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QLabel, QPushButton
    from uni_desktop.tray_notice import TrayNotice
    notice = TrayNotice(QRect(), font_family='Arial')
    assert notice.font().family() == 'Arial'
    assert all(label.font().family() == 'Arial' for label in notice.findChildren(QLabel))
    assert all(button.font().family() == 'Arial' for button in notice.findChildren(QPushButton))
    notice.show_notice()
    qapp.processEvents()
    assert all(label.font().family() == 'Arial' for label in notice.findChildren(QLabel))
    notice.close()
