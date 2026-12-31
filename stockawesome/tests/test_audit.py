"""Stock Audit against real ERPNext documents."""

import json
import random

import frappe
from frappe.utils import flt

from stockawesome import audit, ledger, locations, mapping
from stockawesome.tests import test_stock as base
from stockawesome.tests.test_locations import KEEPER, MANAGER, VIEWER, A, B, make

COUNTER = "sa.counter@example.com"
L1, L2, L3, M1 = "MS-GF-A01-L1", "MS-GF-A01-L2", "MS-GF-A01-L3", "MS-GF-A02-L1"
SR = "Stock Reconciliation"


class TestAudit(base.TestStock):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make("User", COUNTER, email=COUNTER, first_name="Counter", send_welcome_email=0, roles=[{"role": "Stock User"}])

	def setUp(self):
		super().setUp()
		frappe.db.delete(audit.COUNT)
		frappe.db.set_value("Stock Audit", {"sa_status": ["in", audit.OPEN]}, "sa_status", "Closed")
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.append("users", {"user": COUNTER, "access_level": "Counter"})
		doc.save()

	def run_callbacks(self):
		queue = frappe.db.after_commit._functions
		for fn in [f for f in queue if f is ledger.flush or f.__module__ == "stockawesome.audit"]:
			queue.remove(fn)
			fn()

	def start(self, **kw):
		return audit.start(self.p, self.wh, **kw)

	def count(self, name, location, qty, item="SA Plain", lot="", mode="add", **more):
		return audit.count(self.p, name, json.dumps([{"location": location, "item_code": item, "qty": qty, "lot": lot, "mode": mode, **more}]))

	def reconcile(self, name, submit=1):
		r = audit.reconcile(self.p, name, submit)
		self.run_callbacks()
		return r

	def rows(self, name):
		return {(d.item_code, (d.location or "")[6:], d.lot or ""): (d.system, d.qty) for d in audit.review(self.p, name)["rows"]}

	def on_hand(self, item="SA Plain"):
		return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": self.wh}, "actual_qty"))

	# --------------------------------------------------------
	def test_full_audit(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(8, L2)  # 12 stay Unassigned
		name = self.start()
		o = audit.overview(self.p, name)
		self.assertEqual([(b["name"], b["items"], b["counted"]) for b in o["bins"]], [(L1, 1, 0), (L2, 1, 0)])
		self.count(name, L1, 6)
		r = self.count(name, L1, 3)
		self.assertEqual((r["rows"][0]["counted"], r["rows"][0]["system"]), (9, 10))
		audit.bin_done(self.p, name, L2)  # nothing found there
		self.count(name, M1, 19)  # 8 of L2 and 11 of the Unassigned
		left = audit.remaining(self.p, name)
		self.assertEqual([(d.location, d.system, d.found) for d in left], [("", 12, 10)])
		self.assertEqual(audit.not_there(self.p, name, json.dumps([{"item_code": "SA Plain"}])), 1)
		self.assertEqual(audit.remaining(self.p, name), [])
		self.assertEqual(self.rows(name), {("SA Plain", "A01-L1", ""): (10, 9), ("SA Plain", "A01-L2", ""): (8, 0), ("SA Plain", "A02-L1", ""): (0, 19), ("SA Plain", "", ""): (12, 0)})  # fmt: skip
		self.assertEqual(audit.submit(self.p, name), "To Reconcile")
		self.entry(4, source=self.wh)  # sold after the count, from L1
		r = self.reconcile(name)
		self.assertEqual(r["status"], "Reconciled")
		self.assertEqual((self.on_hand(), self.stock()), (24, ({"A01-L1": 5, "A02-L1": 19}, 0)))
		self.assertEqual(frappe.db.get_value("Item Location", {"storage_location": L1}, "last_counted_qty"), 9)
		self.assertEqual(frappe.db.get_value("Item Location", {"storage_location": M1}, "last_counted_qty"), 19)
		doc = frappe.get_doc("Stock Audit", name)
		self.assertEqual((doc.total_qty, doc.valuation_difference_amount, doc.reconciled), (28, -20, 1))
		self.cancel(frappe.get_doc(SR, r["reconciliation"]))
		self.assertEqual((self.on_hand(), self.stock()), (26, ({"A01-L1": 6, "A01-L2": 8}, 12)))
		self.assertEqual(frappe.db.get_value("Stock Audit", name, ["sa_status", "reconciled"]), ("To Reconcile", 0))
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.stock()), (24, ({"A01-L1": 5, "A02-L1": 19}, 0)))

	def test_part_of_the_warehouse(self):
		self.entry(30, to=self.wh)
		self.put(10, L1)
		self.put(10, M1)
		name = self.start(scope="MS-GF-A01")
		self.assertRaises(frappe.ValidationError, self.count, name, M1, 1)
		self.assertRaises(frappe.ValidationError, self.count, name, "", 1)
		self.count(name, L1, 7)
		self.count(name, L2, 8)
		# 5 too many here: they come from the 10 that were in no bin
		self.assertEqual(self.rows(name), {("SA Plain", "A01-L1", ""): (10, 7), ("SA Plain", "A01-L2", ""): (0, 8), ("SA Plain", "", ""): (5, 0)})
		audit.submit(self.p, name)
		self.assertEqual(self.reconcile(name), {"status": "Reconciled"})
		self.assertEqual((self.on_hand(), self.stock()), (30, ({"A01-L1": 7, "A01-L2": 8, "A02-L1": 10}, 5)))
		self.assertEqual(frappe.db.count(SR, {audit.REFERENCE: name}), 0)
		# undone together with the audit
		audit.cancel(self.p, name)
		self.run_callbacks()
		self.assertEqual(self.stock(), ({"A01-L1": 10, "A02-L1": 10}, 10))

	def test_shortage_in_a_part(self):
		self.entry(20, to=self.wh)
		self.put(10, L1)
		name = self.start(scope="MS-GF-A01")
		self.count(name, L1, 7)
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.stock()), (17, ({"A01-L1": 7}, 10)))

	def test_not_counted_stays(self):
		self.entry(10, to=self.wh)
		self.entry(10, "SA Other", to=self.wh)
		self.put(10, L1)
		self.put(4, L2, "SA Other")
		name = self.start()
		self.count(name, L1, 9)
		self.assertEqual(audit.submit(self.p, name), "To Reconcile")
		doc = frappe.get_doc("Stock Audit", name)
		self.assertEqual([(d.item_code, d.storage_location, d.actual_qty) for d in doc.remaining_items if d.item_code == "SA Other"], [("SA Other", L2, 4), ("SA Other", None, 6)])  # fmt: skip
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.on_hand("SA Other")), (9, 10))

	def test_rest_as_zero(self):
		self.entry(10, "SA Other", to=self.wh)
		self.put(4, L2, "SA Other")
		name = self.start()
		audit.submit(self.p, name, rest="zero")
		self.reconcile(name)
		self.assertEqual((self.on_hand("SA Other"), self.stock("SA Other")), (0, ({}, 0)))

	def test_draft_reconciliation(self):
		self.entry(10, to=self.wh)
		self.put(10, L1)
		name = self.start()
		self.count(name, L1, 8)
		audit.submit(self.p, name)
		r = self.reconcile(name, submit=0)
		self.assertEqual(r["status"], "Reconciliation Draft")
		self.assertRaises(frappe.ValidationError, audit.reconcile, self.p, name)
		self.assertRaises(frappe.ValidationError, audit.cancel, self.p, name)
		self.assertEqual(self.stock(), ({"A01-L1": 10}, 0))
		self.entry(3, source=self.wh)
		reco = frappe.get_doc(SR, r["reconciliation"])
		reco.submit()
		self.run_callbacks()
		self.assertEqual((self.on_hand(), self.stock()), (5, ({"A01-L1": 5}, 0)))
		self.cancel(reco)
		self.assertEqual(self.stock(), ({"A01-L1": 7}, 0))
		again = self.reconcile(name, submit=0)["reconciliation"]
		frappe.delete_doc(SR, again)  # a draft that is not wanted
		audit.close(self.p, name)
		self.assertEqual(frappe.db.get_value("Stock Audit", name, "sa_status"), "Closed")

	def test_batches_and_serials(self):
		self.ledger_on()
		self.entry(10, "SA Batch", to=self.wh, batch_no="SAB1")
		self.entry(5, "SA Batch", to=self.wh, batch_no="SAB2")
		self.entry(3, "SA Serial", to=self.wh)
		serials = sorted(frappe.get_all("Serial No", {"warehouse": self.wh, "item_code": "SA Serial"}, pluck="name"))
		self.put(10, L1, "SA Batch", "SAB1")
		self.put(5, L2, "SA Batch", "SAB2")
		for s in serials:
			self.put(1, L3, "SA Serial", s)
		name = self.start()
		self.assertRaises(frappe.ValidationError, self.count, name, L1, 1, "SA Batch")
		self.assertRaises(frappe.ValidationError, self.count, name, L1, 1, "SA Serial", "SAB1")
		self.count(name, L1, 8, "SA Batch", "SAB1")
		self.count(name, L2, 6, "SA Batch", "SAB2")
		self.count(name, L3, 1, "SA Serial", serials[0])
		self.count(name, L3, 1, "SA Serial", serials[1])
		self.count(name, M1, 1, "SA Serial", serials[1])  # scanned again in another bin: it is there now
		audit.bin_done(self.p, name, L3)
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual((self.stock("SA Batch"), self.stock("SA Serial")), (({"A01-L1": 8, "A01-L2": 6}, 0), ({"A01-L3": 1, "A02-L1": 1}, 0)))
		self.assertFalse(frappe.db.get_value("Serial No", serials[2], "warehouse"))
		now = ledger.warehouse_qty("SA Batch", self.wh, "Batch")
		self.assertEqual((now["SAB1"], now["SAB2"]), (8, 6))

	def test_without_ledger(self):
		self.entry(20, to=self.wh)
		self.entry(7, "SA Other", to=self.wh)
		mapping.add(self.p, self.wh, "SA Plain", L1)
		mapping.add(self.p, self.wh, "SA Plain", L2)
		self.ledger_on(use_location_ledger=0, allow_batch_serial=0)
		self.assertRaises(frappe.ValidationError, self.start, scope="MS-GF-A01")
		name = self.start()
		self.count(name, L1, 12)
		self.assertEqual(self.rows(name), {})  # L2 is still open, so nothing can be said yet
		self.count(name, L2, 5)
		self.count(name, "", 7, "SA Other")
		self.assertEqual({k[0]: v for k, v in self.rows(name).items() if k[1] != "A01-L2"}, {"SA Plain": (20, 12), "SA Other": (7, 7)})
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.on_hand("SA Other")), (17, 7))

	def test_blind_count_and_access(self):
		self.entry(10, to=self.wh)
		self.put(10, L1)
		self.assertRaises(frappe.PermissionError, self.as_user, COUNTER, self.start)
		name = self.start(blind=1)
		seen = self.as_user(COUNTER, self.count, name, L1, 8)
		self.assertNotIn("system", seen["rows"][0])
		self.assertNotIn("10", json.dumps([dict(d, item_name="") for d in self.as_user(COUNTER, audit.remaining, self.p, name)]))
		self.assertFalse(self.as_user(COUNTER, audit.overview, self.p, name)["sees"])
		for fn in (audit.review, audit.submit, audit.delete, audit.cancel):
			self.assertRaises(frappe.PermissionError, self.as_user, COUNTER, fn, self.p, name)
			self.assertRaises(frappe.PermissionError, self.as_user, VIEWER, fn, self.p, name)
		self.assertRaises(frappe.PermissionError, self.as_user, VIEWER, self.count, name, L1, 1)
		self.assertRaises(frappe.PermissionError, self.as_user, KEEPER, audit.reconcile, self.p, name)
		open_one = self.start(purpose="Surprise Audit", blind=0)
		self.assertEqual(self.as_user(COUNTER, self.count, open_one, L1, 8)["rows"][0]["system"], 10)
		two = self.profile("SA Two", B)
		self.assertRaises(frappe.PermissionError, self.as_user, MANAGER, audit.overview, two, name)
		self.assertRaises(frappe.PermissionError, self.as_user, MANAGER, audit.start, two, self.wh)

	def as_user(self, user, fn, *args, **kw):
		frappe.set_user(user)
		try:
			return fn(*args, **kw)
		finally:
			frappe.set_user("Administrator")

	def test_several_people_recount_and_network(self):
		self.entry(10, to=self.wh)
		self.put(10, L1)
		name = self.start()
		self.count(name, L1, 6, client_id="x1")
		self.count(name, L1, 6, client_id="x1")  # sent again after a bad connection
		self.as_user(COUNTER, self.count, name, L1, 4)
		row = audit.review(self.p, name)["rows"][0]
		self.assertEqual((row.qty, "2 people" in row.note), (10, True))
		audit.bin_done(self.p, name, L1)
		audit.recount(self.p, name, json.dumps([{"item_code": "SA Plain", "lot": "", "location": L1}]))
		self.assertEqual([d.location for d in audit.remaining(self.p, name)], [L1])
		self.assertFalse(audit.open_bin(self.p, name, L1)["done"])
		self.count(name, L1, 9, mode="set")
		self.count(name, L1, 11, mode="set")
		self.assertEqual(self.rows(name), {("SA Plain", "A01-L1", ""): (10, 11)})
		self.assertEqual(frappe.db.count(audit.COUNT, {"audit": name, "void": 1, "kind": "Count"}), 3)

	def test_stock_that_moves_while_counting(self):
		self.entry(20, to=self.wh)
		self.put(10, L1)
		self.put(10, L2)
		name = self.start()
		self.count(name, L1, 9)  # one is missing
		self.put(5, L2, source=L1)  # moved after L1 was counted
		self.entry(2, source=self.wh)  # sold from L1
		self.count(name, L2, 15)
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.stock()), (17, ({"A01-L1": 2, "A01-L2": 15}, 0)))

	def test_overlap(self):
		self.entry(5, to=self.wh)
		self.put(5, L1)
		first = self.start(scope="MS-GF-A01")
		for kw in ({}, {"scope": "MS"}, {"scope": L1}, {"scope": "MS-GF-A01"}):
			self.assertRaises(frappe.ValidationError, self.start, **kw)
		self.start(scope="MS-GF-A02")
		self.start(purpose="Surprise Audit")
		audit.delete(self.p, first)
		self.start(scope=L1)
		self.assertEqual(frappe.db.count(audit.COUNT, {"audit": first}), 0)

	def test_surprise_audit_changes_nothing(self):
		self.entry(5, to=self.wh)
		self.put(5, L1)
		name = self.start(purpose="Surprise Audit")
		self.count(name, L1, 3)
		self.assertEqual(audit.submit(self.p, name), "Completed")
		self.assertRaises(frappe.ValidationError, audit.reconcile, self.p, name)
		self.assertEqual(self.stock(), ({"A01-L1": 5}, 0))

	def test_item_group(self):
		group = frappe.get_doc({"doctype": "Item Group", "item_group_name": "SA Group", "parent_item_group": frappe.db.get_value("Item Group", {"is_group": 1})}).insert().name  # fmt: skip
		frappe.db.set_value("Item", "SA Other", "item_group", group)
		self.entry(5, to=self.wh)
		self.entry(6, "SA Other", to=self.wh)
		self.put(5, L1)
		self.put(6, L1, "SA Other")
		name = self.start(item_group=group)
		self.assertRaises(frappe.ValidationError, self.count, name, L1, 5)
		self.assertEqual([d["item_code"] for d in audit.open_bin(self.p, name, L1)["rows"]], ["SA Other"])
		audit.bin_done(self.p, name, L1)
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual((self.on_hand(), self.on_hand("SA Other")), (5, 0))

	def test_standard_form_is_guarded(self):
		self.entry(5, to=self.wh)
		self.put(5, L1)
		name = self.start()
		doc = frappe.get_doc("Stock Audit", name)
		doc.append("items", {"item_code": "SA Plain", "qty": 1, "rate": 1, "amount": 1, "warehouse": self.wh})
		self.assertRaises(frappe.ValidationError, doc.save)
		self.assertRaises(frappe.ValidationError, doc.submit)
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "Stock Audit", name)
		self.count(name, L1, 4)
		audit.submit(self.p, name)
		reco = {"doctype": SR, "company": A, "purpose": SR, audit.REFERENCE: name, "items": [{"item_code": "SA Plain", "warehouse": self.wh, "qty": 4, "valuation_rate": 10}]}  # fmt: skip
		self.assertRaises(frappe.ValidationError, frappe.get_doc(reco).insert)

	def test_old_audits_still_work(self):
		self.entry(9, to=self.wh)
		self.put(9, L1)
		row = {"item_code": "SA Plain", "qty": 5, "actual_qty": 9, "rate": 1, "amount": 5, "warehouse": self.wh}
		old = frappe.get_doc({"doctype": "Stock Audit", "company": A, "abbr": "SAONE", "naming_series": "SA.-.abbr.-.YYYY.-", "currency": "PKR",
			"set_warehouse": self.wh, "purpose": SR, "posting_date": "2026-01-05", "posting_time": "10:00:00", "grand_total": 5, "items": [row]}).insert()  # fmt: skip
		old.submit()
		self.assertIn((old.name, "Submitted", False), [(d.name, d.status, d.ours) for d in audit.list_audits(self.p)["rows"]])
		self.assertRaises(frappe.ValidationError, audit.overview, self.p, old.name)
		reco = frappe.get_doc({"doctype": SR, "company": A, "purpose": SR, audit.REFERENCE: old.name, "items": [{"item_code": "SA Plain", "warehouse": self.wh, "qty": 5, "valuation_rate": 10}]}).insert()  # fmt: skip
		reco.submit()
		self.run_callbacks()
		self.assertEqual(self.stock(), ({"A01-L1": 5}, 0))

	def test_locations_change_while_counting(self):
		self.entry(5, to=self.wh)
		self.put(5, L1)
		name = self.start()
		self.count(name, L1, 4)
		locations.change_codes(self.p, "MS-GF-A01", "C09")
		self.assertEqual(self.rows(name), {("SA Plain", "C09-L1", ""): (5, 4)})
		audit.submit(self.p, name)
		self.reconcile(name)
		self.assertEqual(self.stock(), ({"C09-L1": 4}, 0))

	def test_random_audits(self):
		rnd = random.Random(11)
		bins = [L1, L2, L3, M1]
		for _round in range(6):
			self.entry(rnd.randint(5, 30), to=self.wh)
			free = self.stock()[1]
			for b in bins:
				n = rnd.randint(0, 6)
				if n and n <= free:
					self.put(n, b)
					free -= n
			before, truth, name = self.on_hand(), {}, self.start()
			for b in bins:
				truth[b] = rnd.randint(0, 12)
				self.count(name, b, truth[b])
				if rnd.random() < 0.4 and self.on_hand() >= 1:
					content = self.stock()[0]
					self.entry(1, source=self.wh)
					after = self.stock()[0]
					for t in truth:  # the shelf loses what the ledger says was taken from it
						truth[t] -= content.get(t[6:], 0) - after.get(t[6:], 0)
			self.assertTrue(before >= 0)
			audit.submit(self.p, name, rest="zero")
			self.reconcile(name)
			content, free = self.stock()
			self.assertEqual((content, free), ({k[6:]: max(v, 0) for k, v in truth.items() if v > 0}, 0))


for _name in [n for c in base.TestStock.__mro__[:2] for n in vars(c) if n.startswith("test_")]:
	setattr(TestAudit, _name, None)
