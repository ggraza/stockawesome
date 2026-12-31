"""Heatmaps, alerts, replenishment and cycle counts."""

import json

import frappe
from frappe.utils import add_days, now_datetime, nowdate

from stockawesome import audit, insight, locations
from stockawesome.tests import test_stock as base
from stockawesome.tests.test_locations import KEEPER, MANAGER, VIEWER

L1, L2, L3, M1 = "MS-GF-A01-L1", "MS-GF-A01-L2", "MS-GF-A01-L3", "MS-GF-A02-L1"
F = "MS-GF"


class TestInsight(base.TestStock):
	def setUp(self):
		super().setUp()
		frappe.db.delete(audit.COUNT)
		frappe.db.set_value("Stock Audit", {"sa_status": ["in", audit.OPEN]}, "sa_status", "Closed")

	def limits(self, location, item="SA Plain", **values):
		frappe.db.set_value("Item Location", {"item_code": item, "storage_location": location, "warehouse": self.wh}, values)

	def settings(self, **values):
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.update(values)
		doc.save()

	def heat(self, kind, **more):
		return insight.heat(self.p, self.wh, F, kind, **more)

	def replenish(self, **more):
		return {d["location"]: d for d in insight.replenish_list(self.p, self.wh, **more)["rows"]}

	def lines(self, d):
		return [(x["source"], x["lot"], x["qty"]) for x in d["lines"]]

	# --------------------------------------------------------
	def test_heat_value_and_movement(self):
		self.entry(100, to=self.wh)
		for qty, place in ((10, L1), (20, L2), (30, L3), (40, M1)):
			self.put(qty, place)
		h = self.heat("Stock Value")
		self.assertEqual({k: (v["tone"], v["value"]) for k, v in h["bins"].items()}, {L1: (1, 100), L2: (2, 200), L3: (3, 300), M1: (4, 400)})
		self.assertEqual(h["legend"][1:], [(100, 100), (200, 200), (300, 300), (400, 400)])
		self.assertEqual({v["tone"] for v in self.heat("Movement")["bins"].values()}, {0})
		self.entry(3, source=self.wh)
		self.put(5, L2, source=M1)
		self.assertEqual({k: v["value"] for k, v in self.heat("Movement")["bins"].items()}, {L1: 1, L2: 0, L3: 0, M1: 1})
		frappe.db.set_value("Location Ledger Entry", {"storage_location": M1}, "creation", add_days(nowdate(), -40))
		self.assertEqual(self.heat("Movement")["bins"][M1]["value"], 0)
		self.assertEqual(self.heat("Movement", days=90)["bins"][M1]["value"], 1)
		self.assertRaises(frappe.ValidationError, self.heat, "Colour")

	def test_heat_ages(self):
		self.entry(20, to=self.wh)
		self.put(5, L1)
		self.put(5, L2)
		frappe.db.set_value("Location Ledger Entry", {"storage_location": L2}, "creation", add_days(nowdate(), -31))
		self.assertEqual({k: v["tone"] for k, v in self.heat("Not Moved")["bins"].items()}, {L1: 1, L2: 3})
		self.limits(L1, last_counted_on=add_days(nowdate(), -100))
		self.assertEqual({k: v["tone"] for k, v in self.heat("Last Counted")["bins"].items()}, {L1: 3, L2: 4})

	def test_heat_access(self):
		frappe.set_user(KEEPER)
		self.assertRaises(frappe.PermissionError, self.heat, "Movement")
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.append("exceptions", {"user": KEEPER, "feature": "Heatmaps", "rule": "Allow"})
		doc.save()
		frappe.set_user(KEEPER)
		self.heat("Movement")
		self.assertRaises(frappe.PermissionError, self.heat, "Stock Value")

	def test_replenish(self):
		self.entry(100, to=self.wh)
		self.put(2, L1)
		self.put(30, L2)
		self.put(50, L3)
		self.put(18, M1)  # nothing stays Unassigned
		self.limits(L1, min_qty=10, max_qty=50)
		self.limits(L3, min_qty=40)
		d = self.replenish()[L1]
		# small rests first, the bin with a Min last and only what is above it
		self.assertEqual((d["need"], self.lines(d), d["missing"]), (48, [(M1, "", 18), (L2, "", 30)], 0))
		self.limits(L1, min_qty=10, max_qty=70)
		d = self.replenish()[L1]
		self.assertEqual((d["need"], self.lines(d), d["missing"]), (68, [(M1, "", 18), (L2, "", 30), (L3, "", 10)], 10))
		# the bin takes no more than fits in
		locations.set_values(self.p, json.dumps([L1]), "capacity", 20)
		self.assertEqual(self.replenish()[L1]["need"], 18)
		locations.set_values(self.p, json.dumps([M1]), "status", "Blocked")
		d = self.replenish()[L1]
		self.assertEqual(self.lines(d), [(L2, "", 18)])
		frappe.set_user(KEEPER)
		self.assertEqual(insight.replenish(self.p, self.wh, json.dumps([{"item_code": "SA Plain", "source": L2, "target": L1, "lot": "", "qty": 18}])), 1)
		self.assertEqual(self.replenish(), {})
		self.assertEqual(self.stock(), ({"A01-L1": 20, "A01-L2": 12, "A01-L3": 50, "A02-L1": 18}, 0))
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, insight.replenish_list, self.p, self.wh)

	def test_replenish_shares_the_stock(self):
		self.entry(30, to=self.wh)
		self.put(1, L1)
		self.put(1, L2)
		for place in (L1, L2):
			self.limits(place, min_qty=5, max_qty=20)
		rows = self.replenish()
		self.assertEqual((self.lines(rows[L1]), self.lines(rows[L2]), rows[L2]["missing"]), ([("", "", 19)], [("", "", 9)], 10))
		lines = [{"item_code": "SA Plain", "source": x["source"], "target": k, "lot": "", "qty": x["qty"]} for k, d in rows.items() for x in d["lines"]]
		# more than there is: nothing at all is moved
		self.assertRaises(frappe.ValidationError, insight.replenish, self.p, self.wh, json.dumps([*lines, {**lines[0], "target": M1}]))

	def test_batches_by_expiry(self):
		self.settings(allow_batch_serial=1)
		for batch, days in (("SAB1", 60), ("SAB2", 10)):
			frappe.db.set_value("Batch", batch, "expiry_date", add_days(nowdate(), days))
		self.entry(10, item="SA Batch", to=self.wh, batch_no="SAB1")
		self.entry(10, item="SA Batch", to=self.wh, batch_no="SAB2")
		self.put(1, L1, "SA Batch", "SAB1")
		self.put(4, L2, "SA Batch", "SAB2")
		self.limits(L1, "SA Batch", min_qty=3, max_qty=12)
		self.assertEqual(self.lines(self.replenish()[L1]), [("", "SAB2", 6), ("", "SAB1", 5)])
		self.assertEqual({k: (v["tone"], v["value"]) for k, v in self.heat("Batch Expiry")["bins"].items()}, {L1: (2, 60), L2: (3, 10)})
		a = insight.alerts(self.p, self.wh, "Expiring")["rows"]
		self.assertEqual([(d["location"], d["lot"], d["days"], d["qty"]) for d in a], [(L2, "SAB2", 10, 4)])
		# an expired batch is not proposed
		frappe.db.set_value("Batch", "SAB2", "expiry_date", add_days(nowdate(), -1))
		self.assertEqual(self.lines(self.replenish()[L1]), [("", "SAB1", 9)])
		self.assertEqual(insight.alerts(self.p, self.wh)["Unassigned"], 1)
		self.assertEqual(insight.alerts(self.p, self.wh, "Unassigned")["rows"][0]["qty"], 15)

	def test_alerts(self):
		self.entry(50, to=self.wh)
		self.assertEqual(set(insight.alerts(self.p, self.wh).values()), {0})
		self.put(5, L1)
		self.put(30, L2)
		self.put(3, L3)
		self.limits(L1, min_qty=6)
		self.limits(L2, max_qty=20)
		locations.set_values(self.p, json.dumps([L2]), "capacity", 25)
		locations.set_values(self.p, json.dumps([L3]), "status", "Quarantine")
		self.assertEqual(insight.alerts(self.p, self.wh), {"Below Min": 1, "Over Max": 2, "Expiring": 0, "Blocked Stock": 1, "Unassigned": 1, "Count Due": 3})
		d = insight.alerts(self.p, self.wh, "Below Min")["rows"][0]
		self.assertEqual((d["location"], d["qty"], d["limit"]), (L1, 5, 6))
		self.assertEqual(insight.alerts(self.p, self.wh, "Blocked Stock")["rows"][0]["status"], "Quarantine")
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, insight.alerts, self.p, self.wh)

	def test_classes(self):
		self.entry(1000, to=self.wh)
		self.entry(1000, to=self.wh, item="SA Other")
		self.entry(90, source=self.wh)
		self.entry(10, source=self.wh, item="SA Other")
		self.assertEqual(insight.classes(self.wh), {"SA Plain": "A", "SA Other": "B"})
		self.assertEqual(insight.classes(self.shop), {})

	def test_cycle(self):
		self.entry(100, to=self.wh)
		self.entry(100, to=self.wh, item="SA Other")
		self.entry(50, source=self.wh)
		for place in (L1, L2, L3):
			self.put(10, place)
		self.put(5, M1, "SA Other")
		self.put(5, L3, "SA Other")
		self.limits(L1, last_counted_on=add_days(now_datetime(), -31))
		self.limits(L2, last_counted_on=add_days(now_datetime(), -29))
		c = insight.cycle(self.p, self.wh)
		self.assertEqual([(d.location, d.klass, d.late) for d in c["rows"]], [(L3, "A", None), (L1, "A", 1), (M1, "C", None)])
		self.assertEqual((c["bins"], c["due"], c["classes"]["A"]["bins"]), (4, 3, 3))
		# an audit of just these bins
		name = audit.start(self.p, self.wh, bins=json.dumps([L3, L1]))
		o = audit.overview(self.p, name)
		self.assertEqual(([b["name"] for b in o["bins"]], o["no_bin"], o["scope"]), ([L1, L3], 0, "2 bins"))
		rows = {d.location: d.audit for d in insight.cycle(self.p, self.wh)["rows"]}
		self.assertEqual(rows, {M1: None, L3: name, L1: name})
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh, bins=json.dumps([L1]))
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh, scope="MS-GF-A01")
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh)
		audit.start(self.p, self.wh, scope="MS-GF-A02")
		self.assertRaises(frappe.ValidationError, self.count_in, name, L2)
		self.count_in(name, L1, 9)
		self.count_in(name, L3, 10)
		audit.bin_done(self.p, name, L3)  # SA Other is not there
		self.assertEqual(audit.remaining(self.p, name), [])
		audit.submit(self.p, name)
		audit.reconcile(self.p, name, 1)
		for fn in [f for f in frappe.db.after_commit._functions if f.__module__ == "stockawesome.audit"]:
			frappe.db.after_commit._functions.remove(fn)
			fn()
		self.assertEqual(self.stock()[0], {"A01-L1": 9, "A01-L2": 10, "A01-L3": 10})
		self.assertEqual([d.location for d in insight.cycle(self.p, self.wh)["rows"]], [M1])

	def count_in(self, name, location, qty=1):
		audit.count(self.p, name, json.dumps([{"location": location, "item_code": "SA Plain", "qty": qty, "mode": "set"}]))

	def test_cycle_after_change_codes(self):
		self.entry(10, to=self.wh)
		self.put(10, L1)
		name = audit.start(self.p, self.wh, bins=json.dumps([L1]))
		locations.change_codes(self.p, "MS", code="XX")
		self.assertEqual([b["name"] for b in audit.overview(self.p, name)["bins"]], ["XX-GF-A01-L1"])

	def test_daily_summary(self):
		self.entry(10, to=self.wh)
		self.put(5, L1)
		self.settings(daily_alerts=1)
		frappe.db.delete("Notification Log")
		insight.daily_summary()
		logs = frappe.get_all("Notification Log", ["for_user", "subject", "email_content"])
		self.assertEqual({d.for_user for d in logs}, {MANAGER, KEEPER})
		self.assertIn("Unassigned 1", logs[0].email_content)
		self.assertEqual(frappe.session.user, "Administrator")
