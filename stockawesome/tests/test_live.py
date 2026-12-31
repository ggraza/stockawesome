"""Live View: levels, floors, floor plan and the news about bins."""

import json
from unittest.mock import patch

import frappe

from stockawesome import live, locations, mapping
from stockawesome.tests import test_stock as base
from stockawesome.tests.test_locations import KEEPER, MANAGER, VIEWER, B

L1, L2, L3, M1 = "MS-GF-A01-L1", "MS-GF-A01-L2", "MS-GF-A01-L3", "MS-GF-A02-L1"
F = "MS-GF"


class TestLive(base.TestStock):
	def state(self, name=L1, wh=None):
		return live.bins(self.p, wh or self.wh, F, json.dumps([name]))[name]

	def max_qty(self, qty, item="SA Plain", location=L1):
		frappe.db.set_value("Item Location", {"item_code": item, "storage_location": location}, "max_qty", qty)

	def test_levels(self):
		self.entry(200, to=self.wh)
		self.assertEqual((self.state()["level"], self.state()["fill"]), ("Empty", 0))
		self.put(35, L1)
		self.assertEqual((self.state()["level"], self.state()["fill"], self.state()["qty"]), ("Stock", None, 35))
		self.max_qty(100)
		for more, level in ((0, "Low"), (1, "Mid"), (34, "Mid"), (1, "High"), (24, "High"), (1, "Full"), (50, "Full")):
			if more:
				self.put(more, L1)
			self.assertEqual(self.state()["level"], level, (more, self.state()))
		self.assertEqual(self.state()["fill"], 1)
		# the capacity of the bin comes before the Max Qty
		locations.set_values(self.p, json.dumps([L1]), "capacity", 1460)
		self.assertEqual((self.state()["level"], self.state()["fill"]), ("Low", 0.1))
		self.assertRaises(frappe.ValidationError, locations.set_values, self.p, json.dumps([L1]), "capacity", -1)

	def test_two_items_in_a_bin(self):
		self.entry(200, to=self.wh)
		self.entry(10, to=self.wh, item="SA Other")
		self.put(20, L1)
		self.put(10, L1, "SA Other")
		self.max_qty(100)
		self.max_qty(10, "SA Other")
		# 20% and 100%: each in its own unit
		self.assertEqual((self.state()["fill"], self.state()["items"]), (0.6, 2))
		frappe.db.set_value("Item Location", {"item_code": "SA Plain", "storage_location": L1}, "min_qty", 21)
		self.assertEqual(self.state()["below"], 1)

	def test_floor(self):
		self.entry(20, to=self.wh)
		self.put(5, L2)
		f = live.floor(self.p, self.wh, F)
		self.assertEqual([(s["name"], [b["code"] for b in s["bins"]], "x" in s) for s in f["slots"]], [("MS-GF-A01", ["L1", "L2", "L3"], False), ("MS-GF-A02", ["L1", "L2", "L3"], False)])  # fmt: skip
		self.assertEqual([b["level"] for b in f["slots"][0]["bins"]], ["Empty", "Stock", "Empty"])
		# seen from another warehouse the bin is empty, but somebody uses it
		self.assertEqual((self.state(L2, self.shop)["level"], self.state(L2, self.shop)["other"]), ("Empty", 1))
		self.assertEqual([(d["name"], d["slots"]) for d in live.floors(self.p, self.wh)], [(F, 2)])
		# a slot without bins is its own bin, and what is disabled is not shown
		locations.save(self.p, json.dumps({"level": "Slot", "code": "Z01", "parent": F}))
		locations.set_values(self.p, json.dumps([L3]), "disabled", 1)
		f = live.floor(self.p, self.wh, F)
		self.assertEqual([len(s["bins"]) for s in f["slots"]], [2, 3, 1])
		self.assertEqual(f["slots"][2]["bins"][0]["name"], "MS-GF-Z01")

	def test_many_bins_give_the_same_answer(self):
		self.entry(50, to=self.wh)
		self.put(5, L1)
		self.put(9, M1)
		access = live._open(self.p, self.wh)
		few = live._state(access, self.wh, [L1, L2, M1])
		many = live._state(access, self.wh, [L1, L2, M1, *(f"no {i}" for i in range(300))])
		self.assertEqual(few, many)

	def test_find(self):
		self.entry(20, to=self.wh)
		self.put(5, L1)
		self.put(2, M1)
		self.assertEqual(live.find(self.p, self.wh, F, "SA Plain")["bins"], {L1: 5, M1: 2})
		self.assertEqual(live.find(self.p, self.wh, F, "nothing like this")["bins"], {})
		self.assertEqual(live.find(self.p, self.wh, F, " ")["items"], [])

	def test_access(self):
		frappe.set_user(VIEWER)
		live.floor(self.p, self.wh, F)
		args = dict(profile=self.p, floor=F, version=0, slots="[]", marks="[]")
		self.assertRaises(frappe.PermissionError, live.save_plan, **args)
		frappe.set_user(KEEPER)
		self.assertRaises(frappe.PermissionError, live.save_plan, **args)
		frappe.set_user(MANAGER)
		live.save_plan(**args)
		self.assertRaises(frappe.PermissionError, live.floors, self.p, frappe.get_all("Warehouse", {"company": B, "is_group": 0}, pluck="name")[0])
		self.assertRaises(frappe.ValidationError, live.floor, self.p, self.wh, L1)
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Stock Profile", self.p)
		next(d for d in doc.features if d.feature == "Live View").enabled = 0
		doc.save()
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.PermissionError, live.floor, self.p, self.wh, F)

	def test_plan(self):
		slot = {"name": "MS-GF-A01", "x": 1.5, "y": -2, "w": 2.4, "d": 1.2}
		door = {"kind": "Door", "x": 0, "y": 0, "w": 2, "d": 0.3, "text": "<b>Gate</b>" * 20, "more": 1}
		save = lambda version=0, slots=(slot,), marks=(door,): live.save_plan(self.p, F, version, json.dumps(slots), json.dumps(marks))  # noqa: E731
		before = frappe.db.get_value("Storage Location", "MS-GF-A01", ["lft", "rgt"])
		self.assertEqual(save()["version"], 1)
		f = live.floor(self.p, self.wh, F)
		self.assertEqual([f["slots"][0][k] for k in "xywd"], [1.5, -2, 2.4, 1.2])
		self.assertNotIn("x", f["slots"][1])
		self.assertEqual((len(f["marks"][0]["text"]), sorted(f["marks"][0])), (60, ["d", "kind", "text", "w", "x", "y"]))
		self.assertEqual(frappe.db.get_value("Storage Location", "MS-GF-A01", ["lft", "rgt"]), before)
		# somebody else saved in between
		self.assertRaises(frappe.ValidationError, save, 0)
		save(1, [], [])
		self.assertEqual(live.floor(self.p, self.wh, F)["slots"][0]["x"], 1.5)
		for wrong in ({"w": 0}, {"x": "nan"}, {"x": 1e9}, {"d": None}, {"name": L1}, {"name": "nope"}):
			self.assertRaises(frappe.ValidationError, save, 2, [{**slot, **wrong}], [])
		self.assertRaises(frappe.ValidationError, save, 2, [], [{**door, "kind": "Bomb"}])

	def test_news(self):
		self.entry(20, to=self.wh)
		live._forget()
		self.put(5, L1)
		mapping.move(self.p, self.wh, "SA Plain", json.dumps([{"lot": "", "qty": 2}]), L1, L2)
		with patch("frappe.publish_realtime") as send:
			live._send()
			live._send()
		self.assertEqual(send.call_count, 1)
		event, message = send.call_args.args
		# only codes, no quantities, and only for people who may read locations
		self.assertEqual((event, message, send.call_args.kwargs), (live.EVENT, {"locations": [L1, L2]}, {"room": "doctype:Storage Location"}))

	def test_limits(self):
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.mid_until = 20
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_without_ledger(self):
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.use_location_ledger = 0
		doc.save()
		mapping.add(self.p, self.wh, "SA Plain", L1)
		self.assertEqual((self.state()["level"], self.state()["qty"], self.state(L2)["level"]), ("Stock", None, "Empty"))
