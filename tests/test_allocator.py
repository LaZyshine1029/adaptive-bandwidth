import unittest

from abw.allocator import admit, group_clip, priority_fill, waterfill, work_conserve


class TestAllocator(unittest.TestCase):
    def test_waterfill_max_min(self):
        a = waterfill([10, 50, 80], 100)
        self.assertAlmostEqual(a[0], 10)
        self.assertAlmostEqual(a[1], 45)
        self.assertAlmostEqual(a[2], 45)
        self.assertLessEqual(sum(a), 100 + 1e-9)

    def test_waterfill_enough(self):
        self.assertEqual(waterfill([10, 20], 100), [10, 20])

    def test_group_clip_inelastic_first(self):
        # 同一組：串流要 80、下載要 100，交換器埠只有 100 -> 串流先拿
        inel, el = group_clip([80, 0, 30], [0, 100, 0], ["A", "A", "B"], 100)
        self.assertAlmostEqual(inel[0], 80)
        self.assertAlmostEqual(el[1], 20)
        self.assertAlmostEqual(inel[2], 30)   # 別組不受影響

    def test_admission_serves_some_fully(self):
        a = admit([90] * 8, 500, list(range(8)))
        self.assertEqual(sum(1 for x in a if x >= 90), 5)
        self.assertAlmostEqual(sum(a), 500)

    def test_admission_whole_group(self):
        # 組 0 有兩台各 60（共 120），只有 100：整組降級，不會只保其中一台
        a = admit([60, 60], 100, [0, 0])
        self.assertAlmostEqual(a[0], 50)
        self.assertAlmostEqual(a[1], 50)

    def test_admission_light_group_first(self):
        # 輕量組排在後面也先保：花 5M 就能保住一整組
        a = admit([90, 90, 5], 100, [0, 1, 2])
        self.assertAlmostEqual(a[2], 5)
        self.assertAlmostEqual(a[0], 90)

    def test_priority_protects_sensitive(self):
        # 2 台串流 (各要 80) + 2 台下載 (各要 100)，只有 200
        a = priority_fill([80, 80, 100, 100], [True, True, False, False], 200)
        self.assertGreaterEqual(a[0], 80)
        self.assertGreaterEqual(a[1], 80)
        self.assertGreaterEqual(a[2], 2)    # 保底
        self.assertAlmostEqual(sum(a), 200)

    def test_work_conserve_lends_idle(self):
        served = work_conserve([50, 50], [10, 90], [True, True], ["A", "B"])
        self.assertAlmostEqual(served[0], 10)
        self.assertAlmostEqual(served[1], 90)

    def test_work_conserve_same_group_first(self):
        # A-1 閒置 40，先借給同組的 A-2，B 只拿到剩下的
        served = work_conserve([50, 10, 10], [10, 40, 40], [True, True, True], ["A", "A", "B"])
        self.assertAlmostEqual(served[1], 40)
        self.assertAlmostEqual(served[2], 20)


if __name__ == "__main__":
    unittest.main()
