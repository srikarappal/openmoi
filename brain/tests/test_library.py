"""The library through the brain: listing it, taking a file whole, taking one rule and following a file's changes."""

import json

import pytest
from fastapi.testclient import TestClient

from moi_brain.api import create_app
from moi_brain.brain import Brain
from moi_brain.config import REPO_DIR, Paths
from moi_brain.library import rule_lines

TOKEN = "test-token"
SHIPPED = ["calm_news", "young_child", "kinder_feed", "health_without_hype", "deep_work"]


@pytest.fixture
def own(tmp_path, paths, settings, services):
    """A brain whose shipped library is a folder of the test's own, so its files can change."""
    assets = tmp_path / "assets"
    assets.mkdir()
    for name in ("templates", "lenses", "extractors", "policy"):
        (assets / name).symlink_to(REPO_DIR / name)
    library = assets / "library"
    library.mkdir()
    (library / "quiet.md").write_text("# Quiet\n\n## Rules\n* No rage bait.\n* Less bragging.\n\n## Secret\n* not a view's section\n")
    (library / "index.json").write_text(json.dumps({"entries": [{"name": "quiet", "title": "Quiet", "by": "a friend", "about": "Less noise.", "file": "quiet.md"}]}))
    brain = Brain(Paths(home=paths.home, assets=assets), settings, youtube_base=services.base_url)
    yield TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN}), library, brain
    brain.http.close()


def test_the_library_openmoi_ships_is_listed_with_who_wrote_each_file_and_what_it_is_for(client):
    rows = client.get("/library").json()
    assert [row["name"] for row in rows] == SHIPPED
    assert all(row["by"] == "openMoi" and row["about"] and not row["view_id"] and not row["added"] and not row["removed"] for row in rows)
    rules = client.get("/library/young_child/rules").json()
    assert rules == {"name": "young_child", "title": "For a young child", "rules": ["Only science, nature and building videos.", "No scary or violent videos.", "No unboxing and no toy ads."]}
    assert client.get("/library/nothing_here/rules").status_code == 400


def test_taking_a_file_makes_a_view_only_once_you_say_yes(client, paths):
    proposal = client.post("/library/take", json={"name": "young_child"}).json()
    assert proposal["view_id"] == "young_child" and "For a young child as a new view" in proposal["reply"]
    assert not (paths.views / "young_child.md").exists()
    assert client.get("/library").json()[1]["view_id"] == ""
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    text = (paths.views / "young_child.md").read_text()
    assert rule_lines(text)[0] == "Only science, nature and building videos." and "A visit lasts 30 minutes." in text
    row = client.get("/library").json()[1]
    assert (row["view_id"], row["added"], row["removed"]) == ("young_child", [], [])
    # A file you did not say yes to is not followed.
    declined = client.post("/library/take", json={"name": "deep_work"}).json()
    client.post("/edit/discard", json={"proposal_id": declined["proposal_id"]})
    assert client.get("/library").json()[4]["view_id"] == ""
    assert client.post("/library/take", json={"name": "Not A Name"}).status_code == 422
    assert client.post("/library/take", json={"name": "missing_file"}).status_code == 400


def test_one_rule_is_taken_out_of_a_file_into_a_view_of_yours(client, paths):
    before = (paths.views / "feed.md").read_text()
    proposal = client.post("/library/rule", json={"view_id": "feed", "name": "calm_news", "number": 1}).json()
    assert proposal["reply"] == '"No rage bait." from Calm news to the rules of Feed.'
    assert "+* No rage bait." in proposal["changes"][0]["diff"] and (paths.views / "feed.md").read_text() == before
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    after = (paths.views / "feed.md").read_text()
    assert rule_lines(after)[-1] == "No rage bait." and rule_lines(after)[:-1] == rule_lines(before)
    # The same rule is not added twice, and a number the file does not have is said.
    again = client.post("/library/rule", json={"view_id": "feed", "name": "calm_news", "number": 1})
    assert again.status_code == 400 and "has that rule already" in again.json()["detail"]
    beyond = client.post("/library/rule", json={"view_id": "feed", "name": "calm_news", "number": 9})
    assert beyond.status_code == 400 and "Calm news has 4 rules" in beyond.json()["detail"]
    assert client.post("/library/rule", json={"view_id": "no_such_view", "name": "calm_news", "number": 1}).status_code == 400


def test_a_file_you_took_is_followed_and_its_changes_come_as_a_change_you_confirm(own, paths):
    client, library, _ = own
    taken = client.post("/library/take", json={"name": "quiet"}).json()
    client.post("/edit/apply", json={"proposal_id": taken["proposal_id"]})
    mine = paths.views / "quiet.md"
    # Only a view's own sections came along.
    assert "Secret" not in mine.read_text()
    assert client.post("/library/update", json={"name": "quiet"}).status_code == 400
    # You add a rule of your own; later the writer adds one and takes one out.
    mine.write_text(mine.read_text().replace("* Less bragging.", "* Less bragging.\n* More science."))
    (library / "quiet.md").write_text("# Quiet\n\n## Rules\n* No rage bait.\n* No outrage.\n")
    row = client.get("/library").json()[0]
    assert (row["view_id"], row["added"], row["removed"]) == ("quiet", ["No outrage."], ["Less bragging."])
    update = client.post("/library/update", json={"name": "quiet"}).json()
    assert update["reply"] == "what changed in Quiet to Quiet: 1 rule added, 1 taken out."
    # Until you say yes nothing changes, and the library still says the file changed.
    assert "Less bragging." in mine.read_text() and client.get("/library").json()[0]["added"] == ["No outrage."]
    client.post("/edit/apply", json={"proposal_id": update["proposal_id"]})
    assert rule_lines(mine.read_text()) == ["No rage bait.", "More science.", "No outrage."]
    row = client.get("/library").json()[0]
    assert (row["added"], row["removed"]) == ([], [])
    not_taken = client.post("/library/update", json={"name": "nothing"})
    assert not_taken.status_code == 400


def test_a_view_you_deleted_is_no_longer_followed(own, paths):
    client, _, _ = own
    taken = client.post("/library/take", json={"name": "quiet"}).json()
    client.post("/edit/apply", json={"proposal_id": taken["proposal_id"]})
    (paths.views / "quiet.md").unlink()
    assert client.get("/library").json()[0]["view_id"] == ""
    # Taking it again makes the view again.
    assert client.post("/library/take", json={"name": "quiet"}).json()["view_id"] == "quiet"


def test_a_second_library_is_named_by_its_https_address_and_adds_to_the_shipped_one(own, monkeypatch):
    client, _, brain = own
    assert client.post("/library/at", json={"url": "http://files.example/index.json"}).status_code == 400
    assert client.post("/library/at", json={"url": "https://127.0.0.1/index.json"}).status_code == 400
    index = {"entries": [{"name": "quiet", "title": "Another quiet", "url": "https://files.example/quiet.md"}, {"name": "afar", "title": "From afar", "by": "Dr. Lee", "about": "Sleep.", "url": "https://files.example/afar.md"}]}
    fetched = {"https://files.example/index.json": json.dumps(index), "https://files.example/afar.md": "# From afar\n\n## Rules\n* No screens after ten.\n", "https://files.example/empty.json": "{}"}
    monkeypatch.setattr(brain, "fetch_shared", lambda url: fetched[url])
    assert client.post("/library/at", json={"url": "https://files.example/empty.json"}).status_code == 400
    rows = client.post("/library/at", json={"url": "https://files.example/index.json"}).json()
    # A shipped file keeps its name; the other library's files come after.
    assert [(row["name"], row["title"], row["by"]) for row in rows] == [("quiet", "Quiet", "a friend"), ("afar", "From afar", "Dr. Lee")]
    assert client.get("/library/afar/rules").json()["rules"] == ["No screens after ten."]
    assert brain.gateway.settings.library_url == "https://files.example/index.json"
    assert [row["name"] for row in client.post("/library/at", json={"url": None}).json()] == ["quiet"]
