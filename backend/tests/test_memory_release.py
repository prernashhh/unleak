import pytest

from app import main


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_release_runs_without_error(monkeypatch, platform):
    calls = []
    monkeypatch.setattr(main.sys, "platform", platform)
    monkeypatch.setattr(main.ctypes, "CDLL", lambda name: type("Libc", (), {"malloc_trim": lambda self, n: calls.append(n)})())
    main._release_free_memory()
    assert calls == ([0] if platform == "linux" else [])


def test_libc_without_trim_is_ignored(monkeypatch):
    monkeypatch.setattr(main.sys, "platform", "linux")
    monkeypatch.setattr(main.ctypes, "CDLL", lambda name: object())
    main._release_free_memory()
