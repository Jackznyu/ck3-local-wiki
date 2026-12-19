"""Small, synthetic CK3 fixtures for version and balance updates."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "local_skills/ck3-tall-analyzer/scripts"))

import ck3_tall_analyzer as analyzer
from build_wiki import read_game_version
from ck3_parser.clausewitz import parse_text
from ck3_parser.economy_sentinel import _building_tiers, _tier_report, extract_economy_snapshot
from ck3_parser.extract_stacking import _unlock_parameters
from ck3_parser.translator import ScriptRegistry


class UpdateDetectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name) / "game"
        self.game.mkdir()

    def write(self, path, content):
        file = self.game / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8-sig")
        return file

    def test_building_lookup_uses_requested_tier_and_real_conditions(self):
        rows = [{"id": "shop_1", "name_zh": "作坊", "source_file": "common/buildings/test.txt",
                 "tiers": [{"id": f"shop_{n}", "level": n, "name_zh": f"作坊 {n}",
                            "cost": str(25 * n), "modifiers": [f"税 +{n}"]} for n in (1, 2)]}]
        self.write("wiki/buildings.json", json.dumps({"buildings": rows}))
        self.write("common/buildings/test.txt", """
shop_1 = { construction_time = 10 }
shop_2 = { district_level_requirement = 2 can_construct = { is_county_capital = yes } }
""")
        self.assertEqual([t["id"] for _, t in analyzer.find_building_tiers(rows, "作坊")], ["shop_1"])
        self.assertEqual([t["id"] for _, t in analyzer.find_building_tiers(rows, "shop_2")], ["shop_2"])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            analyzer.print_buildings(self.game, self.game / "wiki", ["作坊:2"])
        self.assertIn("shop_2 | 50", output.getvalue())
        self.assertIn("is_county_capital=yes", output.getvalue())
        self.assertNotIn("税 +1", output.getvalue())

    def test_district_query_follows_primary_building_and_excludes_children(self):
        self.write("common/districts/resource_districts.txt", """
mine_district = { primary_building = mine_tier_1 buildings = { mint_1 } }
""")
        self.write("common/buildings/mines.txt", "mine_tier_3 = { cost_gold = 100 }")
        rows = [dict(id=key + "_1", name_zh=name, districts=["矿业区划"],
                     source_file="common/buildings/mines.txt",
                     tiers=[dict(id=key + "_3", name_zh=name + " III", level=3, cost="100", modifiers=[])])
                for key, name in (("mine_tier", "矿井"), ("mint", "铸币厂"))]
        self.write("wiki/buildings.json", json.dumps({"buildings": rows}))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            analyzer.print_buildings(self.game, self.game / "wiki", ["矿业区划:3", "mine_district:3"])
        self.assertEqual(out.getvalue().count("mine_tier_3 | 100"), 2)
        self.assertNotIn("mint_3", out.getvalue())

    def test_start_details_distinguish_county_holder_and_reserved_slot(self):
        site = dict(is_capital=True, holding="castle_holding", districts=[])
        county = dict(zh="测试", id="c_test", baronies=[site], is_duchy_capital=False, cap_port_ok=True,
                      potential_goods_zh=[], province_size=1, capital_terrain_zh="平原", sub_empty=0,
                      holder_id="522", holder_titles=["d_test"], culture_zh="捷克", rite_zh="罗马礼",
                      special_slots=[dict(barony_zh="甲", slot_zh="旧矿", built_level=1),
                                     dict(barony_zh="乙", slot_zh="新矿")])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            analyzer.print_starting_county(county, {"d_test": "测试"}, True)
        self.assertIn("县主ID 522（测试公国）", out.getvalue())
        self.assertIn("捷克/罗马礼", out.getvalue())
        self.assertIn("特殊槽候选 新矿", out.getvalue())
        self.assertNotIn("特殊槽候选 旧矿", out.getvalue())

    def test_culture_summary_filters_comments_and_dlc_fallbacks(self):
        self.write("common/culture/cultures/test.txt", """
test = {
    heritage = heritage_byzantine
    # tradition_monsoon_traders
    dlc_tradition = { trait = tradition_maritime_mercantilism fallback = tradition_agrarian }
}
""")
        self.write("common/culture/pillars/00_heritage.txt", """
heritage_byzantine = {
    hetaireia_guard = yes
    # silver_ingot_currency = yes
}
""")
        summary = analyzer.load_culture_trade_info(self.game, {})["test"]
        self.assertEqual(len(summary["tall_traditions"]), 1)
        self.assertIn("航程+3", next(iter(summary["tall_traditions"].values())))
        self.assertEqual(summary["regional_heritage_demands"], ["丝绸→替代王城骑士大厅皮革"])

    def test_read_only_cache_miss_keeps_cache_directory_untouched(self):
        from unittest.mock import patch
        world = dict(cache_key="test", baronies={}, kingdoms={}, duchies={}, counties={})
        with patch.object(analyzer, "CACHE_DIR", self.game / "cache"), \
                patch.object(analyzer, "load_province_history", return_value={}), \
                patch.object(analyzer, "load_title_history", return_value={}):
            analyzer.load_date_snapshot(self.game, world, (1066, 9, 15), write_cache=False)
            self.assertFalse(analyzer.CACHE_DIR.exists())

    def test_version_warning_only_for_unreliable_local_wiki(self):
        meta = self.write("wiki/meta.json", '{"raw_version":"1.2"}')
        with contextlib.redirect_stderr(io.StringIO()) as warnings:
            self.assertEqual(analyzer.check_wiki_version("1.2", meta), "1.2")
            self.assertEqual(warnings.getvalue(), "")
            analyzer.check_wiki_version("1.3", meta)
            self.assertIn("1.3", warnings.getvalue())

    def test_start_details_show_history_without_suggesting_buildings(self):
        site = {"districts": [{"type": "guild", "level": 2, "buildings": ["weaver"]}]}
        loc = {"guild": "行会", "weaver": "织工"}
        self.assertEqual(analyzer.history_districts(site, loc, False), "行会2")
        self.assertEqual(analyzer.history_districts(site, loc), "行会2(织工)")
        self.assertEqual(analyzer.history_districts({"districts": []}, loc), "未记录区划")

    def test_empty_sites_do_not_supply_grain_or_meat(self):
        grain, cattle = "trade_good_grain", "trade_good_cattle"
        goods = {grain: "trade_category_cereals", cattle: "trade_category_beasts_of_burden"}
        county = dict(id="c_test", barony_count=4, settled_secondary_count=0, special_slots=[],
                      district_options=[], potential_goods=[grain, cattle])
        outputs = {grain: {2: 30, 5: 75}, cattle: {2: 30, 5: 75}}
        empty = analyzer.optimize_duchy_market([county], goods, {}, village_outputs=outputs)
        self.assertFalse(empty["food_pair_possible"])
        self.assertEqual(empty["village_covered_low_margin"], [])
        county["settled_secondary_count"] = 1
        converted = analyzer.optimize_duchy_market([county], goods, {}, village_outputs=outputs)
        self.assertTrue(converted["food_pair_possible"])
        self.assertFalse(converted["food_pair_primary"])
        self.assertEqual(converted["village_covered_low_margin"], ["trade_category_comforts"])

    def test_local_food_precedes_extra_categories_and_counts_only_built_sites(self):
        goods = {"grain": "trade_category_cereals", "fish": "trade_category_meat",
                 "trade_good_iron": "trade_category_base_metals", "wood": "trade_category_carpentry_supplies"}
        def option(*keys):
            cats = {goods[k] for k in keys}
            return dict(district=keys[0], primary_goods=list(keys), processed_goods=[], basic_cats=cats,
                        all_cats=cats, low_margin_cats=set(), terrain_bonus=0)

        counties = [dict(id="c_a", barony_count=4, settled_secondary_count=1, special_slots=[],
                         district_options=[option("wood", "trade_good_iron"), option("grain")],
                         potential_goods=["wood", "trade_good_iron", "grain"]),
                    dict(id="c_b", barony_count=1, settled_secondary_count=0, special_slots=[],
                         district_options=[option("fish")], potential_goods=["fish"])]
        plan = analyzer.optimize_duchy_market(counties, goods, {}, village_outputs={"trade_good_iron": {2: 10, 5: 25}})
        self.assertTrue(plan["food_pair_primary"])
        self.assertFalse(plan["search_truncated"])
        self.assertEqual(plan["conflicts"][0]["village_freeride_lv5"]["trade_good_iron"][1], 25)

    def test_food_tier_prefers_enough_fish_over_extra_categories(self):
        def option(kind, cats):
            return dict(district=kind, primary_goods=[], processed_goods=[], basic_cats=set(cats),
                        all_cats=set(cats), low_margin_cats=set(), terrain_bonus=0)
        meat = "trade_category_meat"
        county = dict(id="c_test", special_slots=[], potential_goods=[], settled_secondary_count=0,
                      baronies=[dict(holding="castle_holding", is_capital=True, province_size=7)],
                      district_options=[option("cattle", [meat, "trade_category_beasts_of_burden"]),
                                        option("fish", [meat])])
        rules = dict(demand={7: 36}, output={"cattle": (0, 20), "fish": (0, 105)})
        for use_rules, expected in ((None, "cattle"), (rules, "fish")):
            result = analyzer.optimize_duchy_market([county], {}, {}, food_rules=use_rules)
            self.assertEqual(result["assignment"][0]["district"], expected)

    def test_food_amounts_exclude_empty_sites_and_unsettled_producers(self):
        sites = [{"is_capital": True, "province_size": 7, "holding": "castle_holding"},
                 {"is_capital": False, "province_size": 1, "holding": "city_holding"},
                 {"is_capital": False, "province_size": 1, "holding": "none"}]
        result = {"market_opt": {"assignment": [{"county": "a", "district": "cattle_district"},
                                                {"county": "b", "district": "fish_district"}]},
                  "counties": [{"id": "a", "baronies": sites},
                               {"id": "b", "baronies": [dict(sites[0], holding="tribal_holding")]}]}
        rules = dict(tier=2, demand={1: 3, 7: 36}, output={"cattle_district": (0, 20), "fish_district": (0, 105)})
        sites[0]["districts"] = [{"type": "fish_district", "level": 4}]
        rules["levels"] = {4: {"fish_district": (0, 195)}}
        food = analyzer.food_comparison(result, rules)
        self.assertEqual((food["gross_each"], food["grain_gap"], food["meat_fish_gap"]), (39, 39, 19))
        self.assertEqual(food["history_meat_fish"], 195)

    def test_control_scenarios_do_not_stack_alternatives(self):
        def site(kind, size=1, capital=False):
            return dict(holding=kind, province_size=size, is_capital=capital)
        county = {"baronies": [site("city_holding", 3, True), site("castle_holding", 2),
                               site("church_holding"), site("none"), site("tribal_holding")]}
        rules = dict(tier=3, base=35, size={1: 0, 2: -5, 7: -45}, castle=3,
                     fort=dict(fixed=12, full=21, gold=820), manor=dict(fixed=4, full=4, gold=610),
                     gate=dict(fixed=30, full=40, gold=380), wall=dict(fixed=30, full=90, gold=980))
        result = analyzer.control_comparison(county, 7, rules)
        self.assertEqual(result["base"], -12)
        self.assertEqual(result["secondary_only"], dict(fixed=4, full=13, gap_to_50_fixed=46, gold=1430))
        self.assertEqual(result["gate_only"]["full"], 28)
        self.assertEqual(result["wall_only"]["full"], 78)
        county["baronies"][0]["holding"] = "tribal_holding"
        self.assertIsNone(analyzer.control_comparison(county, 7, rules))

    def test_wiki_and_cache_follow_launcher(self):
        keys = set()
        for raw in ("1.21.1.1", "1.21.2"):
            version = f"{raw} (Florin)"
            launcher = self.write("../launcher/launcher-settings.json", json.dumps({
                "version": version, "rawVersion": raw,
            }))
            self.assertEqual(read_game_version(launcher), (version, raw))
            self.assertEqual(analyzer.read_game_version(self.game), raw)
            keys.add(analyzer.get_cache_key(self.game))
        self.assertEqual(len(keys), 2)

    def test_shared_unlock_excludes_negative_and_cyclic_conditions(self):
        scripts = ScriptRegistry()
        trigger = parse_text("""
            OR = { culture = { has_cultural_parameter = caravan } loop_trigger = yes }
        """)
        scripts.scripted_triggers["loop_trigger"] = (trigger, {})
        potential = parse_text("""
            loop_trigger = yes
            NOT = { culture = { has_cultural_parameter = alternate } }
            rite = { has_rite_parameter = special }
        """)
        self.assertEqual(_unlock_parameters(potential, scripts), ["caravan", "special"])

    def test_tier_diff_ignores_order_and_catches_changed_outputs_and_gates(self):
        def snapshot(effects, requirement):
            tier = {"id": "farm_2", "name_zh": "Farm II", "modifiers": effects,
                    "district_level_req": requirement}
            return _building_tiers({"buildings": [{"tiers": [tier]}]})

        path = self.game / "changes.md"
        old = snapshot(["food +20", "tax +1"], 5)
        same = snapshot(["tax +1", "food +20"], 5)
        self.assertEqual(_tier_report(old, same, path, "a", "b"), 0)
        new = snapshot(["food +40", "tax +1"], 2)
        self.assertEqual(_tier_report(old, new, path, "a", "b"), 1)
        report = path.read_text(encoding="utf-8")
        self.assertIn("food +40", report)
        self.assertIn("区划等级要求 5", report)
        self.assertNotIn("tax +1", report)

    def test_independent_chamber_needs_and_intermediate_control(self):
        self.write("common/script_values/00_resource_building_values.txt",
                   "luxury_resource_need = 4\nrural_resource_need = 7\n")
        self.write("common/buildings/regular_district_buildings/00_manor_houses_district_buildings.txt", """
manor_chamber_blocks_3 = { province_modifier = { control_baseline_add = 4 } }
manor_chamber_blocks_5 = {
    trade_good_need = {
        trade_good_category = trade_category_luxury_consumption
        amount = luxury_resource_need
        can_be_filled_multiple_times = 5
        modifiers = { county_modifier = { baron_tax_contribution_mult = 0.03 } }
    }
    trade_good_need = {
        trade_good_category = trade_category_carpentry_supplies
        amount = rural_resource_need
        can_be_filled_multiple_times = 3
    }
}
""")
        self.assertEqual(analyzer.load_chamber_rules(self.game), (20, 21, 0.15))
        snapshot = extract_economy_snapshot(self.game, "test")
        self.assertEqual(snapshot["skill_rules"]["manor_chamber_blocks_3"]["base_ctrl"], 4)
        chamber = snapshot["district_buildings"]["manor_chamber_blocks_5"]
        self.assertEqual(chamber["need_mult_max"]["baron_tax_contribution_mult"], 0.15)
