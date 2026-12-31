"""Pick routes, aisle traffic, replay and slotting advice.

The server says which bins; how to walk between them is worked out by the screen (route.js), because only the
screen knows where a slot is that was never placed on the floor plan.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, nowdate

from stockawesome import ledger, search
from stockawesome.insight import _enter, _places, _rows
from stockawesome.ledger import BAL, EPS, IL, LOG, num
from stockawesome.mapping import _add, _move

SL = "Storage Location"
# doctype: (child table, filters of the documents that still have to be picked, field of the partner)
SOURCES = {
	"Pick List": ("Pick List Item", {"docstatus": ["<", 2], "status": ["not in", ["Completed", "Cancelled"]]}, "customer"),
	"Sales Order": ("Sales Order Item", {"docstatus": 1, "status": ["not in", ["Closed", "On Hold", "Completed"]], "per_delivered": ["<", 100]}, "customer_name"),
	"Delivery Note": ("Delivery Note Item", {"docstatus": 0, "is_return": 0}, "customer_name"),
	"Sales Invoice": ("Sales Invoice Item", {"docstatus": 0, "is_return": 0, "update_stock": 1}, "customer_name"),
	"Stock Entry": ("Stock Entry Detail", {"docstatus": 0}, "stock_entry_type"),
}  # fmt: skip
MAX_DOCS = 25


# ---------------------------------------------------------------- what to pick
@frappe.whitelist()
def documents(profile, warehouse, txt=""):
	"""Open documents that take something from this warehouse. A user sees what ERPNext lets him read."""
	_enter(profile, warehouse, "Pick Routes")
	out = []
	for doctype, (child, filters, partner) in SOURCES.items():
		if not frappe.has_permission(doctype, "read"):
			continue
		field = "s_warehouse" if doctype == "Stock Entry" else "warehouse"
		parents = frappe.get_all(child, {field: warehouse, "docstatus": ["<", 2]}, pluck="parent", distinct=True, order_by="creation desc", limit=3000) if not txt else None
		f = [[doctype, k, *(v if isinstance(v, list) else ["=", v])] for k, v in filters.items()]
		f.append([doctype, "name", "in", (parents if parents is not None else _found(doctype, partner, txt)) or [""]])
		rows = frappe.get_list(doctype, filters=f, fields=["name", f"{partner} as partner", "creation"], order_by="creation desc", limit=50)
		lines = {}
		for d in frappe.get_all(child, {field: warehouse, "parent": ["in", [r.name for r in rows] or [""]], "parenttype": doctype}, pluck="parent"):
			lines[d] = lines.get(d, 0) + 1
		out += [{"doctype": doctype, **r, "lines": lines[r.name]} for r in rows if r.name in lines]
	return sorted(out, key=lambda d: d["creation"], reverse=True)


def _found(doctype, partner, txt):
	"""Documents with all the words in the number, the partner, or the phone and tax number of the customer"""
	table, meta = frappe.qb.DocType(doctype), frappe.get_meta(doctype)
	q = frappe.qb.from_(table).select(table.name).where(table.docstatus < 2)
	for w in search.words(txt):
		hit = table.name.like(search._like(w)) | table[partner].like(search._like(w))
		if meta.has_field("customer"):
			customer = frappe.qb.DocType("Customer")
			hit |= table.customer.isin(frappe.qb.from_(customer).select(customer.name).where(search.party_hit("Customer", customer, w, search.party_fields("Customer"))))
		q = q.where(hit)
	return [r[0] for r in q.orderby(table.creation, order=frappe.qb.desc).limit(1000).run()]


def _wanted(doctype, name, warehouse):
	"""[(item, lot, quantity in stock units)] that this document still needs from the warehouse"""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	table = "locations" if doctype == "Pick List" else "items"
	rows = list(doc.get(table))
	# the parts of a product bundle; a Pick List has them in its own rows
	if doctype in ("Sales Order", "Delivery Note", "Sales Invoice"):
		rows += doc.get("packed_items") or []
	out = []
	for d in rows:
		if (d.get("s_warehouse") if doctype == "Stock Entry" else d.get("warehouse")) != warehouse or not d.item_code:
			continue
		if not frappe.get_cached_value("Item", d.item_code, "is_stock_item"):
			continue
		packed = d.doctype == "Packed Item"
		factor = flt(d.get("conversion_factor")) or 1
		if doctype == "Stock Entry":
			qty = flt(d.transfer_qty) or flt(d.qty) * factor
		elif packed:
			line = next((i for i in doc.items if i.name == d.parent_detail_docname), None) if doctype == "Sales Order" else None
			done = flt(line.delivered_qty) / flt(line.qty) if line and flt(line.qty) else 0
			qty = flt(d.qty) * max(1 - done, 0)
		else:
			qty = flt(d.get("stock_qty")) or flt(d.qty) * factor
			if doctype == "Sales Order":
				qty = 0 if d.delivered_by_supplier else qty - flt(d.delivered_qty) * factor
			elif doctype == "Pick List":
				qty -= flt(d.get("delivered_qty"))
		qty = num(qty)
		if qty <= EPS:
			continue
		lots = _lots_of_row(d)
		for lot, n in lots.items():
			n = min(n, qty)
			if n > EPS:
				out.append((d.item_code, lot, num(n)))
				qty = num(qty - n)
		if qty > EPS:
			out.append((d.item_code, "", qty))
	return out


def _lots_of_row(d):
	"""Batches and serial numbers that are chosen already"""
	if d.get("serial_and_batch_bundle"):
		rows = frappe.get_all("Serial and Batch Entry", {"parent": d.serial_and_batch_bundle}, ["serial_no", "batch_no", "qty"])
		out = {}
		for r in rows:
			lot = r.serial_no or r.batch_no
			if lot:
				out[lot] = out.get(lot, 0) + abs(flt(r.qty))
		return out
	if d.get("serial_no"):
		return dict.fromkeys([s.strip() for s in d.serial_no.split("\n") if s.strip()], 1)
	return {d.batch_no: float("inf")} if d.get("batch_no") else {}


@frappe.whitelist()
def picks(profile, warehouse, docs):
	"""docs: [[doctype, name]]. {stops: [{location, item, lot, qty, docs}], loose: [...], missing: [...]}.

	The bins come in the order in which the Location Ledger will take the stock when the document is submitted: so
	what is picked here is what the ledger takes out."""
	access = _enter(profile, warehouse, "Pick Routes")
	docs = [(d[0], d[1]) for d in (frappe.parse_json(docs) or [])]
	if not docs or len(docs) > MAX_DOCS:
		frappe.throw(_("Choose 1 to {0} documents.").format(MAX_DOCS))
	if any(d not in SOURCES for d, _name in docs):
		frappe.throw(_("Not a valid choice."))
	need = {}
	for doctype, name in docs:
		for item_code, lot, qty in _wanted(doctype, name, warehouse):
			need.setdefault(item_code, []).append([lot, name, qty])
	places = _places(access, warehouse)
	stops, missing = {}, []
	for item_code, wants in sorted(need.items()):
		stock = _stock_in_order(item_code, warehouse, places)
		# who wants a certain batch or serial number is served first
		for lot, name, qty in sorted(wants, key=lambda w: not w[0]):
			for s in stock:
				if qty <= EPS:
					break
				if s["qty"] <= EPS or (lot and s["lot"] != lot) or (not lot and s["old"]):
					continue
				take = num(min(qty, s["qty"]))
				s["qty"], qty = num(s["qty"] - take), num(qty - take)
				# any piece of a serial item will do, so do not list every number
				shown = lot if s["kind"] == "Serial No" else s["lot"]
				stop = stops.setdefault((s["location"], item_code, shown), {"location": s["location"], "item_code": item_code, "lot": shown, "qty": 0, "docs": {}})
				stop["qty"] = num(stop["qty"] + take)
				stop["docs"][name] = num(stop["docs"].get(name, 0) + take)
			if qty > EPS:
				missing.append({"item_code": item_code, "lot": lot, "qty": qty, "doc": name})
	info = {
		d.name: d for d in frappe.get_all("Item", {"name": ["in", list(need) or [""]]}, ["name", "item_name", "stock_uom"])
	}
	barcodes = {}
	for d in frappe.get_all("Item Barcode", {"parent": ["in", list(need) or [""]]}, ["parent", "barcode"], order_by="idx"):
		barcodes.setdefault(d.parent, []).append(d.barcode)
	for d in (*stops.values(), *missing):
		d.update(item_name=info[d["item_code"]].item_name, stock_uom=info[d["item_code"]].stock_uom, barcodes=barcodes.get(d["item_code"], []))
	floors = _floor_of(places, {s["location"] for s in stops.values()})
	rows = sorted(stops.values(), key=lambda s: places[s["location"]].lft if s["location"] else 10**9)
	for s in rows:
		s["floor"] = floors.get(s["location"])
	return {"stops": [s for s in rows if s["location"]], "loose": [s for s in rows if not s["location"]], "missing": missing}


def _stock_in_order(item_code, warehouse, places):
	"""[{location, lot, qty, kind, old}] in the order of ledger.bins; with batches the one that expires first"""
	kind = ledger.lot_type(item_code)
	expiry = {}
	if kind == "Batch":
		expiry = {d.name: getdate(d.expiry_date) for d in frappe.get_all("Batch", {"item": item_code, "expiry_date": ["is", "set"]}, ["name", "expiry_date"])}
	mapped = frappe.db.exists(IL, {"item_code": item_code, "warehouse": warehouse})
	order = {d.storage_location: i for i, d in enumerate(ledger.bins(item_code, warehouse)) if d.usable and d.storage_location in places}
	out = [
		{"location": d.storage_location, "lot": d.lot or "", "qty": d.qty}
		for d in frappe.get_all(BAL, {"item_code": item_code, "warehouse": warehouse, "qty": [">", EPS]}, ["storage_location", "lot", "qty"])
		if d.storage_location in order
	]
	free = ledger.unassigned(item_code, warehouse) if mapped else ledger.warehouse_qty(item_code, warehouse, kind, lock=False)
	out += [{"location": "", "lot": lot, "qty": qty} for lot, qty in free.items() if qty > EPS and (lot or not kind)]
	today, never = getdate(nowdate()), getdate("9999-12-31")
	for d in out:
		d.update(kind=kind, old=expiry.get(d["lot"], never) < today)
	return sorted(out, key=lambda d: (expiry.get(d["lot"], never), order.get(d["location"], 10**6), d["lot"]))


def _floor_of(places, names):
	floors = frappe.get_all(SL, {"level": "Floor"}, ["name", "lft", "rgt"])
	return {n: next((f.name for f in floors if f.lft < places[n].lft < f.rgt), None) for n in names if n}


# ---------------------------------------------------------------- aisle traffic
@frappe.whitelist()
def trips(profile, warehouse, floor, days=30):
	"""The bins that each document took stock from, for the last 1000 documents of the period"""
	access = _enter(profile, warehouse, "Analysis")
	places = _places(access, warehouse, floor)
	rows = frappe.get_all(
		LOG,
		{"warehouse": warehouse, "qty": ["<", 0], "entry_type": "Stock Out", "voucher_no": ["is", "set"], "creation": [">=", add_days(nowdate(), -_days(days))]},
		["voucher_no", "storage_location"], order_by="creation desc", limit=100000,
	)  # fmt: skip
	out = {}
	for d in rows:
		if d.storage_location in places:
			if d.voucher_no not in out and len(out) >= 1000:
				continue
			out.setdefault(d.voucher_no, set()).add(d.storage_location)
	return [sorted(v, key=lambda n: places[n].lft) for v in out.values()]


def _days(days):
	return min(max(cint(days) or 30, 1), 730)


# ---------------------------------------------------------------- replay
@frappe.whitelist()
def replay(profile, warehouse, floor, start, end=None):
	"""What was in the bins at `start`, and every change until `end`. Worked out backwards from today."""
	access = _enter(profile, warehouse, "Analysis")
	access.require("View Item Locations")
	places = _places(access, warehouse, floor)
	start = get_datetime(start)
	end = get_datetime(end) if end else get_datetime()
	if not start or start >= end:
		frappe.throw(_("The start must be before the end."))
	events = frappe.get_all(
		LOG, {"warehouse": warehouse, "creation": [">=", start]},
		["creation", "storage_location", "item_code", "qty", "entry_type", "voucher_no"], order_by="creation, name", limit=100001,
	)  # fmt: skip
	if len(events) > 100000:
		frappe.throw(_("There are too many movements since then. Choose a later start."))
	events = [d for d in events if d.storage_location in places]
	state, limits = {}, {}
	for d in frappe.get_all(IL, {"warehouse": warehouse}, ["storage_location", "item_code", "bin_qty", "max_qty"]):
		if d.storage_location in places:
			state[d.storage_location, d.item_code] = d.bin_qty
			if d.max_qty:
				limits.setdefault(d.storage_location, {})[d.item_code] = d.max_qty
	for d in events:
		key = (d.storage_location, d.item_code)
		state[key] = num(state.get(key, 0) - d.qty)
	then = {}
	for (location, item_code), qty in state.items():
		if qty > EPS:
			then.setdefault(location, {})[item_code] = qty
	shown = [d for d in events if d.creation <= end]
	if len(shown) > 20000:
		frappe.throw(_("There are more than 20000 movements in this time. Choose a shorter one."))
	items = {d.item_code for d in shown}
	return {
		"state": then, "limits": limits, "capacity": {n: d.capacity for n, d in places.items() if d.capacity},
		"events": [[str(d.creation)[:19], d.storage_location, d.item_code, d.qty, d.entry_type, d.voucher_no] for d in shown],
		"names": dict(frappe.get_all("Item", {"name": ["in", list(items) or [""]]}, ["name", "item_name"], as_list=True)),
	}  # fmt: skip


# ---------------------------------------------------------------- slotting
@frappe.whitelist()
def slotting(profile, warehouse, floor, days=90):
	"""How often each item was taken from its bin, and the bins that are free. The screen adds the distances."""
	access = _enter(profile, warehouse, "Analysis")
	places = {n: d for n, d in _places(access, warehouse, floor).items() if d.status == "Active"}
	parents = set(frappe.get_all(SL, {"parent_storage_location": ["in", list(places) or [""]], "level": "Bin"}, pluck="parent_storage_location"))
	used = set(frappe.get_all(IL, {"disabled": 0, "warehouse": ["!=", warehouse]}, pluck="storage_location"))
	# the picks belong to the item, not to the bin where it was: otherwise an item that was just moved to a better
	# bin would look as if nobody wanted it. They count for its primary bin, which the ledger takes from first.
	picked = {}
	for d in frappe.get_all(
		LOG, {"warehouse": warehouse, "qty": ["<", 0], "entry_type": "Stock Out", "creation": [">=", add_days(nowdate(), -_days(days))]},
		["item_code"], limit=500000,
	):  # fmt: skip
		picked[d.item_code] = picked.get(d.item_code, 0) + 1
	bins = {}
	for d in _rows(warehouse, places):
		bins.setdefault(d.storage_location, []).append(
			{"item_code": d.item_code, "item_name": d.item_name, "stock_uom": d.stock_uom, "qty": d.bin_qty, "picks": picked.get(d.item_code, 0) if d.is_primary else 0}
		)
	return {
		"bins": bins,
		# free for everybody: no other warehouse has an item there either
		"free": [n for n in places if n not in bins and n not in parents and n not in used],
	}


@frappe.whitelist(methods=["POST"])
@ledger.retry
def swap(profile, warehouse, item_code, source, target):
	"""The item moves from source to target with its Min, Max and Primary. What is in target moves to source."""
	access = _enter(profile, warehouse, "Analysis")
	access.require("Move and Put Away")
	access.require("Edit Item Locations")
	access.check_locations([source, target], warehouse)
	if source == target:
		frappe.throw(_("Choose another location to move to."))

	def in_bin(location):
		return frappe.get_all(IL, {"warehouse": warehouse, "storage_location": location, "disabled": 0}, ["name", "item_code"])

	mine, theirs = in_bin(source), in_bin(target)
	ledger.begin({d.item_code for d in (*mine, *theirs)} | {item_code}, warehouse)
	mine, theirs = in_bin(source), in_bin(target)
	if [d.item_code for d in mine] != [item_code] or len(theirs) > 1:
		frappe.throw(_("The bins have changed. Load the advice again."))
	if theirs and theirs[0].item_code == item_code:
		frappe.throw(_("{0} is in both bins.").format(item_code))
	_relocate(access, warehouse, mine[0].name, target)
	if theirs:
		_relocate(access, warehouse, theirs[0].name, source)
	return len(theirs) + 1


def _relocate(access, warehouse, name, target):
	old = frappe.get_doc(IL, name)
	where = {"item_code": old.item_code, "warehouse": warehouse}
	lots = frappe.get_all(BAL, {**where, "storage_location": old.storage_location, "qty": [">", EPS]}, ["lot", "qty"])
	if lots:
		_move(access, warehouse, old.item_code, old.storage_location, target, lots, _("Slotting"))
	elif not frappe.db.exists(IL, {**where, "storage_location": target}):
		_add(access, warehouse, old.item_code, target)
	new = frappe.get_doc(IL, {**where, "storage_location": target})
	new.update({"min_qty": old.min_qty, "max_qty": old.max_qty, "is_primary": old.is_primary, "disabled": 0})
	new.save(ignore_permissions=True)
	frappe.get_doc(IL, name).delete(ignore_permissions=True)
