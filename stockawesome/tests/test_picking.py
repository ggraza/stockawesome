"""Pick routes, aisle traffic, replay and slotting."""

import json

import frappe
from frappe.utils import add_days, now_datetime, nowdate

from stockawesome import mapping, picking
from stockawesome.tests import test_stock as base
from stockawesome.tests.test_locations import KEEPER, VIEWER, A

L1, L2, L3, M1 = "MS-GF-A01-L1", "MS-GF-A01-L2", "MS-GF-A01-L3", "MS-GF-A02-L1"
F = "MS-GF"


class TestPicking(base.TestStock):
	def draft(self, *rows, submit=False):
		"""A Material Issue: [(item, qty, more)]"""
		doc = frappe.get_doc({"doctype": "Stock Entry", "company": A, "stock_entry_type": "Material Issue", "items": [
			{"item_code": item, "qty": qty, "s_warehouse": self.wh, "conversion_factor": 1, "uom": "Nos", "use_serial_batch_fields": 1, **more} for item, qty, more in rows]})  # fmt: skip
		doc.insert()
		if submit:
			doc.submit()
			self.run_callbacks()
		return doc

	def picks(self, *docs):
		r = picking.picks(self.p, self.wh, json.dumps([[d.doctype, d.name] for d in docs]))
		return [(s["location"], s["item_code"], s["lot"], s["qty"]) for s in (*r["stops"], *r["loose"])], [(m["item_code"], m["qty"]) for m in r["missing"]], r

	def bins(self):
		return {k: v for k, v in self.stock()[0].items()}

	def test_the_ledger_takes_what_was_picked(self):
		self.entry(30, to=self.wh)
		self.put(5, L1)
		self.put(7, L3)
		self.put(9, M1)
		frappe.db.set_value("Item Location", {"storage_location": L1}, "is_primary", 0)
		frappe.db.set_value("Item Location", {"storage_location": L3}, "is_primary", 1)
		doc = self.draft(("SA Plain", 15, {}))
		stops, missing, r = self.picks(doc)
		self.assertEqual((stops, missing), ([(L1, "SA Plain", "", 5), (L3, "SA Plain", "", 7), (M1, "SA Plain", "", 3)], []))
		self.assertEqual((r["stops"][0]["docs"], r["stops"][0]["floor"], r["stops"][0]["barcodes"]), ({doc.name: 5}, F, ["SAP1", "SAC1"]))
		before = self.bins()
		doc.submit()
		self.run_callbacks()
		after = self.bins()
		self.assertEqual({k: before[k] - after.get(k, 0) for k in before if before[k] != after.get(k, 0)}, {s[0][6:]: s[3] for s in stops})

	def test_several_documents_share_the_stock(self):
		self.entry(12, to=self.wh)
		self.entry(3, to=self.wh, item="SA Other")
		self.put(8, L1)
		a, b = self.draft(("SA Plain", 6, {})), self.draft(("SA Plain", 4, {}), ("SA Other", 2, {}))
		stops, missing, r = self.picks(a, b)
		self.assertEqual((stops, missing), ([(L1, "SA Plain", "", 8), ("", "SA Other", "", 2), ("", "SA Plain", "", 2)], []))
		self.assertEqual(sum(r["stops"][0]["docs"].values()), 8)
		self.assertEqual({d["name"] for d in picking.documents(self.p, self.wh)} >= {a.name, b.name}, True)
		self.assertEqual([d["name"] for d in picking.documents(self.p, self.wh, a.name)], [a.name])

	def test_blocked_bins_are_not_a_stop(self):
		self.entry(10, to=self.wh)
		self.put(10, L1)
		frappe.db.set_value("Storage Location", L1, "status", "Blocked")
		self.assertEqual(self.picks(self.draft(("SA Plain", 4, {})))[:2], ([], [("SA Plain", 4)]))

	def test_batches_and_serials(self):
		self.ledger_on()
		for batch, days in (("SAB1", 60), ("SAB2", 10)):
			frappe.db.set_value("Batch", batch, "expiry_date", add_days(nowdate(), days))
			self.entry(5, "SA Batch", to=self.wh, batch_no=batch)
		self.put(5, L1, "SA Batch", "SAB1")
		self.put(5, L2, "SA Batch", "SAB2")
		self.assertEqual(self.picks(self.draft(("SA Batch", 2, {"batch_no": "SAB1"})))[0], [(L1, "SA Batch", "SAB1", 2)])
		rows = [{"location": s["location"], "lot": s["lot"]} for s in picking._stock_in_order("SA Batch", self.wh, {L1: 1, L2: 1})]
		self.assertEqual(rows, [{"location": L2, "lot": "SAB2"}, {"location": L1, "lot": "SAB1"}])
		self.entry(3, "SA Serial", to=self.wh)
		numbers = frappe.get_all("Serial No", {"item_code": "SA Serial", "warehouse": self.wh}, pluck="name", order_by="name")
		mapping.move(self.p, self.wh, "SA Serial", json.dumps([{"lot": n, "qty": 1} for n in numbers]), None, L3)
		self.assertEqual(self.picks(self.draft(("SA Serial", 1, {"serial_no": numbers[1]})))[0], [(L3, "SA Serial", numbers[1], 1)])

	def test_sales_order(self):
		self.entry(30, to=self.wh)
		self.put(30, L1)
		so = frappe.get_doc({"doctype": "Sales Order", "company": A, "customer": "SA Customer", "delivery_date": nowdate(), "currency": "PKR", "conversion_rate": 1, "selling_price_list": None,
			"items": [{"item_code": "SA Plain", "qty": 2, "uom": "Carton", "conversion_factor": 12, "rate": 5, "warehouse": self.wh, "delivery_date": nowdate()}]})  # fmt: skip
		so.flags.ignore_mandatory = True
		so.insert()
		so.submit()
		self.assertEqual(self.picks(so)[0], [(L1, "SA Plain", "", 24)])
		frappe.db.set_value("Sales Order Item", so.items[0].name, "delivered_qty", 1.5)
		self.assertEqual(self.picks(so)[0], [(L1, "SA Plain", "", 6)])

	def test_access(self):
		doc = self.draft(("SA Plain", 1, {})) if self.entry(5, to=self.wh) else None
		args = (self.p, self.wh, json.dumps([[doc.doctype, doc.name]]))
		frappe.set_user(KEEPER)
		picking.picks(*args)
		self.assertRaises(frappe.PermissionError, picking.trips, self.p, self.wh, F)
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, picking.picks, *args)
		frappe.set_user("Administrator")
		self.assertRaises(frappe.ValidationError, picking.picks, self.p, self.wh, json.dumps([["User", "Administrator"]]))
		self.assertRaises(frappe.ValidationError, picking.picks, self.p, self.wh, "[]")

	def test_trips(self):
		self.entry(30, to=self.wh)
		self.put(5, L1)
		self.put(5, M1)
		self.draft(("SA Plain", 7, {}), submit=True)
		self.draft(("SA Plain", 1, {}), submit=True)
		self.assertEqual(sorted(picking.trips(self.p, self.wh, F)), [[L1, M1], [M1]])

	def test_replay(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(4, L2)
		frappe.db.set_value("Location Ledger Entry", {"warehouse": self.wh}, "creation", add_days(now_datetime(), -2))
		between = add_days(now_datetime(), -1)
		self.put(3, L2, source=L1)
		self.entry(5, source=self.wh)
		r = picking.replay(self.p, self.wh, F, str(between))
		self.assertEqual(r["state"], {L1: {"SA Plain": 10}, L2: {"SA Plain": 4}})
		now = {k: dict(v) for k, v in r["state"].items()}
		for _when, location, item, qty, _type, _doc in r["events"]:
			now.setdefault(location, {})[item] = now.get(location, {}).get(item, 0) + qty
		self.assertEqual({k[6:]: v["SA Plain"] for k, v in now.items() if v["SA Plain"]}, self.bins())
		self.assertEqual(picking.replay(self.p, self.wh, F, str(add_days(now_datetime(), -3)))["state"], {})
		self.assertRaises(frappe.ValidationError, picking.replay, self.p, self.wh, F, str(add_days(now_datetime(), 1)))

	def test_picks_follow_the_item(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(10, L2)
		for _i in range(3):
			self.draft(("SA Plain", 1, {}), submit=True)
		count = lambda: {k: v[0]["picks"] for k, v in picking.slotting(self.p, self.wh, F)["bins"].items()}  # noqa: E731
		self.assertEqual(count(), {L1: 3, L2: 0})
		picking.swap(self.p, self.wh, "SA Plain", L1, M1)
		self.assertEqual(count(), {M1: 3, L2: 0})

	def test_swap(self):
		self.entry(30, to=self.wh)
		self.entry(8, to=self.wh, item="SA Other")
		self.put(10, L1)
		self.put(8, M1, "SA Other")
		self.put(4, L3)
		frappe.db.set_value("Item Location", {"storage_location": L1}, {"min_qty": 2, "max_qty": 50, "is_primary": 1})
		frappe.db.set_value("Item Location", {"storage_location": L3}, "is_primary", 0)
		s = picking.slotting(self.p, self.wh, F)
		self.assertEqual((sorted(s["bins"]), L2 in s["free"], M1 in s["free"]), ([L1, L3, M1], True, False))
		self.assertEqual(picking.swap(self.p, self.wh, "SA Plain", L1, M1), 2)
		self.assertEqual((self.stock(), self.stock("SA Other")), (({"A01-L3": 4, "A02-L1": 10}, 16), ({"A01-L1": 8}, 0)))
		row = frappe.get_all("Item Location", {"storage_location": M1, "warehouse": self.wh}, ["item_code", "min_qty", "max_qty", "is_primary"])
		self.assertEqual(row, [{"item_code": "SA Plain", "min_qty": 2, "max_qty": 50, "is_primary": 1}])
		self.assertEqual(picking.swap(self.p, self.wh, "SA Plain", M1, L2), 1)
		self.assertEqual(self.stock()[0], {"A01-L2": 10, "A01-L3": 4})
		self.assertFalse(frappe.db.exists("Item Location", {"storage_location": M1}))
		# the advice was made before somebody else changed the bins
		self.assertRaises(frappe.ValidationError, picking.swap, self.p, self.wh, "SA Plain", L1, M1)
		self.assertRaises(frappe.ValidationError, picking.swap, self.p, self.wh, "SA Plain", L2, L3)
