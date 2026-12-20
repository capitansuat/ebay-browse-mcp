"""Conversion of seller-written HTML descriptions to plain text."""
import pytest

import server
from server import _html_to_text


@pytest.mark.parametrize(
    "markup, text",
    [
        ("Boxed, never used.", "Boxed, never used."),
        ("", ""),
        ("Fully <b>tested</b> and <i>working</i>.", "Fully tested and working."),
        ("<p>First</p><p>Second</p>", "First\nSecond"),
        ("<div>First</div>Second", "First\nSecond"),
        ("First<br>Second<br/>Third", "First\nSecond\nThird"),
        (
            "<h1>Spec</h1><ul><li>16GB RAM</li><li>512GB SSD</li></ul>",
            "Spec\n16GB RAM\n512GB SSD",
        ),
        (
            "<table><tr><th>Part</th><th>Size</th></tr>"
            "<tr><td>RAM</td><td>16GB</td></tr></table>",
            "Part Size\nRAM 16GB",
        ),
        (
            "<p>Grade A\n    refurbished</p>\n\n<p>\tTested </p>",
            "Grade A refurbished\nTested",
        ),
        ("Fish &amp; chips&nbsp;&pound;5 &lt;b&gt;", "Fish & chips £5 <b>"),
        ("Made for AT&T", "Made for AT&T"),
        (
            '<a href="https://example.com" title="Our shop">Shop</a>'
            '<img alt="Logo" src="logo.png">',
            "Shop",
        ),
    ],
    ids=[
        "plain text",
        "empty",
        "inline tags",
        "paragraphs",
        "text after a block",
        "line breaks",
        "headings and lists",
        "table rows and cells",
        "source whitespace",
        "character references",
        "trailing bare ampersand",
        "attributes",
    ],
)
def test_markup_is_reduced_to_lines_of_text(markup, text):
    assert _html_to_text(markup) == text


@pytest.mark.parametrize(
    "markup",
    [
        "<style>p { color: red }</style>Visible",
        "Visible<script>trackView(1)</script>",
        "Vis<!-- internal note -->ible",
        "<html><head><title>Template v3</title></head><body>Visible</body></html>",
        "<script/>trackView(1)</script>Visible",
        "<style/>p { color: red }</style>Visible",
        "Visible<script>never closed <p>and the rest",
        "Visible<style>never closed <p>and the rest",
        "Visible<![bogus]>",
    ],
    ids=[
        "style",
        "script",
        "comment",
        "title",
        "self-closing script",
        "self-closing style",
        "unclosed script",
        "unclosed style",
        "unknown marked section",
    ],
)
def test_unrendered_content_is_left_out(markup):
    assert _html_to_text(markup) == "Visible"


def test_text_read_before_a_parser_error_is_kept(monkeypatch):
    # Older Python patch releases raise AssertionError on some malformed markup.
    def feed(self, markup):
        self.handle_data("Visible")
        raise AssertionError("unknown status keyword")

    monkeypatch.setattr(server._TextExtractor, "feed", feed)

    assert _html_to_text("Visible<![bogus]>and the rest") == "Visible"
