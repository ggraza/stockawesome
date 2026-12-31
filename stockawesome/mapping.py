"""Item locations: list, add, import, find, move and put away. Every call checks the Stock Profile."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from stockawesome import ledger, search
from stockawesome.ledger import BAL, EPS, IL, num
from stockawesome.profile import Access

SL = "Storage Location"
PAGE = 100
MAX_IMPORT = 5000


def _open(profile, feature, warehouse=None):
	access = Access(profile)
	access.require(feature)
	if warehouse is not None:
		access.require_warehouse(warehouse)
	return access



# ---------------------------------------------------------------- finding items and locations
@frappe.whitelist()
def places(profile, warehouse):
	"""The locations an item can be put in, for the location box of the screen."""
	access = _open(profile, "View Item Locations", warehouse)
	rows = frappe.get_all(
		SL,
		{"building": ["in", access.buildings(warehouse=warehouse) or [""]], "level": ["in", ["Slot", "Bin"]], "disabled": 0},
		["name", "level", "building", "floor", "slot", "bin", "status", "location_type as type", "parent_storage_location as parent"],
		order_by="lft",
	)
	have_bins = {d.parent for d in rows if d.level == "Bin"}
	title = dict(frappe.get_all(SL, {"level": "Building"}, ["name", "location_name"], as_list=True))
	for d in rows:
		d.group, d.title = d.name in have_bins, title.get(d.building)
	return rows


@frappe.whitelist()
def search_items(profile, txt="", limit=20, warehouse=None, places=0):
	"""Items; with `places` also the bins that fit the words, as {place, ...}"""
	access = _open(profile, "View Item Locations")
	limit = min(cint(limit) or 20, 50)
	found = search.items(txt, limit)
	if not cint(places):
		return found
	bins = search.locations(txt, access.buildings(warehouse=warehouse or None), 10, bins=True) if (txt or "").strip() else []
	bins = [{"place": d.name, "about": search._about(d)} for d in bins]
	# a word that is only in the group of an item should not push the bins out of sight
	return found[: limit - len(bins)] + bins


def _find_item(code):
	"""Barcode, item code, serial number or batch, in this order; with the quantity of the barcode's UOM."""
	code = (code or "").strip()
	out = frappe.db.get_value("Item Barcode", {"barcode": code}, ["parent as item_code", "uom"], as_dict=True)
	if not out and frappe.db.exists("Item", code):
		out = frappe._dict(item_code=frappe.db.get_value("Item", code, "name"))
	if not out:
		out = frappe.db.get_value("Serial No", code, ["item_code", "name as lot"], as_dict=True)
	if not out:
		out = frappe.db.get_value("Batch", code, ["item as item_code", "name as lot"], as_dict=True)
	if not out:
		return None
	item = frappe.db.get_value(
		"Item", out.item_code, ["item_name", "item_group", "stock_uom", "is_stock_item", "has_variants", "disabled"], as_dict=True
	)
	if not item.is_stock_item or item.has_variants or item.disabled:
		return None
	out.update(item_name=item.item_name, item_group=item.item_group, stock_uom=item.stock_uom, factor=1)
	if out.uom and out.uom != item.stock_uom:
		out.factor = flt(
			frappe.db.get_value("UOM Conversion Detail", {"parent": out.item_code, "parenttype": "Item", "uom": out.uom}, "conversion_factor")
		) or 1  # fmt: skip
	return out


@frappe.whitelist()
def resolve(profile, code, warehouse=None):
	"""What was scanned: a location or an item."""
	access = _open(profile, "View Item Locations", warehouse)
	code = (code or "").strip()
	place = frappe.db.get_value(SL, code, ["name", "building", "level"], as_dict=True) if code else None
	if place and place.building in access.buildings(warehouse=warehouse):
		return {"kind": "location", "name": place.name, "level": place.level}
	item = _find_item(code) if code else None
	return {"kind": "item", **item} if item else {"kind": None}


# ---------------------------------------------------------------- the list
ORDER = {
	"item_code": "item_code", "item_name": "item_name", "storage_location": "lft", "bin_qty": "bin_qty",
	"warehouse_qty": "warehouse_qty", "last_counted_on": "last_counted_on",
}  # fmt: skip


@frappe.whitelist()
def list_rows(profile, warehouse, filters=None, start=0, sort_by="item_name", sort_order="asc", export=0):
	access = _open(profile, "View Item Locations", warehouse)
	f = frappe._dict(frappe.parse_json(filters) or {})
	limit = MAX_IMPORT if cint(export) else PAGE
	out = _without_location(warehouse, f, cint(start), limit) if f.show == "without" else None
	if not out:
		il, item, sl, b = (frappe.qb.DocType(d) for d in (IL, "Item", SL, "Bin"))
		q = (
			frappe.qb.from_(il)
			.join(item).on(item.name == il.item_code)
			.join(sl).on(sl.name == il.storage_location)
			.left_join(b).on((b.item_code == il.item_code) & (b.warehouse == il.warehouse))
			.where((il.warehouse == warehouse) & (il.building.isin(access.buildings(warehouse=warehouse) or [""])))
		)  # fmt: skip
		for field in ("building", "floor", "slot"):
			if f.get(field):
				q = q.where(il[field] == f[field])
		if f.item_group:
			q = q.where(item.item_group.isin(access._expand("Item Group", [f.item_group])))
		if f.show == "below_min":
			q = q.where((il.min_qty > 0) & (il.bin_qty < il.min_qty) & (il.disabled == 0))
		elif f.show == "over_max":
			q = q.where((il.max_qty > 0) & (il.bin_qty > il.max_qty))
		elif f.show == "empty":
			q = q.where(il.bin_qty == 0)
		elif f.show == "disabled":
			q = q.where(il.disabled == 1)
		q = _search(q, item, f.txt, il.storage_location)
		total = q.select(frappe.qb.functions("COUNT", il.name)).run()[0][0]
		columns = {"item_code": il.item_code, "item_name": item.item_name, "lft": sl.lft, "bin_qty": il.bin_qty, "warehouse_qty": b.actual_qty, "last_counted_on": il.last_counted_on}  # fmt: skip
		order = frappe.qb.desc if sort_order == "desc" else frappe.qb.asc
		rows = (
			q.select(
				il.name, il.item_code, item.item_name, item.item_group, item.stock_uom, il.storage_location, il.building, il.floor,
				il.slot, il.bin, il.is_primary, il.min_qty, il.max_qty, il.bin_qty, il.last_counted_qty, il.last_counted_on, il.disabled,
				il.remarks, b.actual_qty.as_("warehouse_qty"), sl.status,
			)
			.orderby(columns[ORDER.get(sort_by, "item_name")], order=order)
			.orderby(il.item_code).orderby(il.is_primary, order=frappe.qb.desc).orderby(sl.lft)
			.limit(limit).offset(cint(start))
			.run(as_dict=True)
		)  # fmt: skip
		out = {"rows": rows, "total": total}
	_add_barcodes(out["rows"])
	return {**out, "page": PAGE}


def _search(q, item, txt, location=None):
	for word in search.words(txt):
		q = q.where(search.item_hit(item, word, location))
	return q


def _add_barcodes(rows):
	codes = {}
	for d in frappe.get_all(
		"Item Barcode", {"parent": ["in", list({d.item_code for d in rows}) or [""]]}, ["parent", "barcode"], order_by="idx"
	):
		codes.setdefault(d.parent, d.barcode)
	for d in rows:
		d.barcode = codes.get(d.item_code)


def _without_location(warehouse, f, start, limit):
	"""Items with stock in the warehouse, but no location there."""
	il, item, b = (frappe.qb.DocType(d) for d in (IL, "Item", "Bin"))
	mapped = frappe.qb.from_(il).select(il.item_code).where(il.warehouse == warehouse)
	q = (
		frappe.qb.from_(b).join(item).on(item.name == b.item_code)
		.where((b.warehouse == warehouse) & (b.actual_qty != 0) & (item.name.notin(mapped)))
	)  # fmt: skip
	if f.item_group:
		q = q.where(item.item_group.isin(Access._expand("Item Group", [f.item_group])))
	q = _search(q, item, f.txt)
	total = q.select(frappe.qb.functions("COUNT", b.name)).run()[0][0]
	rows = (
		q.select(item.name.as_("item_code"), item.item_name, item.item_group, item.stock_uom, b.actual_qty.as_("warehouse_qty"))
		.orderby(item.item_name).limit(limit).offset(start).run(as_dict=True)
	)  # fmt: skip
	return {"rows": rows, "total": total}


# ---------------------------------------------------------------- add and change
def _check_lots(access, item_code):
	if not access.doc.allow_batch_serial and ledger.lot_type(item_code):
		frappe.throw(
			_("{0} is a batch or serial item. Your Stock Profile does not allow these.").format(item_code), title=_("Not allowed")
		)


def _targets(location, all_bins):
	"""The location itself, or all bins of the slot."""
	if not all_bins:
		return [location]
	bins = frappe.get_all(SL, {"parent_storage_location": location, "level": "Bin", "disabled": 0}, pluck="name", order_by="lft")
	if not bins:
		frappe.throw(_("Slot {0} has no bins.").format(location))
	return bins


def _add(access, warehouse, item_code, location, all_bins=0, is_primary=0, min_qty=0, max_qty=0, remarks=None):
	_check_lots(access, item_code)
	if all_bins and not access.doc.allow_all_bins:
		frappe.throw(_("All Bins is switched off in your Stock Profile."), title=_("Not allowed"))
	places = _targets(location, all_bins)
	access.check_locations(places, warehouse)
	added = []
	for i, place in enumerate(places):
		if all_bins and frappe.db.exists(IL, {"item_code": item_code, "warehouse": warehouse, "storage_location": place}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": IL, "warehouse": warehouse, "company": frappe.get_cached_value("Warehouse", warehouse, "company"),
				"item_code": item_code, "storage_location": place, "is_primary": cint(is_primary) and i == 0,
				"min_qty": flt(min_qty), "max_qty": flt(max_qty), "remarks": remarks,
			}
		)  # fmt: skip
		added.append(doc.insert(ignore_permissions=True).name)
	return added


@frappe.whitelist(methods=["POST"])
@ledger.retry
def add(profile, warehouse, item_code, location, all_bins=0, is_primary=0, min_qty=0, max_qty=0, remarks=None):
	access = _open(profile, "Edit Item Locations", warehouse)
	ledger.begin([item_code], warehouse)
	added = _add(access, warehouse, item_code, location, cint(all_bins), is_primary, min_qty, max_qty, remarks)
	if not added:
		frappe.throw(_("{0} is in all bins of {1} already.").format(item_code, location))
	return len(added)


def _my_rows(access, names):
	names = set(frappe.parse_json(names))
	rows = frappe.get_all(IL, {"name": ["in", list(names) or [""]]}, ["name", "warehouse", "storage_location"])
	if len(rows) != len(names):
		frappe.throw(_("An item location was not found. Refresh the list."))
	for warehouse in {d.warehouse for d in rows}:
		access.require_warehouse(warehouse)
		access.check_locations([d.storage_location for d in rows if d.warehouse == warehouse], warehouse)
	return [d.name for d in rows]


@frappe.whitelist(methods=["POST"])
def update(profile, names, values):
	access = _open(profile, "Edit Item Locations")
	values = {k: v for k, v in frappe.parse_json(values).items() if k in ("is_primary", "min_qty", "max_qty", "disabled", "remarks")}
	for name in _my_rows(access, names):
		doc = frappe.get_doc(IL, name)
		doc.update(values)
		doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def remove(profile, names):
	access = _open(profile, "Edit Item Locations")
	names = _my_rows(access, names)
	for name in names:
		frappe.delete_doc(IL, name, ignore_permissions=True)
	return len(names)


@frappe.whitelist(methods=["POST"])
def import_rows(profile, warehouse, rows, save=0):
	"""rows: [{item, location, primary, min, max}]. Checks everything; with save=1 the good rows are saved.
	A row that exists already gets the new Min, Max and Primary."""
	access = _open(profile, "Import Item Locations", warehouse)
	rows = frappe.parse_json(rows) or []
	if len(rows) > MAX_IMPORT:
		frappe.throw(_("At most {0} rows at a time.").format(MAX_IMPORT))
	out, seen = [], set()
	frappe.db.savepoint("sa_import_all")
	for i, d in enumerate(rows, 1):
		result = {"row": i, "item": str(d.get("item") or "").strip(), "location": str(d.get("location") or "").strip()}
		frappe.db.savepoint("sa_import")
		try:
			item = _find_item(result["item"])
			if not item:
				frappe.throw(_("Item not found"))
			location = frappe.db.get_value(SL, result["location"], "name") if result["location"] else None
			if not location:
				frappe.throw(_("Location not found"))
			if (item.item_code, location) in seen:
				frappe.throw(_("Listed twice"))
			seen.add((item.item_code, location))
			for field in ("min", "max"):
				if str(d.get(field) or "").strip() and not _is_number(d[field]):
					frappe.throw(_("Not a number: {0}").format(frappe.utils.escape_html(str(d[field]))))
			values = {"min_qty": _number(d.get("min")), "max_qty": _number(d.get("max"))}
			primary = str(d.get("primary") or "").strip().lower() in ("1", "yes", "y", "x", "true")
			name = frappe.db.get_value(IL, {"item_code": item.item_code, "warehouse": warehouse, "storage_location": location})
			if name:
				access.check_locations([location], warehouse)
				doc = frappe.get_doc(IL, name)
				doc.update({**values, **({"is_primary": 1} if primary else {})})
				doc.save(ignore_permissions=True)
			else:
				_add(access, warehouse, item.item_code, location, is_primary=primary, **values)
			result.update(ok=1, what=_("Changed") if name else _("New"), item=item.item_code, item_name=item.item_name)
		except Exception as e:
			if frappe.db.is_deadlocked(e):
				raise
			if not isinstance(e, frappe.ValidationError | frappe.PermissionError):
				frappe.log_error(title="StockAwesome: import")
			frappe.db.rollback(save_point="sa_import")
			frappe.clear_messages()
			result.update(ok=0, what=str(e) or _("Error"))
		out.append(result)
	if not cint(save):
		# only a test: nothing stays
		frappe.db.rollback(save_point="sa_import_all")
	return out


def _is_number(v):
	try:
		return float(str(v).replace(",", "")) >= 0
	except ValueError:
		return False


def _number(v):
	return flt(str(v or 0).replace(",", ""))


# ---------------------------------------------------------------- what is where
@frappe.whitelist()
def item_stock(profile, warehouse, item_code):
	"""Everything about one item in one warehouse."""
	access = _open(profile, "View Item Locations", warehouse)
	item = frappe.db.get_value("Item", item_code, ["name as item_code", "item_name", "item_group", "stock_uom", "image"], as_dict=True)
	if not item:
		frappe.throw(_("Item not found"))
	tracked = ledger.tracked(item_code, warehouse)
	mapped = frappe.db.exists(IL, {"item_code": item_code, "warehouse": warehouse})
	kind = ledger.lot_type(item_code)
	rows = ledger.bins(item_code, warehouse)
	lots = {}
	for d in frappe.get_all(BAL, {"item_code": item_code, "warehouse": warehouse}, ["storage_location", "lot", "qty"], order_by="lot"):
		lots.setdefault(d.storage_location, []).append({"lot": d.lot or "", "qty": d.qty})
	paths = {
		d.name: d
		for d in frappe.get_all(SL, {"name": ["in", [r.storage_location for r in rows] or [""]]}, ["name", "floor", "slot", "bin", "building"])
	}  # fmt: skip
	visible = set(access.buildings(warehouse=warehouse))
	for d in rows:
		d.update({k: paths[d.storage_location][k] for k in ("floor", "slot", "bin", "building")}, lots=lots.get(d.storage_location, []))
	free = {}
	if tracked:
		free = ledger.unassigned(item_code, warehouse) if mapped else {k: v for k, v in ledger.warehouse_qty(item_code, warehouse, kind, lock=False).items() if v and (k or not kind)}  # fmt: skip
	return {
		**item, "warehouse": warehouse, "lot_type": kind, "tracked": bool(tracked),
		"warehouse_qty": flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty")),
		"bins": [d for d in rows if d.building in visible],
		"unassigned": [{"lot": k, "qty": v} for k, v in sorted(free.items())],
		"unassigned_qty": num(sum(free.values())),
	}  # fmt: skip


@frappe.whitelist()
def location_stock(profile, warehouse, location):
	"""The items of a location, or of everything inside it."""
	access = _open(profile, "View Item Locations", warehouse)
	access.check_locations([location], warehouse)
	places = access._expand(SL, [location])
	rows = frappe.get_all(
		IL,
		{"warehouse": warehouse, "storage_location": ["in", places], "disabled": 0},
		["name", "item_code", "item_name", "stock_uom", "storage_location", "is_primary", "min_qty", "max_qty", "bin_qty"],
		order_by="storage_location, item_name",
		limit=1000,
	)
	return {
		**frappe.db.get_value(SL, location, ["name", "level", "location_name", "building", "floor", "slot", "bin", "status", "disabled"], as_dict=True),
		"items": rows,
	}  # fmt: skip


@frappe.whitelist()
def history(profile, warehouse, item_code=None, location=None, start=0):
	access = _open(profile, "View Item Locations", warehouse)
	filters = {"warehouse": warehouse}
	if item_code:
		filters["item_code"] = item_code
	if location:
		access.check_locations([location], warehouse)
		filters["storage_location"] = ["in", access._expand(SL, [location])]
	rows = frappe.get_all(
		ledger.LOG, filters,
		["entry_type", "item_code", "storage_location", "lot", "qty", "balance", "other_location", "voucher_type", "voucher_no", "user", "creation", "remarks"],
		order_by="creation desc, name desc", start=cint(start), limit=50,
	)  # fmt: skip
	for d in rows:
		d.user = frappe.get_cached_value("User", d.user, "full_name") or d.user
	return rows


# ---------------------------------------------------------------- move and put away
def _move(access, warehouse, item_code, source, target, lots, remarks=None):
	"""source None = Unassigned, target None = back to Unassigned. Call ledger.begin first."""
	source, target = source or None, target or None
	if source == target:
		frappe.throw(_("Choose another location to move to."))
	_check_lots(access, item_code)
	if not ledger.tracked(item_code, warehouse):
		frappe.throw(_("The Location Ledger does not follow {0} in {1}.").format(item_code, warehouse))
	access.check_locations([d for d in (source, target) if d], warehouse)
	if target:
		place = frappe.db.get_value(SL, target, ["status", "disabled"], as_dict=True)
		if place.disabled or place.status == "Blocked":
			frappe.throw(_("Location {0} is {1}. Nothing can be put there.").format(target, _("disabled") if place.disabled else _("blocked")))
	mine = {"item_code": item_code, "warehouse": warehouse}
	new = target and not frappe.db.exists(IL, {**mine, "storage_location": target})
	if new:
		_add(access, warehouse, item_code, target)
	elif target and frappe.db.get_value(IL, {**mine, "storage_location": target}, "disabled"):
		frappe.throw(_("{0} is disabled for {1}.").format(target, item_code))
	ledger.work_in(item_code, warehouse)
	kind = ledger.lot_type(item_code)
	free = ledger.unassigned(item_code, warehouse)
	moved = 0
	for d in lots:
		lot, qty = (d.get("lot") or "") if kind else "", num(d.get("qty"))
		if qty <= 0:
			frappe.throw(_("Enter a quantity above 0."))
		if kind and not lot:
			frappe.throw(_("Choose the {0} of {1}.").format(_(kind), item_code))
		if source:
			ledger.change(item_code, warehouse, source, lot, -qty, "Move" if target else "Take Out", other=target, remarks=remarks)
		elif qty > free.get(lot, 0) + EPS:
			frappe.throw(_("Only {0} of {1} is unassigned.").format(max(free.get(lot, 0), 0), f"{item_code} {lot}".strip()))
		else:
			free[lot] = num(free[lot] - qty)
		if target:
			ledger.change(item_code, warehouse, target, lot, qty, "Move" if source else "Put Away", other=source, remarks=remarks)
		moved = num(moved + qty)
	if target:
		top, now = frappe.db.get_value(IL, {**mine, "storage_location": target}, ["max_qty", "bin_qty"])
		if top and now > top:
			frappe.msgprint(_("{0} now has {1} of {2}, more than its maximum of {3}.").format(target, flt(now), item_code, flt(top)), alert=True, indicator="orange")  # fmt: skip
	return moved


@frappe.whitelist(methods=["POST"])
@ledger.retry
def move(profile, warehouse, item_code, lots, source=None, target=None, remarks=None):
	access = _open(profile, "Move and Put Away", warehouse)
	access.require_ledger()
	lots = frappe.parse_json(lots)
	if not lots:
		frappe.throw(_("Enter a quantity above 0."))
	ledger.begin([item_code], warehouse)
	return _move(access, warehouse, item_code, source, target, lots, remarks)


@frappe.whitelist(methods=["POST"])
@ledger.retry
def move_all(profile, warehouse, source, target, remarks=None):
	"""Everything in one bin to another bin."""
	access = _open(profile, "Move and Put Away", warehouse)
	access.require_ledger()
	if not target:
		frappe.throw(_("Choose another location to move to."))
	where = {"warehouse": warehouse, "storage_location": source, "qty": [">", 0]}
	ledger.begin(frappe.get_all(BAL, where, pluck="item_code"), warehouse)
	content = {}
	for d in frappe.get_all(BAL, where, ["item_code", "lot", "qty"], order_by="item_code"):
		content.setdefault(d.item_code, []).append({"lot": d.lot, "qty": d.qty})
	if not content:
		frappe.throw(_("{0} is empty.").format(source))
	for item_code, lots in content.items():
		_move(access, warehouse, item_code, source, target, lots, remarks)
	return len(content)


@frappe.whitelist()
def put_away_list(profile, warehouse, txt="", item_group=None, start=0):
	"""Items with stock that is in no bin yet, with a proposal where to put it."""
	access = _open(profile, "Move and Put Away", warehouse)
	access.require_ledger()
	b, item, bal = frappe.qb.DocType("Bin"), frappe.qb.DocType("Item"), frappe.qb.DocType(BAL)
	in_bins = (
		frappe.qb.from_(bal).select(bal.item_code, frappe.qb.functions("SUM", bal.qty).as_("qty")).where(bal.warehouse == warehouse).groupby(bal.item_code)
	)  # fmt: skip
	free = b.actual_qty - frappe.qb.functions("IFNULL", in_bins.qty, 0)
	q = (
		frappe.qb.from_(b).join(item).on(item.name == b.item_code).left_join(in_bins).on(in_bins.item_code == b.item_code)
		.where((b.warehouse == warehouse) & (item.is_stock_item == 1) & (item.disabled == 0) & (free > EPS))
	)  # fmt: skip
	if not access.doc.allow_batch_serial:
		q = q.where((item.has_batch_no == 0) & (item.has_serial_no == 0))
	if item_group:
		q = q.where(item.item_group.isin(access._expand("Item Group", [item_group])))
	q = _search(q, item, txt)
	total = q.select(frappe.qb.functions("COUNT", b.name)).run()[0][0]
	rows = (
		q.select(item.name.as_("item_code"), item.item_name, item.stock_uom, b.actual_qty.as_("warehouse_qty"), free.as_("free"))
		.orderby(b.modified, order=frappe.qb.desc).orderby(item.name).limit(50).offset(cint(start)).run(as_dict=True)
	)  # fmt: skip
	visible = set(access.buildings(warehouse=warehouse))
	for d in rows:
		d.free = num(d.free)
		d.lot_type = ledger.lot_type(d.item_code)
		mapped = frappe.db.exists(IL, {"item_code": d.item_code, "warehouse": warehouse})
		if d.lot_type:
			if mapped:
				lots = ledger.unassigned(d.item_code, warehouse)
			else:
				lots = {k: v for k, v in ledger.warehouse_qty(d.item_code, warehouse, d.lot_type, lock=False).items() if k}
			lots = {k: v for k, v in sorted(lots.items()) if v > EPS}
		else:
			lots = {"": d.free}
		d.lines = _propose([r for r in ledger.bins(d.item_code, warehouse) if r.usable and _building(r.storage_location) in visible], lots)
	return {"rows": rows, "total": total, "page": 50}


def _building(location):
	return frappe.get_cached_value(SL, location, "building")


def _propose(bins, lots):
	"""Primary bin up to its maximum, then the other bins with room. The rest is left for the user."""
	room = {d.storage_location: (max(num(d.max_qty - d.bin_qty), 0) if d.max_qty else None) for d in bins}
	lines = []
	for lot, qty in lots.items():
		for d in bins:
			space = room[d.storage_location]
			put = qty if space is None else min(qty, space)
			if put > EPS:
				lines.append({"lot": lot, "location": d.storage_location, "qty": num(put)})
				qty = num(qty - put)
				if space is not None:
					room[d.storage_location] = num(space - put)
			if qty <= EPS:
				break
		if qty > EPS:
			lines.append({"lot": lot, "location": "", "qty": qty})
	return lines


@frappe.whitelist(methods=["POST"])
@ledger.retry
def put_away(profile, warehouse, lines):
	"""lines: [{item_code, lot, location, qty}]; all of them or, after an error, none"""
	access = _open(profile, "Move and Put Away", warehouse)
	access.require_ledger()
	groups = {}
	for d in frappe.parse_json(lines) or []:
		if not d.get("location"):
			frappe.throw(_("{0}: choose the location.").format(d.get("item_code")))
		groups.setdefault((d["item_code"], d["location"]), []).append(d)
	if not groups:
		frappe.throw(_("Nothing to put away."))
	ledger.begin([item_code for item_code, _location in groups], warehouse)
	for (item_code, location), lots in sorted(groups.items()):
		_move(access, warehouse, item_code, None, location, lots)
	return len(groups)
