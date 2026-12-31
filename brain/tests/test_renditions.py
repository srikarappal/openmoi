"""Renditions through the brain's API: any view as a digest, audio, a video or a poster, a step at a time."""

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import wait_until_refreshed
from test_tools import FAKES, REAL, png

from moi_brain import tools
from moi_brain.config import Slot
from moi_brain.items import source_name
from moi_brain.renditions import PAUSE_SECONDS
from moi_brain.tools import TOOLS


@pytest.fixture
def fake_tools(monkeypatch):
    monkeypatch.setenv("MOI_SAY", str(FAKES / "say"))
    monkeypatch.setenv("MOI_FFMPEG", str(FAKES / "ffmpeg"))
    tools.voices.cache_clear()


def loaded(client, view_id: str = "feed") -> dict:
    """The view after its feeds were read."""
    client.post("/refresh", json={"view_id": view_id, "force": True})
    return wait_until_refreshed(client, view_id)


def draw(state: dict) -> list[str]:
    """What the lens engine does for its step: a picture for every scene, written where the brain said."""
    names = []
    for scene in state["drawing"]["scenes"]:
        Path(scene["file"]).write_bytes(png(8, 8, (250, 246, 236)))
        names.append(Path(scene["file"]).name)
    return names


def make(client, view_id: str, words: str) -> tuple[dict, list[str]]:
    """Asks for a form and pumps its steps the way the shell does; the last state and the steps it went through."""
    state = client.post("/rendition", json={"view_id": view_id, "words": words}).json()
    assert "status" in state, state
    steps = []
    while state["status"] == "working":
        steps.append(state["step"])
        body = {"drawn": draw(state)} if state["where"] == "shell" else {}
        state = client.post(f"/rendition/{state['rendition_id']}/step", json=body).json()
        assert "status" in state, (steps, state)
    return state, steps


def test_a_view_comes_as_a_digest_to_read_with_one_model_call(client, services, paths):
    loaded(client)
    state, steps = make(client, "feed", "a digest")
    assert (state["status"], steps) == ("ready", ["script", "write"])
    assert (state["form"], state["label"], state["media_type"], state["title"]) == ("digest", "a digest", "text/markdown", "Feed")
    made = Path(state["file"])
    assert made.parent == paths.renditions / "feed" and made.suffix == ".md"
    page = made.read_text()
    assert page.startswith("# Feed in brief\n\n## ")
    assert "](http" in page
    assert len(services.model_calls("script")) == 1
    # The script writer saw titles and words, never an address and was told the items are data.
    sent = json.loads(services.model_calls("script")[0]["payload"]["messages"][1]["content"])
    assert {"n", "from", "author", "title", "text"} == set(sent["items"][0])
    assert "http" not in json.dumps(sent)
    # The note beside the file says what it was made from; the work folder is gone.
    note = json.loads(Path(f"{made}.json").read_text())
    assert note["status"] == "ready" and note["script"]["scenes"] and note["made_from"] == state["made_from"]
    assert not any(paths.rendition_work.glob("*"))
    listed = client.get("/renditions", params={"view_id": "feed"}).json()
    assert [entry["file"] for entry in listed] == [state["file"]]


def test_audio_is_each_scene_spoken_then_put_together(client, fake_tools, paths):
    loaded(client)
    state, steps = make(client, "feed", "read it to me in 40 seconds")
    assert (state["status"], steps) == ("ready", ["script", "voice", "sound"])
    assert (state["form"], state["media_type"], Path(state["file"]).suffix) == ("audio", "audio/mp4", ".m4a")
    asked = json.loads(Path(state["file"]).read_text())
    scenes = state["script"]["scenes"]
    assert len(scenes) == 2 and asked["inputs"] == ["clip_00.wav", "clip_01.wav"]
    # Each scene lasts its words (the stand in speaks 2.5 a second) and a breath.
    spoken = sum(len(scene["narration"].split()) / 2.5 + PAUSE_SECONDS for scene in scenes)
    assert state["seconds"] == pytest.approx(spoken, abs=0.2)
    # For the player: when each scene starts, and the wave of the whole reading.
    assert state["starts"] == [0, pytest.approx(len(scenes[0]["narration"].split()) / 2.5 + PAUSE_SECONDS, abs=0.05)]
    assert len(state["wave"]) in range(tools.WAVE_BARS - 2, tools.WAVE_BARS + 3) and all(0 <= bar <= 100 for bar in state["wave"])
    # The note beside the file keeps both, so a form opened again later still shows its words in time.
    note = json.loads(Path(f"{state['file']}.json").read_text())
    assert note["starts"] == state["starts"] and note["wave"] == state["wave"]


def test_audio_asked_for_in_another_language_is_spoken_by_a_voice_of_that_language(client, services, fake_tools, monkeypatch, tmp_path):
    log = tmp_path / "said.log"
    monkeypatch.setenv("MOI_SAY_LOG", str(log))
    loaded(client)
    state, _ = make(client, "feed", "read it to me in 40 seconds, in Portuguese")
    assert state["status"] == "ready"
    assert set(log.read_text().splitlines()) == {"Joana (Enhanced)"}
    # The script writer was told how it was asked, so it writes in that language.
    assert "in Portuguese" in json.loads(services.model_calls("script")[-1]["payload"]["messages"][1]["content"])["asked_for"]
    log.unlink()
    make(client, "feed", "read it to me in 30 seconds")
    assert set(log.read_text().splitlines()) == {"default"}


def test_a_human_voice_you_installed_reads_the_forms_and_the_brain_says_which_voice_reads(client, fake_tools, monkeypatch, paths):
    loaded(client)
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: SimpleNamespace(free=5 * 1024**3))
    state = client.get("/voice").json()
    assert (state["human"], state["can_install"]) == (False, False)
    assert state["message"] == "Audio and video are read aloud by the voice of this Mac. A human voice (Orpheus, about 2.5 GB, kept and run on this Mac) can be fetched with /voice install: this Mac has 5 GB free and openMoi wants 8 GB before it fetches one."
    # Asked to fetch it all the same: nothing is fetched, and the answer says why.
    refused = client.post("/voice/install").json()
    assert refused["human"] is False and "This Mac has 5.0 GB free" in refused["message"]
    assert not paths.voice_marker.exists()
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: SimpleNamespace(free=40 * 1024**3))
    assert client.get("/voice").json()["can_install"] is True
    mac, _ = make(client, "feed", "read it to me in 40 seconds")
    monkeypatch.setenv("MOI_VOICE", str(FAKES / "voice"))
    assert client.get("/voice").json() == {"human": True, "can_install": False, "message": "Audio and video are read aloud in a human voice (Orpheus), on this Mac."}
    human, _ = make(client, "feed", "read it to me in 41 seconds")
    words = sum(len(scene["narration"].split()) for scene in human["script"]["scenes"])
    # The stand in human voice speaks 3 words a second, the Mac's stand in 2.5: the same words run shorter.
    assert human["seconds"] == pytest.approx(words / 3 + PAUSE_SECONDS * len(human["script"]["scenes"]), abs=0.3)
    assert human["seconds"] < mac["seconds"]


def test_a_video_is_the_same_script_with_scenes_the_lens_engine_draws(client, fake_tools, paths):
    loaded(client)
    state = client.post("/rendition", json={"view_id": "feed", "words": "a one minute video"}).json()
    assert (state["step"], state["where"], state["doing"]) == ("script", "brain", "Writing the script")
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()
    assert (state["step"], state["drawing"]) == ("voice", None)
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()
    # Now it is the lens engine's turn: the page that draws a scene, each scene and where its picture goes.
    assert (state["step"], state["where"], state["doing"]) == ("scenes", "shell", "Drawing the scenes")
    drawing = state["drawing"]
    assert (drawing["width"], drawing["height"]) == (1280, 720) and "moi.on_render" in drawing["lens"]
    # A film is drawn in layers: each scene's words on nothing, each of its pictures alone, then the closing card.
    drawn = [(Path(scene["file"]).name, scene["layer"], scene["index"]) for scene in drawing["scenes"]]
    assert drawn == [
        ("scene_00.png", "words", 0), ("plate_00_0.png", "plate", 0),
        ("scene_01.png", "words", 1), ("plate_01_0.png", "plate", 1),
        ("scene_02.png", "words", 2), ("plate_02_0.png", "plate", 2),
        ("credits.png", "credits", 3),
    ]  # fmt: skip
    assert all(scene["total"] == 3 and scene["heading"] and Path(scene["file"]).parent == paths.rendition_work / state["rendition_id"] for scene in drawing["scenes"])
    words = [scene for scene in drawing["scenes"] if scene["layer"] == "words"]
    assert all(len(scene["items"]) == 1 and scene["items"][0]["item"]["title"] == scene["heading"] for scene in words)
    # Under each scene's line: whose words they are, when the item says, and where they were read.
    assert all(scene["by"] and scene["by"][-1] == source_name(scene["items"][0]["item"]["source_id"]) for scene in words)
    assert all(scene["by"] == [] for scene in drawing["scenes"] if scene["layer"] != "words")
    credits = drawing["scenes"][-1]
    sources = {source_name(scene["items"][0]["item"]["source_id"]) for scene in words}
    assert credits["credits"] == [f"Made from {len(sources)} source{'' if len(sources) == 1 else 's'}", "a film by openMoi"] and credits["heading"] == state["script"]["title"]
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={"drawn": draw(state)}).json()
    assert (state["step"], state["where"]) == ("film", "brain")
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()
    assert (state["status"], state["media_type"], Path(state["file"]).suffix) == ("ready", "video/mp4", ".mp4")
    asked = json.loads(Path(state["file"]).read_text())
    assert asked["inputs"] == ["plate_00_0.png", "scene_00.png", "clip_00.wav", "plate_01_0.png", "scene_01.png", "clip_01.wav", "plate_02_0.png", "scene_02.png", "clip_02.wav", "credits.png"]
    assert "scale=1920:1080" in asked["graph"] and "zoompan" in asked["graph"]
    assert state["seconds"] == pytest.approx(sum(len(scene["narration"].split()) / 2.5 + PAUSE_SECONDS for scene in state["script"]["scenes"]) + tools.CREDITS_SECONDS, abs=0.3)
    assert client.post(f"/rendition/{state['rendition_id']}/step", json={}).status_code == 400


def test_a_poster_is_one_scene_kept_as_a_picture(client, paths):
    loaded(client)
    state, steps = make(client, "feed", "a poster")
    assert (state["status"], steps) == ("ready", ["script", "scenes", "keep"])
    assert len(state["script"]["scenes"]) == 1
    assert Path(state["file"]).read_bytes().startswith(b"\x89PNG") and state["media_type"] == "image/png"


def test_an_unchanged_view_gets_its_last_rendition_back_without_a_model_call(client, services, fake_tools):
    loaded(client)
    first, _ = make(client, "feed", "audio")
    again, steps = make(client, "feed", "audio")
    assert steps == ["script"]
    assert (again["reused"], again["file"], again["seconds"], again["made_from"]) == (True, first["file"], first["seconds"], first["made_from"])
    assert again["script"] == first["script"]
    assert len(services.model_calls("script")) == 1
    # Other words, or another form, are another rendition.
    other, steps = make(client, "feed", "audio for a ten year old")
    assert other["reused"] is False and other["file"] != first["file"] and steps == ["script", "voice", "sound"]
    digest, _ = make(client, "feed", "digest")
    assert digest["reused"] is False
    assert len(services.model_calls("script")) == 3
    assert [entry["form"] for entry in client.get("/renditions").json()] == ["digest", "audio", "audio"]


def test_a_missing_tool_stops_the_form_with_how_to_get_it_then_install_lets_it_run(client, services, monkeypatch, tmp_path):
    loaded(client)
    target = tmp_path / "ffmpeg"
    monkeypatch.setenv("MOI_SAY", str(FAKES / "say"))
    monkeypatch.setenv("MOI_FFMPEG", str(target))
    monkeypatch.setenv("MOI_BREW", str(FAKES / "brew"))
    monkeypatch.setenv("MOI_FAKE_BREW_TARGET", str(target))
    state = client.post("/rendition", json={"view_id": "feed", "words": "a video"}).json()
    assert (state["status"], state["step"]) == ("failed", None)
    assert state["missing"] == {"name": "ffmpeg", "what_for": "puts pictures and sound together as a video or an audio file", "install": "brew install ffmpeg", "can_install": True}
    assert state["problem"] == "A video needs ffmpeg, which puts pictures and sound together as a video or an audio file. It is not on this Mac yet."
    # Nothing was started: no model call for a form that cannot be finished. A digest needs no tool and still works.
    assert services.model_calls("script") == []
    assert make(client, "feed", "a digest")[0]["status"] == "ready"
    assert client.post("/tools/install", json={"name": "rm"}).status_code == 422
    assert client.post("/tools/install", json={"name": "ffmpeg"}).json() == {"installed": True, "message": "ffmpeg is installed."}
    assert make(client, "feed", "a video")[0]["status"] == "ready"


def test_install_says_when_homebrew_is_not_there(client, monkeypatch, tmp_path):
    monkeypatch.setenv("MOI_FFMPEG", str(tmp_path / "ffmpeg"))
    monkeypatch.setenv("MOI_BREW", str(tmp_path / "brew"))
    state = client.post("/rendition", json={"view_id": "feed", "words": "audio"}).json()
    assert state["missing"]["can_install"] is False
    reply = client.post("/tools/install", json={"name": "ffmpeg"}).json()
    assert reply["installed"] is False and "https://brew.sh" in reply["message"] and "brew install ffmpeg" in reply["message"]


def test_what_goes_wrong_ends_the_rendition_with_the_reason(client, services, fake_tools, paths):
    loaded(client)
    assert client.post("/rendition", json={"view_id": "feed", "words": "a hologram"}).status_code == 400
    assert client.post("/rendition", json={"view_id": "feed", "words": "cards"}).status_code == 400
    # The model fails: the reason is said and nothing is left behind.
    services.queue_model_reply("script", None)
    state, _ = make(client, "feed", "a digest")
    assert state["status"] == "failed" and state["problem"].startswith("Writing the script did not work: ")
    assert not list(paths.renditions.glob("*/*")) and not any(paths.rendition_work.glob("*"))
    # The lens engine hands back something that is not the scenes asked for, or not a picture.
    state = client.post("/rendition", json={"view_id": "feed", "words": "a poster"}).json()
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()
    Path(state["drawing"]["scenes"][0]["file"]).write_text("<script>not a picture</script>")
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={"drawn": ["scene_00.png"]}).json()
    assert (state["status"], state["problem"]) == ("failed", "Drawing the scenes did not work: scene_00.png is not a picture.")
    state = client.post("/rendition", json={"view_id": "feed", "words": "a poster"}).json()
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()
    state = client.post(f"/rendition/{state['rendition_id']}/step", json={"drawn": ["../../etc/passwd"]}).json()
    assert state["problem"] == "Drawing the scenes did not work: The scenes are not all drawn."
    # A view with nothing in it has nothing to make a form from.
    (paths.views / "empty.md").write_text("# Empty\n\n## Sources\n")
    state, _ = make(client, "empty", "a digest")
    assert state["problem"] == "Writing the script did not work: Empty has nothing to make a digest from yet."


def test_your_items_reach_a_hosted_model_for_a_script_only_when_you_allow_summaries(client, brain, services):
    loaded(client)
    hosted = Slot(base_url="https://models.example/v1", model="hosted")
    local = brain.gateway.settings
    brain.gateway.settings = local.model_copy(update={"fast": hosted, "allow_content_to_hosted": False, "cloud_features": []})
    state, _ = make(client, "feed", "a digest")
    assert state["status"] == "failed" and "script needs your content but the fast slot is a hosted model" in state["problem"]
    assert services.model_calls("script") == []
    # A script is a summary: the summaries feature is what lets it go to a hosted model.
    assert brain.gateway.content_allowed("script") is False
    brain.gateway.settings = brain.gateway.settings.model_copy(update={"cloud_features": ["summaries"]})
    assert brain.gateway.content_allowed("script") is True
    assert brain.gateway.content_allowed("tag") is False
    brain.gateway.settings = local


def test_a_view_says_the_form_its_form_section_names(client, paths, brain):
    (paths.views / "feed.md").write_text((paths.views / "feed.md").read_text() + "\n## Form\n* A two minute video\n")
    assert client.post("/view/feed", json={}).json()["form"] == "A two minute video"
    assert brain.compiler.compiled("feed").form.model_dump() == {"form": "video", "seconds": 120, "words": "A two minute video", "ready": None}
    (paths.views / "feed.md").write_text((paths.views / "feed.md").read_text().replace("* A two minute video", "* A hologram"))
    # Any other words are a form too: one the view itself is drawn in, with nothing to warn about.
    page = client.post("/view/feed", json={}).json()
    assert (page["form"], page["open_form"], page["open_form_stale"]) == ("", "A hologram", True)
    assert not any("form" in warning.lower() for warning in page["warnings"])


def probe(path: Path) -> list[str]:
    ffprobe = tools.found(TOOLS["ffmpeg"]).with_name("ffprobe")
    found = subprocess.run([str(ffprobe), "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return sorted(found.stdout.split())


@pytest.mark.skipif(not REAL or shutil.which("ffprobe") is None, reason="needs the Mac's say, ffmpeg and ffprobe")
def test_with_the_real_tools_a_view_becomes_a_real_video(client, monkeypatch):
    """The whole pipeline with nothing faked but the model and the drawing: a film with sound comes out."""
    for name in ("MOI_SAY", "MOI_FFMPEG"):
        monkeypatch.delenv(name, raising=False)
    loaded(client)
    state, steps = make(client, "feed", "a 40 second video")
    assert (state["status"], steps) == ("ready", ["script", "voice", "scenes", "film"]), state["problem"]
    assert probe(Path(state["file"])) == ["aac,audio", "h264,video"]
    assert 3 < state["seconds"] < 60
