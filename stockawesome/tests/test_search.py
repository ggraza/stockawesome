"""Any word, in any order, as any part of any field."""

import json

import frappe

from stockawesome import audit, live, mapping, picking, search
from stockawesome.tests import test_audit as base
from stockawesome.tests.test_audit import L1, L2, M1
from stockawesome.tests.test_locations import make

NAME = "786 TRADER AP"


class TestSearch(base.TestAudit):
	def supplier(self, txt):
		return [d["value"] for d in search.choose(self.p, "Supplier", txt)]

	def test_supplier(self):
		make("Supplier", NAME, supplier_name=NAME, supplier_type="Company", tax_id="4420111-7")
		make("Supplier", "SA Other 100%", supplier_name="SA Other 100%", supplier_type="Company")
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "Zubair", "phone_nos": [{"phone": "+92 300-7654321", "is_primary_mobile_no": 1}], "links": [{"link_doctype": "Supplier", "link_name": NAME}]}).insert()
		for txt in ("trad 7 P", "ap 786", "TRADER", "ader 86", "4420111", "44201117", "4420111-7 trad", "7654321", "03007654321", "0300-7654321", "+923007654321", "923007654321", "zubair", "zub 786 7654"):
			self.assertIn(NAME, self.supplier(txt), txt)
		for txt in ("trad 7 X9", "zubair other", "03007654322"):
			self.assertNotIn(NAME, self.supplier(txt), txt)
		self.assertEqual(self.supplier("100% sa"), ["SA Other 100%"])
		self.assertEqual(self.supplier("%"), ["SA Other 100%"])  # not a wildcard
		row = next(d for d in search.choose(self.p, "Supplier", "786 trad") if d["value"] == NAME)
		self.assertIn("7654321", row["description"])
		self.assertIn("4420111-7", row["description"])
		contact.delete()
		frappe.db.set_value("Supplier", NAME, "disabled", 1)
		self.assertNotIn(NAME, self.supplier("786 trader"))

	def test_items_and_places(self):
		find = lambda txt, **kw: mapping.search_items(self.p, txt, **kw)  # noqa: E731
		self.assertEqual([d["item_code"] for d in find("plain sa")], ["SA Plain"])
		self.assertEqual([d["item_code"] for d in find("ain AP1 s")], ["SA Plain"])  # barcode and name
		self.assertEqual([d.get("place") for d in find("l2 a01", places=1, warehouse=self.wh)], [L2])
		self.assertEqual([d.get("place") for d in find("ground store a02 l1", places=1, warehouse=self.wh)], [M1])
		self.assertEqual([d["value"] for d in search.choose(self.p, "Storage Location", "L1 main A01", self.wh)], [L1])
		self.assertEqual([d["value"] for d in search.choose(self.p, "Item Group", "group item all")][:1], ["All Item Groups"])
		self.assertRaises(frappe.ValidationError, search.choose, self.p, "User", "a")
		link = search.location_link("Storage Location", "l1 a01 main", "name", 0, 20, {"disabled": 0})
		self.assertIn(L1, [d[0] for d in link])

	def test_lists(self):
		self.entry(10, to=self.wh)
		self.put(4, L1)
		show = lambda txt: [d["storage_location"] for d in mapping.list_rows(self.p, self.wh, json.dumps({"txt": txt}))["rows"]]  # noqa: E731
		self.assertEqual((show("l1 plain a01"), show("l1 plain a02"), show("ground sap1")), ([L1], [], [L1]))
		self.assertEqual(mapping.put_away_list(self.p, self.wh, "ain sa")["total"], 1)
		floor = frappe.db.get_value("Storage Location", {"level": "Floor", "building": "MS", "location_name": "Ground Floor"})
		self.assertEqual(list(live.find(self.p, self.wh, floor, "plain sa")["bins"]), [L1])
		self.assertEqual(list(live.find(self.p, self.wh, floor, "l2 a01")["bins"]), [L2])
		name = audit.start(self.p, self.wh, remarks="year end count")
		self.assertEqual([d["name"] for d in audit.list_audits(self.p, txt="count year")["rows"]], [name])
		self.assertEqual(audit.list_audits(self.p, txt="count month")["rows"], [])
		self.assertEqual(picking.documents(self.p, self.wh, "nothing like this"), [])


# only the tests of this file, not those of the base classes again
for _name in [n for c in base.TestAudit.__mro__ for n in vars(c) if n.startswith("test_") and n not in vars(TestSearch)]:
	setattr(TestSearch, _name, None)
