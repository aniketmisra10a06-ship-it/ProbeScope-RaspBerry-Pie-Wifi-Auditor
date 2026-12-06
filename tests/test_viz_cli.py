import pytest

from probescope import analysis as an
from probescope.cli import main
from probescope.viz.charts import generate_all
from probescope.viz.mapview import build_map
from probescope.viz.report import build_report


def test_analysis(demo_rows):
    s = an.summary(demo_rows)
    assert s["devices"] > 50 and 0 <= s["wildcard_share"] <= 1
    assert len(an.hour_of_day_profile(demo_rows)) == 24
    assert an.top_ssids(demo_rows, 3)


def test_charts(demo_rows, tmp_path):
    out = generate_all(demo_rows, tmp_path)
    assert all(p.stat().st_size > 2000 for p in out.values())


def test_charts_handle_empty(tmp_path):
    assert generate_all([], tmp_path)["overview"].exists()


def test_map_and_escaping(demo_rows, tmp_path):
    p = build_map(demo_rows, tmp_path / "m.html", tiles="none")
    text = p.read_text()
    assert "demo-cafe" in text and "Individual devices are never plotted" in text


def test_map_popup_escapes_sensor_name(store, tmp_path):
    from probescope.models import Probe

    store.insert_many([Probe(1e9, "d", False, "n", -50, 1, "<script>alert(1)</script>", 1.0, 1.0)])
    text = build_map(store.query(), tmp_path / "m.html", tiles="none").read_text()
    assert "<script>alert(1)</script>" not in text


def test_map_requires_coordinates(store, tmp_path):
    from probescope.models import Probe

    store.insert_many([Probe(1e9, "d", False, "n", -50, 1, "s", None, None)])
    with pytest.raises(ValueError):
        build_map(store.query(), tmp_path / "m.html")


def test_report(demo_rows, tmp_path):
    assert "unique devices" in build_report(demo_rows, tmp_path, tiles="none").read_text()


def test_cli_flow(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PROBESCOPE_HOME", str(tmp_path))
    db = str(tmp_path / "d.db")
    assert main(["demo", "--db", db, "--days", "2"]) == 0
    assert main(["stats", "--db", db]) == 0
    assert main(["export", "--db", db, "--csv", str(tmp_path / "e.csv")]) == 0
    assert main(["purge", "--db", db, "--all"]) == 0
    assert "no data" in (main(["stats", "--db", db]), capsys.readouterr().out)[1]


def test_capture_requires_ack(tmp_path, monkeypatch):
    import probescope.config as cfg

    monkeypatch.setattr(cfg, "ACK_PATH", tmp_path / "ack")
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert main(["capture", "--db", str(tmp_path / "d.db"), "--iface", "wlan1"]) == 2
