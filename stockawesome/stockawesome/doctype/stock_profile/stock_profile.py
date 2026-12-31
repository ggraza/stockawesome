import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from stockawesome import ledger, series
from stockawesome.profile import FEATURES, default_features


class StockProfile(Document):
	def validate(self):
		self.validate_companies()
		self.validate_warehouses()
		self.validate_users()
		self.set_features()
		self.validate_series()
		self.validate_ledger()
		self.validate_live()
		self.validate_audits()

	def on_update(self):
		ledger.clear_settings()
		if self.use_location_ledger:
			frappe.enqueue("stockawesome.ledger.sync_all", queue="long", enqueue_after_commit=True, deduplicate=True, job_id="stockawesome_sync")

	def on_trash(self):
		ledger.clear_settings()

	def validate_live(self):
		if not 0 < flt(self.low_until) < flt(self.mid_until) < flt(self.high_until) <= 100:
			frappe.throw(_("Live View: Low, Mid and High must rise, and be between 0 and 100."))
		self.tv_seconds = max(cint(self.tv_seconds) or 20, 5)
		for field, days in (("cycle_a", 30), ("cycle_b", 90), ("cycle_c", 180)):
			self.set(field, cint(self.get(field)) or days)

	def validate_audits(self):
		"""An open audit must not disappear with its screen."""
		before = self.get_doc_before_save()
		for field, table in (("audit_form", 1), ("audit_bins", 0)):
			if not before or self.get(field) or not before.get(field) or not frappe.get_meta("Stock Audit").has_field("sa_table"):
				continue
			name = frappe.db.get_value("Stock Audit", {"sa_profile": self.name, "sa_status": "Counting", "sa_table": table, "docstatus": 0})
			if name:
				frappe.throw(_("{0} cannot be switched off yet: audit {1} is still being counted. Submit or delete it first.").format(_(self.meta.get_label(field)), name))

	def validate_ledger(self):
		"""A sale knows its warehouse, not a Stock Profile: the settings must be the same for a warehouse."""
		if self.disabled:
			return
		mine = None
		fields = ["use_location_ledger", "allow_batch_serial", "incoming_to"]
		for other in frappe.get_all("Stock Profile", {"disabled": 0, "name": ["!=", self.name]}, ["name", *fields]):
			different = [f for f in fields if (self.get(f) or 0) != (other[f] or 0)]
			if not self.use_location_ledger and not other.use_location_ledger:
				different = []
			if not different:
				continue
			mine = mine or set(ledger.profile_warehouses(self))
			both = mine & set(ledger.profile_warehouses(frappe.get_doc("Stock Profile", other.name)))
			if both:
				frappe.throw(
					_("Stock Profile {0} has the same warehouse {1}, but another setting for: {2}. Use the same setting in both.").format(
						other.name, sorted(both)[0], ", ".join(_(self.meta.get_label(f)) for f in different)
					)
				)

	def validate_companies(self):
		if not self.companies:
			self.append("companies", {"company": self.company})
		companies = [d.company for d in self.companies]
		if len(companies) != len(set(companies)):
			frappe.throw(_("A company is listed twice in Allowed Companies."))
		if self.company not in companies:
			frappe.throw(_("Default Company {0} must also be in Allowed Companies.").format(self.company))

	def validate_warehouses(self):
		companies = {d.company for d in self.companies}
		default_for = set()
		for d in self.warehouses:
			wh = frappe.db.get_value("Warehouse", d.warehouse, ["company", "is_group"], as_dict=True)
			d.company = wh.company
			if d.company not in companies:
				frappe.throw(
					_("Row {0}: warehouse {1} belongs to {2}, which is not an allowed company.").format(d.idx, d.warehouse, d.company)
				)
			if d.is_default:
				if wh.is_group:
					frappe.throw(_("Row {0}: a group warehouse cannot be the default.").format(d.idx))
				if d.company in default_for:
					frappe.throw(_("Only one default warehouse is allowed for {0}.").format(d.company))
				default_for.add(d.company)

	def validate_users(self):
		users = [d.user for d in self.users]
		if len(users) != len(set(users)):
			frappe.throw(_("A user is listed twice."))
		for d in self.users:
			other = d.is_default and frappe.db.get_value(
				"Stock Profile User", {"user": d.user, "is_default": 1, "parent": ["!=", self.name]}, "parent"
			)
			if other:
				frappe.throw(_("{0} is already the default profile of {1}.").format(other, d.user))
		seen = set()
		for d in self.exceptions:
			if d.user not in users:
				frappe.throw(_("Exceptions, row {0}: add {1} under Users first.").format(d.idx, d.user))
			if (d.user, d.feature) in seen:
				frappe.throw(_("Exceptions, row {0}: this user and feature are listed twice.").format(d.idx))
			seen.add((d.user, d.feature))

	def set_features(self):
		"""Always the full list, in one order: a row that is missing gets its defaults."""
		have = {d.feature: d for d in self.features if d.feature in FEATURES}
		rows = [have.get(row["feature"]) or row for row in default_features()]
		self.set("features", rows)
		for i, d in enumerate(self.features, 1):
			d.idx = i

	def validate_series(self):
		self.code_pattern = series.validate_pattern(self.code_pattern or series.DEFAULT)
		self.bin_prefix = series.clean_code(self.bin_prefix, "Bin Prefix") if (self.bin_prefix or "").strip() else ""
		self.default_bins = min(max(cint(self.default_bins) or 3, 1), series.MAX_BINS)
		self.default_positions = min(cint(self.default_positions), 99)
		slots = series.expand_slots(self.default_slots, self.default_positions, cint(self.slot_digits) or 2) or ["A01"]
		self.series_example = series.location_id(self.code_pattern, ["MS", "GF", slots[0], f"{self.bin_prefix}2"])
