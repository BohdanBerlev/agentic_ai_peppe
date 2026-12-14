"""Termin 9: Kunde 03 (HarborFlow) über die Projekt-Registry, isoliert von Kunde 01/02."""

import pytest

from src.agents.common import REPO_ROOT
from src.projects import assert_target_belongs_to_project, default_checkout, get_project


def test_client03_registered():
    cfg = get_project("client-03")
    assert cfg.customer == "HarborFlow"
    assert cfg.checkout_dir == "client-03-harborflow"
    assert cfg.repository == "Vanitas50/client-03-harborflow"
    assert default_checkout("client-03") == (REPO_ROOT / "client-03-harborflow").resolve()


def test_client03_own_subdirectory_allowed():
    assert_target_belongs_to_project("client-03", str(REPO_ROOT / "client-03-harborflow" / "app"))


@pytest.mark.parametrize("foreign", ["client-01-website", "client-02-quotation"])
def test_client03_cannot_target_previous_customers(foreign):
    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project("client-03", str(REPO_ROOT / foreign / "sub"))


@pytest.mark.parametrize("project_id", ["client-01", "client-02"])
def test_previous_customers_cannot_target_client03(project_id):
    with pytest.raises(ValueError, match="Project isolation violation"):
        assert_target_belongs_to_project(project_id, str(REPO_ROOT / "client-03-harborflow" / "app"))
