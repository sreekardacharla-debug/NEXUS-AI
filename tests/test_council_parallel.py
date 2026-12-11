import asyncio
import unittest

from app.main import _bounded_async_map


class CouncilParallelTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_map_preserves_input_order_and_respects_limit(self):
        active = 0
        peak = 0

        async def worker(value):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01 * (4 - value))
            active -= 1
            return value * 10

        result = await _bounded_async_map([1, 2, 3], worker, concurrency=2)
        self.assertEqual(result, [10, 20, 30])
        self.assertEqual(peak, 2)

    async def test_parallel_map_caps_requested_concurrency_at_three(self):
        active = 0
        peak = 0

        async def worker(value):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.005)
            active -= 1
            return value

        result = await _bounded_async_map(list(range(8)), worker, concurrency=20)
        self.assertEqual(result, list(range(8)))
        self.assertLessEqual(peak, 3)


if __name__ == "__main__":
    unittest.main()
