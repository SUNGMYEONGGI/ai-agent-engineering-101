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

    def test_callout_never_mentions_item_missing_from_155_char_offers(self):
        items = [
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "grade": "B", "price": 14259,
             "units": ["u-r"], "expires_at": self.now + 440 * 3600},
            {"sku": "G6e208aec", "name": "[도드람한돈] 생 삼겹살 구이용 500g", "grade": "B", "price": 9400,
             "units": ["u-p"], "expires_at": self.now + 500 * 3600},
            {"sku": "G65142db1", "name": "(냉장) 다담 된장/청국장 양념", "grade": "B", "price": 13438,
             "units": ["u-d"], "expires_at": self.now + 400 * 3600},
            {"sku": "G180066f2", "name": "군산 엄마손 칼국수 3인세트", "grade": "B", "price": 5904,
             "units": ["u-n"], "expires_at": self.now + 360 * 3600},
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
            {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 계란 20구", "grade": "C", "price": 6875,
             "units": ["u-e"], "expires_at": self.now + 12 * 3600},
        ]
        targets = [
            {"short_name": "김진혁", "item_label": "쌀", "sku": "G08f8a849"},
            {"short_name": "배진선", "item_label": "계란", "sku": "Gab7c8b3d"},
        ]
        ad = vr.build_forum_ad_155(items, targets, self.now)
        self.assertLessEqual(len(ad), 155)
        head, body = ad.split("!", 1) if "!" in ad else ("", ad)
        if "계란" in head:
            self.assertIn("계란", body)
        self.assertLess(body.index("계란"), body.index("왕소라") if "왕소라" in body else len(body))
        # C-grade egg with only 4h left (< 6h) must not be called out or prioritized ahead of core A/B
        items_short = [dict(it) for it in items]
        items_short[-1]["expires_at"] = self.now + 4 * 3600
        ad_short = vr.build_forum_ad_155(items_short, targets, self.now)
        self.assertLessEqual(len(ad_short), 155)
        head_s, body_s = ad_short.split("!", 1) if "!" in ad_short else ("", ad_short)
        self.assertNotIn("계란", head_s)

    def test_core_hold_ranks_ahead_of_non_core_snacks(self):
        self.assertEqual(len(vr.PRIORITY_SKUS), 12)
        self.assertIn("G82c2dc86", vr.PRIORITY_SKUS)
        self.assertIn("G1f5bc355", vr.PRIORITY_SKUS)
        items = [
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
            {"sku": "G82c2dc86", "name": "Fresh 노르웨이산 자반고등어 1손", "grade": "B", "price": 6336,
             "units": ["u-m"], "expires_at": self.now + 100 * 3600},
            {"sku": "G1f5bc355", "name": "당일수확 GAP인증 쌈채소 모듬 1kg", "grade": "B", "price": 5900,
             "units": ["u-v"], "expires_at": self.now + 80 * 3600},
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "grade": "B", "price": 14259,
             "units": ["u-r"], "expires_at": self.now + 300 * 3600},
        ]
        ad = vr.build_forum_ad_155(items, [], self.now)
        self.assertLessEqual(len(ad), 155)
        self.assertIn("새청무쌀5kg", ad)
        self.assertIn("고등어", ad)
        self.assertIn("쌈채소", ad)
        self.assertLess(ad.index("고등어"), ad.index("왕소라") if "왕소라" in ad else len(ad))

    def test_doenjang_and_snack_callouts_render_matching_offer_text_for_g15(self):
        items = [
            {"sku": "G65142db1", "name": "(냉장) 다담 된장/청국장/우렁강된장 양념 3개", "grade": "B", "price": 13438,
             "units": ["u-d"], "expires_at": self.now + 400 * 3600},
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
        ]
        targets = [
            {"short_name": "오봉수", "item_label": "된장", "sku": "G65142db1"},
            {"short_name": "김간식", "item_label": "과자", "sku": "G527d0404"},
        ]
        ad = vr.build_forum_ad_155(items, targets, self.now)
        self.assertLessEqual(len(ad), 155)
        head, body = ad.split("!", 1)
        self.assertIn("된장", head)
        self.assertIn("된장", body)
        self.assertIn("과자", head)
        self.assertIn("과자", body)


if __name__ == "__main__":
    unittest.main()
