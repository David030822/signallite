"""A vizuális bemutató minden jelenete hiba nélkül lefut (a jelenetek maguk is ellenőrzik az állításaikat)."""
from __future__ import annotations

import pytest

from demo import vizualis


@pytest.mark.parametrize("scene", vizualis.SCENES, ids=lambda s: s.__name__)
def test_scene_runs_clean(scene, capsys):
    scene()
    assert "➜" in capsys.readouterr().out
