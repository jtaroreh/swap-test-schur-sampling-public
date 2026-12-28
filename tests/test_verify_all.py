"""verify_all.py rejects option combinations that would run no gate. The gates are stubbed, so nothing heavy runs."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "verify_all.py"


def no_gate(*args, **kwargs):
    raise AssertionError("gate invoked")


@pytest.mark.parametrize("part", ["1", "2"])
def test_quick_with_part_is_a_usage_error(part, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("verify_all", SCRIPT)
    verify_all = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify_all)
    monkeypatch.setattr(verify_all, "command", no_gate)
    monkeypatch.setattr(verify_all, "physical_simulation", no_gate)
    monkeypatch.setattr("sys.argv", ["verify_all.py", "--quick", "--part", part])
    with pytest.raises(SystemExit) as exit_info:
        verify_all.main()
    assert exit_info.value.code == 2
    assert "ALL PASS" not in capsys.readouterr().out
