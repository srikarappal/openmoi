import json

import httpx
import pytest

from moi_brain.compile import BadInput
from moi_brain.config import REPO_DIR, Paths, ensure_home
from moi_brain.edits import Editor, FileEdit, LessReply
from moi_brain.items import Item
from moi_brain.llm import Gateway

VIEW = "# Feed\n\n## Sources\n* X\n\n## Rules\n* No shorts.\n\n## Layout\nCards.\n"


@pytest.fixture
def editor(tmp_path, settings):
    paths = Paths(home=tmp_path, assets=REPO_DIR)
    ensure_home(paths)
    (paths.views / "feed.md").write_text(VIEW)
    with httpx.Client(timeout=5) as http:
        yield Editor(paths, Gateway(settings, paths.llm_log, http))


def test_files_lists_the_view_and_memory_topic_files(editor):
    files = editor.files("feed")
    assert list(files) == ["views/feed.md", "memory/about_me.md", "memory/likes.md", "memory/dislikes.md", "memory/people.md"]
    assert files["views/feed.md"] == VIEW
    assert editor.files("tech")["views/tech.md"] == ""


def test_change_for_view_sections_and_memory_bodies(editor):
    files = editor.files("feed")
    rules = editor.change_for("feed", FileEdit(file="views/feed.md", section="rules", text="* No shorts.\n* Hide politics."), files)
    assert "## Rules\n* No shorts.\n* Hide politics.\n\n## Layout" in rules.new_text
    assert "+* Hide politics." in rules.diff
    memory = editor.change_for("feed", FileEdit(file="./memory/dislikes.md", text="* crypto"), files)
    assert memory.new_text == "# dislikes\n\n* crypto\n"
    new_view = editor.change_for("tech", FileEdit(file="views/tech.md", section="Sources", text="* X"), editor.files("tech"))
    assert new_view.new_text == "# tech\n\n## Sources\n* X\n"


@pytest.mark.parametrize(
    "edit",
    [
        FileEdit(file="views/other.md", section="Rules", text="* x"),
        FileEdit(file="memory/journal/20261104.md", text="* x"),
        FileEdit(file="../secrets.md", text="* x"),
        FileEdit(file="views/feed.md", section="Scripts", text="* x"),
        FileEdit(file="views/feed.md", section=None, text="* x"),
        FileEdit(file="views/feed.md", section="Rules", text="* No shorts."),
    ],
)
def test_change_for_refuses_other_files_sections_and_no_op_edits(editor, edit):
    assert editor.change_for("feed", edit, editor.files("feed")) is None


def test_edits_to_one_file_build_on_each_other(editor, services):
    reply = {
        "edits": [
            {"file": "views/feed.md", "section": "Sources", "text": ""},
            {"file": "views/feed.md", "section": "Rules", "text": "* No shorts.\n* No The Verge."},
        ],
        "reply": "Removed the source and added a rule.",
    }
    services.queue_model_reply("edit", json.dumps(reply))
    proposal = editor.propose("feed", "drop X and hide The Verge", None, [])
    [change] = proposal.changes
    assert "-* X" in change.diff and "+* No The Verge." in change.diff
    editor.apply(proposal.proposal_id)
    written = (editor.paths.views / "feed.md").read_text()
    assert "* X" not in written and "* No The Verge." in written


def test_propose_sends_files_and_item_then_apply_writes(editor, services):
    proposal = editor.propose("feed", "hide politics and maya first", None, ["* 09:30 opened: Sourdough tips (https://a.com/1)"])
    assert [change.file for change in proposal.changes] == ["views/feed.md"]
    assert proposal.reply == "Updated 1 file."
    request = json.loads(services.model_calls("edit")[0]["payload"]["messages"][1]["content"])
    assert request["files"]["views/feed.md"] == VIEW
    assert request["item"] is None
    assert request["recent_journal"] == ["* 09:30 opened: Sourdough tips (https://a.com/1)"]
    assert (editor.paths.views / "feed.md").read_text() == VIEW
    applied = editor.apply(proposal.proposal_id)
    written = (editor.paths.views / "feed.md").read_text()
    assert written == applied.changes[0].new_text
    assert "* Hide politics.\n* Posts from @maya always first." in written


def test_apply_refuses_unknown_reused_and_stale_proposals(editor):
    with pytest.raises(BadInput, match="gone"):
        editor.apply("nope")
    first = editor.propose("feed", "no shorts and hide politics", None, [])
    editor.apply(first.proposal_id)
    with pytest.raises(BadInput, match="gone"):
        editor.apply(first.proposal_id)
    stale = editor.propose("feed", "maya first", None, [])
    (editor.paths.views / "feed.md").write_text(VIEW + "\n")
    with pytest.raises(BadInput, match="changed since"):
        editor.apply(stale.proposal_id)


def test_discard_and_rollback_without_edits(editor):
    proposal = editor.propose("feed", "bring back the previous look", None, [])
    assert proposal.changes == []
    assert proposal.lens_action == "rollback"
    editor.discard(proposal.proposal_id)
    with pytest.raises(BadInput):
        editor.apply(proposal.proposal_id)


def test_proposals_are_bounded(editor, monkeypatch):
    monkeypatch.setattr("moi_brain.edits.MAX_PROPOSALS", 3)
    ids = [editor.propose("feed", "vegetarian", None, []).proposal_id for _ in range(5)]
    assert list(editor.proposals) == ids[-3:]


def post(text: str, handle: str = "shaneboleng", name: str = "Shane", topics: tuple[str, ...] = ()) -> Item:
    return Item(item_id="x:1", source_id="x", native_id="1", kind="post", url="https://x.com/shaneboleng/status/1", text=text, author_handle=handle, author_name=name, topics=list(topics), fetched_at="2026-12-27T00:00:00Z")


def test_less_like_this_adds_one_line_about_the_kind_and_touches_nothing_else(editor, services):
    """Never the author, never the exact words: one plain line in the view's Rules, with your other lines as they were."""
    view = "# Feed\n\n## Sources\n* X\n\n## Rules\n* No shorts.\n<!-- my own note -->\n\n## Layout\nCards.\n"
    (editor.paths.views / "feed.md").write_text(view)
    dislikes = (editor.paths.memory / "dislikes.md").read_text()
    proposal = editor.propose_less("feed", post("Local bakery wins national prize, says the mayor"))
    [change] = proposal.changes
    assert change.file == "views/feed.md"
    assert change.new_text == view.replace("<!-- my own note -->\n", "<!-- my own note -->\n* Less local bakery stories.\n")
    assert proposal.reply == "Show less of this kind here, whoever posts it: local bakery stories. Each item is judged by what it says, not by its author or exact words."
    # The model is shown the item without who wrote it or where it is from.
    [call] = services.model_calls("kind")
    assert json.loads(call["payload"]["messages"][1]["content"]) == {"item": {"title": None, "text": "Local bakery wins national prize, says the mayor", "media_kind": None, "topics": []}}
    assert services.model_calls("edit") == []
    assert editor.take_exemplar(proposal.proposal_id) == ("x:1", "local bakery stories")
    assert editor.take_exemplar(proposal.proposal_id) is None
    editor.apply(proposal.proposal_id)
    assert (editor.paths.memory / "dislikes.md").read_text() == dislikes
    # Asked again for the same kind, nothing is added twice.
    with pytest.raises(BadInput, match="Your rules already say: Less local bakery stories."):
        editor.propose_less("feed", post("Local bakery opens a second shop"))


@pytest.mark.parametrize(
    ("said", "topics", "kind"),
    [
        ("  Boasting about getting rich.  ", (), "boasting about getting rich"),
        # The author by handle or by name, or the item's own words, is not a kind: its topics stand in.
        ("posts by shaneboleng", ("business",), "posts about business"),
        ("Shane bragging", ("business", "technology", "science"), "posts about business and technology"),
        ("I'll be a billionaire", ("business",), "posts about business"),
    ],
)
def test_the_kind_is_never_the_author_or_a_quote_of_the_item(editor, monkeypatch, said, topics, kind):
    monkeypatch.setattr(editor.gateway, "complete_json", lambda *args: LessReply(kind=said))
    assert editor.kind_of(post("I'll be a billionaire.", topics=topics)) == kind


def test_a_kind_openmoi_cannot_say_asks_you_for_your_own_words(editor, monkeypatch):
    monkeypatch.setattr(editor.gateway, "complete_json", lambda *args: LessReply(kind="posts by @shaneboleng"))
    with pytest.raises(BadInput, match="Say it in your own words"):
        editor.propose_less("feed", post("I'll be a billionaire."))
    assert editor.proposals == {} and editor.exemplars == {}


def test_a_discarded_or_forgotten_less_proposal_forgets_its_card(editor, monkeypatch):
    monkeypatch.setattr("moi_brain.edits.MAX_PROPOSALS", 1)
    first = editor.propose_less("feed", post("Local bakery wins national prize"))
    second = editor.propose_less("feed", post("Crypto coin doubles overnight"))
    assert list(editor.exemplars) == [second.proposal_id] and first.proposal_id not in editor.proposals
    editor.discard(second.proposal_id)
    assert editor.exemplars == {}


def test_an_edit_that_lists_every_section_adds_no_empty_heading(editor):
    """A model that sends back Match, Time and Form with nothing in them leaves the file without those headings."""
    files = editor.files("feed", "any")
    edits = [
        FileEdit(file="views/feed.md", section="Rules", text="* No shorts.\n* No politics."),
        FileEdit(file="views/feed.md", section="Match", text=""),
        FileEdit(file="views/feed.md", section="Time", text="  \n"),
        FileEdit(file="views/feed.md", section="Form", text=""),
    ]
    [change] = editor.changes_for("feed", edits, files)
    assert change.new_text == VIEW.replace("* No shorts.\n", "* No shorts.\n* No politics.\n")
    # Emptying a section the file has is still an edit.
    assert editor.change_for("feed", FileEdit(file="views/feed.md", section="Layout", text=""), files).new_text == VIEW.replace("Cards.\n", "")
