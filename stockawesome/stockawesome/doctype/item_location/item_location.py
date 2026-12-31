import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from stockawesome import ledger, live


class ItemLocation(Document):
	def validate(self):
		if self.is_new():
			self.validate_item_and_place()
		if flt(self.max_qty) and flt(self.min_qty) > flt(self.max_qty):
			frappe.throw(_("Min Qty cannot be more than Max Qty."))
		others = {"item_code": self.item_code, "warehouse": self.warehouse, "name": ["!=", self.name], "disabled": 0}
		if self.disabled:
			if flt(self.bin_qty):
				frappe.throw(_("{0} still has stock of {1}. Move it first.").format(self.storage_location, self.item_code))
			self.is_primary = 0
		elif not self.is_primary and not frappe.db.exists("Item Location", {**others, "is_primary": 1}):
			# an item has a primary bin as soon as it has one bin
			self.is_primary = 1
		set_path(self)

	def validate_item_and_place(self):
		item = frappe.db.get_value("Item", self.item_code, ["is_stock_item", "has_variants", "disabled"], as_dict=True)
		if not item or not item.is_stock_item or item.has_variants or item.disabled:
			frappe.throw(_("{0} is not an active stock item.").format(self.item_code))
		wh = frappe.db.get_value("Warehouse", self.warehouse, ["company", "is_group"], as_dict=True)
		if not wh or wh.is_group:
			frappe.throw(_("Choose a warehouse that is not a group."))
		self.company = wh.company
		place = frappe.db.get_value("Storage Location", self.storage_location, ["level", "disabled"], as_dict=True)
		if not place or place.disabled:
			frappe.throw(_("Location {0} is disabled.").format(self.storage_location))
		if place.level != "Bin" and (
			place.level != "Slot" or frappe.db.exists("Storage Location", {"parent_storage_location": self.storage_location})
		):
			frappe.throw(_("{0} is not a bin. Choose a bin, or a slot that has no bins.").format(self.storage_location))
		if frappe.db.exists(
			"Item Location",
			{"item_code": self.item_code, "warehouse": self.warehouse, "storage_location": self.storage_location},
		):
			frappe.throw(_("{0} has the location {1} already.").format(self.item_code, self.storage_location))
		self.bin_qty = 0

	def on_update(self):
		live.tell(self.storage_location)
		if self.is_primary:
			frappe.db.set_value(
				"Item Location",
				{"item_code": self.item_code, "warehouse": self.warehouse, "name": ["!=", self.name], "is_primary": 1},
				"is_primary",
				0,
			)
		elif self.has_value_changed("is_primary") or self.has_value_changed("disabled"):
			self.pass_on_primary()

	def after_insert(self):
		# the ledger starts with the first location: what is in the warehouse now is Unassigned
		if not frappe.db.exists("Location Stock Total", {"item_code": self.item_code, "warehouse": self.warehouse}):
			ledger.work_in(self.item_code, self.warehouse)

	def on_trash(self):
		if flt(self.bin_qty):
			frappe.throw(_("{0} still has stock of {1}. Move it first.").format(self.storage_location, self.item_code))

	def after_delete(self):
		live.tell(self.storage_location)
		self.pass_on_primary()
		if not frappe.db.exists("Item Location", {"item_code": self.item_code, "warehouse": self.warehouse}):
			frappe.db.delete("Location Stock Total", {"item_code": self.item_code, "warehouse": self.warehouse})

	def pass_on_primary(self):
		rows = ledger.bins(self.item_code, self.warehouse)
		rows = [d for d in rows if not d.disabled]
		if rows and not any(d.is_primary for d in rows):
			frappe.db.set_value("Item Location", rows[0].name, "is_primary", 1)


def set_path(doc):
	doc.update(
		frappe.db.get_value("Storage Location", doc.storage_location, ["building", "floor", "slot", "bin"], as_dict=True)
	)


def update_paths(building):
	"""After names or codes of locations changed."""
	frappe.db.sql(
		"""update `tabItem Location` il join `tabStorage Location` sl on sl.name = il.storage_location
		set il.building = sl.building, il.floor = sl.floor, il.slot = sl.slot, il.bin = sl.bin
		where sl.building = %s""",
		building,
	)
