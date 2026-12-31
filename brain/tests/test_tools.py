"""The tool belt: each tool is found, runs without a shell and says how to get it when it is missing."""

import json
import wave
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

from moi_brain import tools
from moi_brain.config import REPO_DIR
from moi_brain.tools import TOOLS, ToolError, ToolNeed

FAKES = REPO_DIR / "fixtures" / "fake_tools"
REAL = shutil.which("say") is not None and tools.found(TOOLS["ffmpeg"]) is not None


def png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """A plain picture of one color, written by hand so the tests need no imaging library."""
    rows = b"".join(b"\x00" + bytes(color) * width for _ in range(height))
    chunks = [(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)) for kind, data in chunks)


@pytest.fixture
def fake_tools(monkeypatch):
    monkeypatch.setenv("MOI_SAY", str(FAKES / "say"))
    monkeypatch.setenv("MOI_FFMPEG", str(FAKES / "ffmpeg"))
    tools.voices.cache_clear()


def test_a_tool_is_found_where_its_setting_says_or_on_the_path(monkeypatch, tmp_path):
    monkeypatch.setenv("MOI_FFMPEG", str(FAKES / "ffmpeg"))
    assert tools.found(TOOLS["ffmpeg"]) == FAKES / "ffmpeg"
    monkeypatch.setenv("MOI_FFMPEG", str(tmp_path / "nowhere"))
    assert tools.found(TOOLS["ffmpeg"]) is None
    # The lens engine is a part of openMoi: nothing to find and never missing.
    assert tools.found(TOOLS["lens engine"]) is None
    assert tools.missing(["draw"]) is None


def test_a_missing_tool_says_what_it_is_for_and_how_to_get_it(monkeypatch, tmp_path):
    monkeypatch.setenv("MOI_SAY", str(FAKES / "say"))
    monkeypatch.setenv("MOI_FFMPEG", str(tmp_path / "ffmpeg"))
    monkeypatch.setenv("MOI_BREW", str(tmp_path / "brew"))
    need = tools.missing(["speak", "draw", "film"])
    assert need == ToolNeed(name="ffmpeg", what_for="puts pictures and sound together as a video or an audio file", install="brew install ffmpeg", can_install=False)
    with pytest.raises(ToolError, match="Homebrew is not on this Mac"):
        tools.install("ffmpeg")
    monkeypatch.setenv("MOI_BREW", str(FAKES / "brew"))
    assert tools.missing(["film"]).can_install is True


def test_install_runs_only_a_declared_tool_s_own_command(monkeypatch, tmp_path):
    target = tmp_path / "ffmpeg"
    monkeypatch.setenv("MOI_FFMPEG", str(target))
    monkeypatch.setenv("MOI_BREW", str(FAKES / "brew"))
    monkeypatch.setenv("MOI_FAKE_BREW_TARGET", str(target))
    assert tools.install("ffmpeg") == "ffmpeg is installed."
    assert tools.missing(["film", "sound"]) is None
    assert tools.install("ffmpeg") == "ffmpeg is already on this Mac."
    for name in ("say", "lens engine", "rm -rf", "brew"):
        with pytest.raises(ToolError, match="knows no way to install"):
            tools.install(name)


def test_the_voice_writes_a_clip_and_says_how_long_it_runs(fake_tools, tmp_path):
    seconds = tools.speak("Five words are spoken here", tmp_path / "clip.wav")
    assert seconds == pytest.approx(2.0, abs=0.01)
    assert not (tmp_path / "clip.txt").exists()


def test_a_voice_of_the_language_is_picked_from_the_ones_this_mac_has(fake_tools):
    # The larger voice wins over the plain one, and a plain one over a novelty voice.
    assert tools.voices() == {"es": "Paulina", "pt": "Joana (Enhanced)", "en": "Samantha"}
    assert (tools.voice_for("es"), tools.voice_for("pt")) == ("Paulina", "Joana (Enhanced)")
    # English, a language nobody can tell and one this Mac has no voice for are left to the voice you chose.
    assert tools.voice_for("en") is None and tools.voice_for("und") is None and tools.voice_for("te") is None


def test_a_mac_whose_voices_cannot_be_listed_speaks_in_the_voice_you_chose(monkeypatch, tmp_path):
    monkeypatch.setenv("MOI_SAY", str(tmp_path / "missing"))
    tools.voices.cache_clear()
    assert tools.voices() == {} and tools.voice_for("es") is None
    tools.voices.cache_clear()


def test_a_named_voice_speaks_the_clip(fake_tools, tmp_path, monkeypatch):
    log = tmp_path / "said.log"
    monkeypatch.setenv("MOI_SAY_LOG", str(log))
    tools.speak("Hola a todos", tmp_path / "a.wav", "Paulina")
    tools.speak("Hello everyone", tmp_path / "b.wav")
    assert log.read_text().splitlines() == ["Paulina", "default"]


def test_a_human_voice_reads_when_you_have_one_and_the_mac_s_voice_when_it_fails(fake_tools, tmp_path, monkeypatch, capsys):
    marker = tmp_path / "voice.json"
    # None installed and none named: the Mac's voice (2.5 words a second in the stand in).
    assert tools.human_voice(marker) is None
    assert tools.speak("One two three four five six", tmp_path / "mac.wav", None, tools.human_voice(marker)) == pytest.approx(2.4, abs=0.01)
    monkeypatch.setenv("MOI_VOICE", str(FAKES / "voice"))
    human = tools.human_voice(marker)
    assert human == [str(FAKES / "voice")]
    assert tools.speak("One two three four five six", tmp_path / "human.wav", None, human) == pytest.approx(2.0, abs=0.01)
    # A voice that fails loses no form: the Mac's voice reads that clip, and the reason is noted.
    assert tools.speak("One two BROKEN four five six", tmp_path / "fallback.wav", None, human) == pytest.approx(2.4, abs=0.01)
    assert "human voice: the human voice failed: the voice lost its words" in capsys.readouterr().err
    monkeypatch.setenv("MOI_VOICE", str(tmp_path / "gone"))
    assert tools.human_voice(marker) is None


def test_the_human_voice_is_not_fetched_onto_a_mac_with_little_room(tmp_path, monkeypatch):
    monkeypatch.delenv("MOI_VOICE", raising=False)
    marker = tmp_path / "state" / "voice.json"
    with pytest.raises(ToolError, match=r"about 2\.5 GB and openMoi wants 8 GB free before it fetches one\. This Mac has 5\.0 GB free"):
        tools.install_voice(marker, 5 * 1024**3)
    assert not marker.exists()
    # One that is there already is not fetched again.
    monkeypatch.setenv("MOI_VOICE", str(FAKES / "voice"))
    assert tools.install_voice(marker, 1) == "The human voice is installed."


def loud_clip(path: Path, levels: list[int], rate: int = 8000) -> Path:
    """A WAV whose loudness steps through the levels given, a tenth of a second each."""
    with wave.open(str(path), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(rate)
        clip.writeframes(b"".join(struct.pack("<h", level) * (rate // 10) for level in levels))
    return path


def test_a_clip_s_wave_follows_how_loud_it_is_and_a_reading_s_wave_gives_each_scene_its_share(tmp_path):
    clip = loud_clip(tmp_path / "a.wav", [0, 8000, 16000, 4000])
    assert tools.clip_peaks(clip, 4) == [0, 50, 100, 25]
    assert tools.clip_peaks(clip, 2) == [50, 100]
    assert tools.clip_peaks(tmp_path / "gone.wav", 3) == [0, 0, 0]
    quiet = loud_clip(tmp_path / "b.wav", [0, 0])
    assert tools.clip_peaks(quiet, 2) == [0, 0]
    # Two scenes: 0.4 s of voice and 0.4 s of breath, then 0.2 s of voice. Each gets bars for its share of the second.
    whole = tools.wave_of([(clip, 0.8), (quiet, 0.2)], bars=10)
    assert whole == [0, 50, 100, 25, 0, 0, 0, 0, 0, 0]
    assert len(tools.wave_of([(clip, 0.8), (quiet, 0.2)])) == tools.WAVE_BARS


def test_film_and_sound_give_each_scene_its_own_length(fake_tools, tmp_path):
    for name in ("a.png", "a1.png", "a2.png", "b.png", "b1.png", "end.png"):
        (tmp_path / name).write_bytes(png(4, 4, (200, 60, 30)))
    for name in ("a.wav", "b.wav"):
        tools.speak("One two three four five", tmp_path / name)
    scenes = [
        tools.FilmScene(plates=[tmp_path / "a1.png", tmp_path / "a2.png"], words=tmp_path / "a.png", clip=tmp_path / "a.wav", seconds=2.6),
        tools.FilmScene(plates=[tmp_path / "b1.png"], words=tmp_path / "b.png", clip=tmp_path / "b.wav", seconds=3.1),
    ]
    assert tools.film(scenes, tmp_path / "end.png", tmp_path / "out.mp4", 1920, 1080) == pytest.approx(5.7 + tools.CREDITS_SECONDS)
    asked = json.loads((tmp_path / "out.mp4").read_text())
    # Each scene: its pictures, then its words, then its voice; the closing card last.
    assert asked["inputs"] == ["a1.png", "a2.png", "a.png", "a.wav", "b1.png", "b.png", "b.wav", "end.png"]
    graph = asked["graph"].split(";")
    # Two pictures share the scene's 62 frames and cut from one to the other; the camera never moves the same way twice in a row.
    assert "zoompan=z='1+0.1*on/30'" in graph[0] and ":d=31:s=1920x1080:fps=24" in graph[0] and graph[0].endswith("[p0_0]")
    assert "zoompan=z='1.1-0.1*on/30'" in graph[1] and graph[1].endswith("[p0_1]")
    assert "[p0_0][p0_1]concat=n=2:v=1:a=0[g0]" in graph
    assert "zoompan=z='1.1':x='(iw-iw/zoom)*on/73'" in next(part for part in graph if part.endswith("[p1_0]"))
    # The words are laid over the moving pictures and stay where they are.
    assert "[g0][w0]overlay=0:0:format=auto,format=yuv420p[v0]" in graph and "[p1_0][w1]overlay=0:0:format=auto,format=yuv420p[v1]" in graph
    assert "atrim=0:2.60[a0]" in asked["graph"] and "atrim=0:3.10[a1]" in asked["graph"]
    assert f"anullsrc=r=44100:cl=mono,atrim=0:{tools.CREDITS_SECONDS}[ac]" in graph
    assert asked["graph"].endswith("[v0][a0][v1][a1][vc][ac]concat=n=3:v=1:a=1[v][a]")
    # Without a closing card the film is its scenes.
    assert tools.film(scenes, None, tmp_path / "plain.mp4", 1920, 1080) == pytest.approx(5.7)
    assert json.loads((tmp_path / "plain.mp4").read_text())["graph"].endswith("[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    assert tools.sound([(tmp_path / "a.wav", 2.6), (tmp_path / "b.wav", 3.1)], tmp_path / "out.m4a") == pytest.approx(5.7)
    assert json.loads((tmp_path / "out.m4a").read_text())["graph"].endswith("[a0][a1]concat=n=2:v=0:a=1[a]")


def test_a_tool_that_fails_says_so_in_its_own_words(fake_tools, tmp_path):
    with pytest.raises(ToolError, match="ffmpeg failed: .*gone.wav: No such file"):
        tools.sound([(tmp_path / "gone.wav", 1.0)], tmp_path / "out.m4a")


def probe(path: Path) -> list[str]:
    """Each stream of a media file as "kind,codec", by ffprobe."""
    ffprobe = tools.found(TOOLS["ffmpeg"]).with_name("ffprobe")
    found = subprocess.run([str(ffprobe), "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return sorted(found.stdout.split())


@pytest.mark.skipif(not REAL, reason="needs the Mac's say and ffmpeg")
def test_the_real_tools_make_a_real_video_and_a_real_audio_file(tmp_path, monkeypatch):
    """Nothing faked: the Mac's own voice speaks two scenes and ffmpeg films them."""
    for name in ("MOI_SAY", "MOI_FFMPEG"):
        monkeypatch.delenv(name, raising=False)
    scenes = []
    for number, (words, color) in enumerate([("Good morning. Three things need you today.", (250, 246, 236)), ("Priya asks you to look over the lease.", (33, 42, 34))]):
        picture, clip = tmp_path / f"scene_{number}.png", tmp_path / f"clip_{number}.wav"
        picture.write_bytes(png(320, 180, color))
        scenes.append(tools.FilmScene(plates=[picture, picture][: number + 1], words=picture, clip=clip, seconds=round(tools.speak(words, clip) + 0.6, 2)))
    assert all(1.0 < scene.seconds < 8.0 for scene in scenes)
    seconds = tools.film(scenes, scenes[0].words, tmp_path / "film.mp4", 640, 360)
    assert probe(tmp_path / "film.mp4") == ["aac,audio", "h264,video"]
    assert (tmp_path / "film.mp4").stat().st_size > 5_000
    assert tools.sound([(scene.clip, scene.seconds) for scene in scenes], tmp_path / "talk.m4a") == pytest.approx(seconds - tools.CREDITS_SECONDS)
    assert probe(tmp_path / "talk.m4a") == ["aac,audio"]
