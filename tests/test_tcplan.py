import unittest

from abw import tcplan
from abw.traffic import Device


def devs(groups):
    return [Device(f"G{g + 1}", f"G{g + 1}-{k + 1}", ty)
            for g, types in enumerate(groups) for k, ty in enumerate(types)]


class TestTcPlan(unittest.TestCase):
    def test_htb_equal_share(self):
        d = devs([["a", "b"], ["c"]])
        p = tcplan.plan(d, [100, 100, 100], "htb")
        self.assertAlmostEqual(p["devices"][0]["rate"], 125)
        self.assertAlmostEqual(p["devices"][2]["rate"], 250)
        self.assertEqual({x["prio"] for x in p["devices"]}, {0})

    def test_evolve_protects_sensitive(self):
        # 串流 80 + 下載 100（同組），另一組下載 100：串流拿到 80、prio 0
        d = devs([["stream", "dl"], ["dl"]])
        p = tcplan.plan(d, [80, 100, 100], "evolve", [True, False, False])
        self.assertGreaterEqual(p["devices"][0]["rate"], 80)
        self.assertEqual([x["prio"] for x in p["devices"]], [0, 1, 1])
        self.assertLessEqual(sum(x["rate"] for x in p["devices"]), 500 + 1e-6)
        self.assertLessEqual(p["groups"]["G1"], 100 + 1e-6)   # 組內不超過交換器埠

    def test_admission_deferred_low_prio(self):
        d = devs([["live"]] * 8)
        p = tcplan.plan(d, [90] * 8, "admission", [True] * 8)
        full = [x for x in p["devices"] if x["rate"] >= 90 - 1e-6]
        self.assertEqual(len(full), 5)
        self.assertTrue(all(x["prio"] == 0 for x in full))
        self.assertTrue(all(x["prio"] == 1 for x in p["devices"] if x["rate"] < 90 - 1e-6))

    def test_commands(self):
        d = devs([["a"], ["b"]])
        p = tcplan.plan(d, [10, 10], "htb")
        cmds = tcplan.commands("eth0", d, ["10.0.0.1", "10.0.0.2"], p)
        self.assertIn("match ip dst 10.0.0.2/32 flowid 1:1001", cmds[-1])
        self.assertTrue(any("classid 1:100 " in c for c in cmds))
        fifo = tcplan.commands("eth0", d, ["10.0.0.1", "10.0.0.2"], tcplan.plan(d, [10, 10], "fifo"))
        self.assertFalse(any("filter" in c for c in fifo))

    def test_change_commands(self):
        d = devs([["a", "b"]])
        p = tcplan.from_rates(d, [30, 10], [0, 1])
        cmds = tcplan.change_commands("eth0", d, p)
        self.assertIn("class change dev eth0 parent 1:1 classid 1:100 htb rate 40.0mbit", cmds[0])
        self.assertTrue(cmds[2].endswith("prio 1"))

    def test_parse_stats(self):
        text = """qdisc htb 1: root refcnt 2 r2q 10 default 0xffff direct_packets_stat 0
 Sent 999 bytes 9 pkt (dropped 0, overlimits 0 requeues 0)
 backlog 0b 0p requeues 0
qdisc pfifo 1000: parent 1:1000 limit 100p
 Sent 125000 bytes 90 pkt (dropped 3, overlimits 0 requeues 0)
 backlog 1514b 1p requeues 0
qdisc pfifo 1001: parent 1:1001 limit 100p
 Sent 0 bytes 0 pkt (dropped 0, overlimits 0 requeues 0)
 backlog 0b 0p requeues 0
"""
        st = tcplan.parse_stats(text)
        self.assertEqual(st[0], dict(bytes=125000, pkts=90, drops=3, backlog=1))
        self.assertEqual(st[1]["pkts"], 0)
        self.assertEqual(len(st), 2)


if __name__ == "__main__":
    unittest.main()
