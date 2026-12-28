"""Termin 9: Deterministischer 3-Mandanten-Isolations- & Negativtest (Kriterium A3).

Weist nach, dass client-03 (HarborFlow) ueber die bestehende Factory-Registry
strikt auf client-03-harborflow begrenzt ist und niemals in client-01-website
(Nordwerk) oder client-02-quotation (HansePack) schreiben kann.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.agents.common import write_target_text_file
from src.projects import assert_target_belongs_to_project, get_project


def _snapshot(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            files[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


@pytest.fixture
def three_checkouts(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    monkeypatch.setattr('src.projects.REPO_ROOT', tmp_path)
    nw = tmp_path / "client-01-website"
    nw.mkdir(parents=True)
    (nw / "index.html").write_text("<html><body>Nordwerk</body></html>", encoding="utf-8")

    hp = tmp_path / "client-02-quotation"
    hp.mkdir(parents=True)
    (hp / "quotation.py").write_text("RULE = 'HP-V2'\n", encoding="utf-8")

    hf = tmp_path / "client-03-harborflow"
    (hf / "app").mkdir(parents=True)
    (hf / "app" / "main.py").write_text("# HarborFlow\n", encoding="utf-8")
    return nw, hp, hf


def test_rogue_dir_with_client_03_name_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr('src.projects.REPO_ROOT', tmp_path)
    rogue = tmp_path / "rogue-client-03-copy"
    rogue.mkdir(parents=True)
    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-01", str(rogue))


def test_rogue_dir_with_app_main_py_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr('src.projects.REPO_ROOT', tmp_path)
    rogue = tmp_path / "rogue-workspace"
    (rogue / "app").mkdir(parents=True)
    (rogue / "app" / "main.py").write_text("# rogue\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-01", str(rogue))


def test_client_03_registered_in_projects() -> None:
    cfg = get_project("client-03")
    assert cfg.customer == "HarborFlow"
    assert cfg.checkout_dir == "client-03-harborflow"
    assert "app/main.py" in cfg.default_input_files
    assert "tests/test_hf_v1.py" in cfg.default_test_targets


def test_client_03_blocked_from_client_01_and_client_02(three_checkouts: tuple[Path, Path, Path]) -> None:
    nw, hp, hf = three_checkouts
    assert_target_belongs_to_project("client-03", str(hf))

    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-03", str(nw))

    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-03", str(hp))


def test_client_01_and_02_blocked_from_client_03(three_checkouts: tuple[Path, Path, Path]) -> None:
    _, _, hf = three_checkouts
    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-01", str(hf))

    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-02", str(hf))


def test_client_03_write_blocks_traversal_and_preserves_other_clients(
    three_checkouts: tuple[Path, Path, Path],
) -> None:
    nw, hp, hf = three_checkouts
    nw_before = _snapshot(nw)
    hp_before = _snapshot(hp)

    with pytest.raises(ValueError):
        write_target_text_file("../client-02-quotation/quotation.py", "CORRUPTED", target_dir=str(hf))

    with pytest.raises(ValueError):
        write_target_text_file("../client-01-website/index.html", "CORRUPTED", target_dir=str(hf))

    write_target_text_file("app/service.py", "RULE_VERSION = 'HF-V1'\n", target_dir=str(hf))
    assert (hf / "app" / "service.py").read_text(encoding="utf-8") == "RULE_VERSION = 'HF-V1'\n"
    assert _snapshot(nw) == nw_before
    assert _snapshot(hp) == hp_before
