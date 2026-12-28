import socket
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.config import DEFAULT_CONFIG
from backend.collectors.network import (
    NetworkSpeedCollector,
    collect_public_ips,
    extract_ip_from_text,
    is_excluded_interface,
)


class TestNetworkCollector(unittest.TestCase):
    def test_excludes_clash_meta_and_virtual_nics(self):
        patterns = DEFAULT_CONFIG["network"]["exclude_interfaces"]
        self.assertTrue(is_excluded_interface("Meta", patterns))
        self.assertTrue(is_excluded_interface("lo", patterns))
        self.assertTrue(is_excluded_interface("tun0", patterns))
        self.assertTrue(is_excluded_interface("docker0", patterns))
        self.assertFalse(is_excluded_interface("wlp0s20f3", patterns))
        self.assertFalse(is_excluded_interface("enp8s0", patterns))

    def test_lan_ip_picks_physical_nic_over_clash_meta(self):
        stats = {
            "lo": SimpleNamespace(isup=True),
            "Meta": SimpleNamespace(isup=True),
            "wlp0s20f3": SimpleNamespace(isup=True),
        }
        addrs = {
            "Meta": [SimpleNamespace(family=socket.AF_INET, address="198.18.0.1")],
            "wlp0s20f3": [SimpleNamespace(family=socket.AF_INET, address="192.168.1.19")],
        }
        collector = NetworkSpeedCollector(DEFAULT_CONFIG["network"]["exclude_interfaces"])
        with patch("backend.collectors.network.psutil.net_if_stats", return_value=stats), \
             patch("backend.collectors.network.psutil.net_if_addrs", return_value=addrs):
            iface, ip = collector.collect_lan_ip()
        self.assertEqual(iface, "wlp0s20f3")
        self.assertEqual(ip, "192.168.1.19")

    def test_network_speed_clamps_counter_reset_to_zero(self):
        stats = {
            "Meta": SimpleNamespace(isup=True),
            "wlp0s20f3": SimpleNamespace(isup=True),
        }
        counters_seq = iter([
            {
                "Meta": SimpleNamespace(bytes_recv=9000, bytes_sent=9000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=1000, bytes_sent=500),
            },
            {
                "Meta": SimpleNamespace(bytes_recv=19000, bytes_sent=19000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=3000, bytes_sent=1500),
            },
            {
                "Meta": SimpleNamespace(bytes_recv=20000, bytes_sent=20000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=100, bytes_sent=50),
            },
        ])
        times = iter([100.0, 102.0, 104.0])
        collector = NetworkSpeedCollector(DEFAULT_CONFIG["network"]["exclude_interfaces"])
        with patch("backend.collectors.network.psutil.net_if_stats", return_value=stats), \
             patch("backend.collectors.network.psutil.net_io_counters", side_effect=lambda pernic=True: next(counters_seq)), \
             patch("backend.collectors.network.time.monotonic", side_effect=lambda: next(times)):
            first = collector.collect_speed()
            second = collector.collect_speed()
            third = collector.collect_speed()
        self.assertEqual((first["rx_bps"], first["tx_bps"]), (0.0, 0.0))
        self.assertEqual((second["rx_bps"], second["tx_bps"]), (1000.0, 500.0))
        self.assertEqual((third["rx_bps"], third["tx_bps"]), (0.0, 0.0))

    def test_extract_ip_from_text_handles_plain_and_annotated_body(self):
        self.assertEqual(extract_ip_from_text(" 203.0.113.10 \n"), "203.0.113.10")
        self.assertEqual(extract_ip_from_text("当前 IP：198.51.100.25 来自于：..."), "198.51.100.25")
        self.assertIsNone(extract_ip_from_text("error page"))

    def test_network_speed_clamps_on_interface_switch(self):
        stats_seq = iter([
            {"wlp0s20f3": SimpleNamespace(isup=True), "enp8s0": SimpleNamespace(isup=False)},
            {"wlp0s20f3": SimpleNamespace(isup=False), "enp8s0": SimpleNamespace(isup=True)},
        ])
        counters_seq = iter([
            {"wlp0s20f3": SimpleNamespace(bytes_recv=1000, bytes_sent=500), "enp8s0": SimpleNamespace(bytes_recv=900000, bytes_sent=500000)},
            {"wlp0s20f3": SimpleNamespace(bytes_recv=1000, bytes_sent=500), "enp8s0": SimpleNamespace(bytes_recv=900500, bytes_sent=500200)},
        ])
        times = iter([10.0, 11.0])
        collector = NetworkSpeedCollector(DEFAULT_CONFIG["network"]["exclude_interfaces"])
        with patch("backend.collectors.network.psutil.net_if_stats", side_effect=lambda: next(stats_seq)), \
             patch("backend.collectors.network.psutil.net_io_counters", side_effect=lambda pernic=True: next(counters_seq)), \
             patch("backend.collectors.network.time.monotonic", side_effect=lambda: next(times)):
            collector.collect_speed()
            switched = collector.collect_speed()
        self.assertEqual((switched["rx_bps"], switched["tx_bps"]), (0.0, 0.0))
        self.assertEqual(switched["interface"], "enp8s0")

    def test_collect_public_ips_redacts_proxy_credentials_in_logs(self):
        with patch("backend.collectors.network._fetch_url_text", return_value="203.0.113.10"), \
             self.assertLogs("backend.collectors.network", level="WARNING") as cm:
            collect_public_ips(
                direct_urls=["https://direct.example"],
                proxy_urls=["https://proxy.example"],
                proxy_url="socks5://alice:supersecret@127.0.0.1:7897",
            )
        joined = "\n".join(cm.output)
        self.assertIn("socks5", joined)
        self.assertNotIn("supersecret", joined)
        self.assertNotIn("alice", joined)

    def test_collect_public_ips_fallback_and_unsupported_socks_degrades(self):
        def fake_fetch(url, timeout_s, opener):
            if "fail" in url:
                raise OSError("timeout")
            if "direct" in url:
                return "203.0.113.10"
            return "198.51.100.25"

        with patch("backend.collectors.network._fetch_url_text", side_effect=fake_fetch):
            res = collect_public_ips(
                direct_urls=["https://fail.example", "https://direct.example"],
                proxy_urls=["https://proxy.example"],
                timeout_s=2.0,
                proxy_url="socks5://127.0.0.1:7897",
            )
        self.assertEqual(res["direct_ip"], "203.0.113.10")
        self.assertEqual(res["proxy_ip"], "198.51.100.25")
        self.assertIsInstance(res["ip_updated_at"], float)
