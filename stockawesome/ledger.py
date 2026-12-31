"""Location Ledger: how much of an item is in which bin.

ERPNext keeps the quantity per warehouse. This keeps, for items that have an Item Location:
- Location Stock Total: the warehouse quantity as far as it is worked in here,
- Location Balance: the quantity per bin (and batch or serial number),
- Location Ledger Entry: every change of a bin.
Unassigned = warehouse quantity - all bins. It is never stored, so bins and Unassigned always add up.

A stock transaction only notes which items it touched. Right after its commit the real warehouse
quantity is compared with Location Stock Total and the difference goes into the bins. So backdated
entries, reconciliations and cancellations need no rules of their own, and whatever was missed (for
example while the ledger was off) is made up by the next transaction or by the hourly sync_all.
"""

from functools import wraps

import frappe
from frappe import _
from frappe.utils import flt

from stockawesome import live

IL, BAL, TOT, LOG = "Item Location", "Location Balance", "Location Stock Total", "Location Ledger Entry"
EPS = 0.000001
CACHE = "stockawesome:ledger_settings"


def num(v):
	return flt(v, 6)


# ---------------------------------------------------------------- settings
def profile_warehouses(doc):
	"""Names of the non-group warehouses of a Stock Profile."""
	from stockawesome.profile import Access

	companies = [d.company for d in doc.companies] or [doc.company]
	filters = {"company": ["in", companies], "is_group": 0}
	if doc.warehouses:
		filters["name"] = ["in", Access._expand("Warehouse", [d.warehouse for d in doc.warehouses]) or [""]]
	return frappe.get_all("Warehouse", filters, pluck="name")


def all_settings():
	"""{warehouse: {incoming, lots}} of the warehouses that have a ledger"""

	def build():
		out = {}
		for name in frappe.get_all("Stock Profile", {"disabled": 0, "use_location_ledger": 1}, pluck="name", order_by="name"):
			doc = frappe.get_doc("Stock Profile", name)
			for wh in profile_warehouses(doc):
				out.setdefault(wh, {"incoming": doc.incoming_to or "Unassigned", "lots": bool(doc.allow_batch_serial)})
		return out

	out = frappe.cache.get_value(CACHE, expires=True)
	if out is None:
		out = build()
		frappe.cache.set_value(CACHE, out, expires_in_sec=3600)
	return out


def clear_settings(doc=None, method=None, *args, **kwargs):
	frappe.cache.delete_value(CACHE)
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(CACHE))


def lot_type(item_code):
	"""What tells the pieces of an item apart: a serial number, a batch or nothing."""
	item = frappe.db.get_value("Item", item_code, ["has_serial_no", "has_batch_no"], as_dict=True, cache=True)
	return "Serial No" if item.has_serial_no else "Batch" if item.has_batch_no else ""


def tracked(item_code, warehouse):
	settings = all_settings().get(warehouse)
	return settings if settings and (settings["lots"] or not lot_type(item_code)) else None


# ---------------------------------------------------------------- following ERPNext
def on_stock_ledger_entry(doc, method=None):
	touched = getattr(frappe.local, "stockawesome_touched", None)
	if touched is None:
		touched = frappe.local.stockawesome_touched = {}
		frappe.db.after_commit.add(flush)
		frappe.db.after_rollback.add(forget)
	t = touched.setdefault((doc.item_code, doc.warehouse), {"vouchers": {}, "lots": set(), "all_lots": False})
	t["vouchers"][(doc.voucher_type, doc.voucher_no)] = bool(doc.is_cancelled)
	if doc.serial_and_batch_bundle:
		t["bundles"] = {*t.get("bundles", ()), doc.serial_and_batch_bundle}
	elif doc.batch_no and not doc.serial_no:
		t["lots"].add(doc.batch_no)
	else:
		t["all_lots"] = True


def forget():
	frappe.local.stockawesome_touched = None


def begin(items, warehouse):
	"""Starts a fresh transaction and locks the stock row of each item in ERPNext, which is what a sale locks
	too. Everything read after this is up to date, and nobody else changes these bins until the commit."""
	if not frappe.in_test:
		frappe.db.commit()
	for item_code in sorted(set(items)):
		# plain sql on purpose: the first ordinary read fixes what this transaction can see, and the helpers of
		# Frappe may read a doctype before the lock is there
		if not frappe.db.sql(
			"select name from `tabBin` where item_code = %s and warehouse = %s for update", (item_code, warehouse)
		):
			frappe.db.sql("select name from `tabItem` where name = %s for update", item_code)



def flush():
	"""Runs right after the commit of a stock transaction, in transactions of its own: the sale is saved, so a
	fault here cannot stop it. What goes wrong is logged and made up for by the next one or by sync_all."""
	touched = getattr(frappe.local, "stockawesome_touched", None) or {}
	forget()
	settings = all_settings()
	for (item_code, warehouse), t in sorted(touched.items()):
		if warehouse in settings and not _of_audit(t["vouchers"]):
			attempt_work(item_code, warehouse, lambda i=item_code, w=warehouse, t=t: work_in(i, w, t))


def _of_audit(vouchers):
	"""The reconciliation of a stock audit sets the bins itself, see audit.set_bins"""
	from stockawesome.audit import audit_of

	return any(voucher_type == "Stock Reconciliation" and audit_of(voucher_no) for voucher_type, voucher_no in vouchers)


def attempt_work(item_code, warehouse, work):
	for attempt in (1, 2, 3):
		begin([item_code], warehouse)
		frappe.db.savepoint("stockawesome")
		try:
			work()
			if not frappe.in_test:
				frappe.db.commit()
			return
		except Exception as e:
			frappe.db.rollback(**({"save_point": "stockawesome"} if frappe.in_test else {}))
			if frappe.db.is_deadlocked(e) and attempt < 3:
				continue
			frappe.log_error(title=f"StockAwesome: Location Ledger of {item_code} in {warehouse}"[:140])
			if not frappe.in_test:
				frappe.db.commit()
			return


def retry(fn):
	"""For moves on the screen: two people at the same items at the same moment."""

	@wraps(fn)
	def run(*args, **kwargs):
		for attempt in (1, 2, 3):
			try:
				return fn(*args, **kwargs)
			except frappe.QueryDeadlockError:
				if attempt == 3 or frappe.in_test:
					raise
				frappe.db.rollback()
				frappe.clear_messages()

	return run


def work_in(item_code, warehouse, touched=None):
	"""Brings the bins of one item and warehouse in line with ERPNext. Call begin first."""
	settings = tracked(item_code, warehouse)
	if not settings or not frappe.db.exists(IL, {"item_code": item_code, "warehouse": warehouse}):
		return
	kind = lot_type(item_code)
	lots = None
	if kind and touched and not touched["all_lots"]:
		lots = set(touched["lots"])
		if touched.get("bundles"):
			field = "serial_no" if kind == "Serial No" else "batch_no"
			lots |= set(
				frappe.get_all(
					"Serial and Batch Entry", {"parent": ["in", list(touched["bundles"])], field: ["is", "set"]}, pluck=field
				)
			)
	seen = _totals(item_code, warehouse)
	first = not seen
	now = warehouse_qty(item_code, warehouse, kind, lots)
	vouchers = touched["vouchers"] if touched else {}
	if not first:
		for lot in sorted({*now, *(seen if lots is None else lots)} - ({""} if kind else set())):
			delta = num(now.get(lot, 0) - (seen[lot].qty if lot in seen else 0))
			_spread(item_code, warehouse, lot, delta, now.get(lot, 0), settings, vouchers)
	_save_totals(item_code, warehouse, seen, now, kind, lots)


def warehouse_qty(item_code, warehouse, kind, lots=None, lock=True):
	"""{lot: quantity in ERPNext}. An item without batch or serial number has the one lot ''."""
	total = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty", for_update=lock)
	out = {"": num(total)}
	if kind == "Serial No":
		filters = {"item_code": item_code, "warehouse": warehouse}
		if lots is not None:
			filters["name"] = ["in", list(lots) or [""]]
		out.update(dict.fromkeys(frappe.get_all("Serial No", filters, pluck="name"), 1.0))
	elif kind == "Batch":
		sle, entry = frappe.qb.DocType("Stock Ledger Entry"), frappe.qb.DocType("Serial and Batch Entry")
		total = frappe.qb.functions("SUM", entry.qty)
		q = (
			frappe.qb.from_(sle)
			.join(entry)
			.on(entry.parent == sle.serial_and_batch_bundle)
			.select(entry.batch_no, total)
			.where((sle.item_code == item_code) & (sle.warehouse == warehouse) & (sle.is_cancelled == 0))
			.groupby(entry.batch_no)
		)
		# documents of older versions have the batch on the ledger entry itself
		old = (
			frappe.qb.from_(sle)
			.select(sle.batch_no, frappe.qb.functions("SUM", sle.actual_qty))
			.where((sle.item_code == item_code) & (sle.warehouse == warehouse) & (sle.is_cancelled == 0))
			.where((sle.serial_and_batch_bundle.isnull()) | (sle.serial_and_batch_bundle == ""))
			.groupby(sle.batch_no)
		)
		if lots is not None:
			q, old = q.where(entry.batch_no.isin(list(lots) or [""])), old.where(sle.batch_no.isin(list(lots) or [""]))
		for batch, qty in (*q.run(), *old.run()):
			if batch:
				out[batch] = num(out.get(batch, 0) + flt(qty))
	return out


def _totals(item_code, warehouse):
	"""The rows of Location Stock Total"""
	t = frappe.qb.DocType(TOT)
	rows = (
		frappe.qb.from_(t)
		.select(t.name, t.lot, t.qty)
		.where((t.item_code == item_code) & (t.warehouse == warehouse))
		.run(as_dict=True)
	)
	return {d.lot or "": d for d in rows}


def _save_totals(item_code, warehouse, seen, now, kind, lots):
	for lot in {*now, *(seen if lots is None else lots)}:
		qty, row = now.get(lot, 0), seen.get(lot)
		if not row:
			if qty or not lot:
				_insert(TOT, item_code=item_code, warehouse=warehouse, lot=lot, qty=qty)
		elif lot and not qty:
			frappe.db.delete(TOT, {"name": row.name})
		elif abs(row.qty - qty) > EPS:
			frappe.db.set_value(TOT, row.name, "qty", qty)


def _insert(doctype, **values):
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.set_user_and_timestamp()
	doc.set_new_name()
	doc.db_insert()
	return doc.name


# ---------------------------------------------------------------- into and out of the bins
def bins(item_code, warehouse, lot=None):
	"""The bins of an item in the order stock is taken from them: primary, then active bins, then the rest."""
	il, sl, b = frappe.qb.DocType(IL), frappe.qb.DocType("Storage Location"), frappe.qb.DocType(BAL)
	rows = (
		frappe.qb.from_(il)
		.join(sl)
		.on(sl.name == il.storage_location)
		.select(
			il.name, il.storage_location, il.is_primary, il.min_qty, il.max_qty, il.bin_qty, il.disabled,
			sl.status, sl.lft, sl.disabled.as_("location_disabled"),
		)
		.where((il.item_code == item_code) & (il.warehouse == warehouse))
		.run(as_dict=True)
	)  # fmt: skip
	if lot is not None:
		have = {}
		for loc, qty in (
			frappe.qb.from_(b)
			.select(b.storage_location, b.qty)
			.where((b.item_code == item_code) & (b.warehouse == warehouse) & (b.lot == lot))
			.run()
		):
			have[loc] = num(have.get(loc, 0) + qty)
		for d in rows:
			d.qty = have.get(d.storage_location, 0)
	for d in rows:
		d.usable = d.status == "Active" and not d.disabled and not d.location_disabled
	return sorted(rows, key=lambda d: (not d.usable, not d.is_primary, d.lft))


def _spread(item_code, warehouse, lot, delta, now, settings, vouchers):
	rows = bins(item_code, warehouse, lot)
	in_bins = num(sum(d.qty for d in rows))
	voucher = list(vouchers)[-1] if vouchers else (None, None)
	cancelled = [v for v, c in vouchers.items() if c]
	before = _bins_of_vouchers(item_code, warehouse, lot, cancelled) if cancelled and delta else {}

	# more in the bins than in the warehouse cannot be, whatever happened
	out = min(max(-delta, in_bins - max(now, 0)), in_bins)
	if out > EPS:
		# a cancelled receipt leaves the bin it went into
		rows.sort(key=lambda d: before.get(d.storage_location, 0) <= 0)
		for d in rows:
			take = min(out, d.qty)
			if take > EPS:
				kind = "Cancelled" if before.get(d.storage_location, 0) > 0 else "Stock Out"
				change(item_code, warehouse, d.storage_location, lot, -take, kind, voucher)
				out = num(out - take)
	elif delta > EPS:
		room = min(delta, num(now - in_bins))
		# a cancelled sale goes back to the bins it was taken from
		for d in rows:
			back = min(room, -before.get(d.storage_location, 0))
			if back > EPS:
				change(item_code, warehouse, d.storage_location, lot, back, "Cancelled", voucher)
				room = num(room - back)
		primary = next((d for d in rows if d.is_primary and d.usable), None)
		if room > EPS and settings["incoming"] == "Primary Bin" and primary and not cancelled:
			change(item_code, warehouse, primary.storage_location, lot, room, "Stock In", voucher)


def _bins_of_vouchers(item_code, warehouse, lot, vouchers):
	"""{location: net quantity} these documents brought into the bins"""
	out = {}
	for voucher_type, voucher_no in vouchers:
		for d in frappe.get_all(
			LOG,
			{"voucher_type": voucher_type, "voucher_no": voucher_no, "item_code": item_code, "warehouse": warehouse, "lot": lot},
			["storage_location", "qty"],
		):  # fmt: skip
			out[d.storage_location] = num(out.get(d.storage_location, 0) + d.qty)
	return out


def change(item_code, warehouse, location, lot, qty, entry_type, voucher=(None, None), other=None, remarks=None):
	"""Every change of a bin goes through here."""
	where = {"item_code": item_code, "warehouse": warehouse, "storage_location": location, "lot": lot}
	row = frappe.db.get_value(BAL, where, ["name", "qty"], as_dict=True)
	balance = num((row.qty if row else 0) + qty)
	if balance < -EPS:
		frappe.throw(_("Bin {0} has only {1} of {2}.").format(location, flt(balance - qty), item_code))
	if row and abs(balance) <= EPS:
		frappe.db.delete(BAL, {"name": row.name})
	elif row:
		frappe.db.set_value(BAL, row.name, "qty", balance)
	else:
		_insert(BAL, **where, qty=balance)
	total = num(sum(frappe.get_all(BAL, {k: where[k] for k in where if k != "lot"}, pluck="qty")))
	frappe.db.set_value(
		IL, {"item_code": item_code, "warehouse": warehouse, "storage_location": location}, "bin_qty", total, update_modified=False
	)
	live.tell(location)
	_insert(
		LOG, **where, qty=num(qty), balance=total, entry_type=entry_type, voucher_type=voucher[0], voucher_no=voucher[1],
		other_location=other, user=frappe.session.user, remarks=remarks,
	)  # fmt: skip


def unassigned(item_code, warehouse):
	"""{lot: quantity that is in no bin}"""
	kind = lot_type(item_code)
	if kind:
		out = {lot: d.qty for lot, d in _totals(item_code, warehouse).items() if lot}
	else:
		out = {"": flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"))}
	for d in frappe.get_all(BAL, {"item_code": item_code, "warehouse": warehouse}, ["lot", "qty"]):
		out[d.lot or ""] = num(out.get(d.lot or "", 0) - d.qty)
	return {lot: num(qty) for lot, qty in out.items() if abs(qty) > EPS}


# ---------------------------------------------------------------- after a stock audit
def apply_count(item_code, warehouse, changes, voucher):
	"""changes: {lot: {real, bins: {location: difference}}}. `real` is what the reconciliation changed in the
	warehouse; each bin gets its own difference, so what was sold since the count stays sold."""
	settings = tracked(item_code, warehouse)
	mine = {"item_code": item_code, "warehouse": warehouse}
	if not settings or frappe.db.exists(LOG, {**mine, "voucher_type": voucher[0], "voucher_no": voucher[1], "entry_type": "Count"}):
		return
	seen = _totals(item_code, warehouse)
	for lot, d in changes.items():
		for location, qty in d["bins"].items():
			if qty > 0 and not frappe.db.exists(IL, {**mine, "storage_location": location}):
				frappe.get_doc(
					{"doctype": IL, **mine, "storage_location": location, "company": frappe.get_cached_value("Warehouse", warehouse, "company")}
				).insert(ignore_permissions=True)  # fmt: skip
			_change_up_to(item_code, warehouse, location, lot, qty, "Count", voucher)
	_settle(item_code, warehouse, seen, {lot: d["real"] for lot, d in changes.items()}, settings)


def undo_count(item_code, warehouse, changes, voucher):
	"""The reconciliation was cancelled: the bins go back by what the audit had changed."""
	settings = tracked(item_code, warehouse)
	if not settings:
		return
	seen = _totals(item_code, warehouse)
	for lot in {*changes, *frappe.get_all(LOG, {"voucher_no": voucher[1], "item_code": item_code, "warehouse": warehouse}, pluck="lot")}:
		for location, qty in _bins_of_vouchers(item_code, warehouse, lot or "", [voucher]).items():
			_change_up_to(item_code, warehouse, location, lot or "", -qty, "Cancelled", voucher)
	_settle(item_code, warehouse, seen, {lot: -d["real"] for lot, d in changes.items()}, settings)


def _change_up_to(item_code, warehouse, location, lot, qty, entry_type, voucher):
	have = frappe.db.get_value(BAL, {"item_code": item_code, "warehouse": warehouse, "storage_location": location, "lot": lot}, "qty")
	qty = max(num(qty), -flt(have))
	if abs(qty) > EPS:
		change(item_code, warehouse, location, lot, qty, entry_type, voucher)


def _settle(item_code, warehouse, seen, explained, settings):
	"""The rest of the difference to ERPNext, e.g. a sale in the same moment, goes the usual way."""
	if not frappe.db.exists(IL, {"item_code": item_code, "warehouse": warehouse}):
		return
	kind = lot_type(item_code)
	now = warehouse_qty(item_code, warehouse, kind)
	for lot in sorted({*now, *seen} - ({""} if kind else set())):
		# without totals the item was not followed before, so there is nothing to make up for
		before = seen[lot].qty if lot in seen else 0
		delta = num(now.get(lot, 0) - before - explained.get(lot, 0)) if seen else 0
		_spread(item_code, warehouse, lot, delta, now.get(lot, 0), settings, {})
	_save_totals(item_code, warehouse, _totals(item_code, warehouse), now, kind, None)


# ---------------------------------------------------------------- catching up
def sync_all():
	"""Hourly: items whose stock changed without passing through here, e.g. a repost or a restore."""
	b, t = frappe.qb.DocType("Bin"), frappe.qb.DocType(TOT)
	rows = (
		frappe.qb.from_(t)
		.left_join(b)
		.on((b.item_code == t.item_code) & (b.warehouse == t.warehouse))
		.select(t.item_code, t.warehouse, t.qty, b.actual_qty)
		.where(t.lot == "")
		.run(as_dict=True)
	)
	for d in rows:
		if abs(flt(d.qty) - flt(d.actual_qty)) > EPS:
			attempt_work(d.item_code, d.warehouse, lambda d=d: work_in(d.item_code, d.warehouse))
