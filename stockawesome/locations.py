"""Storage locations: list, auto create, change codes, labels. Every call checks the Stock Profile."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from stockawesome import series
from stockawesome.bulk_rename import bulk_rename
from stockawesome.profile import Access
from stockawesome.series import LEVELS, location_id
from stockawesome.stockawesome.doctype.item_location.item_location import update_paths
from stockawesome.tree import renumber

SL = "Storage Location"
FIELDS = [
	"name", "location_name", "code", "level", "parent_storage_location as parent", "building", "floor", "slot", "bin",
	"location_type", "status", "sequence", "capacity", "disabled", "remarks", "lft", "rgt",
]  # fmt: skip


# ---------------------------------------------------------------- read
@frappe.whitelist()
def list_locations(profile, company=None, warehouse=None):
	access = Access(profile)
	access.require("View Locations")
	buildings = access.buildings(company, warehouse)
	rows = frappe.get_all(SL, {"building": ["in", buildings or [""]]}, FIELDS, order_by="lft")
	allowed = {}
	for d in frappe.get_all(
		"Storage Location Access", {"parent": ["in", buildings or [""]]}, ["parent", "company", "warehouse"], order_by="idx"
	):
		allowed.setdefault(d.parent, []).append({"company": d.company, "warehouse": d.warehouse})
	patterns = dict(frappe.get_all(SL, {"level": "Building"}, ["name", "code_pattern"], as_list=True))
	for d in rows:
		if d.level == "Building":
			d.allowed_in = allowed.get(d.name, [])
			d.code_pattern = patterns[d.name]
	return rows


@frappe.whitelist()
def dashboard(profile):
	access = Access(profile)
	access.require("View Locations")
	rows = frappe.get_all(SL, {"building": ["in", access.buildings() or [""]]}, ["level", "status", "disabled"])
	logs = frappe.get_all(
		"Storage Location Log",
		{"stock_profile": access.doc.name},
		["name", "action", "building", "count", "user", "creation", "undone"],
		order_by="creation desc",
		limit=10,
	)
	for d in logs:
		d.user = frappe.get_cached_value("User", d.user, "full_name") or d.user
	return {
		"items": _item_tiles(access),
		"audits": _open_audits(access),
		"levels": {level: sum(d.level == level for d in rows) for level in LEVELS},
		"blocked": sum(d.level == "Bin" and d.status != "Active" for d in rows),
		"disabled": sum(bool(d.disabled) for d in rows),
		"logs": logs,
	}


def _open_audits(access):
	if not (access.can("Count Stock") or access.can("Start and Submit Audits")) or not frappe.db.exists("DocType", "Stock Audit"):
		return None
	warehouses = [w for names in access.warehouses.values() for w in names] or [""]
	return frappe.db.count(
		"Stock Audit", {"set_warehouse": ["in", warehouses], "sa_status": ["in", ["Counting", "To Reconcile", "Reconciliation Draft"]]}
	)


def _item_tiles(access):
	if not access.can("View Item Locations"):
		return None
	warehouses = [w for names in access.warehouses.values() for w in names] or [""]
	rows = frappe.get_all(
		"Item Location", {"warehouse": ["in", warehouses], "disabled": 0}, ["item_code", "warehouse", "min_qty", "bin_qty"]
	)
	return {
		"items": len({(d.item_code, d.warehouse) for d in rows}),
		"below_min": sum(d.min_qty > 0 and d.bin_qty < d.min_qty for d in rows) if access.doc.use_location_ledger else None,
	}


@frappe.whitelist()
def get_children(doctype=None, parent=None, is_root=False, **kwargs):
	"""Standard tree of the desk; the normal role permissions apply there."""
	parent = "" if is_root or cint(is_root) or not parent or parent == _("All Storage Locations") else parent
	return frappe.get_list(
		SL,
		{"parent_storage_location": parent or ["in", ["", None]]},
		["name as value", "is_group as expandable", "location_name as title"],
		order_by="lft",
		limit=0,
	)


# ---------------------------------------------------------------- auto create
def _text(value, what):
	value = str(value or "").strip()
	if not value or len(value) > 100:
		frappe.throw(_("Enter the {0} (up to 100 letters).").format(_(what)))
	return value


@frappe.whitelist()
def suggest(profile, slots, positions=0, bins=3, digits=2, prefix="L"):
	"""The slots and bins for the preview, where the user can still change every one of them."""
	access = Access(profile)
	access.require("Auto Create Locations")
	digits, bins = min(max(cint(digits), 1), 3), cint(bins)
	if not 1 <= bins <= series.MAX_BINS:
		frappe.throw(_("Bins per slot: 1 to {0}.").format(series.MAX_BINS))
	prefix = series.clean_code(prefix, "Bin Prefix") if (prefix or "").strip() else ""
	codes = series.expand_slots(slots, min(cint(positions), 99), digits)
	if not codes:
		frappe.throw(_("Enter at least one slot."))
	return [{"code": c, "bins": [f"{prefix}{i}" for i in range(1, bins + 1)]} for c in codes]


def _plan(access, spec):
	"""Every location of the request, parents first, with what the site has already."""
	spec = frappe._dict(frappe.parse_json(spec) or {})
	building = series.clean_code(spec.building_code, "Building")
	floor = series.clean_code(spec.floor_code, "Floor")
	pattern = series.validate_pattern(spec.pattern or access.doc.code_pattern)
	slots = spec.slots or []
	if not isinstance(slots, list) or not slots:
		frappe.throw(_("Enter at least one slot."))
	if len(slots) > series.MAX_SLOTS:
		frappe.throw(_("At most {0} slots at a time.").format(series.MAX_SLOTS))
	kind = spec.location_type if spec.location_type in ("Rack", "Floor Area") else "Rack"

	# a building keeps its own series
	found = frappe.db.get_value(
		SL, {"level": "Building", "code": building}, ["name", "code_pattern", "location_name"], as_dict=True
	)
	if found:
		if found.name not in access.buildings():
			frappe.throw(_("Building code {0} is used by a building that is not in your Stock Profile.").format(building))
		pattern = found.code_pattern

	rows = []

	def add(level, codes, name, sequence):
		rows.append(
			frappe._dict(
				name=location_id(pattern, codes), level=level, code=codes[-1], location_name=name, sequence=sequence,
				parent=location_id(pattern, codes[:-1]) if len(codes) > 1 else None, location_type=kind,
			)
		)  # fmt: skip

	add("Building", [building], found.location_name if found else _text(spec.building_name, "Building"), 0)
	add("Floor", [building, floor], _text(spec.floor_name, "Floor"), 0)
	for i, slot in enumerate(slots, 1):
		code = series.clean_code(slot.get("code"), "Slot")
		add("Slot", [building, floor, code], code, i)
		bins = slot.get("bins") or []
		if len(bins) > series.MAX_BINS:
			frappe.throw(_("Slot {0}: at most {1} bins.").format(code, series.MAX_BINS))
		for j, b in enumerate(bins, 1):
			b = series.clean_code(b, "Bin")
			add("Bin", [building, floor, code, b], b, j)
	if len(rows) > series.MAX_LOCATIONS:
		frappe.throw(_("At most {0} locations at a time.").format(series.MAX_LOCATIONS))

	names = [d.name for d in rows]
	double = sorted({n for n in names if names.count(n) > 1}) if len(set(names)) != len(names) else []
	if double:
		frappe.throw(_("These locations are listed twice: {0}").format(", ".join(double[:10])))
	if len(max(names, key=len)) > 140:
		frappe.throw(_("The codes are too long."))
	exists = {d.name: d for d in frappe.get_all(SL, {"name": ["in", names]}, ["name", "level", "parent_storage_location"])}
	for d in rows:
		old = exists.get(d.name)
		d.exists = bool(old)
		if old and (old.level != d.level or (old.parent_storage_location or None) != d.parent):
			frappe.throw(_("{0} is already used for something else. Change the code or the series.").format(d.name))
	return pattern, rows


def _check_allowed_in(access, rows):
	out = []
	for d in rows or []:
		company, warehouse = d.get("company"), d.get("warehouse") or None
		if company not in access.companies or (
			warehouse and frappe.db.get_value("Warehouse", warehouse, "company") != company
		):
			frappe.throw(_("Allowed In: this company or warehouse is not in your Stock Profile."), frappe.PermissionError)
		if {"company": company, "warehouse": warehouse} not in out:
			out.append({"company": company, "warehouse": warehouse})
	return out


@frappe.whitelist(methods=["POST"])
def preview(profile, spec):
	access = Access(profile)
	access.require("Auto Create Locations")
	pattern, rows = _plan(access, spec)
	return {
		"pattern": pattern,
		"new": {level: sum(d.level == level and not d.exists for d in rows) for level in LEVELS},
		"existing": sum(d.exists for d in rows),
		"first": next((d.name for d in rows if d.level == "Bin"), rows[-1].name),
		"last": rows[-1].name,
		"exists": [d.name for d in rows if d.exists],
		"building_exists": rows[0].exists,
	}


@frappe.whitelist(methods=["POST"])
def create(profile, spec):
	access = Access(profile)
	access.require("Auto Create Locations")
	spec = frappe.parse_json(spec) or {}
	pattern, rows = _plan(access, spec)
	allowed_in = _check_allowed_in(access, spec.get("allowed_in"))
	new = [d for d in rows if not d.exists]
	if not new:
		frappe.throw(_("All of these locations exist already."))
	log = _log(access, "Create", rows[0].name, len(new), [d.name for d in new])
	for d in new:
		doc = frappe.get_doc(
			{
				"doctype": SL, "level": d.level, "code": d.code, "location_name": d.location_name, "sequence": d.sequence,
				"parent_storage_location": d.parent, "location_type": d.location_type, "log": log,
				**({"code_pattern": pattern, "allowed_in": allowed_in} if d.level == "Building" else {}),
			}
		)  # fmt: skip
		# the Stock Profile decided above
		doc.flags.skip_tree = True
		doc.insert(ignore_permissions=True)
	renumber()
	return {"log": log, "count": len(new), "skipped": len(rows) - len(new), "building": rows[0].name}


def _log(access, action, building, count, details):
	doc = frappe.get_doc(
		{
			"doctype": "Storage Location Log", "action": action, "building": building, "count": count,
			"user": frappe.session.user, "stock_profile": access.doc.name, "details": json.dumps(details, indent=1),
		}
	)  # fmt: skip
	return doc.insert(ignore_permissions=True).name


def _delete(names):
	"""Deletes from the bins up. What is in use, or still has something inside, stays."""
	rows = frappe.get_all(SL, {"name": ["in", names or [""]]}, ["name"], order_by="lft desc")
	deleted, kept = [], []
	for d in rows:
		if frappe.db.exists(SL, {"parent_storage_location": d.name}):
			kept.append(d.name)
			continue
		frappe.db.savepoint("sa_delete")
		try:
			frappe.delete_doc(SL, d.name, ignore_permissions=True, flags={"skip_tree": True})
			deleted.append(d.name)
		except frappe.LinkExistsError:
			frappe.db.rollback(save_point="sa_delete")
			frappe.clear_last_message()
			kept.append(d.name)
	renumber()
	return deleted, kept


@frappe.whitelist(methods=["POST"])
def undo(profile, log):
	"""Takes back one Auto Create, as far as its locations are not used yet."""
	access = Access(profile)
	access.require("Auto Create Locations")
	doc = frappe.get_doc("Storage Location Log", log)
	if doc.stock_profile != access.doc.name or doc.action != "Create" or doc.undone:
		frappe.throw(_("This cannot be undone."))
	names = frappe.get_all(SL, {"log": doc.name}, pluck="name")
	access.check_locations(names)
	deleted, kept = _delete(names)
	if not kept:
		doc.db_set("undone", 1)
	if deleted:
		_log(access, "Undo", doc.building, len(deleted), deleted)
	return {"deleted": len(deleted), "kept": sorted(kept)}


# ---------------------------------------------------------------- one location, or a selection
@frappe.whitelist(methods=["POST"])
def save(profile, location):
	"""Adds a location, or changes name, type, status, order and Allowed In of an existing one."""
	access = Access(profile)
	access.require("Add and Edit Locations")
	data = frappe._dict(frappe.parse_json(location) or {})
	if data.name:
		access.check_locations([data.name])
		doc = frappe.get_doc(SL, data.name)
	else:
		if data.level != "Building":
			access.check_locations([data.parent])
		doc = frappe.get_doc(
			{"doctype": SL, "level": data.level, "code": data.code, "parent_storage_location": data.parent or None,
			"code_pattern": access.doc.code_pattern if data.level == "Building" else None}
		)  # fmt: skip
	for field in ("location_name", "location_type", "status", "sequence", "capacity", "disabled", "remarks"):
		if field in data:
			doc.set(field, data[field])
	if doc.level == "Building" and "allowed_in" in data:
		new = _check_allowed_in(access, data.allowed_in)
		# rows of companies outside this profile are not shown to the user, so keep them
		others = [
			{"company": d.company, "warehouse": d.warehouse} for d in doc.allowed_in if d.company not in access.companies
		]
		if others and not new:
			frappe.throw(_("This building is also limited to other companies. Keep at least one row, or ask a System Manager."))
		doc.set("allowed_in", others + new)
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def set_values(profile, names, field, value):
	access = Access(profile)
	access.require("Add and Edit Locations")
	names = frappe.parse_json(names)
	if field == "disabled":
		value = cint(value)
	elif field == "capacity":
		value = flt(value)
		if value < 0:
			frappe.throw(_("Enter a quantity of 0 or more."))
	elif field not in ("status", "location_type") or value not in frappe.get_meta(SL).get_field(field).options.split("\n"):
		frappe.throw(_("Not a valid choice."))
	access.check_locations(names)
	for name in names:
		doc = frappe.get_doc(SL, name)
		doc.set(field, value)
		doc.save(ignore_permissions=True)
	return len(names)


@frappe.whitelist(methods=["POST"])
def delete(profile, names):
	"""Deletes the chosen locations with everything inside them, as far as they are not used."""
	access = Access(profile)
	access.require("Delete Locations")
	names = frappe.parse_json(names)
	access.check_locations(names)
	everything = access._expand(SL, names)
	deleted, kept = _delete(everything)
	if deleted:
		_log(access, "Delete", min(names, key=len), len(deleted), deleted)
	return {"deleted": len(deleted), "kept": sorted(kept)}


# ---------------------------------------------------------------- change codes
def _plan_codes(access, name, code=None, pattern=None):
	"""New codes of a location and everything in it: another short code, or another series for a building."""
	access.check_locations([name])
	top = frappe.get_doc(SL, name)
	if pattern and top.level != "Building":
		frappe.throw(_("The series belongs to the building."))
	new_pattern = series.validate_pattern(pattern or frappe.db.get_value(SL, top.building, "code_pattern"))
	code = series.clean_code(code, top.level) if code else top.code
	above = [d.code for d in top.parents()]
	rows = frappe.get_all(
		SL, {"lft": [">=", top.lft], "rgt": ["<=", top.rgt]}, ["name", "code", "parent_storage_location as parent"], order_by="lft"
	)
	paths, changes = {}, []
	for d in rows:
		paths[d.name] = [*above, code] if d.name == name else [*paths[d.parent], d.code]
		new = location_id(new_pattern, paths[d.name])
		if new != d.name:
			changes.append((d.name, new))
	new_names = [n for _o, n in changes]
	used = frappe.get_all(SL, {"name": ["in", new_names or [""]]}, pluck="name")
	if used:
		frappe.throw(_("These codes are used already: {0}").format(", ".join(used[:10])))
	if len(max(new_names or [""], key=len)) > 140:
		frappe.throw(_("The codes are too long."))
	return top, code, new_pattern, changes


@frappe.whitelist(methods=["POST"])
def preview_codes(profile, name, code=None, pattern=None):
	access = Access(profile)
	access.require("Change Location Codes")
	changes = _plan_codes(access, name, code, pattern)[-1]
	return {"count": len(changes), "changes": changes[:200]}


@frappe.whitelist(methods=["POST"])
def change_codes(profile, name, code=None, pattern=None):
	access = Access(profile)
	access.require("Change Location Codes")
	top, code, pattern, changes = _plan_codes(access, name, code, pattern)
	if not changes:
		frappe.throw(_("Nothing changes."))
	values = {"code": code, **({"code_pattern": pattern} if top.level == "Building" else {})}
	if top.level in ("Slot", "Bin") and top.location_name == top.code:
		# slots and bins are called by their code: A01 becomes C09 everywhere
		values["location_name"] = code
		frappe.db.set_value(SL, {"lft": [">=", top.lft], "rgt": ["<=", top.rgt]}, top.level.lower(), code)
	frappe.db.set_value(SL, name, values)
	# also changes every link to the locations
	bulk_rename(SL, changes)
	new_name = dict(changes).get(name, name)
	update_paths(frappe.db.get_value(SL, new_name, "building"))
	_log(access, "Change Codes", frappe.db.get_value(SL, new_name, "building"), len(changes), changes)
	return {"count": len(changes), "name": new_name}


# ---------------------------------------------------------------- labels
@frappe.whitelist(methods=["POST"])
def labels(profile, names, kind="QR Code"):
	access = Access(profile)
	access.require("Print Labels")
	names = frappe.parse_json(names)
	if len(names) > 1000:
		frappe.throw(_("At most {0} labels at a time.").format(1000))
	access.check_locations(names)
	rows = frappe.get_all(SL, {"name": ["in", names]}, FIELDS, order_by="lft")
	titles = dict(frappe.get_all(SL, {"level": "Building"}, ["name", "location_name"], as_list=True))
	for d in rows:
		d.building_name = titles.get(d.building)
		if kind == "QR Code":
			d.qr = _qr(d.name)
	return rows


def _qr(text):
	"""One svg path, so it prints sharp at every size."""
	import pyqrcode

	code = pyqrcode.create(text, error="M").code
	path = "".join(f"M{x} {y}h1v1h-1z" for y, line in enumerate(code) for x, on in enumerate(line) if on)
	return {"size": len(code), "path": path}
