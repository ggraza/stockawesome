"""bench --site <test site> run-tests --app stockawesome"""

import json
import re
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase

from stockawesome import account, api, locations, series
from stockawesome.profile import FEATURES

SL = "Storage Location"
A, B = "SA Test One", "SA Test Two"
USERS = {"sa.manager@example.com": "Manager", "sa.keeper@example.com": "Storekeeper", "sa.viewer@example.com": "Viewer"}
MANAGER, KEEPER, VIEWER = USERS


def make(doctype, name, **values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	return name


def spec(building="MS", floor="GF", slots=(("A01", 3), ("A02", 3)), **more):
	return json.dumps({
		"building_name": "Main Store", "building_code": building, "floor_name": "Ground Floor", "floor_code": floor,
		"slots": [{"code": c, "bins": [f"L{i}" for i in range(1, n + 1)]} for c, n in slots], **more,
	})  # fmt: skip


class TestLocations(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		for name, abbr in ((A, "SAONE"), (B, "SATWO")):
			make("Company", name, company_name=name, abbr=abbr, default_currency="PKR", country="Pakistan",
				create_chart_of_accounts_based_on="Standard Template", chart_of_accounts="Standard")  # fmt: skip
		cls.wh = make("Warehouse", "SA Main - SAONE", warehouse_name="SA Main", company=A)
		cls.shop = make("Warehouse", "SA Shop - SAONE", warehouse_name="SA Shop", company=A)
		for user in USERS:
			make("User", user, email=user, first_name=user.split("@")[0], send_welcome_email=0, roles=[{"role": "Stock User"}])

	def setUp(self):
		frappe.set_user("Administrator")
		for doctype in ("Item Location", "Location Balance", "Location Stock Total", "Location Ledger Entry"):
			frappe.db.delete(doctype)
		frappe.db.delete("Storage Location Access")
		for doctype in ("Stock Audit Item", "Stock Audit Remaining", "Stock Audit Count"):
			frappe.db.delete(doctype)
		frappe.db.delete(SL)
		for name in ("SA One", "SA Two"):
			frappe.delete_doc_if_exists("Stock Profile", name, force=1)
		self.p = self.profile("SA One", A)

	def tearDown(self):
		frappe.set_user("Administrator")

	def profile(self, name, company, **values):
		return frappe.get_doc({"doctype": "Stock Profile", "__newname": name, "company": company,
			"users": [{"user": u, "access_level": level} for u, level in USERS.items()], **values}).insert().name  # fmt: skip

	def create(self, **kw):
		return locations.create(self.p, spec(**kw))

	# -------------------------------------------------------- series
	def test_slots(self):
		x = series.expand_slots
		self.assertEqual(x("A-H, X, Y, Z"), list("ABCDEFGHXYZ"))
		self.assertEqual(x("a-b", 2, 2), ["A01", "A02", "B01", "B02"])
		self.assertEqual(x("A01, C03"), ["A01", "C03"])
		self.assertEqual(x("A08-A11"), ["A08", "A09", "A10", "A11"])
		self.assertEqual(x("A, B07", 2, 1), ["A1", "A2", "B07"])
		for bad in ("H-A", "A-B-C", "A 1", "A, A", "A-", "1-9999", "A<b>"):
			self.assertRaises(frappe.ValidationError, x, bad)

	def test_pattern(self):
		v = series.validate_pattern
		self.assertEqual(v("wh.{Building}_{floor} {slot}-{bin}"), "WH.{building}_{floor} {slot}-{bin}")
		self.assertEqual(series.location_id(v("WH-{building}-{floor}-{slot}-{bin}-X"), ["MS", "GF"]), "WH-MS-GF")
		for bad in ("", "{building}-{floor}-{slot}", "{floor}-{building}-{slot}-{bin}", "{building}{floor}-{slot}-{bin}", "{building}/{floor}-{slot}-{bin}", "{building}-{floor}-{slot}-{bin}-{bin}"):  # fmt: skip
			self.assertRaises(frappe.ValidationError, v, bad)

	def test_example_on_profile(self):
		self.assertEqual(frappe.db.get_value("Stock Profile", self.p, "series_example"), "MS-GF-A01-L2")

	# -------------------------------------------------------- auto create
	def test_create_and_skip(self):
		frappe.set_user(MANAGER)
		got = locations.suggest(self.p, "A-H, X, Y, Z", 1, 4)
		self.assertEqual((len(got), got[0]), (11, {"code": "A01", "bins": ["L1", "L2", "L3", "L4"]}))
		p = locations.preview(self.p, spec())
		self.assertEqual((p["new"], p["existing"]), ({"Building": 1, "Floor": 1, "Slot": 2, "Bin": 6}, 0))
		self.assertEqual(self.create()["count"], 10)
		d = frappe.get_doc(SL, "MS-GF-A01-L2")
		self.assertEqual((d.building, d.floor, d.slot, d.bin, d.is_group), ("MS", "Ground Floor", "A01", "L2", 0))
		self.assertEqual(frappe.db.get_value(SL, "MS", "building"), "MS")
		r = self.create(slots=(("A02", 5), ("B01", 1)))
		self.assertEqual((r["count"], r["skipped"]), (4, 6))
		self.assertRaises(frappe.ValidationError, self.create)
		self.assertTree()

	def assertTree(self):
		rows = frappe.get_all(SL, fields=["name", "lft", "rgt", "parent_storage_location as p"], order_by="lft")
		by = {d.name: d for d in rows}
		self.assertEqual(sorted(v for d in rows for v in (d.lft, d.rgt)), list(range(1, 2 * len(rows) + 1)))
		for d in rows:
			if d.p:
				self.assertTrue(by[d.p].lft < d.lft < d.rgt < by[d.p].rgt)

	def test_bad_requests(self):
		for kw in ({"slots": (("A 1", 1),)}, {"slots": (("A01", 1), ("a01", 1))}, {"slots": ()}, {"building": ""}, {"slots": (("A01", 31),)}, {"pattern": "{bin}"}):  # fmt: skip
			self.assertRaises(frappe.ValidationError, self.create, **kw)
		self.assertEqual(frappe.db.count(SL), 0)

	def test_undo(self):
		first = self.create(slots=(("A01", 2),))
		second = self.create(slots=(("A01", 3), ("B01", 1)))
		# the first step still has a bin of the second one inside
		r = locations.undo(self.p, first["log"])
		self.assertEqual((r["deleted"], r["kept"]), (2, ["MS", "MS-GF", "MS-GF-A01"]))
		self.assertEqual(locations.undo(self.p, second["log"])["kept"], [])
		self.assertRaises(frappe.ValidationError, locations.undo, self.p, second["log"])
		self.assertEqual(locations.undo(self.p, first["log"])["kept"], [])
		self.assertEqual(frappe.db.count(SL), 0)

	# -------------------------------------------------------- codes
	def test_change_series_and_code(self):
		self.create(allowed_in=[{"company": A}])
		todo = frappe.get_doc({"doctype": "ToDo", "description": "x", "reference_type": SL, "reference_name": "MS-GF-A02-L3"}).insert()
		other = frappe.get_doc({"doctype": "ToDo", "description": "x", "reference_type": "Company", "reference_name": A}).insert()
		r = locations.preview_codes(self.p, "MS", pattern="WH.{building}.{floor}.{slot}.{bin}")
		self.assertEqual((r["count"], r["changes"][-1][1]), (10, "WH.MS.GF.A02.L3"))
		self.assertTrue(frappe.db.exists(SL, "MS-GF-A02-L3"))
		locations.change_codes(self.p, "MS", pattern="WH.{building}.{floor}.{slot}.{bin}")
		d = frappe.get_doc(SL, "WH.MS.GF.A02.L3")
		self.assertEqual((d.building, d.parent_storage_location), ("WH.MS", "WH.MS.GF.A02"))
		self.assertEqual((d.old_parent, frappe.db.get_value("ToDo", todo.name, "reference_name")), ("WH.MS.GF.A02", d.name))
		self.assertEqual(frappe.db.get_value("ToDo", other.name, "reference_name"), A)
		self.assertEqual([r.company for r in frappe.get_doc(SL, "WH.MS").allowed_in], [A])
		self.assertFalse(frappe.db.exists(SL, {"name": ["like", "MS-%"]}))
		d.remarks = "still saves"
		d.save()
		# more slots follow the series of the building, not the one of the profile
		self.create(slots=(("B01", 1),))
		self.assertTrue(frappe.db.exists(SL, "WH.MS.GF.B01.L1"))
		self.assertRaises(frappe.ValidationError, locations.change_codes, self.p, "WH.MS.GF.A01", "A02")
		locations.change_codes(self.p, "WH.MS.GF.A01", "C09")
		self.assertTrue(frappe.db.exists(SL, "WH.MS.GF.C09.L1"))
		self.assertEqual(frappe.db.get_value(SL, "WH.MS.GF.C09.L1", ["slot", "bin"]), ("C09", "L1"))
		self.assertRaises(frappe.ValidationError, locations.change_codes, self.p, "WH.MS.GF.C09", None, "{building}-{floor}-{slot}-{bin}")
		self.assertTree()

	def test_form_cannot_change_codes(self):
		self.create()
		for field, value in (("code", "ZZ"), ("level", "Slot"), ("parent_storage_location", "MS-GF-A02")):
			d = frappe.get_doc(SL, "MS-GF-A01-L1")
			d.set(field, value)
			self.assertRaises(frappe.ValidationError, d.save)

	def test_rename_label_updates_path(self):
		self.create()
		locations.save(self.p, json.dumps({"name": "MS-GF", "location_name": "Basement"}))
		self.assertEqual(frappe.db.get_value(SL, "MS-GF-A01-L1", "floor"), "Basement")

	def test_levels(self):
		self.create()
		add = lambda **d: locations.save(self.p, json.dumps(d))  # noqa: E731
		self.assertEqual(add(level="Bin", parent="MS-GF-A01", code="l9"), "MS-GF-A01-L9")
		for bad in ({"level": "Bin", "parent": "MS-GF"}, {"level": "Slot", "parent": "MS"}, {"level": "Floor"}):
			self.assertRaises((frappe.ValidationError, frappe.PermissionError), add, code="Q", **bad)

	# -------------------------------------------------------- who may do what
	def test_access_levels(self):
		self.create()
		calls = {
			"Auto Create Locations": lambda: locations.create(self.p, spec(floor="F1")),
			"Add and Edit Locations": lambda: locations.set_values(self.p, '["MS-GF-A01"]', "status", "Blocked"),
			"Change Location Codes": lambda: locations.change_codes(self.p, "MS-GF-A02", "Z02"),
			"Delete Locations": lambda: locations.delete(self.p, '["MS-GF-A01"]'),
			"Print Labels": lambda: locations.labels(self.p, '["MS-GF"]'),
			"View Locations": lambda: locations.list_locations(self.p),
		}
		mine = {f for f in FEATURES if f in ("Print Labels", "View Locations") or f in list(FEATURES)[1:5]}
		self.assertEqual(set(calls), mine)
		for user, may in ((VIEWER, {"View Locations"}), (KEEPER, {"View Locations", "Print Labels"}), (MANAGER, mine)):
			frappe.set_user(user)
			for feature, fn in calls.items():
				if feature in may:
					fn()
				else:
					self.assertRaises(frappe.PermissionError, fn)

	def test_switch_and_exceptions(self):
		self.create()
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.append("exceptions", {"user": VIEWER, "feature": "Print Labels", "rule": "Allow"})
		doc.append("exceptions", {"user": MANAGER, "feature": "Delete Locations", "rule": "Deny"})
		doc.save()
		frappe.set_user(VIEWER)
		locations.labels(self.p, '["MS"]')
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.PermissionError, locations.delete, self.p, '["MS"]')
		frappe.set_user("Administrator")
		doc.reload()
		next(d for d in doc.features if d.feature == "Print Labels").enabled = 0
		doc.save()
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, locations.labels, self.p, '["MS"]')

	def test_not_a_member(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Stock Profile", self.p)
		doc.users = doc.users[:1]
		doc.save()
		frappe.set_user(VIEWER)
		self.assertRaises(frappe.PermissionError, locations.list_locations, self.p)
		self.assertRaises(frappe.PermissionError, api.setup_boot, self.p)
		self.assertRaises(frappe.PermissionError, locations.list_locations, "nothing")

	def test_companies_and_warehouses(self):
		two = self.profile("SA Two", B)
		self.create()
		self.create(building="ONE", allowed_in=[{"company": A, "warehouse": self.wh}])
		names = lambda p, **kw: {d.building for d in locations.list_locations(p, **kw)}  # noqa: E731
		self.assertEqual(names(self.p), {"MS", "ONE"})
		self.assertEqual(names(self.p, warehouse=self.shop), {"MS"})
		self.assertEqual(names(two), {"MS"})
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.PermissionError, names, two, company=A)
		self.assertRaises(frappe.PermissionError, locations.delete, two, '["ONE-GF"]')
		self.assertRaises(frappe.ValidationError, locations.create, two, spec(building="ONE", floor="F2"))
		self.assertRaises(frappe.PermissionError, locations.create, two, spec(building="TWO", allowed_in=[{"company": A}]))
		# a building of both companies: one profile cannot drop the row of the other
		locations.create(self.p, spec(building="BOTH", allowed_in=[{"company": A}]))
		frappe.set_user("Administrator")
		d = frappe.get_doc(SL, "BOTH")
		d.append("allowed_in", {"company": B})
		d.save()
		frappe.set_user(MANAGER)
		locations.save(two, json.dumps({"name": "BOTH", "allowed_in": [{"company": B}]}))
		self.assertEqual({r.company for r in frappe.get_doc(SL, "BOTH").allowed_in}, {A, B})

	def test_delete_keeps_used(self):
		self.create()
		frappe.get_doc({"doctype": "ToDo", "description": "x", "reference_type": SL, "reference_name": "MS-GF-A01-L1"}).insert()
		r = locations.delete(self.p, '["MS-GF"]')
		self.assertIn("MS-GF-A02", {d for d in json.loads(frappe.get_last_doc("Storage Location Log", {"action": "Delete"}).details)})
		self.assertEqual(frappe.db.count(SL), 10 - r["deleted"])
		self.assertTree()

	def test_labels(self):
		self.create()
		rows = locations.labels(self.p, '["MS-GF-A01-L1"]')
		self.assertEqual(rows[0].building_name, "Main Store")
		self.assertTrue(rows[0].qr["path"].startswith("M"))
		self.assertNotIn("qr", locations.labels(self.p, '["MS-GF-A01-L1"]', "Barcode (Code 128)")[0])

	def test_boot_and_look(self):
		frappe.set_user(KEEPER)
		boot = api.get_boot()
		self.assertEqual((boot["profile"]["level"], boot["can"]["Print Labels"], boot["can"]["Delete Locations"]), ("Storekeeper", True, False))
		self.assertEqual(account.save_look(self.p, '{"theme": "Ocean Blue"}')["theme"], "Ocean Blue")
		self.assertEqual(account.save_look(self.p, "{}", 1)["theme"], "Default")
		account.guide("user", self.p)

	def test_theme_names(self):
		js = Path(frappe.get_app_path("stockawesome", "public", "js", "stock", "themes.js")).read_text()
		self.assertEqual(re.findall(r'^\t"([^"]+)": \{ p:', js, re.M), account.options()["theme"])
