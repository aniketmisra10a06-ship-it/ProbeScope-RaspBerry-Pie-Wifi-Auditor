from scapy.layers.dot11 import Dot11, Dot11Elt, Dot11ProbeReq, RadioTap

from probescope.capture import Pipeline, replay_pcap
from probescope.demo import to_scapy_packet, write_sample_pcap
from probescope.models import RawProbe
from probescope.parser import freq_to_channel, parse_packet


def test_parser_roundtrip():
    raw = RawProbe(1_800_000_000.5, "da:a1:19:00:00:01", "Cafe", -61, 6)
    got = parse_packet(to_scapy_packet(raw))
    assert (got.src_mac, got.ssid, got.rssi, got.channel) == ("da:a1:19:00:00:01", "Cafe", -61, 6)


def test_parser_ignores_other_frames():
    pkt = RadioTap() / Dot11(type=0, subtype=8, addr2="aa:bb:cc:dd:ee:ff")
    assert parse_packet(pkt) is None


def test_parser_wildcard_and_bad_rssi():
    pkt = (
        RadioTap(
            present="Flags+Channel+dBm_AntSignal",
            Flags=0,
            ChannelFrequency=2412,
            ChannelFlags=0x00A0,
            dBm_AntSignal=-50,
        )
        / Dot11(type=0, subtype=4, addr1="ff:ff:ff:ff:ff:ff", addr2="02:00:00:00:00:09", addr3="ff:ff:ff:ff:ff:ff")
        / Dot11ProbeReq()
        / Dot11Elt(ID=0, info=b"")
    )
    assert parse_packet(pkt).ssid == ""


def test_freq_to_channel():
    assert freq_to_channel(2412) == 1 and freq_to_channel(2437) == 6 and freq_to_channel(5180) == 36
    assert freq_to_channel(1) is None


def test_dedupe_and_min_rssi(store, anon):
    p = Pipeline(store, anon, min_interval=2.0, min_rssi=-80)
    for dt in (0, 0.5, 1.0, 3.0):
        p.process(RawProbe(1000 + dt, "02:00:00:00:00:01", "Net", -60, 1))
    p.process(RawProbe(1000, "02:00:00:00:00:02", "Net", -90, 1))
    p.flush()
    assert p.stored == 2 and p.dropped == 3


def test_pcap_replay_end_to_end_has_no_raw_mac(tmp_path, store, anon):
    pcap = tmp_path / "s.pcap"
    n = write_sample_pcap(pcap, n_frames=300)
    assert replay_pcap(pcap, Pipeline(store, anon)) == n
    rows = store.query()
    assert rows
    blob = " ".join(str(tuple(r)) for r in rows)
    assert not any(c in blob for c in ("aa:bb:", "da:a1:"))
    cols = {r[1] for r in store._conn.execute("PRAGMA table_info(probes)")}
    assert "mac" not in cols and "src_mac" not in cols


def test_bad_mac_dropped(store, anon):
    p = Pipeline(store, anon)
    p.process(RawProbe(1.0, "not-a-mac", "x", -50, 1))
    assert p.dropped == 1
