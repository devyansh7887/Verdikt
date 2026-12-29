from pathlib import Path

import pytest

from tools.replay_release import verify


def test_static_distribution(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    html = tmp_path / "index.html"
    html.write_text("connect-src 'none' index-script.js index-style.css")
    js = tmp_path / "assets/index-script.js"
    js.write_text("synthetic-v1")
    (tmp_path / "assets/index-style.css").write_text("")
    assert len(verify(tmp_path)) == 3
    js.write_text("synthetic-v1 REVIEW_TOKEN")
    with pytest.raises(ValueError, match="Private marker"):
        verify(tmp_path)
    js.write_text("synthetic-v1")
    html.write_text("index-script.js index-style.css")
    with pytest.raises(ValueError, match="network-enabled"):
        verify(tmp_path)
    (tmp_path / "study.json").write_text("{}")
    with pytest.raises(ValueError, match="Unexpected public file"):
        verify(tmp_path)
