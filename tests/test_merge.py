import json
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.merge import plan


class ScoreMergeTests(unittest.TestCase):
    def setUp(self):
        example = Path(__file__).parents[1] / "examples" / "reviews.json"
        self.data = json.loads(example.read_text(encoding="utf-8"))

    def test_mapped_columns_and_order(self):
        result = plan(self.data)
        self.assertEqual(result["maximum"], 105)
        first, second = result["rows"]
        self.assertEqual((first["id"], first["total"]), ("001", 90))
        self.assertEqual(second["total"], 80.5)
        self.assertEqual(first["comments"]["乙"], "答辩解释了三轮结果差异。")
        self.assertEqual(second["omitted"], ["附加题"])

    def test_reviewer_weights_and_zero(self):
        self.data["reviewers"]["甲"]["weight"] = 2
        self.data["reviewers"]["乙"]["rows"][0]["talk"] = 0
        rows = plan(self.data)["rows"]
        self.assertAlmostEqual(rows[0]["items"]["报告"]["mean"], 250 / 3)
        self.assertEqual(rows[1]["items"]["答辩"]["earned"], 14)

    def test_three_reviewers_and_required_count(self):
        self.data["reviewers"]["丙"] = {
            "id": "key", "columns": {"报告": "a", "答辩": "b", "附加题": "c"},
            "rows": [{"key": "001", "a": 70, "b": 6, "c": 4}]}
        self.data["min_reviews"] = 2
        self.assertIn("002", plan(self.data)["blocked"])
        self.data["allow_missing_rows"] = True
        first, second = plan(self.data)["rows"]
        self.assertEqual(first["total"], 83)
        self.assertEqual(second["pending"], ["答辩"])
        self.assertIsNone(second["total"])
        self.assertEqual(second["missing_reviewers"], ["丙"])

    def test_best_after_averaging(self):
        self.data["method"] = "best"
        for criterion in self.data["rubric"].values():
            criterion["points"] = 100
        result = plan(self.data)
        self.assertEqual(result["maximum"], 100)
        self.assertEqual(result["rows"][0]["total"], 90)

    def test_omitted_and_invalid(self):
        self.data["reviewers"]["乙"]["rows"][0]["extra"] = 0
        self.data["reviewers"]["乙"]["rows"][1]["talk"] = 11
        self.assertEqual(set(plan(self.data)["blocked"]), {"001", "002"})

    def test_duplicate_and_unknown_id(self):
        self.data["roster"].pop()
        self.assertEqual(plan(self.data)["unmatched"]["乙"], ["002"])
        self.data["roster"].append({"id": " 001 "})
        with self.assertRaises(ValueError):
            plan(self.data)

    def test_legacy_preview(self):
        prefix = ["X", None, None, None, "B1", None, None]
        legacy = {"teacher1": [prefix + [7, 6.5, "已评分", "正式", 10, 10, "参考"]],
                  "teacher2": [prefix + [8, 7, "待评分", "补充"]],
                  "summary": [prefix[:5]]}
        row = plan(legacy)["rows"][0]
        self.assertEqual(row["G_to_P"][6:], [Decimal("9.525"), 7.5, "正式", "补充"])
        self.assertTrue(row["review_Q"])


if __name__ == "__main__":
    unittest.main()
