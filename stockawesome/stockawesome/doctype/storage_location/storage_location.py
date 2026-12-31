import frappe
from frappe import _
from frappe.utils.nestedset import NestedSet

from stockawesome import live
from stockawesome.series import DEFAULT, LEVELS, clean_code, location_id, validate_pattern
from stockawesome.stockawesome.doctype.item_location.item_location import update_paths


class StorageLocation(NestedSet):
	nsm_parent_field = "parent_storage_location"

	def autoname(self):
		self.code = clean_code(self.code, self.level)
		path = self.parents()
		if self.level == "Building":
			self.code_pattern = validate_pattern(self.code_pattern or DEFAULT)
		pattern = path[0].code_pattern if path else self.code_pattern
		self.name = location_id(pattern, [d.code for d in path] + [self.code])

	def parents(self):
		"""From the building down to the parent."""
		if self.level not in LEVELS:
			frappe.throw(_("Choose the level."))
		if self.level == "Building":
			if self.parent_storage_location:
				frappe.throw(_("A building has no parent."))
			return []
		above = LEVELS[LEVELS.index(self.level) - 1]
		path, name = [], self.parent_storage_location
		while name:
			d = frappe.db.get_value(
				"Storage Location",
				name,
				["name", "level", "code", "location_name", "code_pattern", "parent_storage_location"],
				as_dict=True,
			)
			if not d:
				break
			path.insert(0, d)
			name = d.parent_storage_location
		if not path or path[-1].level != above:
			frappe.throw(_("A {0} must be inside a {1}.").format(_(self.level), _(above)))
		return path

	def validate(self):
		if not self.is_new():
			for field in ("code", "level", "parent_storage_location", "code_pattern"):
				if self.has_value_changed(field) and not self.flags.recoding:
					frappe.throw(_("{0} cannot be changed here. Use Change Codes on the screen.").format(_(self.meta.get_label(field))))
		self.location_name = (self.location_name or "").strip() or self.code
		self.is_group = int(self.level != "Bin")
		if self.is_new() and self.flags.skip_tree:
			# otherwise the next save would take it for a move in the tree
			self.old_parent = self.parent_storage_location
		names = [d.location_name for d in self.parents()] + [self.location_name]
		names += [None] * (4 - len(names))
		if self.level != "Building":
			self.building = self.parents()[0].name
		self.floor, self.slot, self.bin = names[1:]
		if self.level != "Building":
			self.allowed_in = []
			self.code_pattern = None
		for d in self.allowed_in:
			if d.warehouse and frappe.db.get_value("Warehouse", d.warehouse, "company") != d.company:
				frappe.throw(_("Row {0}: warehouse {1} does not belong to {2}.").format(d.idx, d.warehouse, d.company))

	def after_insert(self):
		super().after_insert()
		if self.level == "Building":
			# a link to itself: only possible once it is there
			self.db_set("building", self.name, update_modified=False)

	def on_trash(self):
		if self.flags.skip_tree:
			self.validate_if_child_exists()
		else:
			super().on_trash()

	def on_update(self):
		live.tell(self.name)
		if not self.flags.skip_tree:
			super().on_update()
		before = self.get_doc_before_save()
		if before and before.location_name != self.location_name and self.level in ("Floor", "Slot"):
			# the path below shows this name
			frappe.db.set_value(
				"Storage Location", {"lft": [">", self.lft], "rgt": ["<", self.rgt]}, self.level.lower(), self.location_name
			)
		if before and before.location_name != self.location_name:
			update_paths(self.building)
