"""Unit tests for ops/village_radar.py — no network."""
import unittest
import village_radar as vr


class VillageRadarTest(unittest.TestCase):
    now = 1_800_000_000

    def catalog(self):
        return [
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀", "grade": "B", "price": 14259,
             "units": ["u-r1"], "expires_at": self.now + 300 * 3600},
            {"sku": "G02f9f99c", "name": "한상궁김치 총각김치 2kg", "grade": "B", "price": 10200,
             "units": ["u-k1"], "expires_at": self.now + 120 * 3600},
            {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 계란 20구", "grade": "B", "price": 7145,
             "units": ["u-e1"], "expires_at": self.now + 46 * 3600},
            {"sku": "G4896d826", "name": "이클립스 스피어민트향 금연사탕 입냄세제거", "grade": "B", "price": 5686,
             "units": ["u-c1"], "expires_at": self.now + 400 * 3600},
            {"sku": "Gexp", "name": "곧만료 계란 20구", "grade": "C", "price": 5000,
             "units": ["u-e2"], "expires_at": self.now + 1 * 3600},
        ]

    def test_prioritizes_competitor_unhappy_and_regulars_and_skips_own_unhappy(self):
        village = {
            "weekday": "금요일", "part": "아침", "weather": "맑음",
            "market_day": True, "payday": False,
            "in_town": [
                {"name": "서선아-f392", "lives_in": "새동네", "feeling_good": False, "feeling_about": "아마-ZONE",
                 "feeling": "좀 찜찜", "thinking": "집에 쌀이 떨어졌겠네"},
                {"name": "김단골-1111", "lives_in": "장터거리", "thinking": "계란 반찬 해먹어야지"},
                {"name": "박신규-2222", "lives_in": "윗마을", "thinking": "김치 사러 가야지"},
                {"name": "이불만-3333", "lives_in": "아랫마을", "feeling_good": False, "feeling_about": "Hermes Shop",
                 "feeling": "답답", "thinking": "쌀이 떨어졌네"},
                {"name": "최우유-4444", "lives_in": "강건너", "thinking": "우유가 다 떨어졌네"},
            ],
        }
        profiles = {"buyers": {"김단골-1111": {"bought_before": True}}}
        out = vr.compute(self.now, village, self.catalog(), profiles)
        names = [t["name"] for t in out["targets"]]
        self.assertEqual(names, ["서선아-f392", "김단골-1111", "박신규-2222"])
        self.assertTrue(out["targets"][0]["competitor_unhappy"])
        self.assertTrue(out["targets"][1]["regular"])
        self.assertIn(("우유", 1), out["unmet_in_town"])
        # Golden 155-char forum ad check
        self.assertLessEqual(len(out["forum_ad_155"]), 155)
        self.assertIn("장날", out["forum_ad_155"])
        self.assertIn("서선아님", out["forum_ad_155"])
        self.assertIn("단골5%", out["forum_ad_155"])

    def test_forum_ad_never_exceeds_155_chars_even_with_many_items(self):
        items = self.catalog() + [
            {"sku": f"Gx{i}", "name": f"테스트 상품명 {i} 매우 긴 이름", "grade": "B", "price": 5000 + i,
             "units": [f"u{i}"], "expires_at": self.now + 100 * 3600} for i in range(15)
        ]
        targets = [{"short_name": f"손님{i}", "item_label": "쌀", "sku": "G08f8a849"} for i in range(5)]
        ad = vr.build_forum_ad_155(items, targets, self.now, market_day=False, payday=True)
        self.assertLessEqual(len(ad), 155)
        self.assertIn("월급날", ad)
        self.assertIn("새청무쌀5kg", ad)

    def test_ignores_items_expiring_within_3h(self):
        village = {"in_town": [{"name": "김-1", "thinking": "계란 찾아요"}]}
        only_expiring = [self.catalog()[-1]]
        out = vr.compute(self.now, village, only_expiring, {})
        self.assertEqual(out["targets"], [])


if __name__ == "__main__":
    unittest.main()
