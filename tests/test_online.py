import unittest

from abw.online import OnlineController
from abw.traffic import Device


class TestOnline(unittest.TestCase):
    def setUp(self):
        # G1：UDP 串流；G2：TCP 下載。兩個都被擠壓（有丟包）
        self.d = [Device("G1", "G1-1", "x"), Device("G2", "G2-1", "y")]

    def test_learns_who_is_sensitive(self):
        c = OnlineController(self.d)            # 不辨識：一開始都當重要
        self.assertEqual(c.prio, [True, True])
        for _ in range(5):
            # 串流丟 40%；下載只丟 1%（TCP 會自己降速）
            rate, prio = c.step(used=[50, 50], sent_pkts=[4000, 4000], drops=[2700, 40])
        self.assertEqual(prio, [0, 1])

    def test_raises_when_pressed_and_lowers_when_idle(self):
        d = [Device(f"G{g}", f"G{g}-1", "x") for g in range(1, 13)]   # 12 組，每組一開始約 41.7M
        c = OnlineController(d)
        r0 = c.rate[0]
        idle = [1] * 11
        rate, _ = c.step(used=[r0] + idle, sent_pkts=[1000] + [10] * 11, drops=[100] + [0] * 11)
        self.assertGreater(rate[0], r0)          # 頂住 -> 調高
        for _ in range(15):
            rate, _ = c.step(used=[5] + idle, sent_pkts=[400] + [10] * 11, drops=[0] * 12)
        self.assertLess(rate[0], 10)             # 用得少 -> 調降

    def test_registration_prior(self):
        c = OnlineController(self.d, prior=[1.0, 0.0])   # 人工登記：G2 是下載
        self.assertEqual(c.prio, [True, False])


if __name__ == "__main__":
    unittest.main()
