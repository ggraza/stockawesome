"""The Location Ledger against real ERPNext documents."""

import json
import random

import frappe
from frappe.utils import add_days, flt, nowdate

from stockawesome import ledger, locations, mapping
from stockawesome.tests import test_locations as base
from stockawesome.tests.test_locations import KEEPER, MANAGER, VIEWER, A, B, make

IL, BAL = "Item Location", "Location Balance"


class TestStock(base.TestLocations):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
		group = frappe.db.get_value("Item Group", {"is_group": 0})
		if not frappe.db.exists("UOM", "Carton"):
			make("UOM", "Carton", uom_name="Carton")
		for code, more in (
			("SA Plain", {"barcodes": [{"barcode": "SAP1"}, {"barcode": "SAC1", "uom": "Carton"}], "uoms": [{"uom": "Carton", "conversion_factor": 12}]}),
			("SA Other", {}),
			("SA Batch", {"has_batch_no": 1, "create_new_batch": 0}),
			("SA Serial", {"has_serial_no": 1, "serial_no_series": "SAS.####"}),
		):  # fmt: skip
			make("Item", code, item_code=code, item_name=code, item_group=group, stock_uom="Nos", is_stock_item=1, valuation_rate=10, **more)
		for batch in ("SAB1", "SAB2"):
			make("Batch", batch, batch_id=batch, item="SA Batch")
		make("Customer", "SA Customer", customer_name="SA Customer", customer_type="Company")

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("sa_test")
		super().setUp()
		self.create()
		self.run_callbacks()

	def tearDown(self):
		# the stock of one test is not there in the next
		frappe.db.rollback(save_point="sa_test")
		ledger.clear_settings()
		frappe.local.document_cache = {}
		super().tearDown()

	def ledger_on(self, **values):
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.update({"allow_batch_serial": 1, **values})
		doc.save()

	def run_callbacks(self):
		"""What frappe.db.commit does after the commit"""
		callbacks = [fn for fn in frappe.db.after_commit._functions if fn is ledger.flush]
		if callbacks:
			frappe.db.after_commit._functions.remove(ledger.flush)
			ledger.flush()

	def entry(self, qty, item="SA Plain", to=None, source=None, date=None, **more):
		doc = frappe.get_doc({"doctype": "Stock Entry", "company": A, "set_posting_time": 1 if date else 0, "posting_date": date or nowdate(),
			"stock_entry_type": "Material Transfer" if to and source else "Material Issue" if source else "Material Receipt",
			"items": [{"item_code": item, "qty": qty, "s_warehouse": source, "t_warehouse": to, "basic_rate": 10, "conversion_factor": 1, "uom": "Nos",
				"use_serial_batch_fields": 1, **more}]})  # fmt: skip
		doc.insert()
		doc.submit()
		self.run_callbacks()
		return doc

	def cancel(self, doc):
		doc.reload()
		doc.cancel()
		self.run_callbacks()

	def put(self, qty, location, item="SA Plain", lot="", source=None):
		return mapping.move(self.p, self.wh, item, json.dumps([{"lot": lot, "qty": qty}]), source, location)

	def stock(self, item="SA Plain", warehouse=None):
		"""({short bin: qty}, unassigned); also checks that everything adds up"""
		warehouse = warehouse or self.wh
		s = mapping.item_stock(self.p, warehouse, item)
		self.assertAlmostEqual(sum(d.bin_qty for d in s["bins"]) + s["unassigned_qty"], s["warehouse_qty"])
		for d in s["bins"]:
			where = {"item_code": item, "warehouse": warehouse, "storage_location": d.storage_location}
			self.assertGreaterEqual(d.bin_qty, 0)
			self.assertAlmostEqual(sum(frappe.get_all(ledger.LOG, where, pluck="qty")), d.bin_qty)
			self.assertAlmostEqual(sum(frappe.get_all(BAL, where, pluck="qty")), d.bin_qty)
		return {d.storage_location[6:]: d.bin_qty for d in s["bins"] if d.bin_qty}, s["unassigned_qty"]

	# -------------------------------------------------------- ledger
	def test_receive_put_away_sell_cancel(self):
		self.entry(20, to=self.wh)
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L1", max_qty=15)
		self.assertEqual(self.stock(), ({}, 20))
		row = mapping.put_away_list(self.p, self.wh)["rows"][0]
		self.assertEqual([(d["location"], d["qty"]) for d in row.lines], [("MS-GF-A01-L1", 15), ("", 5)])
		self.put(15, "MS-GF-A01-L1")
		self.put(3, "MS-GF-A02-L2")
		self.assertEqual(self.stock(), ({"A01-L1": 15, "A02-L2": 3}, 2))
		# out: primary, other bins, then what is unassigned
		out = self.entry(17, source=self.wh)
		self.assertEqual(self.stock(), ({"A02-L2": 1}, 2))
		self.cancel(out)
		self.assertEqual(self.stock(), ({"A01-L1": 15, "A02-L2": 3}, 2))
		out = self.entry(20, source=self.wh)
		self.assertEqual(self.stock(), ({}, 0))
		self.cancel(out)
		self.assertEqual(self.stock(), ({"A01-L1": 15, "A02-L2": 3}, 2))

	def test_incoming_to_primary(self):
		self.ledger_on(incoming_to="Primary Bin")
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L1")
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L2")
		doc = self.entry(8, to=self.wh)
		self.assertEqual(self.stock(), ({"A01-L1": 8}, 0))
		self.put(5, "MS-GF-A01-L2", source="MS-GF-A01-L1")
		self.entry(2, to=self.wh)
		self.assertEqual(self.stock(), ({"A01-L1": 5, "A01-L2": 5}, 0))
		self.cancel(doc)  # 8 go: first from the bin it went into, then the other
		self.assertEqual(self.stock(), ({"A01-L2": 2}, 0))

	def test_transfer_backdated_and_reconciliation(self):
		self.ledger_on(incoming_to="Primary Bin")
		for wh in (self.wh, self.shop):
			mapping.add(self.p, wh, "SA Plain", "MS-GF-A01-L1")
		self.entry(10, to=self.wh)
		self.entry(4, source=self.wh, to=self.shop)
		self.assertEqual((self.stock(), self.stock(warehouse=self.shop)), (({"A01-L1": 6}, 0), ({"A01-L1": 4}, 0)))
		self.entry(5, to=self.wh, date=add_days(nowdate(), -3))
		self.assertEqual(self.stock(), ({"A01-L1": 11}, 0))
		reco = frappe.get_doc({"doctype": "Stock Reconciliation", "company": A, "purpose": "Stock Reconciliation",
			"items": [{"item_code": "SA Plain", "warehouse": self.wh, "qty": 7, "valuation_rate": 10}]}).insert()  # fmt: skip
		reco.submit()
		self.run_callbacks()
		self.assertEqual(self.stock(), ({"A01-L1": 7}, 0))
		self.cancel(reco)
		self.assertEqual(self.stock(), ({"A01-L1": 11}, 0))

	def test_sales_invoice_and_return(self):
		self.entry(10, to=self.wh)
		self.put(10, "MS-GF-A01-L1")
		si = frappe.get_doc({"doctype": "Sales Invoice", "company": A, "customer": "SA Customer", "update_stock": 1, "currency": "PKR",
			"items": [{"item_code": "SA Plain", "qty": 4, "rate": 20, "warehouse": self.wh}]}).insert()  # fmt: skip
		si.submit()
		self.run_callbacks()
		self.assertEqual(self.stock(), ({"A01-L1": 6}, 0))
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

		back = make_sales_return(si.name)
		back.insert()
		back.submit()
		self.run_callbacks()
		self.assertEqual(self.stock(), ({"A01-L1": 6}, 4))
		h = mapping.history(self.p, self.wh, "SA Plain")
		self.assertIn(("Stock Out", si.name), {(d.entry_type, d.voucher_no) for d in h})

	def test_batches(self):
		self.ledger_on()
		self.entry(10, "SA Batch", to=self.wh, batch_no="SAB1")
		self.entry(5, "SA Batch", to=self.wh, batch_no="SAB2")
		self.put(6, "MS-GF-A01-L1", "SA Batch", "SAB1")
		self.put(5, "MS-GF-A01-L2", "SA Batch", "SAB2")
		self.assertRaises(frappe.ValidationError, self.put, 5, "MS-GF-A01-L1", "SA Batch", "SAB1")
		self.assertRaises(frappe.ValidationError, self.put, 1, "MS-GF-A01-L1", "SA Batch")
		# the sold batch leaves its own bin, not the primary one
		out = self.entry(3, "SA Batch", source=self.wh, batch_no="SAB2")
		self.assertEqual(self.stock("SA Batch"), ({"A01-L1": 6, "A01-L2": 2}, 4))
		self.cancel(out)
		self.assertEqual(self.stock("SA Batch"), ({"A01-L1": 6, "A01-L2": 5}, 4))
		self.assertEqual(mapping.item_stock(self.p, self.wh, "SA Batch")["unassigned"], [{"lot": "SAB1", "qty": 4}])

	def test_serials(self):
		self.ledger_on()
		self.entry(4, "SA Serial", to=self.wh)
		free = [d["lot"] for d in mapping.item_stock(self.p, self.wh, "SA Serial")["unassigned"]]
		self.assertEqual(len(free), 4)
		lots = lambda names: json.dumps([{"lot": n, "qty": 1} for n in names])  # noqa: E731
		mapping.move(self.p, self.wh, "SA Serial", lots(free[:1]), None, "MS-GF-A01-L1")
		mapping.move(self.p, self.wh, "SA Serial", lots(free[1:3]), None, "MS-GF-A01-L2")
		out = self.entry(1, "SA Serial", source=self.wh, serial_no=free[2])
		self.assertEqual(self.stock("SA Serial"), ({"A01-L1": 1, "A01-L2": 1}, 1))
		self.cancel(out)
		self.assertEqual(self.stock("SA Serial"), ({"A01-L1": 1, "A01-L2": 2}, 1))
		self.assertRaises(frappe.ValidationError, mapping.move, self.p, self.wh, "SA Serial", lots(free[:1]), None, "MS-GF-A01-L2")

	def test_blocked_bins_are_last(self):
		self.entry(9, to=self.wh)
		for i in (1, 2, 3):
			self.put(3, f"MS-GF-A01-L{i}")
		locations.set_values(self.p, '["MS-GF-A01-L1"]', "status", "Quarantine")
		self.entry(5, source=self.wh)
		self.assertEqual(self.stock(), ({"A01-L1": 3, "A01-L3": 1}, 0))
		locations.set_values(self.p, '["MS-GF-A01-L2"]', "status", "Blocked")
		self.assertRaises(frappe.ValidationError, self.put, 1, "MS-GF-A01-L2", source="MS-GF-A01-L1")

	def test_switched_off_and_catch_up(self):
		self.entry(10, to=self.wh)
		self.put(10, "MS-GF-A01-L1")
		self.ledger_on(use_location_ledger=0)
		self.entry(4, source=self.wh)
		self.assertRaises(frappe.ValidationError, self.put, 1, "MS-GF-A01-L2", source="MS-GF-A01-L1")
		self.assertEqual(frappe.db.get_value(IL, {"item_code": "SA Plain"}, "bin_qty"), 10)
		self.ledger_on(use_location_ledger=1)
		ledger.sync_all()
		self.assertEqual(self.stock(), ({"A01-L1": 6}, 0))

	def test_fault_does_not_stop_a_sale(self):
		self.entry(10, to=self.wh)
		self.put(10, "MS-GF-A01-L1")
		real = ledger._spread
		ledger._spread = lambda *a: 1 / 0
		try:
			doc = self.entry(4, source=self.wh)
		finally:
			ledger._spread = real
		self.assertEqual(doc.docstatus, 1)
		self.assertTrue(frappe.db.exists("Error Log", {"method": ["like", "StockAwesome: Location Ledger%"]}))
		ledger.sync_all()
		self.assertEqual(self.stock(), ({"A01-L1": 6}, 0))

	def test_many_random_steps(self):
		rnd = random.Random(7)
		bins = [f"MS-GF-A0{s}-L{b}" for s in (1, 2) for b in (1, 2, 3)]
		mapping.add(self.p, self.wh, "SA Plain", bins[0])
		docs = []
		for _step in range(60):
			on_hand = flt(frappe.db.get_value("Bin", {"item_code": "SA Plain", "warehouse": self.wh}, "actual_qty"))
			what = rnd.choice(["in", "in", "out", "out", "move", "move", "put", "cancel"])
			if what == "in":
				docs.append(self.entry(rnd.randint(1, 9), to=self.wh, date=add_days(nowdate(), -rnd.randint(0, 2))))
			elif what == "out" and on_hand >= 1:
				docs.append(self.entry(rnd.randint(1, int(on_hand)), source=self.wh))
			elif what == "cancel" and docs:
				doc = docs.pop()  # the last one, so that ERPNext allows it
				self.cancel(doc)
			elif what in ("move", "put"):
				content, free = self.stock()
				if what == "put" and free > 0:
					self.put(rnd.randint(1, int(free)), rnd.choice(bins))
				elif what == "move" and content:
					source = rnd.choice(sorted(content))
					self.put(rnd.randint(1, int(content[source])), rnd.choice([b for b in bins if b[6:] != source]), source="MS-GF-" + source)
			self.stock()

	# -------------------------------------------------------- item locations
	def test_primary_and_all_bins(self):
		self.assertEqual(mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01", all_bins=1, min_qty=2, max_qty=9), 3)
		get = lambda: frappe.get_all(IL, {"item_code": "SA Plain", "is_primary": 1}, pluck="storage_location")  # noqa: E731
		self.assertEqual(get(), ["MS-GF-A01-L1"])
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Plain", "MS-GF-A01", all_bins=1)
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Plain", "MS-GF-A01")
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Plain", "MS-GF-A01-L1")
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Other", "MS-GF-A01-L1", min_qty=9, max_qty=2)
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A02-L1", is_primary=1)
		self.assertEqual(get(), ["MS-GF-A02-L1"])
		name = frappe.db.get_value(IL, {"storage_location": "MS-GF-A02-L1"})
		mapping.remove(self.p, json.dumps([name]))
		self.assertEqual(get(), ["MS-GF-A01-L1"])
		self.ledger_on(allow_all_bins=0)
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Other", "MS-GF-A01", all_bins=1)

	def test_stock_keeps_locations(self):
		self.entry(5, to=self.wh)
		self.put(5, "MS-GF-A01-L1")
		name = frappe.db.get_value(IL, {"item_code": "SA Plain"})
		self.assertRaises(frappe.ValidationError, mapping.remove, self.p, json.dumps([name]))
		self.assertRaises(frappe.ValidationError, mapping.update, self.p, json.dumps([name]), '{"disabled": 1}')
		self.assertIn("MS-GF-A01-L1", locations.delete(self.p, '["MS-GF"]')["kept"])
		locations.change_codes(self.p, "MS-GF-A01", "C09")
		row = mapping.list_rows(self.p, self.wh)["rows"][0]
		self.assertEqual((row.storage_location, row.slot, row.bin_qty), ("MS-GF-C09-L1", "C09", 5))
		self.entry(2, source=self.wh)
		self.assertEqual(self.stock(), ({"C09-L1": 3}, 0))

	def test_list_and_filters(self):
		self.entry(5, to=self.wh)
		self.entry(3, "SA Other", to=self.wh)
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L1", min_qty=10)
		show = lambda **f: [d.item_code for d in mapping.list_rows(self.p, self.wh, json.dumps(f))["rows"]]  # noqa: E731
		self.assertEqual(show(), ["SA Plain"])
		self.assertEqual(show(show="without"), ["SA Other"])
		self.assertEqual(show(show="below_min"), ["SA Plain"])
		self.assertEqual(show(txt="SAP1"), ["SA Plain"])
		self.assertEqual(show(txt="A02"), [])
		self.assertEqual(show(slot="A02"), [])
		for sort in mapping.ORDER:
			mapping.list_rows(self.p, self.wh, sort_by=sort, sort_order="desc")

	def test_scan(self):
		r = lambda code: mapping.resolve(self.p, code, self.wh)  # noqa: E731
		self.assertEqual((r("SAC1")["item_code"], r("SAC1")["factor"]), ("SA Plain", 12))
		self.assertEqual((r("SAP1")["factor"], r("SAB1")["lot"]), (1, "SAB1"))
		self.assertEqual(r("ms-gf-a01-l1")["name"], "MS-GF-A01-L1")
		self.assertEqual((r("nothing")["kind"], r("")["kind"]), (None, None))
		self.assertEqual([d.item_code for d in mapping.search_items(self.p, "SA Pl")], ["SA Plain"])

	def test_import(self):
		rows = json.dumps([
			{"item": "SAP1", "location": "MS-GF-A01-L1", "primary": "yes", "min": "1", "max": "1,000"},
			{"item": "SA Plain", "location": "ms-gf-a01-l1"}, {"item": "??", "location": "MS-GF-A01-L1"},
			{"item": "SA Other", "location": "MS-GF"}, {"item": "SA Other", "location": "MS-GF-A01-L1", "max": "ten"},
			{"item": "SA Other", "location": "MS-GF-A01-L2"},
		])  # fmt: skip
		self.assertEqual([d["ok"] for d in mapping.import_rows(self.p, self.wh, rows)], [1, 0, 0, 0, 0, 1])
		self.assertEqual(frappe.db.count(IL), 0)
		mapping.import_rows(self.p, self.wh, rows, save=1)
		self.assertEqual(sorted(frappe.get_all(IL, fields=["item_code", "max_qty"], as_list=True)), [("SA Other", 0), ("SA Plain", 1000)])

	def test_move_all_and_put_away(self):
		self.entry(5, to=self.wh)
		self.entry(3, "SA Other", to=self.wh)
		lines = [{"item_code": i, "location": "MS-GF-A01-L1", "qty": q} for i, q in (("SA Plain", 5), ("SA Other", 3))]
		self.assertRaises(frappe.ValidationError, mapping.put_away, self.p, self.wh, json.dumps([{**lines[0], "qty": 6}]))
		self.assertEqual(mapping.put_away(self.p, self.wh, json.dumps(lines)), 2)
		self.assertEqual(mapping.put_away_list(self.p, self.wh)["rows"], [])
		self.assertEqual(mapping.move_all(self.p, self.wh, "MS-GF-A01-L1", "MS-GF-A02-L3"), 2)
		self.assertEqual((self.stock(), self.stock("SA Other")), (({"A02-L3": 5}, 0), ({"A02-L3": 3}, 0)))
		mapping.move(self.p, self.wh, "SA Plain", '[{"qty": 2}]', "MS-GF-A02-L3", None)
		self.assertEqual(self.stock(), ({"A02-L3": 3}, 2))
		self.assertRaises(frappe.ValidationError, self.put, 4, "MS-GF-A01-L1", source="MS-GF-A02-L3")

	# -------------------------------------------------------- who may do what
	def test_item_access(self):
		self.entry(5, to=self.wh)
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L1")
		name = json.dumps(frappe.get_all(IL, pluck="name"))
		see = [lambda: mapping.list_rows(self.p, self.wh), lambda: mapping.item_stock(self.p, self.wh, "SA Plain"), lambda: mapping.location_stock(self.p, self.wh, "MS"), lambda: mapping.places(self.p, self.wh), lambda: mapping.history(self.p, self.wh)]  # fmt: skip
		work = [lambda: mapping.add(self.p, self.wh, "SA Other", "MS-GF-A01-L1"), lambda: mapping.update(self.p, name, '{"min_qty": 1}'), lambda: self.put(1, "MS-GF-A01-L1"), lambda: mapping.put_away_list(self.p, self.wh)]  # fmt: skip
		lead = [lambda: mapping.import_rows(self.p, self.wh, "[]")]
		for user, may, not_allowed in ((VIEWER, see, work + lead), (KEEPER, see + work, lead), (MANAGER, lead, [])):
			frappe.set_user(user)
			for fn in may:
				fn()
			for fn in not_allowed:
				self.assertRaises(frappe.PermissionError, fn)

	def test_other_company(self):
		two = self.profile("SA Two", B)
		mapping.add(self.p, self.wh, "SA Plain", "MS-GF-A01-L1")
		name = json.dumps(frappe.get_all(IL, pluck="name"))
		self.create(building="ONE", allowed_in=[{"company": A, "warehouse": self.shop}])
		frappe.set_user(MANAGER)
		for fn in (lambda: mapping.list_rows(two, self.wh), lambda: mapping.update(two, name, "{}"), lambda: mapping.remove(two, name), lambda: mapping.move(two, self.wh, "SA Plain", '[{"qty": 1}]', None, "MS-GF-A01-L1")):  # fmt: skip
			self.assertRaises(frappe.PermissionError, fn)
		# a building that is limited to the shop
		self.assertRaises(frappe.PermissionError, mapping.add, self.p, self.wh, "SA Plain", "ONE-GF-A01-L1")
		mapping.add(self.p, self.shop, "SA Plain", "ONE-GF-A01-L1")

	def test_profiles_must_agree(self):
		self.assertRaises(frappe.ValidationError, self.profile, "SA Two", A, incoming_to="Primary Bin")
		self.profile("SA Two", A)
		self.assertRaises(frappe.ValidationError, self.ledger_on)

	def test_batch_items_need_the_switch(self):
		self.entry(5, "SA Batch", to=self.wh, batch_no="SAB1")
		self.assertRaises(frappe.ValidationError, mapping.add, self.p, self.wh, "SA Batch", "MS-GF-A01-L1")
		self.assertEqual(mapping.put_away_list(self.p, self.wh)["rows"], [])


# the tests of the parent class run in their own module
for _name in [n for n in vars(base.TestLocations) if n.startswith("test_")]:
	setattr(TestStock, _name, None)
