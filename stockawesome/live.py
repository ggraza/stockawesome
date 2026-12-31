"""Live View: how full every bin of a floor is, the floor plan, and the news about bins that changed."""

import json

import frappe
from frappe import _
from frappe.realtime import get_doctype_room
from frappe.utils import cint, flt

from stockawesome.profile import Access

SL, IL = "Storage Location", "Item Location"
EVENT = "stockawesome_live"
MARKS = ("Wall", "Door", "Area")
MAX = 10000  # metres
EPS = 0.000001


def _open(profile, warehouse=None, floor=None, feature="Live View"):
	access = Access(profile)
	access.require(feature)
	if warehouse:
		access.require_warehouse(warehouse)
	if floor:
		access.check_locations([floor], warehouse)
		if frappe.db.get_value(SL, floor, "level") != "Floor":
			frappe.throw(_("Choose a floor."))
	return access


# ---------------------------------------------------------------- read
@frappe.whitelist()
def floors(profile, warehouse):
	"""The floors a warehouse can use, in the order of the tree"""
	access = _open(profile, warehouse)
	rows = frappe.get_all(
		SL,
		{"building": ["in", access.buildings(warehouse=warehouse) or [""]], "level": ["in", ["Building", "Floor", "Slot"]], "disabled": 0},
		["name", "level", "location_name", "building", "parent_storage_location as parent"],
		order_by="lft",
	)
	names = {d.name: d.location_name for d in rows if d.level == "Building"}
	slots = {}
	for d in rows:
		if d.level == "Slot":
			slots[d.parent] = slots.get(d.parent, 0) + 1
	return [
		{"name": d.name, "title": d.location_name, "building": names[d.building], "slots": slots.get(d.name, 0)}
		for d in rows
		if d.level == "Floor" and d.building in names
	]


@frappe.whitelist()
def floor(profile, warehouse, floor):
	"""The plan and the bins of one floor. A slot without bins is its own bin."""
	access = _open(profile, warehouse, floor)
	top = frappe.db.get_value(SL, floor, ["name", "location_name", "building", "lft", "rgt", "status", "plan_version", "plan_marks"], as_dict=True)
	rows = frappe.get_all(
		SL,
		{"lft": [">", top.lft], "rgt": ["<", top.rgt], "disabled": 0},
		["name", "level", "code", "location_name", "location_type", "status", "parent_storage_location as parent", "plan_x", "plan_y", "plan_w", "plan_d"],
		order_by="lft",
	)
	slots = {
		d.name: {
			"name": d.name, "code": d.code, "title": d.location_name, "type": d.location_type, "status": d.status, "bins": [],
			# a width means that the slot was placed on the plan
			**({"x": d.plan_x, "y": d.plan_y, "w": d.plan_w, "d": d.plan_d} if d.plan_w else {}),
		}
		for d in rows
		if d.level == "Slot"
	}  # fmt: skip
	names = {d.name: d.parent for d in rows if d.level == "Bin" and d.parent in slots}
	for name in set(slots) - set(names.values()):
		names[name] = name
	state = _state(access, warehouse, names)
	for d in rows:
		if d.name in names:
			slots[names[d.name]]["bins"].append({"name": d.name, "code": d.code, **state[d.name]})
	return {
		"name": top.name, "title": top.location_name, "building": top.building, "version": cint(top.plan_version),
		"marks": json.loads(top.plan_marks or "[]"), "slots": list(slots.values()),
	}  # fmt: skip


@frappe.whitelist()
def bins(profile, warehouse, floor, names):
	"""The bins that changed, as they are now"""
	_acc = _open(profile, warehouse, floor)
	lft, rgt = frappe.db.get_value(SL, floor, ["lft", "rgt"])
	names = (frappe.parse_json(names) or [])[:2000]
	names = frappe.get_all(SL, {"name": ["in", names or [""]], "lft": [">", lft], "rgt": ["<", rgt], "disabled": 0}, pluck="name")
	return _state(_acc, warehouse, names)


def _state(access, warehouse, names):
	"""{bin: {level, fill, items, qty, capacity, status, below, other}}. fill: 0 to 1, None = not known."""
	names = set(names)
	if not names:
		return {}
	# asking for thousands of names one by one is slower than reading the building
	many = len(names) > 200
	place = {"building": ["in", access.buildings(warehouse=warehouse) or [""]]} if many else {}
	info = {
		d.name: d
		for d in frappe.get_all(SL, place or {"name": ["in", list(names)]}, ["name", "status", "capacity"])
		if d.name in names
	}
	rows = frappe.get_all(
		IL, {**(place or {"storage_location": ["in", list(names)]}), "disabled": 0},
		["storage_location", "warehouse", "item_code", "min_qty", "max_qty", "bin_qty"],
	)  # fmt: skip
	mine, others = {}, set()
	for d in rows:
		if d.storage_location not in names:
			continue
		if d.warehouse == warehouse:
			mine.setdefault(d.storage_location, []).append(d)
		elif d.bin_qty > EPS:
			others.add(d.storage_location)
	limits = [flt(access.doc.get(f)) / 100 for f in ("low_until", "mid_until", "high_until")]
	ledger = cint(access.doc.use_location_ledger)
	out = {}
	for name, d in info.items():
		items = mine.get(name, [])
		level, fill = _level(items, flt(d.capacity), limits, ledger)
		out[name] = {
			"level": level, "fill": fill, "items": len(items), "qty": flt(sum(i.bin_qty for i in items), 6) if ledger else None,
			"capacity": flt(d.capacity), "status": d.status, "below": int(ledger and any(i.min_qty > 0 and i.bin_qty < i.min_qty for i in items)),
			"other": int(name in others),
		}  # fmt: skip
	return out


def _level(items, capacity, limits, ledger=1):
	"""Empty, Low, Mid, High or Full; Stock = something is there, but nobody has said how much fits."""
	if not ledger:
		return ("Stock" if items else "Empty"), None
	qty = sum(d.bin_qty for d in items)
	if qty <= EPS:
		return "Empty", 0
	if capacity > 0:
		fill = qty / capacity
	else:
		# each item has its own unit, so not the quantities are added up but how full each one is
		shares = [min(d.bin_qty / d.max_qty, 1) for d in items if d.max_qty > 0]
		if not shares:
			return "Stock", None
		fill = sum(shares) / len(shares)
	fill = round(min(fill, 1), 4)
	low, mid, high = limits
	return ("Low" if fill <= low else "Mid" if fill <= mid else "High" if fill <= high else "Full"), fill


@frappe.whitelist()
def find(profile, warehouse, floor, txt):
	"""The bins of this floor with an item, and the other floors that have it"""
	access = _open(profile, warehouse, floor)
	access.require("View Item Locations")
	from stockawesome import search
	from stockawesome.mapping import _find_item

	txt = (txt or "").strip()
	if not txt:
		return {"items": [], "bins": {}, "floors": []}
	hit = _find_item(txt)
	items = [hit["item_code"]] if hit else [d.item_code for d in search.items(txt, 50)]
	visible = access.buildings(warehouse=warehouse)
	rows = frappe.get_all(
		IL, {"item_code": ["in", items or [""]], "warehouse": warehouse, "disabled": 0, "building": ["in", visible or [""]]},
		["storage_location", "item_code", "item_name", "bin_qty"],
	)  # fmt: skip
	if not items:
		# not an item: the words may describe bins, e.g. "a01 l2"
		rows = [frappe._dict(storage_location=d.name, item_name=d.name, bin_qty=0) for d in search.locations(txt, visible, 500, bins=True)]
	lft, rgt = frappe.db.get_value(SL, floor, ["lft", "rgt"])
	places = {
		d.name: d.lft for d in frappe.get_all(SL, {"name": ["in", [d.storage_location for d in rows] or [""]]}, ["name", "lft"])
	}
	here, elsewhere = {}, {}
	for d in rows:
		at = places[d.storage_location]
		if lft < at < rgt:
			here[d.storage_location] = flt(here.get(d.storage_location, 0) + d.bin_qty, 6)
		else:
			elsewhere[d.storage_location] = at
	other = []
	if elsewhere:
		for f in frappe.get_all(SL, {"level": "Floor", "building": ["in", visible], "disabled": 0}, ["name", "location_name", "lft", "rgt"], order_by="lft"):
			n = sum(f.lft < at < f.rgt for at in elsewhere.values())
			if n:
				other.append({"name": f.name, "title": f.location_name, "bins": n})
	return {"items": sorted({d.item_name for d in rows})[:5], "bins": here, "floors": other}


# ---------------------------------------------------------------- the floor plan
def _number(value, low, high):
	try:
		value = round(float(value), 3)
	except (TypeError, ValueError):
		value = None
	if value is None or not low <= value <= high:
		frappe.throw(_("The floor plan has a position or size that is not valid."))
	return value


@frappe.whitelist(methods=["POST"])
def save_plan(profile, floor, version, slots, marks):
	"""slots: [{name, x, y, w, d}], marks: [{kind, x, y, w, d, text}]. Only slots that are sent change."""
	access = _open(profile, floor=floor, feature="Edit Floor Plan")
	now = frappe.db.sql("select plan_version from `tabStorage Location` where name = %s for update", floor)[0][0]
	if cint(now) != cint(version):
		frappe.throw(_("Somebody else has changed this floor plan. Reload it and make your changes again."), title=_("Not saved"))
	slots, marks = frappe.parse_json(slots) or [], frappe.parse_json(marks) or []
	if len(marks) > 500:
		frappe.throw(_("A floor can have 500 walls, doors and areas."))
	mine = set(frappe.get_all(SL, {"parent_storage_location": floor, "level": "Slot"}, pluck="name"))
	changes = {}
	for d in slots:
		if d.get("name") not in mine:
			frappe.throw(_("{0} is not a slot of this floor.").format(frappe.utils.escape_html(str(d.get("name")))))
		changes[d["name"]] = {
			"plan_x": _number(d.get("x"), -MAX, MAX), "plan_y": _number(d.get("y"), -MAX, MAX),
			"plan_w": _number(d.get("w"), 0.1, MAX), "plan_d": _number(d.get("d"), 0.1, MAX),
		}  # fmt: skip
	clean = []
	for d in marks:
		if d.get("kind") not in MARKS:
			frappe.throw(_("Not a valid choice."))
		clean.append({
			"kind": d["kind"], "x": _number(d.get("x"), -MAX, MAX), "y": _number(d.get("y"), -MAX, MAX),
			"w": _number(d.get("w"), 0.1, MAX), "d": _number(d.get("d"), 0.1, MAX), "text": str(d.get("text") or "")[:60],
		})  # fmt: skip
	for name, values in changes.items():
		frappe.db.set_value(SL, name, values, update_modified=False)
	frappe.db.set_value(SL, floor, {"plan_marks": json.dumps(clean), "plan_version": cint(now) + 1})
	tell(floor)
	return {"version": cint(now) + 1, "by": access.level}


# ---------------------------------------------------------------- news
def tell(location):
	"""After the commit, open Live Views hear which bins changed. Only codes are sent: what is in a bin is asked
	for by the screen, and the server checks the profile again."""
	changed = getattr(frappe.local, "stockawesome_changed", None)
	if changed is None:
		changed = frappe.local.stockawesome_changed = set()
		frappe.db.after_commit.add(_send)
		frappe.db.after_rollback.add(_forget)
	changed.add(location)


def _forget():
	frappe.local.stockawesome_changed = None


def _send():
	changed = getattr(frappe.local, "stockawesome_changed", None)
	_forget()
	if changed:
		# more than this at once: reload the floor
		names = sorted(changed) if len(changed) <= 500 else []
		frappe.publish_realtime(EVENT, {"locations": names}, room=get_doctype_room(SL))
