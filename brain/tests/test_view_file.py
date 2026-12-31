"""A view's own file read and written through the brain, for showing and editing it in the app."""

from moi_brain.md import parse_sections, section_text

FEED = "# Feed\n\n## Sources\n* RSS: https://blog.example/rss\n\n## Rules\n* No politics.\n"


def test_a_views_file_is_read_as_it_is_with_what_reading_it_warned_about(client, paths):
    (paths.views / "feed.md").write_text(FEED)
    read = client.get("/views/feed/file").json()
    assert read == {"view_id": "feed", "title": "Feed", "path": str(paths.views / "feed.md"), "text": FEED, "warnings": []}
    (paths.views / "odd.md").write_text("# Odd\n\n## Sources\n* Myspace\n")
    assert client.get("/views/odd/file").json()["warnings"] == ["Unknown source line: Myspace"]
    assert client.get("/views/none/file").status_code == 400
    assert client.get("/views/..%2Fsecret/file").status_code in (400, 404)


def test_saving_writes_the_file_whole_and_the_view_follows(client, paths):
    (paths.views / "feed.md").write_text(FEED)
    edited = FEED.replace("* No politics.\n", "* No politics.\n* More science.\n") + "\n\n\n"
    saved = client.post("/views/feed/file", json={"text": edited}).json()
    # The file ends with one line end, and is what any editor would have written.
    assert saved["text"] == (paths.views / "feed.md").read_text() == edited.rstrip() + "\n"
    _, sections = parse_sections(saved["text"])
    assert "More science." in section_text(sections, "rules")
    assert client.get("/overview/feed").json()["sections"]["Rules"].count("*") == 2
    # No temporary file is left beside it.
    assert sorted(path.name for path in paths.views.iterdir()) == ["feed.md"]


def test_a_save_that_would_leave_nothing_or_is_no_view_is_refused(client, paths):
    (paths.views / "feed.md").write_text(FEED)
    assert client.post("/views/feed/file", json={"text": "  \n"}).status_code == 400
    assert client.post("/views/feed/file", json={"text": "x" * 200_001}).status_code == 400
    assert client.post("/views/other/file", json={"text": "# Other\n"}).status_code == 400
    assert (paths.views / "feed.md").read_text() == FEED and not (paths.views / "other.md").exists()
