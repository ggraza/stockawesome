"""The Stock Audit form (sheet.py) against real ERPNext documents."""

import json

import frappe
from frappe.utils import flt

from stockawesome import audit, insight, sheet
from stockawesome.tests import test_audit as base
from stockawesome.tests.test_audit import COUNTER, L1, L2, L3, M1, SR
from stockawesome.tests.test_locations import VIEWER


class TestSheet(base.TestAudit):
	def start(self, **kw):
		return sheet.start(self.p, self.wh, **kw)

	def put_in(self, name, location, qty, item="SA Plain", lot="", mode="add", **more):
		return sheet.put(self.p, name, json.dumps([{"location": location, "item_code": item, "qty": qty, "lot": lot, "mode": mode, **more}]))

	def grid(self, r):
		return [(d.get("no"), d["item_code"], (d["location"] or "")[6:], d["qty"], d["system"], d["diff"]) for d in r["rows"]]

	def test_form_from_scan_to_reconciliation(self):
		self.entry(30, to=self.wh)
		self.put(16, L1)  # 14 stay Unassigned
		name = self.start()
		look = sheet.look(self.p, name, "SA Plain")
		self.assertEqual((look["location"], look["next"], look["rows"], look["bins"][0]["qty"]), (L1, 1, [], 16))
		self.put_in(name, L1, 16)
		look = sheet.look(self.p, name, "SA Plain")
		self.assertEqual(look["rows"], [{"no": 1, "lot": "", "location": L1, "qty": 16}])
		r = self.put_in(name, L1, 3)  # existing 16 + 3
		self.assertEqual(self.grid(r)[0], (1, "SA Plain", "A01-L1", 19, 16, 3))
		row = r["rows"][0]
		self.assertEqual((row["building"], row["floor"], row["slot"], row["bin"], row["type"]), ("Main Store", "Ground Floor", "A01", "L1", frappe.db.get_value("Storage Location", L1, "location_type")))
		self.assertEqual(self.grid(r)[1], (None, "SA Plain", "", 0, 3, -3))  # the 3 had been put in no bin
		self.assertEqual([(d.location, d.system, d.found) for d in r["elsewhere"]], [("", 14, 3)])
		r = sheet.add_rows(self.p, name, json.dumps([{"item_code": "SA Plain", "location": ""}]))
		self.assertEqual(r["rows"][1]["no"], 2)
		self.put_in(name, "", 9)
		self.assertEqual(audit.submit(self.p, name), "To Reconcile")
		doc = frappe.get_doc("Stock Audit", name)
		self.assertEqual([(d.storage_location, d.sa_slot, d.sa_bin, d.qty, d.actual_qty) for d in doc.items], [(L1, "A01", "L1", 19, 16), (None, None, None, 9, 14)])
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.stock()), (28, ({"A01-L1": 19}, 9)))
		self.assertEqual(len(sheet.table(self.p, name)["rows"]), 2)

	def test_other_bins_are_never_touched(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(8, L2)
		name = self.start()
		r = self.put_in(name, L1, 7)
		self.assertEqual({(d.location, d.system) for d in r["elsewhere"]}, {(L2, 8), ("", 12)})
		self.assertEqual(audit.remaining(self.p, name), [])
		audit.submit(self.p, name, rest="zero")
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.stock()), (27, ({"A01-L1": 7, "A01-L2": 8}, 12)))

	def test_double_scan_and_set(self):
		self.entry(5, to=self.wh)
		self.put(5, L1)
		name = self.start()
		self.put_in(name, L1, 2, client_id="x1")
		self.assertEqual(self.put_in(name, L1, 2, client_id="x1")["rows"][0]["qty"], 2)
		self.assertEqual(self.put_in(name, L1, 9, mode="set")["rows"][0]["qty"], 9)
		r = sheet.relocate(self.p, name, json.dumps({"item_code": "SA Plain", "lot": "", "location": L1}), L3)
		self.assertEqual(self.grid(r)[0][:4], (1, "SA Plain", "A01-L3", 9))
		self.put_in(name, L1, 1)
		r = sheet.relocate(self.p, name, json.dumps({"item_code": "SA Plain", "lot": "", "location": L1}), L3)
		self.assertEqual([d[:4] for d in self.grid(r) if d[0]], [(1, "SA Plain", "A01-L3", 10)])
		r = sheet.remove(self.p, name, json.dumps([{"item_code": "SA Plain", "location": L3}]))
		self.assertEqual(r["rows"], [])

	def test_add_items(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(8, L2)
		name = self.start()
		group = frappe.db.get_value("Item", "SA Plain", "item_group")
		r = sheet.add_items(self.p, name, item_group=group, with_stock=1)
		mine = [d["location"] for d in r["rows"] if d["item_code"] == "SA Plain"]
		self.assertEqual(sorted(mine), ["", L1, L2])
		self.assertTrue(all(d["qty"] is None for d in r["rows"]))
		self.assertEqual(sheet.add_items(self.p, name, item_group=group, with_stock=1)["added"], 0)
		one = sheet.start(self.p, self.wh, purpose="Surprise Audit")
		self.assertEqual([(d["item_code"], d["location"]) for d in sheet.add_items(self.p, one, location=L1)["rows"]], [("SA Plain", L1)])
		base.make("Supplier", "SA Supplier", supplier_name="SA Supplier", supplier_type="Company")
		self.assertEqual(sheet.add_items(self.p, one, supplier="SA Supplier")["added"], 0)
		item = frappe.get_doc("Item", "SA Plain")
		item.append("supplier_items", {"supplier": "SA Supplier"})
		item.save()
		r = sheet.add_items(self.p, one, supplier="SA Supplier")
		self.assertEqual((r["added"], r["rows"][0]["supplier"]), (2, "SA Supplier"))
		self.assertRaises(frappe.ValidationError, sheet.add_items, self.p, one)

	def test_two_audits_of_the_same_stock(self):
		self.entry(20, to=self.wh)
		self.put(10, L1)
		self.put(10, L2)
		a, b = self.start(), self.start()
		self.put_in(a, L1, 10)
		self.assertRaises(frappe.ValidationError, self.put_in, b, L1, 10)
		self.put_in(b, L2, 10)
		self.assertEqual(sheet.add_items(self.p, b, location=L1)["busy"], 1)
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh)
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh, scope=L1)
		by_bin = audit.start(self.p, self.wh, scope=M1)
		self.assertRaises(frappe.ValidationError, self.put_in, a, M1, 1)
		self.assertEqual(insight._being_counted(self.wh, audit)[a], {L1})
		self.assertEqual({d["name"] for d in audit.list_audits(self.p, status="Open", table=0)["rows"]}, {by_bin})

	def test_batch_and_serial(self):
		self.ledger_on()
		self.entry(10, "SA Batch", to=self.wh, batch_no="SAB1")
		self.entry(3, "SA Serial", to=self.wh)
		self.put(10, L1, "SA Batch", "SAB1")
		serial = frappe.get_all("Serial No", {"warehouse": self.wh, "item_code": "SA Serial"}, pluck="name")[0]
		name = self.start()
		self.assertRaises(frappe.ValidationError, self.put_in, name, L1, 1, "SA Batch")
		self.assertIn("SAB1", sheet.look(self.p, name, "SA Batch")["batches"])
		self.assertEqual(self.grid(self.put_in(name, L1, 8, "SA Batch", "SAB1")), [(1, "SA Batch", "A01-L1", 8, 10, -2)])
		self.put_in(name, L1, 1, "SA Serial", serial)
		self.put_in(name, L2, 1, "SA Serial", serial)  # scanned in another bin: its row moves along
		r = sheet.table(self.p, name)
		self.assertEqual([(d["location"], d["qty"]) for d in r["rows"] if d["item_code"] == "SA Serial" and d["no"]], [(L2, 1)])
		self.assertEqual({d.lot for d in r["elsewhere"]} & {serial}, set())

	def test_switches_and_rights(self):
		name = self.start()
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.audit_form = 0
		self.assertRaises(frappe.ValidationError, doc.save)
		audit.delete(self.p, name)
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.audit_form = doc.audit_bins = 0
		doc.save()
		self.assertRaises(frappe.ValidationError, self.start)
		self.assertRaises(frappe.ValidationError, audit.start, self.p, self.wh)
		doc.audit_form = 1
		doc.save()
		self.entry(5, to=self.wh)
		self.put(5, L1)
		name = self.start(blind=1)
		frappe.set_user(COUNTER)
		r = self.put_in(name, L1, 4)
		self.assertEqual((r["rows"][0]["qty"], r["rows"][0]["system"], r["elsewhere"]), (4, None, []))
		self.assertNotIn("qty", sheet.look(self.p, name, "SA Plain")["bins"][0])
		self.assertRaises(frappe.PermissionError, self.start)
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, sheet.table, self.p, name)
		frappe.set_user("Administrator")

	def test_cycle_count_in_the_form(self):
		self.entry(20, to=self.wh)
		self.put(10, L1)
		self.put(10, L2)
		name = sheet.start(self.p, self.wh, bins=json.dumps([L1]))
		r = sheet.table(self.p, name)
		self.assertEqual([(d["location"], d["qty"], d["system"]) for d in r["rows"]], [(L1, None, 10)])
		self.assertEqual([d.location for d in audit.remaining(self.p, name)], [L1])
		self.put_in(name, L1, 10)
		self.assertEqual(audit.submit(self.p, name), "Completed")


# only the tests of this file, not those of the base classes again
for _name in [n for c in base.TestAudit.__mro__ for n in vars(c) if n.startswith("test_") and n not in vars(TestSheet)]:
	setattr(TestSheet, _name, None)
