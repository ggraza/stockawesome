"""What the session user may do, according to the Stock Profile."""

import frappe
from frappe import _

LEVELS = ("Viewer", "Counter", "Storekeeper", "Supervisor", "Manager")
# feature: access levels that have it in a new profile
FEATURES = {
	"View Locations": LEVELS,
	"Add and Edit Locations": ("Supervisor", "Manager"),
	"Auto Create Locations": ("Manager",),
	"Change Location Codes": ("Manager",),
	"Delete Locations": ("Manager",),
	"Print Labels": ("Storekeeper", "Supervisor", "Manager"),
	"View Item Locations": LEVELS,
	"Edit Item Locations": ("Storekeeper", "Supervisor", "Manager"),
	"Import Item Locations": ("Supervisor", "Manager"),
	"Move and Put Away": ("Storekeeper", "Supervisor", "Manager"),
	"Count Stock": ("Counter", "Storekeeper", "Supervisor", "Manager"),
	"Start and Submit Audits": ("Supervisor", "Manager"),
	"Reconcile Audits": ("Manager",),
	"See Stock Value": ("Manager",),
	"Live View": LEVELS,
	"Edit Floor Plan": ("Supervisor", "Manager"),
	"Heatmaps": ("Supervisor", "Manager"),
	"TV Mode": LEVELS,
	"See Alerts": ("Storekeeper", "Supervisor", "Manager"),
	"Replenish": ("Storekeeper", "Supervisor", "Manager"),
	"Pick Routes": ("Storekeeper", "Supervisor", "Manager"),
	"Analysis": ("Supervisor", "Manager"),
}


@frappe.whitelist()
def default_features():
	return [
		{"feature": name, "enabled": 1, **{level.lower(): int(level in levels) for level in LEVELS}}
		for name, levels in FEATURES.items()
	]


def user_profiles():
	filters = {"disabled": 0}
	if frappe.session.user != "Administrator":
		mine = frappe.get_all("Stock Profile User", {"user": frappe.session.user}, pluck="parent")
		filters["name"] = ["in", mine or [""]]
	names = frappe.get_all("Stock Profile", filters, pluck="name", order_by="name")
	default = frappe.db.get_value("Stock Profile User", {"user": frappe.session.user, "is_default": 1}, "parent")
	return sorted(names, key=lambda n: n != default)


class Access:
	"""A profile the user may use. Whoever may edit a profile can also use its setup tools (Manager level)."""

	def __init__(self, name):
		user = frappe.session.user
		if not isinstance(name, str) or not frappe.db.exists("Stock Profile", name):
			frappe.throw(_("Stock Profile not found."), frappe.PermissionError)
		self.doc = frappe.get_cached_doc("Stock Profile", name)
		self.row = next((d for d in self.doc.users if d.user == user), None)
		if self.doc.disabled or not (self.row or frappe.has_permission("Stock Profile", "write", self.doc)):
			frappe.throw(
				_("You are not allowed to use Stock Profile {0}.").format(frappe.utils.escape_html(name)),
				frappe.PermissionError,
			)
		self.level = self.row.access_level if self.row else "Manager"
		self.companies = [d.company for d in self.doc.companies] or [self.doc.company]
		self._warehouses = None

	@property
	def warehouses(self):
		"""{company: [warehouse]} of non-group, enabled warehouses."""
		if self._warehouses is None:
			filters = {"company": ["in", self.companies], "is_group": 0, "disabled": 0}
			if self.doc.warehouses:
				filters["name"] = ["in", self._expand("Warehouse", [d.warehouse for d in self.doc.warehouses]) or [""]]
			self._warehouses = {c: [] for c in self.companies}
			for wh in frappe.get_all("Warehouse", filters, ["name", "company"], order_by="name"):
				self._warehouses[wh.company].append(wh.name)
		return self._warehouses

	def default_warehouse(self, company):
		allowed = self.warehouses.get(company) or []
		wanted = next((d.warehouse for d in self.doc.warehouses if d.is_default and d.company == company), None)
		return wanted if wanted in allowed else allowed[0] if len(allowed) == 1 else None

	@staticmethod
	def _expand(doctype, names):
		out = set()
		for name in names:
			pos = frappe.db.get_value(doctype, name, ["lft", "rgt"])
			if pos:
				out.update(frappe.get_all(doctype, {"lft": [">=", pos[0]], "rgt": ["<=", pos[1]]}, pluck="name"))
		return list(out)

	# ------------------------------------------------------------ features
	def can(self, feature):
		row = next((d for d in self.doc.features if d.feature == feature), None)
		if not row or not row.enabled:
			return False
		if self.row:
			for d in self.doc.exceptions:
				if d.user == self.row.user and d.feature == feature:
					return d.rule == "Allow"
		return bool(row.get(self.level.lower()))

	def require(self, feature):
		if not self.can(feature):
			frappe.throw(
				_("Your Stock Profile does not allow: {0}").format(_(feature)), frappe.PermissionError, title=_("Not allowed")
			)

	def require_ledger(self):
		if not self.doc.use_location_ledger:
			frappe.throw(_("The Location Ledger is switched off in this Stock Profile."), title=_("Not allowed"))

	def require_warehouse(self, warehouse):
		if not warehouse:
			frappe.throw(_("Choose a warehouse."))
		if not any(warehouse in names for names in self.warehouses.values()):
			frappe.throw(_("Warehouse {0} is not in your Stock Profile.").format(warehouse), frappe.PermissionError)

	# ------------------------------------------------------------ buildings
	def buildings(self, company=None, warehouse=None):
		"""Buildings that a company and warehouse of this profile can use. No Allowed In = everybody."""
		if company and company not in self.companies:
			frappe.throw(_("Company {0} is not in your Stock Profile.").format(company), frappe.PermissionError)
		if warehouse and not any(warehouse in w for w in self.warehouses.values()):
			frappe.throw(_("Warehouse {0} is not in your Stock Profile.").format(warehouse), frappe.PermissionError)
		if warehouse:
			company = frappe.get_cached_value("Warehouse", warehouse, "company")
		companies = [company] if company else self.companies
		rules = {}
		for d in frappe.get_all(
			"Storage Location Access", {"parenttype": "Storage Location"}, ["parent", "company", "warehouse"]
		):
			rules.setdefault(d.parent, []).append(d)

		def fits(d):
			if d.company not in companies:
				return False
			if not d.warehouse:
				return True
			allowed = self._expand("Warehouse", [d.warehouse])
			return any(w in allowed for w in ([warehouse] if warehouse else self.warehouses[d.company]))

		names = frappe.get_all("Storage Location", {"level": "Building"}, pluck="name", order_by="lft")
		return [n for n in names if n not in rules or any(fits(d) for d in rules[n])]

	def check_locations(self, names, warehouse=None):
		"""Every location must be in a building this profile (and this warehouse) can use."""
		names = set(names)
		found = frappe.get_all("Storage Location", {"name": ["in", list(names) or [""]]}, ["name", "building"])
		visible = set(self.buildings(warehouse=warehouse))
		if len(found) != len(names) or any(d.building not in visible for d in found):
			frappe.throw(_("A location was not found, or cannot be used here: {0}").format(
					", ".join(sorted(str(n) for n in names if n not in {d.name for d in found if d.building in visible})[:5])
				), frappe.PermissionError)
