"""Checks on ops/systemd/: every service has a timer, and every ExecStart names a real
fetcher mode, so a typo is caught here and not by a silent timer on the server."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

UNITS = Path(__file__).resolve().parents[1] / "ops" / "systemd"
SERVICES = sorted(UNITS.glob("*.service"))


def test_every_service_has_a_timer():
    for service in SERVICES:
        assert service.with_suffix(".timer").exists(), f"{service.name} has no timer"


def test_every_timer_has_a_service():
    for timer in UNITS.glob("*.timer"):
        assert timer.with_suffix(".service").exists(), f"{timer.name} has no service"


@pytest.mark.parametrize("service", SERVICES, ids=lambda p: p.stem)
def test_exec_start_runs_a_known_mode(service):
    text = service.read_text(encoding="utf-8")
    match = re.search(r"^ExecStart=@VENV@/bin/python -m (\S+) (\S+)", text, re.M)
    assert match, f"{service.name}: ExecStart should be '@VENV@/bin/python -m <module> <mode>'"
    module, mode = match.groups()
    source = importlib.import_module(module)
    main = Path(source.__file__).read_text(encoding="utf-8")
    choices = re.search(r'add_argument\("mode", choices=\[([^\]]*)\]', main)
    assert choices and f'"{mode}"' in choices.group(1), f"{module} has no mode {mode!r}"


@pytest.mark.parametrize("service", SERVICES, ids=lambda p: p.stem)
def test_service_uses_placeholders_only(service):
    text = service.read_text(encoding="utf-8")
    for line in ("User=@PIPELINE_USER@", "WorkingDirectory=@REPO@",
                 "Environment=PIPELINE_DATA_ROOT=@DATA_ROOT@", "UMask=0027"):
        assert line in text, f"{service.name} is missing {line}"
