import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent))

import dtek


class DtekTest(unittest.TestCase):
    def test_build_output(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            target_streets = ["вул. Малишка Андрія", "вул. Юності"]

            mock_result = {
                "banner": None,
                "is_global_emergency": False,
                "active_emergencies": [
                    {
                        "pattern": "вул. Малишка Андрія",
                        "matched_street": "вул. Андрія Малишка",
                        "house": "3",
                        "sub_type": "Аварійне відключення",
                        "reasons": ["Пошкодження кабельної лінії"],
                        "start_date": "2026-11-05 15:00",
                        "end_date": "2026-11-05 19:00",
                    }
                ],
                "streets": {
                    "вул. Малишка Андрія": {
                        "pattern": "вул. Малишка Андрія",
                        "matched_name": "вул. Андрія Малишка",
                        "has_emergency": True,
                        "emergencies_count": 1,
                        "emergencies": [],
                        "houses_total": 40,
                        "houses": {},
                        "preset": None,
                        "fact": None,
                    },
                    "вул. Юності": {
                        "pattern": "вул. Юності",
                        "matched_name": "вул. Юності",
                        "has_emergency": False,
                        "emergencies_count": 0,
                        "emergencies": [],
                        "houses_total": 20,
                        "houses": {},
                        "preset": None,
                        "fact": None,
                    },
                },
            }

            now = dt.datetime(2026, 11, 5, 15, 0, 0, tzinfo=dt.timezone.utc)
            dtek.build_output(out, target_streets, mock_result, now=now)

            # Перевіряємо згенеровані файли
            latest_file = out / "dtek" / "latest.json"
            self.assertTrue(latest_file.exists())
            latest_data = json.loads(latest_file.read_text(encoding="utf-8"))
            self.assertEqual(latest_data["summary"]["emergencies_count"], 1)
            self.assertTrue(latest_data["summary"]["has_active_emergencies"])

            em_file = out / "dtek" / "active_emergencies.json"
            self.assertTrue(em_file.exists())
            em_data = json.loads(em_file.read_text(encoding="utf-8"))
            self.assertEqual(len(em_data), 1)
            self.assertEqual(em_data[0]["house"], "3")

            status_file = out / "dtek" / "status.json"
            self.assertTrue(status_file.exists())
            status_data = json.loads(status_file.read_text(encoding="utf-8"))
            self.assertEqual(status_data["status"], "EMERGENCY")

            area_file = out / "dtek" / "areas" / "pivnichno-brovarskyi.json"
            self.assertTrue(area_file.exists())
            area_data = json.loads(area_file.read_text(encoding="utf-8"))
            self.assertEqual(area_data["area"], "pivnichno-brovarskyi")
            self.assertTrue(area_data["has_emergencies"])

            # Перевіряємо згенеровані Markdown-таблиці
            readme_file = out / "dtek" / "README.md"
            self.assertTrue(readme_file.exists())
            readme_text = readme_file.read_text(encoding="utf-8")
            self.assertIn("Де зараз аварії та коли повернуть світло", readme_text)
            self.assertIn("Немає світла", readme_text)
            self.assertIn("3", readme_text)

            status_md = out / "dtek" / "status.md"
            self.assertTrue(status_md.exists())

            # Перевіряємо згенеровану HTML-сторінку
            html_file = out / "dtek" / "index.html"
            self.assertTrue(html_file.exists())
            html_text = html_file.read_text(encoding="utf-8")
            self.assertIn("<!DOCTYPE html>", html_text)
            self.assertIn("Де зараз аварії та коли повернуть світло", html_text)
            self.assertIn("Немає світла", html_text)

            # Перевіряємо кореневий редирект для GitHub Pages
            root_html = out / "index.html"
            self.assertTrue(root_html.exists())
            root_text = root_html.read_text(encoding="utf-8")
            self.assertIn("url=dtek/", root_text)
            self.assertTrue((out / ".nojekyll").exists())

    # Сайт відповів 403 посеред списку: вулиця з аварією не прочиталась — аварія лишається
    def test_unread_street_keeps_state(self):
        a, b, c = "вул. Перша", "вул. Друга", "вул. Третя"
        t0 = dt.datetime(2026, 12, 25, 8, 0, tzinfo=dt.timezone.utc)

        def street(name, em=None):
            ems = [{"pattern": name, "matched_street": name, "house": em, "end_date": "20:00 25.12.2026"}] if em else []
            return {"pattern": name, "matched_name": name, "has_emergency": bool(em), "emergencies_count": len(ems),
                    "emergencies": ems, "houses_total": 10, "houses": {}}

        def run(out, now, streets):
            prev = dtek.load_previous(out)
            order = dtek.street_order([a, b, c], prev)
            res = dtek.merge_previous({"streets": {s["pattern"]: s for s in streets}}, prev, [a, b, c], now)
            dtek.build_output(out, [a, b, c], res, now)
            area = json.loads((out / "dtek/areas/pivnichno-brovarskyi.json").read_text(encoding="utf-8"))
            return order, area, {s["pattern"]: s for s in area["streets"]}

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            _, area, st = run(out, t0, [street(a), street(b, "3")])
            self.assertEqual(len(area["emergencies"]), 1)
            self.assertTrue(st[b]["fresh"])
            self.assertFalse(st[c]["fresh"])  # ще жодного разу не читали
            self.assertIsNone(st[c]["checked_kyiv"])
            md = (out / "dtek/status.md").read_text(encoding="utf-8")
            self.assertIn("Немає свіжих даних", md)

            # за годину прочиталась лише «c»: аварія на «b» не зникає, час перевірки — старий
            order, area, st = run(out, t0 + dt.timedelta(hours=1), [street(c)])
            self.assertEqual(order[0], c)
            self.assertEqual([e["house"] for e in area["emergencies"]], ["3"])
            self.assertEqual(st[b]["checked_kyiv"], "25.12.2026, 10:00:00")
            self.assertTrue(all(s["fresh"] for s in st.values()))

            # понад 3 год без читання — «не свіжа», понад добу — даних немає
            order, area, st = run(out, t0 + dt.timedelta(hours=4), [street(a)])
            self.assertEqual(order, [a, b, c])
            self.assertFalse(st[b]["fresh"])
            self.assertEqual([(e["house"], e["fresh"]) for e in area["emergencies"]], [("3", False)])
            for page in ("status.md", "index.html"):
                text = (out / "dtek" / page).read_text(encoding="utf-8")
                self.assertIn("Станом на 25.12.2026, 10:00:00", text)
                self.assertNotIn("🔴 Немає світла", text.replace("*", ""))
            _, area, st = run(out, t0 + dt.timedelta(hours=25), [])
            self.assertEqual(area["emergencies"], [])
            self.assertEqual(st[b]["houses_total"], 0)

            # прочиталась без аварії — лише тепер аварії немає
            run(out, t0 + dt.timedelta(hours=26), [street(b, "3")])
            _, area, st = run(out, t0 + dt.timedelta(hours=27), [street(b)])
            self.assertEqual(area["emergencies"], [])
            self.assertTrue(st[b]["fresh"])

    def test_previous_without_checked(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            self.assertEqual(dtek.load_previous(out), {})
            (out / "dtek").mkdir()
            (out / "dtek/latest.json").write_text(json.dumps({
                "metadata": {"generated_utc": "2026-12-25T09:24:39Z"},
                "streets": {"a": {"houses_total": 5}, "b": {"houses_total": 0}}}), encoding="utf-8")
            self.assertEqual(dtek.load_previous(out), {"a": {"houses_total": 5, "checked_utc": "2026-12-25T09:24:39Z"}})


if __name__ == "__main__":
    unittest.main()
