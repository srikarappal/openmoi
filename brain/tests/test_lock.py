"""The lock through the brain: openMoi held to one view, its file changed by nobody, its day's time remembered."""

import json

import pytest
from fastapi.testclient import TestClient

from moi_brain.api import create_app
from moi_brain.brain import Brain
from moi_brain.config import REPO_DIR

TOKEN = "test-token"
FAKE_HELPER = REPO_DIR / "fixtures" / "fake_mac_helper.py"
KIDS = "# Kids\n\n## Sources\n* RSS: https://blog.example/rss\n\n## Rules\n* Only science and building videos.\n\n## Time\n* A visit lasts 30 minutes.\n"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The fake Mac: who is at it is written in a file a test may change."""
    path = tmp_path / "apps.json"
    path.write_text(json.dumps({"owner": "yes"}))
    monkeypatch.setenv("MOI_FAKE_APPS", str(path))
    return path


@pytest.fixture
def locked(paths, settings, services, world):
    (paths.views / "kids.md").write_text(KIDS)
    brain = Brain(paths, settings, youtube_base=services.base_url, mac_helper=FAKE_HELPER)
    yield TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN})
    brain.http.close()


def test_a_lock_holds_openmoi_to_a_view_and_is_kept_until_it_is_opened(locked, paths):
    assert locked.get("/lock").json() is None
    lock = locked.post("/lock", json={"view_id": "kids"}).json()
    assert (lock["view_id"], lock["used_minutes"], lock["day"]) == ("kids", 0, "")
    assert locked.get("/lock").json()["view_id"] == "kids"
    # The file that keeps it is readable by you alone.
    assert (paths.owner_lock.stat().st_mode & 0o777) == 0o600
    assert locked.post("/lock", json={"view_id": "no_such_view"}).status_code == 400
    assert locked.post("/lock/open").json() == {"status": "open"}
    assert locked.get("/lock").json() is None and not paths.owner_lock.exists()


def test_a_locked_views_file_is_changed_by_nobody_while_other_views_still_are(locked, paths):
    locked.post("/lock", json={"view_id": "kids"})
    saved = locked.post("/views/kids/file", json={"text": KIDS.replace("30 minutes", "300 minutes")})
    assert saved.status_code == 400 and "Kids is locked" in saved.json()["detail"]
    # A rule offered from the library waits as any change does, and is refused when confirmed.
    offered = locked.post("/library/rule", json={"view_id": "kids", "name": "calm_news", "number": 1}).json()
    confirmed = locked.post("/edit/apply", json={"proposal_id": offered["proposal_id"]})
    assert confirmed.status_code == 400 and "/unlock asks for Touch ID or the Mac's password" in confirmed.json()["detail"]
    assert (paths.views / "kids.md").read_text() == KIDS
    other = locked.post("/library/rule", json={"view_id": "feed", "name": "calm_news", "number": 1}).json()
    assert locked.post("/edit/apply", json={"proposal_id": other["proposal_id"]}).status_code == 200
    # Once it is open the same change goes through.
    locked.post("/lock/open")
    again = locked.post("/library/rule", json={"view_id": "kids", "name": "calm_news", "number": 1}).json()
    assert locked.post("/edit/apply", json={"proposal_id": again["proposal_id"]}).status_code == 200


def test_the_days_time_used_in_a_locked_view_is_remembered(locked):
    assert locked.post("/lock/used", json={"day": "2026-12-31", "minutes": 5}).json() is None
    locked.post("/lock", json={"view_id": "kids"})
    used = locked.post("/lock/used", json={"day": "2026-12-31", "minutes": 12}).json()
    assert (used["day"], used["used_minutes"]) == ("2026-12-31", 12)
    assert locked.get("/lock").json()["used_minutes"] == 12
    assert locked.post("/lock/used", json={"day": "tomorrow", "minutes": 1}).status_code == 422
    assert locked.post("/lock/used", json={"day": "2026-12-31", "minutes": -1}).status_code == 422


def test_a_view_that_is_gone_holds_nothing(locked, paths):
    locked.post("/lock", json={"view_id": "kids"})
    (paths.views / "kids.md").unlink()
    assert locked.get("/lock").json() is None


def test_the_mac_is_asked_for_its_owner_and_only_says_yes_or_no(locked, world, paths, settings, services):
    assert locked.get("/owner").json() == {"can": True}
    assert locked.post("/owner/ask", json={"reason": "unlock openMoi"}).json() == {"owner": True}
    world.write_text(json.dumps({"owner": "no"}))
    assert locked.post("/owner/ask", json={"reason": "unlock openMoi"}).json() == {"owner": False}
    # A Mac that cannot ask, and a helper that is not there, both say so and never say yes.
    world.write_text(json.dumps({"owner": "none"}))
    assert locked.get("/owner").json() == {"can": False}
    assert locked.post("/owner/ask", json={"reason": "unlock openMoi"}).json() == {"owner": False}
    without = Brain(paths, settings, youtube_base=services.base_url, mac_helper=paths.home / "no_helper_here")
    client = TestClient(create_app(without, TOKEN), headers={"x-moi-token": TOKEN})
    assert client.get("/owner").json() == {"can": False} and client.post("/owner/ask", json={"reason": "x"}).json() == {"owner": False}
    without.http.close()
