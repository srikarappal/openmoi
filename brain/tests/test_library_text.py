"""The library's own text work: reading an index, telling which rules changed and putting rules into a view."""

import json

from moi_brain.library import changes_words, read_index, rule_changes, rule_lines, with_rules

THEIRS = "# Calm news\n\n## Rules\n* No rage bait.\n* More reporting that names its sources.\n"
MINE = "# Feed\n\n## Sources\n* RSS: https://blog.example/rss\n\n## Rules\n* No politics.\n  * unless it is about science\n\n## Layout\nCards.\n"


def test_an_index_keeps_entries_with_a_name_and_a_place_and_the_first_of_each_name():
    entries = [
        {"name": "calm_news", "title": "Calm news", "by": "openMoi", "about": "News without the alarm.", "file": "calm_news.md"},
        {"name": "calm_news", "title": "A second of the same name", "file": "other.md"},
        {"name": "from_afar", "title": "From afar", "url": "https://files.example/afar.md"},
        {"name": "Bad Name", "title": "x", "file": "x.md"},
        {"name": "sneaky", "title": "x", "file": "../../secret.md"},
        {"name": "plain_http", "title": "x", "url": "http://files.example/x.md"},
        {"name": "nowhere", "title": "x"},
    ]
    kept = read_index(json.dumps({"entries": entries}))
    assert [(entry.name, entry.title) for entry in kept] == [("calm_news", "Calm news"), ("from_afar", "From afar")]
    assert read_index("not json") == [] and read_index("{}") == [] and read_index('{"entries": "x"}') == []


def test_rules_gained_and_lost_are_told_without_minding_case_spacing_or_a_full_stop():
    now = "# Calm news\n\n## Rules\n* no  rage bait\n* No headlines that hide the point.\n"
    assert rule_changes(THEIRS, now) == (["No headlines that hide the point."], ["More reporting that names its sources."])
    assert rule_changes(THEIRS, THEIRS) == ([], [])
    assert rule_lines("# No rules here\n") == []
    assert [changes_words(["a"], []), changes_words(["a", "b"], ["c"]), changes_words([], ["c"]), changes_words([], [])] == ["1 rule added", "2 rules added, 1 taken out", "1 taken out", ""]


def test_a_rule_is_put_at_the_end_of_a_views_rules_once_and_the_rest_of_the_file_stays():
    taken = with_rules(MINE, ["No rage bait."])
    assert taken == MINE.replace("  * unless it is about science\n", "  * unless it is about science\n* No rage bait.\n")
    # A rule the view has already is not added again, however it is spelled.
    assert with_rules(taken, ["no rage  bait", "No rage bait."]) == taken
    # A view with no Rules gets the section.
    assert with_rules("# Bare\n", ["Less bragging."]) == "# Bare\n\n## Rules\n* Less bragging.\n"


def test_rules_a_file_lost_are_taken_out_only_where_the_view_still_has_them_as_written():
    mine = with_rules(MINE, ["No rage bait.", "More long reads."])
    updated = with_rules(mine, ["No outrage."], ["No rage bait.", "A rule I never had."])
    assert rule_lines(updated) == ["No politics.", "unless it is about science", "More long reads.", "No outrage."]
    assert "## Sources\n* RSS: https://blog.example/rss" in updated and "## Layout\nCards." in updated
