"""What the numbers of the Location Ledger say: heatmaps, alerts, replenishment and cycle counts.

Nothing here is stored. Every answer is worked out from the bins as they are now, so it can never be out of date.
"""

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.query_builder.functions import Count, IfNull, Max, Min, Sum
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate

from stockawesome import ledger, search
from stockawesome.ledger import BAL, EPS, IL, LOG, TOT, num
from stockawesome.mapping import _move, _open

SL = "Storage Location"
OUT = ("Stock Out", "Move", "Take Out")
ABC_DAYS = 180


def _enter(profile, warehouse, feature):
	access = _open(profile, feature, warehouse)
	access.require_ledger()
	return access


def _places(access, warehouse, floor=None):
	"""{bin: its location} of everything a warehouse can use, or of one floor"""
	filters = {"building": ["in", access.buildings(warehouse=warehouse) or [""]], "disabled": 0, "level": ["in", ["Slot", "Bin"]]}
	if floor:
		access.check_locations([floor], warehouse)
		lft, rgt = frappe.db.get_value(SL, floor, ["lft", "rgt"])
		filters.update(lft=[">", lft], rgt=["<", rgt])
	return {d.name: d for d in frappe.get_all(SL, filters, ["name", "lft", "status", "capacity", "building"])}


def _rows(warehouse, places):
	fields = ["item_code", "item_name", "stock_uom", "storage_location", "is_primary", "min_qty", "max_qty", "bin_qty", "last_counted_on"]
	return [d for d in frappe.get_all(IL, {"warehouse": warehouse, "disabled": 0}, fields) if d.storage_location in places]


# ---------------------------------------------------------------- heatmaps
@frappe.whitelist()
def heat(profile, warehouse, floor, kind, days=30):
	"""{bins: {name: {tone, value}}, legend: [text of tone 0 to 4]}. Tone 4 is what stands out most; a bin that is
	not in the answer has nothing to say, such as an empty bin on the map of value."""
	access = _enter(profile, warehouse, "Heatmaps")
	places = _places(access, warehouse, floor)
	days = min(max(cint(days) or 30, 1), 730)
	if kind == "Movement":
		return _shares(_picks(warehouse, places, days), _("not moved"), _("times taken from"))
	if kind == "Stock Value":
		access.require("See Stock Value")
		rates = dict(frappe.get_all("Bin", {"warehouse": warehouse}, ["item_code", "valuation_rate"], as_list=True))
		value = {}
		for d in _rows(warehouse, places):
			if d.bin_qty > EPS:
				value[d.storage_location] = flt(value.get(d.storage_location, 0) + d.bin_qty * flt(rates.get(d.item_code)), 2)
		return _shares(value, _("nothing"), frappe.get_cached_value("Company", frappe.get_cached_value("Warehouse", warehouse, "company"), "default_currency"))
	if kind == "Not Moved":
		return _ages(_last_move(warehouse, places), (7, 30, 90), (_("today to 7 days"), _("8 to 30 days"), _("31 to 90 days"), _("longer")))
	if kind == "Last Counted":
		return _ages(_last_count(warehouse, places), (30, 90, 180), (_("up to 30 days ago"), _("31 to 90 days"), _("91 to 180 days"), _("longer, or never")))
	if kind == "Batch Expiry":
		out = {}
		for location, date in _expiry(warehouse, places).items():
			left = date_diff(date, nowdate())
			out[location] = {"tone": 4 if left < 0 else 3 if left <= 30 else 2 if left <= 90 else 1, "value": left}
		return {"bins": out, "legend": [None, _("later"), _("in 31 to 90 days"), _("within 30 days"), _("expired")], "unit": "days left"}
	frappe.throw(_("Not a valid choice."))


def _picks(warehouse, places, days):
	log = frappe.qb.DocType(LOG)
	rows = (
		frappe.qb.from_(log).select(log.storage_location, Count(log.name))
		.where((log.warehouse == warehouse) & (log.qty < 0) & log.entry_type.isin(OUT) & (log.creation >= add_days(nowdate(), -days)))
		.groupby(log.storage_location).run()
	)  # fmt: skip
	moved = dict(rows)
	return {name: moved.get(name, 0) for name in {d.storage_location for d in _rows(warehouse, places)} | {n for n in moved if n in places}}


def _shares(values, none, unit):
	"""Four equal groups of the bins that have a value, so one very busy bin does not make the rest look the same."""
	order = sorted(v for v in values.values() if v > EPS)
	cuts = [order[(len(order) * i) // 4 - 1] if len(order) >= 4 else None for i in (1, 2, 3)]
	if None in cuts:
		top = order[-1] if order else 0
		cuts = [top * i / 4 for i in (1, 2, 3)]
	tone = lambda v: 0 if v <= EPS else 1 + sum(v > c for c in cuts)  # noqa: E731
	used = {}
	for v in order:
		low, high = used.get(tone(v), (v, v))
		used[tone(v)] = (min(low, v), max(high, v))
	legend = [none] + [used.get(i) for i in (1, 2, 3, 4)]
	return {"bins": {k: {"tone": tone(v), "value": v} for k, v in values.items()}, "legend": legend, "unit": unit}


def _ages(dates, limits, texts):
	out = {}
	for location, date in dates.items():
		age = date_diff(nowdate(), getdate(date)) if date else None
		out[location] = {"tone": 4 if age is None else 1 + sum(age > n for n in limits), "value": age}
	return {"bins": out, "legend": [None, *texts], "unit": "days"}


def _in_use(warehouse, places):
	return {d.storage_location for d in _rows(warehouse, places) if d.bin_qty > EPS}


def _last_move(warehouse, places):
	log = frappe.qb.DocType(LOG)
	last = dict(
		frappe.qb.from_(log).select(log.storage_location, Max(log.creation)).where((log.warehouse == warehouse) & (log.entry_type != "Count")).groupby(log.storage_location).run()
	)  # fmt: skip
	return {name: last.get(name) for name in _in_use(warehouse, places)}


def _last_count(warehouse, places):
	"""The oldest count of the items in a bin; None = one of them was never counted"""
	out = {}
	for d in _rows(warehouse, places):
		if d.bin_qty > EPS:
			old = out.get(d.storage_location, d.last_counted_on)
			out[d.storage_location] = min(old, d.last_counted_on) if old and d.last_counted_on else None
	return out


def _expiry(warehouse, places, until=None):
	b, batch = frappe.qb.DocType(BAL), frappe.qb.DocType("Batch")
	q = (
		frappe.qb.from_(b).join(batch).on((batch.name == b.lot) & (batch.item == b.item_code)).select(b.storage_location, Min(batch.expiry_date))
		.where((b.warehouse == warehouse) & (b.qty > EPS) & batch.expiry_date.isnotnull()).groupby(b.storage_location)
	)  # fmt: skip
	return {k: v for k, v in q.run() if k in places}


# ---------------------------------------------------------------- A, B and C
def classes(warehouse):
	"""{item: "A" or "B"}: A = the first 80 % of what went out by value in half a year, B = the next 15 %. The rest is C.
	Kept for some hours, because it reads the whole Stock Ledger of that time."""
	key = f"stockawesome:abc:{warehouse}"
	out = None if frappe.in_test else frappe.cache.get_value(key, expires=True)
	if out is None:
		sle = frappe.qb.DocType("Stock Ledger Entry")
		value = Sum(-sle.stock_value_difference)
		rows = (
			frappe.qb.from_(sle).select(sle.item_code, value)
			.where((sle.warehouse == warehouse) & (sle.is_cancelled == 0) & (sle.actual_qty < 0) & (sle.voucher_type != "Stock Reconciliation"))
			.where(sle.posting_date >= add_days(nowdate(), -ABC_DAYS)).groupby(sle.item_code).orderby(value, order=Order.desc).run()
		)  # fmt: skip
		rows = [(item, flt(v)) for item, v in rows if flt(v) > 0]
		total, seen, out = sum(v for _i, v in rows), 0, {}
		for item, v in rows:
			# the item that crosses the line still belongs to the better class
			share = seen / total
			if share < 0.95:
				out[item] = "A" if share < 0.8 else "B"
			seen += v
		frappe.cache.set_value(key, out, expires_in_sec=6 * 3600)
	return out


# ---------------------------------------------------------------- cycle counts
def _due(access, warehouse, places):
	"""One row per bin with stock: class, last count, and how many days it is late (None = never counted)"""
	abc = classes(warehouse)
	limit = {c: cint(access.doc.get(f"cycle_{c.lower()}")) for c in "ABC"}
	bins = {}
	for d in _rows(warehouse, places):
		if d.bin_qty <= EPS:
			continue
		b = bins.setdefault(d.storage_location, frappe._dict(location=d.storage_location, items=0, klass="C", last=d.last_counted_on, never=False))
		b["items"] += 1
		b.klass = min(b.klass, abc.get(d.item_code, "C"))
		b.never = b.never or not d.last_counted_on
		b.last = min(b.last, d.last_counted_on) if b.last and d.last_counted_on else b.last or d.last_counted_on
	for b in bins.values():
		b.late = None if b.never else date_diff(nowdate(), getdate(b.last)) - limit[b.klass]
		b.due = b.never or b.late >= 0
	return bins


@frappe.whitelist()
def cycle(profile, warehouse):
	from stockawesome import audit

	access = _enter(profile, warehouse, "Start and Submit Audits")
	places = _places(access, warehouse)
	bins = _due(access, warehouse, places)
	busy = _being_counted(warehouse, audit)
	due = [d for d in bins.values() if d.due]
	for d in due:
		d.audit = next((name for name, where in busy.items() if where is None or d.location in where), None)
	# never counted first, then the most late; A before B before C
	due.sort(key=lambda d: (bool(d.audit), d.klass, not d.never, -(d.late or 0), places[d.location].lft))
	return {
		"rows": due[:500], "due": len(due), "bins": len(bins),
		"classes": {c: {"bins": sum(d.klass == c for d in bins.values()), "due": sum(d.klass == c for d in due), "days": cint(access.doc.get(f"cycle_{c.lower()}"))} for c in "ABC"},
	}  # fmt: skip


def _being_counted(warehouse, audit):
	out = {}
	for d in frappe.get_all(
		audit.SA, {"set_warehouse": warehouse, "sa_status": ["in", audit.OPEN], "purpose": "Stock Reconciliation", "desire_item_group": ["is", "not set"]}, ["name", "sa_scope", "sa_bins", "sa_table"]
	):  # fmt: skip
		# an audit in the form covers only the bins of its rows
		out[d.name] = {place for _item, place in audit.table_keys(d.name)} if d.sa_table else audit._scope(d)
	return out


# ---------------------------------------------------------------- replenishment
@frappe.whitelist()
def replenish_list(profile, warehouse, txt=""):
	"""Bins below their Min Qty, with the stock that can fill them up to Max: first Unassigned, then the other bins of
	the item, as far as these keep their own Min Qty. Batches that expire first go first; expired ones stay."""
	access = _enter(profile, warehouse, "Replenish")
	places = _places(access, warehouse)
	rows = _rows(warehouse, places)
	in_bin = {}
	for d in rows:
		in_bin[d.storage_location] = in_bin.get(d.storage_location, 0) + d.bin_qty
	targets = [d for d in rows if d.min_qty > 0 and d.bin_qty < d.min_qty - EPS and places[d.storage_location].status == "Active"]
	if txt:
		for w in search.words(txt):
			items, spots = search.items_with(w), {d.name for d in search.locations(w, access.buildings(warehouse=warehouse), 10**6)}
			targets = [d for d in targets if d.item_code in items or d.storage_location in spots]
	targets.sort(key=lambda d: (not d.is_primary, places[d.storage_location].lft))
	total, targets = len(targets), targets[:200]
	stock = {}
	for item_code in {d.item_code for d in targets}:
		if ledger.tracked(item_code, warehouse):
			stock[item_code] = _sources(item_code, warehouse, places, [d for d in rows if d.item_code == item_code])
	out = []
	for d in targets:
		goal = max(d.max_qty or d.min_qty, d.min_qty)
		need = num(goal - d.bin_qty)
		capacity = places[d.storage_location].capacity
		if capacity:
			need = max(num(min(need, capacity - in_bin[d.storage_location])), 0)
		lines, rest = [], need
		for s in stock.get(d.item_code, []):
			if rest <= EPS:
				break
			if s["location"] == d.storage_location:
				continue
			for lot in s["lots"]:
				take = num(min(rest, lot["qty"], s["free"]))
				if take > EPS:
					lines.append({"source": s["location"], "lot": lot["lot"], "qty": take})
					lot["qty"], s["free"], rest = num(lot["qty"] - take), num(s["free"] - take), num(rest - take)
		out.append({
			"item_code": d.item_code, "item_name": d.item_name, "stock_uom": d.stock_uom, "location": d.storage_location, "primary": d.is_primary,
			"qty": d.bin_qty, "min": d.min_qty, "max": d.max_qty, "need": need, "lines": lines, "missing": rest, "lot_type": ledger.lot_type(d.item_code),
		})  # fmt: skip
	return {"rows": out, "total": total}


def _sources(item_code, warehouse, places, rows):
	"""[{location, free, lots: [{lot, qty}]}] in the order to take from. Bins that are blocked give nothing."""
	kind = ledger.lot_type(item_code)
	expiry = {}
	if kind == "Batch":
		expiry = dict(frappe.get_all("Batch", {"item": item_code, "expiry_date": ["is", "set"]}, ["name", "expiry_date"], as_list=True))
	today = getdate(nowdate())

	def sort(lots):
		good = [(lot, qty) for lot, qty in lots.items() if qty > EPS and (lot or not kind) and not (lot in expiry and expiry[lot] < today)]
		return [{"lot": lot, "qty": num(qty)} for lot, qty in sorted(good, key=lambda d: (expiry.get(d[0]) or getdate("9999-12-31"), d[0]))]

	free = sort(ledger.unassigned(item_code, warehouse))
	out = [{"location": "", "free": num(sum(d["qty"] for d in free)), "lots": free}]
	have = {}
	for d in frappe.get_all(BAL, {"item_code": item_code, "warehouse": warehouse}, ["storage_location", "lot", "qty"]):
		have.setdefault(d.storage_location, {})[d.lot or ""] = d.qty
	bins = [d for d in rows if places[d.storage_location].status == "Active" and d.bin_qty - max(d.min_qty, 0) > EPS]
	# reserve bins before primary ones, and small rests first, which empties bins
	for d in sorted(bins, key=lambda d: (d.is_primary, d.min_qty > 0, d.bin_qty)):
		out.append({"location": d.storage_location, "free": num(d.bin_qty - max(d.min_qty, 0)), "lots": sort(have.get(d.storage_location, {}))})
	return out


@frappe.whitelist(methods=["POST"])
@ledger.retry
def replenish(profile, warehouse, lines):
	"""lines: [{item_code, source, target, lot, qty}]; all of them or, after an error, none"""
	access = _enter(profile, warehouse, "Replenish")
	groups = {}
	for d in frappe.parse_json(lines) or []:
		if not d.get("target"):
			frappe.throw(_("{0}: choose the location.").format(d.get("item_code")))
		groups.setdefault((d["item_code"], d.get("source") or "", d["target"]), []).append(d)
	if not groups:
		frappe.throw(_("Nothing to move."))
	ledger.begin([d[0] for d in groups], warehouse)
	for (item_code, source, target), lots in sorted(groups.items()):
		_move(access, warehouse, item_code, source, target, lots, _("Replenishment"))
	return len({(item, target) for item, _source, target in groups})


# ---------------------------------------------------------------- alerts
KINDS = ("Below Min", "Over Max", "Expiring", "Blocked Stock", "Unassigned", "Count Due")


@frappe.whitelist()
def alerts(profile, warehouse, kind=None):
	"""Without a kind: how many there are of each. With a kind: up to 500 rows of it."""
	access = _enter(profile, warehouse, "See Alerts")
	if kind and kind not in KINDS:
		frappe.throw(_("Not a valid choice."))
	places = _places(access, warehouse)
	rows = _rows(warehouse, places)
	found = {k: _alert(k, access, warehouse, places, rows) for k in ((kind,) if kind else KINDS)}
	if kind:
		return {"rows": found[kind][:500], "total": len(found[kind])}
	return {k: len(v) for k, v in found.items()}


def _alert(kind, access, warehouse, places, rows):
	lft = lambda d: places[d["location"]].lft  # noqa: E731
	row = lambda d, **more: {"item_code": d.item_code, "item_name": d.item_name, "uom": d.stock_uom, "location": d.storage_location, "qty": d.bin_qty, **more}  # noqa: E731
	if kind == "Below Min":
		out = [row(d, limit=d.min_qty) for d in rows if d.min_qty > 0 and d.bin_qty < d.min_qty - EPS]
		return sorted(out, key=lambda d: (d["qty"] > EPS, lft(d)))
	if kind == "Over Max":
		out = [row(d, limit=d.max_qty) for d in rows if d.max_qty > 0 and d.bin_qty > d.max_qty + EPS]
		full = {}
		for d in rows:
			full[d.storage_location] = num(full.get(d.storage_location, 0) + d.bin_qty)
		out += [{"location": k, "qty": v, "limit": places[k].capacity, "capacity": 1} for k, v in full.items() if places[k].capacity and v > places[k].capacity + EPS]
		return sorted(out, key=lft)
	if kind == "Blocked Stock":
		return sorted((row(d, status=places[d.storage_location].status) for d in rows if d.bin_qty > EPS and places[d.storage_location].status != "Active"), key=lft)
	if kind == "Expiring":
		b, batch, item = frappe.qb.DocType(BAL), frappe.qb.DocType("Batch"), frappe.qb.DocType("Item")
		out = (
			frappe.qb.from_(b).join(batch).on((batch.name == b.lot) & (batch.item == b.item_code)).join(item).on(item.name == b.item_code)
			.select(b.item_code, item.item_name, item.stock_uom.as_("uom"), b.storage_location.as_("location"), b.qty, b.lot, batch.expiry_date.as_("date"))
			.where((b.warehouse == warehouse) & (b.qty > EPS) & (batch.expiry_date <= add_days(nowdate(), cint(access.doc.expiry_days))))
			.orderby(batch.expiry_date).run(as_dict=True)
		)  # fmt: skip
		return [{**d, "days": date_diff(d.date, nowdate())} for d in out if d.location in places]
	if kind == "Unassigned":
		# only items that have a location: what never got one is on the Put Away screen
		t, b, item = frappe.qb.DocType(TOT), frappe.qb.DocType(BAL), frappe.qb.DocType("Item")
		# the row without a lot has the quantity of the whole warehouse, also for batch and serial items
		total = frappe.qb.from_(t).select(t.item_code, Sum(t.qty).as_("qty")).where((t.warehouse == warehouse) & (IfNull(t.lot, "") == "")).groupby(t.item_code)
		put = frappe.qb.from_(b).select(b.item_code, Sum(b.qty).as_("qty")).where(b.warehouse == warehouse).groupby(b.item_code)
		free = total.qty - IfNull(put.qty, 0)
		return (
			frappe.qb.from_(total).join(item).on(item.name == total.item_code).left_join(put).on(put.item_code == total.item_code)
			.select(item.name.as_("item_code"), item.item_name, item.stock_uom.as_("uom"), free.as_("qty")).where(free > EPS).orderby(item.item_name).run(as_dict=True)
		)  # fmt: skip
	due = [d for d in _due(access, warehouse, places).values() if d.due]
	return sorted(({"location": d.location, "klass": d.klass, "date": None if d.never else d.last, "days": d.late, "items": d["items"]} for d in due), key=lambda d: (d["klass"], lft(d)))


def daily_summary():
	"""A notification every morning, where the profile wants it and there is something to do"""
	me = frappe.session.user
	try:
		for name in frappe.get_all("Stock Profile", {"disabled": 0, "daily_alerts": 1, "use_location_ledger": 1}, pluck="name"):
			for user in frappe.get_all("Stock Profile User", {"parent": name, "parenttype": "Stock Profile"}, pluck="user"):
				if not frappe.db.get_value("User", user, "enabled"):
					continue
				frappe.set_user(user)
				try:
					_tell(name, user)
				except Exception:
					frappe.log_error(title=f"StockAwesome: daily summary of {name} for {user}"[:140])
	finally:
		frappe.set_user(me)


def _tell(profile, user):
	from stockawesome.profile import Access

	access = Access(profile)
	if not access.can("See Alerts"):
		return
	parts = []
	for warehouse in (w for names in access.warehouses.values() for w in names):
		counts = {k: n for k, n in alerts(profile, warehouse).items() if n}
		if counts:
			parts.append((warehouse, counts))
	if not parts:
		return
	esc = frappe.utils.escape_html
	text = "".join(f"<p><b>{esc(w)}</b>: " + ", ".join(f"{_(k)} {n}" for k, n in counts.items()) + "</p>" for w, counts in parts)
	total = sum(sum(c.values()) for _w, c in parts)
	frappe.get_doc({
		"doctype": "Notification Log", "type": "Alert", "for_user": user, "from_user": "Administrator", "document_type": "Stock Profile", "document_name": profile,
		"subject": _("Warehouse: {0} things to look at").format(total), "email_content": text, "link": "/desk/stock-awesome/alerts",
	}).insert(ignore_permissions=True)  # fmt: skip
