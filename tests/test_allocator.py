import unittest

from abw.allocator import admit, hierarchical, priority_fill, waterfill, work_conserve
from abw.traffic import Site


class TestAllocator(unittest.TestCase):
    def test_waterfill_max_min(self):
        a = waterfill([10, 50, 80], 100)
        self.assertAlmostEqual(a[0], 10)
        self.assertAlmostEqual(a[1], 45)
        self.assertAlmostEqual(a[2], 45)
        self.assertLessEqual(sum(a), 100 + 1e-9)

    def test_waterfill_enough(self):
        self.assertEqual(waterfill([10, 20], 100), [10, 20])

    def test_admission_serves_some_fully(self):
        a = admit([90] * 8, 500, list(range(8)))
        self.assertEqual(sum(1 for x in a if x >= 90), 5)
        self.assertAlmostEqual(sum(a), 500)

    def test_priority_protects_sensitive(self):
        # 2 組串流 (各要 80) + 2 組下載 (各要 100)，只有 200
        a = priority_fill([80, 80, 100, 100], [True, True, False, False], 200)
        self.assertGreaterEqual(a[0], 80)
        self.assertGreaterEqual(a[1], 80)
        self.assertGreaterEqual(a[2], 2)    # 保底
        self.assertAlmostEqual(sum(a), 200)

    def test_hierarchical_guarantee_and_borrow(self):
        sites = {"a": Site("a", 500, 1000), "b": Site("b", 500, 1000)}
        # a 想要 800，b 只要 100 -> a 可以借到 b 沒用的
        alloc, salloc = hierarchical([800, 100], [True, True], ["a", "b"], sites, 1000)
        self.assertGreaterEqual(salloc["a"], 800)
        self.assertGreaterEqual(salloc["b"], 100)
        # b 也想要 800 -> 各自至少拿回保證值
        alloc, salloc = hierarchical([800, 800], [True, True], ["a", "b"], sites, 1000)
        self.assertAlmostEqual(salloc["a"], 500)
        self.assertAlmostEqual(salloc["b"], 500)

    def test_work_conserve_lends_idle(self):
        served = work_conserve([50, 50], [10, 90], [True, True], ["s", "s"])
        self.assertAlmostEqual(served[0], 10)
        self.assertAlmostEqual(served[1], 90)


if __name__ == "__main__":
    unittest.main()
