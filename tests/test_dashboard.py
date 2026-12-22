"""Opens every section of the dashboard in a real browser, from the disk."""

import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "dashboard" / "index.html"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")
SECTIONS = {
    "overview": "The conditions",
    "orders/e071": "Show the expected answer",
    "results": "Compare two variants",
    "errors": "What the variant said",
    "costs": "Every size, and where it breaks even",
    "reliability": "Instructions hidden in a message",
    "audit": "The requests behind it",
}


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
@pytest.mark.parametrize("section", SECTIONS)
def test_every_section_opens_without_a_server(section, tmp_path):
    page = subprocess.run(
        [
            CHROME,
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={tmp_path}",
            "--dump-dom",
            f"{PAGE.as_uri()}#{section}",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout
    assert SECTIONS[section] in page
    # The data has none of these, so they would be mistakes of the page.
    for mistake in ("undefined", "NaN", "[object"):
        assert mistake not in page.split("<main")[1]
