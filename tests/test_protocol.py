from datetime import date

from bloodhound_f14.extract import extract_text
from bloodhound_f14.protocol import TEMPLATE, protocol_filename, protocol_html


def test_filename_is_dated_slug_and_unique():
    when = date(2026, 11, 25)
    assert protocol_filename("Architecture Sync #6", when) == "2026-11-25-architecture-sync-6.html"
    taken = {"2026-11-25-ux.html", "2026-11-25-ux-2.html"}
    assert protocol_filename("UX", when, taken) == "2026-11-25-ux-3.html"
    assert protocol_filename("!!!", when) == "2026-11-25-meeting.html"


def test_html_keeps_filled_sections_only():
    text = TEMPLATE.replace("## Decisions\n- \n", "## Decisions\n- Use <Vue> for the portal.\n")
    html = protocol_html("UX review", date(2026, 11, 25), "Anna, Bob", text)
    assert "<h2>Decisions</h2><ul><li>Use &lt;Vue&gt; for the portal.</li></ul>" in html
    assert "<h2>Risks</h2>" not in html  # left empty in the template
    assert "<h2>Action items</h2>" in html  # placeholder text counts as content
    extracted = extract_text(html, "x.html")
    assert extracted.text.startswith("UX review - 2026-11-25")
    assert "Meeting date: 2026-11-25" in extracted.text
    assert "Participants: Anna, Bob" in extracted.text
