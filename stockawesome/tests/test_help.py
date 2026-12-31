"""Every form has a Help tab with a text."""

import frappe
from frappe.tests import IntegrationTestCase

from stockawesome import help


class TestHelp(IntegrationTestCase):
	def test_every_form(self):
		names = frappe.get_all("DocType", {"module": "StockAwesome", "istable": 0, "custom": 0}, pluck="name")
		self.assertGreater(len(names), 8)
		for name in {*names, "Stock Audit"}:
			fields = frappe.get_meta(name).fields
			self.assertEqual([d.fieldname for d in fields[-2:]], ["sa_help_tab", "sa_help"], name)
			html = help.get(name)
			self.assertIn("<polygon", html, name)
			self.assertEqual(html.count("<li"), len(help.HELP[name]["steps"]), name)
		self.assertEqual(help.get("User"), "")

	def test_rights(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, help.get, "Stock Profile")
		frappe.set_user("Administrator")
