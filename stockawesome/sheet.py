"""The Stock Audit form: a table of items like a Purchase Receipt.

It is a second face of audit.py. A row is an item in a location (and a batch or serial number); its quantity is the
sum of its scans in Stock Audit Count, saved at once. So several people can fill the same table, and differences,
submitting and the Stock Reconciliation are those of audit.py. A `Listed` entry is the row itself: it keeps the
order, and lets a row wait for its count.
"""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from stockawesome import audit, ledger, mapping
from stockawesome.audit import COUNT, COUNTER, LEAD, LISTED, SA, SL
from stockawesome.ledger import BAL, EPS, IL, num
from stockawesome.profile import Access

MAX_ROWS = 5000


def _open(profile, name, *features, status="Counting"):
	access, doc = audit._open(profile, name, *(features or (COUNTER, LEAD)), status=status)
	if not doc.sa_table and not doc.docstatus:
		frappe.throw(_("This audit is counted bin by bin. Open it there."))
	return access, doc


def _key(d):
	return (d.get("item_code"), (d.get("lot") or ""), (d.get("location") or d.get("storage_location") or ""))


def _where(key):
	return {"item_code": key[0], "lot": key[1], "storage_location": key[2] or ["is", "not set"]}


# ---------------------------------------------------------------- the table
@frappe.whitelist()
def table(profile, name, items=None):
	"""{rows, elsewhere}: the rows in the order they were added. System quantities only for those who may see them.
	With `items` only the rows of these, which is what a scan changes, so a long table stays quick."""
	access, doc = _open(profile, name, COUNTER, LEAD, "Reconcile Audits", status=None)
	sees, money = audit._sees(access, doc), access.can("See Stock Value")
	doc.flags.sa_items = frappe.parse_json(items) or None
	more = []
	rows = _saved(doc) if doc.docstatus else _counting(doc, more)
	info = audit._item_info({d["item_code"] for d in (*rows, *more)})
	rates = audit._rates(doc, info) if money else {}
	paths = audit.location_paths({d["location"] for d in rows if d["location"]})
	suppliers = {}
	for d in frappe.get_all("Item Supplier", {"parent": ["in", list(info) or [""]], "parenttype": "Item"}, ["parent", "supplier"], order_by="idx"):
		suppliers.setdefault(d.parent, d.supplier)
	number = {_key(d): i for i, d in enumerate(audit.listed(name), 1)} if doc.docstatus == 0 else {}
	out = []
	for i, d in enumerate(rows, 1):
		if d.get("auto") and not sees:
			continue
		item = info[d["item_code"]]
		d.update(
			no=None if d.get("auto") else number.get(_key(d), i), item_name=item.item_name, item_group=item.item_group, brand=item.brand, stock_uom=item.stock_uom, barcode=item.get("barcode"),
			supplier=suppliers.get(d["item_code"]), lot_type=ledger.lot_type(d["item_code"]), **(paths.get(d["location"]) or dict.fromkeys(("building", "floor", "slot", "bin", "type"))),
		)  # fmt: skip
		if not sees:
			d.update(system=None, diff=None, note="")
		if money:
			rate, cost = rates[d["item_code"]]
			d.update(rate=rate, valuation_rate=cost, amount=num((d["qty"] or 0) * rate))
			if sees:
				d["value"] = num((d["diff"] or 0) * cost)
		out.append(d)
	return {"rows": out, "items": doc.flags.sa_items, "elsewhere": _elsewhere(more, info) if sees else [], "status": doc.sa_status}


def _elsewhere(rows, info):
	"""Stock of the items of the form in places that are not in it"""
	for d in rows:
		d.item_name, d.stock_uom = info[d.item_code].item_name, info[d.item_code].stock_uom
	return sorted(rows, key=lambda d: (d.item_name, d.lot, d.location or "~"))


def _saved(doc):
	return [
		{
			"item_code": d.item_code, "lot": d.get("lot") or "", "location": d.get("storage_location") or "", "qty": d.qty, "system": d.actual_qty, "diff": num(d.qty - d.actual_qty),
			"by": d.get("counted_by"), "on": d.get("counted_on"), "note": d.get("sa_note"), "auto": not d.get("counted_by"),
		}
		for d in doc.items
	]  # fmt: skip


def _counting(doc, more):
	counts, _done = audit._counted(doc)
	compared, left = audit._compare(doc, more)
	found = {_key(d): d for d in compared}
	waiting = {_key(d): d for d in left}
	only = doc.flags.sa_items
	keys = dict.fromkeys(_key(d) for d in audit.listed(doc.name) if not only or d.item_code in only)
	keys.update(dict.fromkeys(k for k in counts if k not in keys))
	out = []
	for key in keys:
		c, d = counts.get(key), found.get(key)
		system = d.system if d else waiting[key].system if key in waiting else None if c else 0
		out.append({
			"item_code": key[0], "lot": key[1], "location": key[2], "qty": c.qty if c else None, "system": system,
			"diff": num(c.qty - system) if c and system is not None else None, "by": audit._names(c.users) if c else "", "on": c.last if c else None, "note": d.note if d else "",
		})  # fmt: skip
	# what the counts say about stock that lies in no bin; without these lines the differences would not add up
	out += [{"item_code": d.item_code, "lot": d.lot, "location": d.location, "qty": d.qty, "system": d.system, "diff": d.diff, "by": "", "on": None, "note": d.note, "auto": True} for k, d in found.items() if k not in keys]
	return out


# ---------------------------------------------------------------- scanning
@frappe.whitelist()
def near(profile, name=None):
	"""The first, previous, next and last audit of the form, for its arrows"""
	access = audit._access(profile, COUNTER, LEAD, "Reconcile Audits")
	filters = {"sa_table": 1, "set_warehouse": ["in", [w for names in access.warehouses.values() for w in names] or [""]]}

	def one(order, *more):
		return next(iter(frappe.get_all(SA, [*[[k, "in" if isinstance(v, list) else "=", v[1] if isinstance(v, list) else v] for k, v in filters.items()], *more], pluck="name", order_by=order, limit=1)), None)

	at = frappe.db.get_value(SA, name, "creation") if name else None
	return {
		"first": one("creation asc"), "last": one("creation desc"),
		"prev": one("creation desc", ["creation", "<", at]) if at else one("creation desc"), "next": one("creation asc", ["creation", ">", at]) if at else None,
	}  # fmt: skip


@frappe.whitelist()
def look(profile, name, item_code, lot="", location=None):
	"""For the popup after a scan: where the item belongs, and what was counted of it so far"""
	access, doc = _open(profile, name)
	kind = ledger.lot_type(item_code)
	sees = audit._sees(access, doc) and doc.sa_ledger
	visible = set(access.buildings(warehouse=doc.set_warehouse))
	bins = [d for d in ledger.bins(item_code, doc.set_warehouse) if not d.disabled and not d.location_disabled and mapping._building(d.storage_location) in visible]
	counts, _done = audit._counted(doc)
	rows = [_key(d) for d in audit.listed(doc.name)]
	mine = [{"no": i, "lot": k[1], "location": k[2], "qty": counts[k].qty if k in counts else None} for i, k in enumerate(rows, 1) if k[0] == item_code]
	if location is None:
		# the row that was started, else the primary bin, else the bin that has some
		location = next((m["location"] for m in mine if not lot or m["lot"] == lot), None)
		if location is None:
			location = next((d.storage_location for d in sorted(bins, key=lambda d: (not d.is_primary, d.bin_qty <= EPS))), "")
	return {
		"lot_type": kind, "location": location, "rows": mine, "next": len(rows) + 1,
		"bins": [{"name": d.storage_location, "primary": d.is_primary, **({"qty": d.bin_qty} if sees else {})} for d in bins],
		"batches": frappe.get_all("Batch", {"item": item_code, "disabled": 0}, pluck="name", order_by="creation desc", limit=200) if kind == "Batch" and not lot else [],
	}  # fmt: skip


def _busy(doc):
	"""Is this item in this location counted by another open audit? The same difference would be corrected twice."""
	if doc.purpose != "Stock Reconciliation":
		return lambda item_code, location: None
	others = []
	for d in frappe.get_all(
		SA, {"set_warehouse": doc.set_warehouse, "sa_status": ["in", audit.OPEN], "purpose": "Stock Reconciliation", "name": ["!=", doc.name]},
		["name", "sa_table", "sa_scope", "sa_bins", "desire_item_group"],
	):  # fmt: skip
		others.append((d.name, audit.table_keys(d.name), None, None) if d.sa_table else (d.name, None, audit._scope(d), audit._groups(d)))

	def check(item_code, location):
		for name, keys, places, groups in others:
			if keys is not None:
				if (item_code, location) in keys:
					return name
			elif (places is None or location in places) and (groups is None or frappe.get_cached_value("Item", item_code, "item_group") in groups):
				return name
		return None

	return check


@frappe.whitelist(methods=["POST"])
def put(profile, name, entries):
	"""entries like those of audit.count. A new item or location gets its row by itself."""
	audit._lock(name)
	access, doc = _open(profile, name, COUNTER)
	entries = [frappe._dict(d) for d in frappe.parse_json(entries) or []]
	if len(entries) > 200:
		frappe.throw(_("Too many counts at once."))
	have = {_key(d) for d in audit.listed(name)}
	busy = _busy(doc)
	for d in entries:
		if d.client_id and frappe.db.exists(COUNT, {"audit": name, "client_id": d.client_id}):
			continue
		location, lot = d.location or "", (d.lot or "").strip() if ledger.lot_type(d.item_code) else ""
		key = (d.item_code, lot, location)
		if key not in have:
			other = busy(d.item_code, location)
			if other:
				frappe.throw(_("{0} is counted in audit {1} already, which is still open.").format(d.item_code, other))
		audit._check_place(access, doc, location, None)
		if ledger.lot_type(d.item_code) == "Serial No" and num(d.qty):
			# a serial number is in one place only: its row moves along
			for old in [k for k in have if k[0] == d.item_code and k[1] == lot and k != key]:
				_strike(name, old, (LISTED,))
				have.discard(old)
		audit._count_one(access, doc, d, location, None)
		if key not in have:
			ledger._insert(COUNT, audit=name, kind=LISTED, item_code=d.item_code, lot=lot, storage_location=location or None, user=frappe.session.user, void=0)
			have.add(key)
	return table(profile, name, list({d.item_code for d in entries}))


def _strike(name, key, kinds=(LISTED, "Count")):
	frappe.db.set_value(COUNT, {"audit": name, "void": 0, "kind": ["in", list(kinds)], **_where(key)}, "void", 1)


@frappe.whitelist(methods=["POST"])
def remove(profile, name, rows):
	"""Takes rows out of the audit. The scans are kept, marked as replaced."""
	audit._lock(name)
	_open(profile, name, COUNTER, LEAD)
	for d in frappe.parse_json(rows) or []:
		_strike(name, _key(d))
	return table(profile, name)


@frappe.whitelist(methods=["POST"])
def relocate(profile, name, row, location):
	"""The row was counted in another location than it says."""
	audit._lock(name)
	access, doc = _open(profile, name, COUNTER)
	old, location = _key(frappe.parse_json(row)), location or ""
	new = (old[0], old[1], location)
	listed = {_key(d): d.name for d in audit.listed(name)}
	if old not in listed or old == new:
		return table(profile, name)
	audit._check_place(access, doc, location, None)
	other = _busy(doc)(old[0], location)
	if other:
		frappe.throw(_("{0} is counted in audit {1} already, which is still open.").format(old[0], other))
	counts, _done = audit._counted(doc)
	if new in listed:
		_strike(name, old)
	else:
		# the row keeps its number
		frappe.db.set_value(COUNT, listed[old], "storage_location", location or None)
		_strike(name, old, ("Count",))
	if old in counts:
		audit._insert(doc, "Count", location, old[0], old[1], counts[old].qty)
	return table(profile, name)


# ---------------------------------------------------------------- many rows at once
@frappe.whitelist(methods=["POST"])
def add_items(profile, name, item_group=None, supplier=None, location=None, items=None, bins=None, with_stock=0):
	"""Rows to be counted: the items of a group, a supplier, a location, or those that are named; with several of them
	only what fits all. An item gets one row for each bin that has some of it, and one for what is in no bin."""
	audit._lock(name)
	access, doc = _open(profile, name, COUNTER, LEAD)
	items, bins = frappe.parse_json(items) or None, frappe.parse_json(bins) or None
	if not (item_group or supplier or location or items or bins):
		frappe.throw(_("Choose an Item Group, a Supplier or a Storage Location."))
	places = None
	if location or bins:
		access.check_locations([location] if location else bins, doc.set_warehouse)
		places = set(Access._expand(SL, [location])) if location else set(bins)
	filters = {"is_stock_item": 1, "has_variants": 0, "disabled": 0}
	if item_group:
		filters["item_group"] = ["in", Access._expand("Item Group", [item_group])]
	wanted = set(items) if items else None
	if supplier:
		wanted = _of_supplier(supplier) if wanted is None else wanted & _of_supplier(supplier)
	if places is not None:
		here = set(frappe.get_all(IL, {"warehouse": doc.set_warehouse, "disabled": 0, "storage_location": ["in", list(places) or [""]]}, pluck="item_code"))
		wanted = here if wanted is None else wanted & here
	if wanted is not None:
		filters["name"] = ["in", list(wanted) or [""]]
	if not access.doc.allow_batch_serial:
		filters.update(has_batch_no=0, has_serial_no=0)
	found = {d.name: d for d in frappe.get_all("Item", filters, ["name", "item_name", "has_batch_no", "has_serial_no"], order_by="item_name", limit=MAX_ROWS + 1)}
	if len(found) > MAX_ROWS:
		frappe.throw(_("These are more than {0} items. Choose a smaller part.").format(MAX_ROWS))
	have = {_key(d) for d in audit.listed(name)}
	keys = [k for k in _rows_of(doc, found, places, cint(with_stock)) if k not in have]
	busy = _busy(doc)
	free = [k for k in keys if not busy(k[0], k[2])]
	if len(have) + len(free) > MAX_ROWS:
		frappe.throw(_("An audit can have {0} rows. Choose a smaller part.").format(MAX_ROWS))
	_list(name, free)
	return {**table(profile, name), "added": len(free), "busy": len(keys) - len(free)}


def _list(name, keys):
	now, user = now_datetime(), frappe.session.user
	fields = ["name", "idx", "creation", "modified", "owner", "modified_by", "audit", "kind", "item_code", "lot", "storage_location", "user", "void"]
	rows = [(frappe.generate_hash(length=12), i, now, now, user, user, name, LISTED, k[0], k[1], k[2] or None, user, 0) for i, k in enumerate(keys, 1)]
	if rows:
		frappe.db.bulk_insert(COUNT, fields, rows)


def _of_supplier(supplier):
	"""Items that name the supplier, have him as default, or were bought from him"""
	out = set(frappe.get_all("Item Supplier", {"supplier": supplier, "parenttype": "Item"}, pluck="parent"))
	out |= set(frappe.get_all("Item Default", {"default_supplier": supplier, "parenttype": "Item"}, pluck="parent"))
	for parent in ("Purchase Receipt", "Purchase Invoice"):
		p, d = frappe.qb.DocType(parent), frappe.qb.DocType(f"{parent} Item")
		q = frappe.qb.from_(d).join(p).on(p.name == d.parent).select(d.item_code).distinct().where((p.supplier == supplier) & (p.docstatus == 1))
		out |= {r[0] for r in q.run() if r[0]}
	return out


def _rows_of(doc, items, places, with_stock):
	"""[(item, lot, location)] in the order of the item names, the primary bin first"""
	names, warehouse = list(items) or [""], doc.set_warehouse
	where = {"item_code": ["in", names], "warehouse": warehouse}
	out = {}
	if doc.sa_ledger:
		for d in frappe.get_all(BAL, {**where, "qty": [">", EPS]}, ["item_code", "lot", "storage_location"]):
			out.setdefault(d.item_code, set()).add((d.lot or "", d.storage_location))
	mapped, first = {}, {}
	for d in frappe.get_all(IL, {**where, "disabled": 0}, ["item_code", "storage_location", "is_primary"]):
		mapped.setdefault(d.item_code, []).append(d.storage_location)
		if d.is_primary:
			first[d.item_code] = d.storage_location
	stock = dict(frappe.get_all("Bin", where, ["item_code", "actual_qty"], as_list=True))
	keys = []
	for name, item in items.items():
		kind = item.has_batch_no or item.has_serial_no
		rows = set(out.get(name, ()))
		if not doc.sa_ledger:
			rows |= {("", place) for place in mapped.get(name, [])} if not kind else set()
			if not mapped.get(name):
				rows |= {(lot, "") for lot, qty in (ledger.warehouse_qty(name, warehouse, ledger.lot_type(name), lock=False) if kind else {"": stock.get(name) or 0}).items() if (lot or not kind) and qty > EPS}
		elif (stock.get(name) or 0) > EPS:
			free = ledger.unassigned(name, warehouse) if name in mapped else ledger.warehouse_qty(name, warehouse, ledger.lot_type(name), lock=False) if kind else {"": stock[name]}
			rows |= {(lot, "") for lot, qty in free.items() if qty > EPS and (lot or not kind)}
		if not rows and not with_stock and not kind:
			rows = {("", first.get(name, ""))}
			if places is not None:
				rows = {("", place) for place in mapped.get(name, []) if place in places}
		if places is not None:
			rows = {r for r in rows if r[1] in places} or ({("", p) for p in mapped.get(name, []) if p in places} if not with_stock and not kind else set())
		keys += [(name, lot, place) for lot, place in sorted(rows, key=lambda r: (r[1] != first.get(name), not r[1], r[1], r[0]))]
	return keys


@frappe.whitelist(methods=["POST"])
def add_rows(profile, name, rows):
	"""Rows for places the form has pointed out: [{item_code, lot, location}]"""
	audit._lock(name)
	access, doc = _open(profile, name, COUNTER, LEAD)
	have, busy, keys = {_key(d) for d in audit.listed(name)}, _busy(doc), []
	for d in (frappe.parse_json(rows) or [])[:500]:
		key = _key(d)
		audit._check_place(access, doc, key[2], None)
		if not frappe.db.exists("Item", key[0]):
			frappe.throw(_("{0} is not a stock item.").format(key[0]))
		if key not in have and not busy(key[0], key[2]):
			keys.append(key)
	_list(name, list(dict.fromkeys(keys)))
	return table(profile, name)


@frappe.whitelist(methods=["POST"])
def start(profile, warehouse, purpose="Stock Reconciliation", blind=1, remarks=None, bins=None):
	"""bins: a cycle count in the form; the rows are what should be in these bins"""
	name = audit.start(profile, warehouse, purpose, blind=blind, remarks=remarks, table=1)
	if frappe.parse_json(bins):
		add_items(profile, name, bins=bins)
	return name


@frappe.whitelist(methods=["POST"])
def save_head(profile, name, remarks=None, blind=None):
	audit._lock(name)
	_acc, doc = _open(profile, name, LEAD)
	values = {"remarks": (remarks or "")[:500]} if remarks is not None else {}
	if blind is not None:
		values["sa_blind"] = cint(blind)
	if values:
		frappe.db.set_value(SA, doc.name, values)
	return values
