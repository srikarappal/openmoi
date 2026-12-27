"""A setup draft stays private until the user saves exactly what they saw."""

import zipfile

import httpx

from moi_brain.policy import SitePolicy

PAGE = {
    "kind": "page",
    "url": "https://store.example/laptops",
    "records": [
        {"title": "Orbit Pro", "url": "/orbit", "extra.price_text": "USD 1899"},
        {"title": "Aero", "url": "/aero", "text": "Light at 2.6 lb", "extra.price_text": "$1,500"},
        {"title": "Fieldbook", "url": "/field", "extra.price_text": "$999"},
    ],
}


def test_personalize_and_reopen(client, paths, brain, services):
    original = (paths.views / "feed.md").read_text()
    assert client.get("/setup").json() is False
    initial = client.post("/setup/source", json=PAGE).json()
    assert len(initial["items"]) == 3
    rule = "Hide USD prices above $1500"
    filtered = client.post("/setup/filter", json={"token": initial["token"], "rule": rule}).json()
    assert [item["title"] for item in filtered["hidden"]] == ["Orbit Pro"]
    assert not services.model_calls()
    assert brain.compiler.view_ids() == ["feed"]
    assert [option["label"] for option in filtered["filters"]] == ["Hide items containing", "Hide USD prices above", "Hide weights above"]
    assert filtered["details"] == [{"name": "weight_lb", "label": "weight", "shown": "weight_text"}]
    save = {"title": "Under budget", "layout": "grid", "details": ["weight_lb"], "token": initial["token"]}
    assert client.post("/setup/save", json=save).status_code == 400
    save["token"] = filtered["token"]
    assert client.post("/setup/save", json=save).json()["view_id"] == "my_under_budget"
    assert client.post("/setup/save", json=save).status_code == 400
    assert (paths.views / "feed.md").read_text() == original
    compiled = brain.compiler.compiled("my_under_budget")
    assert compiled.layout == "Grid with weight on each card"
    assert '<body data-layout="grid" data-details="weight_text">' in brain.lenses.html("my_under_budget")
    assert compiled.summary == filtered["summary"]
    page = brain.view_page("my_under_budget", [])
    assert {entry.item.title for entry in page.items} == {"Aero", "Fieldbook"}
    assert next(entry.item.extra["weight_text"] for entry in page.items if entry.item.title == "Aero") == "2.6 lb"


POSTS = {
    "kind": "page",
    "url": "https://forum.example/new",
    "records": [
        {"title": "Show and tell: my first loaf", "url": "/loaf", "extra.score": "512", "extra.comments": "88"},
        {"title": "Is this crumb normal?", "url": "/crumb", "extra.score": "3", "extra.comments": "1"},
    ],
}


def test_a_feed_of_posts_gets_filters_and_details_of_its_own(client, brain, services):
    """Nothing about setup is a store's: a forum's posts offer their score and comment count the same way."""
    draft = client.post("/setup/source", json=POSTS).json()
    assert [option["label"] for option in draft["filters"]] == ["Hide items containing", "Hide scores below", "Hide comment counts below"]
    assert [option["shown"] for option in draft["details"]] == ["score=points", "comments=comments"]
    filtered = client.post("/setup/filter", json={"token": draft["token"], "rule": "Hide scores below 100"}).json()
    assert [item["title"] for item in filtered["hidden"]] == ["Is this crumb normal?"]
    assert not services.model_calls()
    save = {"title": "Bakers", "layout": "list", "details": ["score", "weight_lb"], "token": filtered["token"]}
    assert client.post("/setup/save", json=save).status_code == 400
    save["details"] = ["score", "comments"]
    assert client.post("/setup/save", json=save).json()["view_id"] == "my_bakers"
    assert brain.compiler.compiled("my_bakers").layout == "List with score and comment count on each card"
    assert '<body data-layout="list" data-details="score=points comments=comments">' in brain.lenses.html("my_bakers")


def test_cancel_and_disallow_reading(client, paths, brain):
    draft = client.post("/setup/source", json=PAGE).json()
    bad_title = {"title": "View\n## Sources", "layout": "list", "token": draft["token"]}
    assert client.post("/setup/save", json=bad_title).status_code == 400
    assert client.post("/setup/close").is_success
    assert client.post("/setup/filter", json={"token": draft["token"], "rule": ""}).status_code == 400
    for url in ("file:///private", "https://user:secret@site.com"):
        assert client.post("/setup/source", json={**PAGE, "url": url}).status_code == 400
    brain.policies.sites["store.example"] = SitePolicy(status="removed")
    assert client.post("/setup/source", json=PAGE).status_code == 400
    assert brain.compiler.view_ids() == ["feed"]


def test_failed_probe_does_not_change_model(client, services, brain):
    services.queue_model_reply("connection_test", None)
    previous = brain.model_settings()
    response = client.post("/setup/model", json={"provider": "current"})
    assert response.status_code == 400
    assert brain.model_settings() == previous


class Probe:
    def __init__(self):
        self.calls = []

    def post(self, url, headers, json, timeout, follow_redirects):
        self.calls.append((url, headers, json, follow_redirects))
        return httpx.Response(200, request=httpx.Request("POST", url), json={"choices": [{"message": {"content": "ready"}}]})


def test_hosted_setup_uses_sample_only(client, brain, paths, monkeypatch):
    probe = Probe()
    monkeypatch.setattr(brain, "http", probe)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    response = client.post("/setup/model", json={"provider": "openai", "model": "sample", "key": "secret_marker"})
    assert response.is_success
    assert response.json()["fast"]["key_ready"]
    assert response.json()["smart"]["model"] == "sample"
    assert not brain.gateway.content_allowed("tag")
    assert "secret_marker" not in response.text
    assert "secret_marker" not in (paths.state / "config.json").read_text()
    url, headers, body, redirects = probe.calls[0]
    assert url == "https://api.openai.com/v1/chat/completions"
    assert not redirects
    assert headers["authorization"] == "Bearer secret_marker"
    assert body["messages"] == [{"role": "user", "content": "Reply with the word ready."}]


def test_export_omits_keys(paths, brain):
    for name in ("openai.key", "openrouter.key", "openai.key.tmp"):
        (paths.state / name).write_text("encrypted")
    archive = brain.export_everything()
    with zipfile.ZipFile(archive) as saved:
        assert not any(".key" in name for name in saved.namelist())
