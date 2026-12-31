import frappe
from frappe.model.document import Document
from frappe.utils import cint


class StockAwesomeSettings(Document):
	def validate(self):
		self.logo_width = min(max(cint(self.logo_width) or 32, 16), 160)

	def on_update(self):
		# the name and logo are part of what each session has loaded
		frappe.clear_cache()
