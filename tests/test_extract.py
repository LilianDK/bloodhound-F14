from bloodhound_f14.extract import extract_text

PAGE = """
<html><head><title>Space : Project Kickoff</title><style>.x{}</style></head>
<body>
  <div id="header">Navigation stuff</div>
  <div id="main-content" class="wiki-content">
    <h1 id="title-text">Project Kickoff</h1>
    <p>We decided&nbsp;to use <b>PostgreSQL</b>.</p>
    <ul><li>Risk: supplier late</li><li>Anna sends quote</li></ul>
    <table><tr><th>Owner</th><th>Task</th></tr><tr><td>Bob</td><td>Fix server</td></tr></table>
    <script>alert(1)</script>
  </div>
</body></html>
"""


def test_extracts_main_content_only():
    r = extract_text(PAGE, "kickoff.html")
    assert r.title == "Project Kickoff"
    assert r.text.splitlines() == [
        "Project Kickoff",
        "We decided to use PostgreSQL.",
        "Risk: supplier late",
        "Anna sends quote",
        "Owner | Task",
        "Bob | Fix server",
    ]


def test_falls_back_to_body_and_filename():
    r = extract_text("<body><p>Hello</p></body>", "notes.html")
    assert r.title == "notes"
    assert r.text == "Hello"
