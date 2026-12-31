"""Stock Audit: count bin by bin, compare, reconcile.

Every scan is one row of Stock Audit Count with the bin quantity of that moment. So several people can count at
once, nothing is overwritten, and stock that is sold after its bin was counted does no harm: the audit works with
differences (counted - system at that moment), not with the quantities at the end.

While counting, the Stock Audit is a draft without rows. Submitting it writes one row per item and bin. The row
without a location stands for the stock that was in no bin (Unassigned), so the rows of an item always add up to
the difference of the whole warehouse.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from stockawesome import ledger, mapping, search
from stockawesome.ledger import BAL, EPS, IL, TOT, num
from stockawesome.profile import Access

SA, COUNT, SR, SL = "Stock Audit", "Stock Audit Count", "Stock Reconciliation", "Storage Location"
LEAD, COUNTER = "Start and Submit Audits", "Count Stock"
REFERENCE = "custom_source_doc_reference"
TO_COUNT = "Bin To Count"
LISTED = "Listed"  # a row of the Stock Audit form, counted or not
OPEN = ("Counting", "To Reconcile", "Reconciliation Draft")


# ---------------------------------------------------------------- the documents
def guard(doc, method=None):
	"""An audit of this screen is counted, submitted and cancelled on this screen only: the standard form knows
	nothing of its counts."""
	if doc.get("sa_profile") and not doc.flags.stockawesome:
		frappe.throw(_("This audit belongs to the StockAwesome screen. Open it there."), title=_("Stock Audit"))


def audit_of(reconciliation):
	"""The audit of this screen a Stock Reconciliation was made from, or None"""
	if not frappe.get_meta(SR).has_field(REFERENCE):
		return None
	name = frappe.db.get_value(SR, reconciliation, REFERENCE)
	return name if name and _is_ours(name) else None


def _is_ours(name):
	return frappe.get_meta(SA).has_field("sa_profile") and frappe.db.get_value(SA, name, "sa_profile")


def guard_reconciliation(doc, method=None):
	if doc.is_new() and doc.get(REFERENCE) and not doc.flags.stockawesome and _is_ours(doc.get(REFERENCE)):
		frappe.throw(_("Create the reconciliation of this audit on the StockAwesome screen."), title=_("Stock Audit"))


def on_reconciliation(doc, method=None):
	name = doc.get(REFERENCE)
	if not name or not _is_ours(name):
		return
	if method == "on_submit":
		_set(name, "Reconciled", reconciled=1, sa_reconciliation=doc.name)
		_after_commit(lambda: set_bins(name, (SR, doc.name)))
	elif frappe.db.get_value(SA, name, "sa_reconciliation") == doc.name:
		_set(name, "To Reconcile", reconciled=0, sa_reconciliation=None)
		if method == "on_cancel":
			_after_commit(lambda: set_bins(name, (SR, doc.name), undo=True))


def _after_commit(fn):
	frappe.db.after_commit.add(fn)


def _set(name, status, **values):
	frappe.db.set_value(SA, name, {"sa_status": status, **values})


def set_bins(name, voucher, undo=False):
	"""After the reconciliation: every bin gets the difference that was counted in it."""
	warehouse = frappe.db.get_value(SA, name, "set_warehouse")
	work = ledger.undo_count if undo else ledger.apply_count
	for item_code, changes in sorted(_changes(name).items()):
		ledger.attempt_work(item_code, warehouse, lambda i=item_code, c=changes: work(i, warehouse, c, voucher))
	if not undo:
		# a bin in which an item was found for the first time has its Item Location only now
		_note_count(frappe.get_doc(SA, name))
		if not frappe.in_test:
			frappe.db.commit()


def _changes(name):
	"""{item: {lot: {real, bins: {location: difference}}}} of a submitted audit"""
	out = {}
	for d in frappe.get_all(
		"Stock Audit Item", {"parent": name, "parenttype": SA}, ["item_code", "lot", "storage_location", "qty", "actual_qty"]
	):
		lot = out.setdefault(d.item_code, {}).setdefault(d.lot or "", {"real": 0, "bins": {}})
		diff = num(d.qty - d.actual_qty)
		lot["real"] = num(lot["real"] + diff)
		if d.storage_location:
			lot["bins"][d.storage_location] = num(lot["bins"].get(d.storage_location, 0) + diff)
	return out


# ---------------------------------------------------------------- opening an audit
def _access(profile, *features):
	access = Access(profile)
	if not any(access.can(f) for f in features):
		access.require(features[0])
	return access


def _lock(name):
	"""One change of an audit at a time: a scan that is sent twice, or that comes while somebody submits. The commit
	first, so that everything read after the lock is what the one before has written."""
	if not frappe.in_test:
		frappe.db.commit()
	frappe.db.sql("select name from `tabStock Audit` where name = %s for update", name)


def _open(profile, name, *features, status=None):
	access = _access(profile, *(features or (COUNTER, LEAD, "Reconcile Audits")))
	doc = frappe.get_doc(SA, name)
	if not doc.get("sa_profile"):
		frappe.throw(_("This audit was not made on this screen."))
	access.require_warehouse(doc.set_warehouse)
	if status and doc.sa_status != status:
		frappe.throw(_("This audit is {0}.").format(_(doc.sa_status)))
	return access, doc


def _sees(access, doc):
	"""May this user see system quantities of the audit?"""
	return not doc.sa_blind or access.can(LEAD) or access.can("Reconcile Audits")


@frappe.whitelist()
def list_audits(profile, start=0, status=None, table=None, txt=""):
	from stockawesome.setup.stock_audit import ready

	access = _access(profile, COUNTER, LEAD, "Reconcile Audits")
	if not ready():
		frappe.throw(_("Stock Audit is not prepared on this site. Run bench migrate and look at the Error Log."))
	warehouses = [w for names in access.warehouses.values() for w in names] or [""]
	filters = {"set_warehouse": ["in", warehouses]}
	if table is not None:
		# the form shows its own audits and those of the older form, the screen by bin all but the ones of the form
		filters.update({"sa_table": 0} if not cint(table) else {})
	if status:
		filters["sa_status"] = ["in", OPEN] if status == "Open" else status
	typed = search.words(txt)
	if typed:
		sa, user = frappe.qb.DocType(SA), frappe.qb.DocType("User")
		q = frappe.qb.from_(sa).left_join(user).on(user.name == sa.owner).select(sa.name).where(sa.set_warehouse.isin(warehouses))
		for w in typed:
			q = q.where(search._any([sa[f].like(search._like(w)) for f in ("name", "remarks", "set_warehouse", "purpose", "sa_status", "sa_scope", "desire_item_group")] + [user.full_name.like(search._like(w))]))
		filters["name"] = ["in", [r[0] for r in q.run()] or [""]]
	rows = frappe.get_all(
		SA, filters,
		["name", "company", "set_warehouse as warehouse", "posting_date", "purpose", "sa_status as status", "sa_scope as scope", "sa_bins as bins", "desire_item_group as item_group",
			"sa_profile", "sa_table", "docstatus", "reconciled", "owner", "remarks", "valuation_difference_amount as value", "sa_reconciliation as reconciliation"],
		order_by="creation desc", start=cint(start), limit=50,
	)  # fmt: skip
	money = access.can("See Stock Value")
	for d in rows:
		d.ours = bool(d.sa_profile)
		if not d.ours:
			d.status = "Draft" if d.docstatus == 0 else "Cancelled" if d.docstatus == 2 else "Reconciled" if d.reconciled else "Submitted"
		if not money or not d.ours:
			d.value = None
		d.owner = frappe.get_cached_value("User", d.owner, "full_name") or d.owner
	return {"rows": rows, "total": frappe.db.count(SA, filters)}


@frappe.whitelist(methods=["POST"])
def start(profile, warehouse, purpose="Stock Reconciliation", scope=None, item_group=None, blind=1, remarks=None, bins=None, table=0):
	"""bins: names of the bins of a cycle count, instead of a scope"""
	access = _access(profile, LEAD)
	access.require_warehouse(warehouse)
	if not access.doc.get("audit_form" if cint(table) else "audit_bins"):
		frappe.throw(_("This way of counting is switched off in your Stock Profile."), title=_("Not allowed"))
	if cint(table):
		scope = item_group = bins = None
	scope, item_group = scope or None, item_group or None
	if purpose not in ("Surprise Audit", "Stock Reconciliation"):
		frappe.throw(_("Not a valid choice."))
	bins = sorted(set(frappe.parse_json(bins) or []))
	if len(bins) > 500:
		frappe.throw(_("A cycle count can have at most 500 bins."))
	if bins:
		scope = None
		access.check_locations(bins, warehouse)
	if scope:
		access.check_locations([scope], warehouse)
	if item_group and not frappe.db.exists("Item Group", item_group):
		frappe.throw(_("Item Group not found."))
	followed = bool(access.doc.use_location_ledger)
	if (scope or bins) and not followed:
		frappe.throw(_("Counting only a part of the warehouse needs the Location Ledger, because ERPNext has no quantity per location."))
	company = frappe.get_cached_value("Warehouse", warehouse, "company")
	if purpose == "Stock Reconciliation" and not cint(table):
		_check_overlap(warehouse, scope, item_group, bins)
	doc = frappe.get_doc(
		{
			"doctype": SA, "company": company, "abbr": frappe.get_cached_value("Company", company, "abbr"), "title": company,
			"naming_series": (frappe.get_meta(SA).get_field("naming_series").options or "").split("\n")[0],
			"set_posting_time": 1, "posting_date": now_datetime().date(), "posting_time": now_datetime().strftime("%H:%M:%S"),
			"currency": frappe.get_cached_value("Company", company, "default_currency"), "selling_price_list": access.doc.audit_price_list,
			"purpose": purpose, "set_warehouse": warehouse, "desire_item_group": item_group, "remarks": remarks,
			"sa_profile": access.doc.name, "sa_status": "Counting", "sa_scope": scope, "sa_bins": len(bins), "sa_table": cint(table), "sa_blind": cint(blind), "sa_ledger": cint(followed),
			"reconciled": 0, "qty_input_popup": 0,
		}
	)  # fmt: skip
	doc.flags.stockawesome = doc.flags.ignore_mandatory = True
	doc.insert(ignore_permissions=True)
	for location in bins:
		# as rows with a link, so that Change Codes finds them
		ledger._insert(COUNT, audit=doc.name, kind=TO_COUNT, storage_location=location, user=frappe.session.user, void=0)
	return doc.name


def table_keys(name):
	"""{(item, location)} of the rows of an audit in the form"""
	return {
		(d.item_code, d.storage_location or "")
		for d in frappe.get_all(COUNT, {"audit": name, "void": 0, "kind": ["in", [LISTED, "Count"]]}, ["item_code", "storage_location"])
	}


def _part(doc):
	"""Is only a part of the warehouse counted?"""
	return bool(doc.sa_scope or doc.sa_bins)


def _check_overlap(warehouse, scope, item_group, bins=()):
	"""The same difference found by two audits would be corrected twice."""

	def pos(doctype, name):
		return frappe.db.get_value(doctype, name, ["lft", "rgt"]) if name else None

	def meet(a, b):
		return not a or not b or (a[0] <= b[0] and a[1] >= b[1]) or (b[0] <= a[0] and b[1] >= a[1])

	for d in frappe.get_all(
		SA, {"set_warehouse": warehouse, "sa_status": ["in", OPEN], "purpose": "Stock Reconciliation"}, ["name", "sa_scope", "sa_bins", "sa_table", "desire_item_group"]
	):
		if d.sa_table:
			mine = _scope(frappe._dict(sa_scope=scope, sa_bins=0)) if not bins else set(bins)
			groups = _groups(frappe._dict(desire_item_group=item_group))
			keys = table_keys(d.name)
			group_of = dict(frappe.get_all("Item", {"name": ["in", list({k[0] for k in keys}) or [""]]}, ["name", "item_group"], as_list=True)) if groups else {}
			if any((mine is None or place in mine) and (groups is None or group_of.get(item) in groups) for item, place in keys):
				frappe.throw(_("Audit {0} has items of the same stock and is still open. Finish it first, or choose another part of the warehouse.").format(d.name))
			continue
		if bins or d.sa_bins:
			mine, theirs = set(bins) or _scope(frappe._dict(sa_scope=scope)), _scope(d)
			same_place = mine is None or theirs is None or bool(mine & theirs)
		else:
			same_place = meet(pos(SL, scope), pos(SL, d.sa_scope))
		if same_place and meet(pos("Item Group", item_group), pos("Item Group", d.desire_item_group)):
			frappe.throw(_("Audit {0} of the same stock is still open. Finish it first, or choose another part of the warehouse.").format(d.name))


# ---------------------------------------------------------------- what should be there
def _scope(doc):
	"""Names of the locations of this audit, or None for the whole warehouse"""
	if doc.sa_bins:
		return set(frappe.get_all(COUNT, {"audit": doc.name, "kind": TO_COUNT}, pluck="storage_location"))
	return set(Access._expand(SL, [doc.sa_scope])) if doc.sa_scope else None


def _groups(doc):
	return set(Access._expand("Item Group", [doc.desire_item_group])) if doc.desire_item_group else None


def _expected(doc, location=None):
	"""{(item, lot, location): system quantity}. Location '' = stock that is in no bin. Without the ledger the
	quantity of a location is not known (None), and '' has the quantity of the warehouse. With a location: only
	what is in it, which is quick also in a big warehouse."""
	warehouse, places, groups = doc.set_warehouse, {location} if location else _scope(doc), _groups(doc)
	settings = ledger.all_settings().get(warehouse) or {}
	lots_too = bool(settings.get("lots")) if doc.sa_ledger else bool(frappe.db.get_value("Stock Profile", doc.sa_profile, "allow_batch_serial"))
	here = {"storage_location": location} if location else {}
	if doc.sa_table:
		# only the items of the form; the rest of the warehouse is nobody's business here
		here["item_code"] = ["in", doc.flags.sa_items or list({item for item, _place in table_keys(doc.name)}) or [""]]
	if doc.sa_ledger:
		stock = frappe.get_all(BAL, {"warehouse": warehouse, "qty": [">", EPS], **here}, ["item_code", "lot", "storage_location", "qty"])
	else:
		stock = frappe.get_all(IL, {"warehouse": warehouse, "disabled": 0, **here}, ["item_code", "storage_location"])
	of_warehouse = frappe.get_all("Bin", {"warehouse": warehouse, **here}, ["item_code", "actual_qty"]) if places is None else []
	names = {d.item_code for d in (*stock, *of_warehouse)}
	items = {
		d.name: d
		for d in frappe.get_all(
			"Item", {"is_stock_item": 1, "has_variants": 0, "name": ["in", list(names) or [""]]}, ["name", "item_group", "has_batch_no", "has_serial_no"]
		)
		if (groups is None or d.item_group in groups) and (lots_too or not (d.has_batch_no or d.has_serial_no))
	}
	out = {}
	if doc.sa_ledger:
		in_bins = {}
		for d in stock:
			if d.item_code not in items:
				continue
			in_bins[d.item_code, d.lot or ""] = in_bins.get((d.item_code, d.lot or ""), 0) + d.qty
			if places is None or d.storage_location in places:
				key = (d.item_code, d.lot or "", d.storage_location)
				out[key] = num(out.get(key, 0) + d.qty)
	else:
		for d in stock:
			if d.item_code in items and not (items[d.item_code].has_batch_no or items[d.item_code].has_serial_no):
				out[d.item_code, "", d.storage_location] = None
	if places is not None:
		return out

	totals = {}
	for d in frappe.get_all(TOT, {"warehouse": warehouse, "lot": ["is", "set"], **here}, ["item_code", "lot", "qty"]):
		totals.setdefault(d.item_code, {})[d.lot] = d.qty
	for d in of_warehouse:
		if d.item_code not in items:
			continue
		kind = ledger.lot_type(d.item_code) if items[d.item_code].has_batch_no or items[d.item_code].has_serial_no else ""
		if not kind:
			lots = {"": d.actual_qty}
		elif d.item_code in totals and doc.sa_ledger:
			lots = totals[d.item_code]
		elif d.actual_qty:
			lots = {k: v for k, v in ledger.warehouse_qty(d.item_code, warehouse, kind, lock=False).items() if k}
		else:
			continue
		for lot, qty in lots.items():
			free = num(qty - (in_bins.get((d.item_code, lot), 0) if doc.sa_ledger else 0))
			if abs(free) > EPS:
				out[d.item_code, lot, ""] = free
	return out


# ---------------------------------------------------------------- counting
def _entries(doc, location=None):
	filters = {"audit": doc.name, "void": 0, "kind": ["in", ["Count", "Bin Done"]]}
	if location is not None:
		filters["storage_location"] = location or ["is", "not set"]
	if doc.flags.sa_items:
		filters["item_code"] = ["in", doc.flags.sa_items]
	return frappe.get_all(
		COUNT, filters,
		["name", "kind", "storage_location", "item_code", "lot", "qty", "system_qty", "free_qty", "user", "counted_on"], order_by="creation, name",
	)  # fmt: skip


def _counted(doc, location=None):
	"""{(item, lot, location): sum of the scans} and {location: who finished it}"""
	counts, done = {}, {}
	for d in _entries(doc, location):
		place = d.storage_location or ""
		if d.kind == "Bin Done":
			done[place] = d
			continue
		c = counts.setdefault(
			(d.item_code, d.lot or "", place), frappe._dict(qty=0, users=[], first=d.counted_on, system=0, free=0, last=d.counted_on)
		)
		c.qty = num(c.qty + d.qty)
		c.system, c.free, c.last = d.system_qty, d.free_qty, d.counted_on
		if d.user not in c.users:
			c.users.append(d.user)
	return counts, done


def _names(users):
	return ", ".join(frappe.get_cached_value("User", u, "full_name") or u for u in users)


@frappe.whitelist(methods=["POST"])
def count(profile, name, entries):
	"""entries: [{client_id, location, item_code, lot, qty, mode}]. mode "set" replaces what was counted of this item
	in this bin, "add" adds to it. An entry that arrives twice (bad network) counts once."""
	_lock(name)
	access, doc = _open(profile, name, COUNTER, status="Counting")
	entries = frappe.parse_json(entries) or []
	if len(entries) > 200:
		frappe.throw(_("Too many counts at once."))
	places, groups = _scope(doc), _groups(doc)
	location = None
	for d in entries:
		d = frappe._dict(d)
		location = d.location or ""
		if d.client_id and frappe.db.exists(COUNT, {"audit": name, "client_id": d.client_id}):
			continue
		_check_place(access, doc, location, places)
		_count_one(access, doc, d, location, groups)
	return _bin(access, doc, location) if location is not None else None


def _check_place(access, doc, location, places):
	if not location:
		if places is not None:
			frappe.throw(_("Scan the bin first."))
		return
	if places is not None and location not in places:
		frappe.throw(_("{0} is not part of this audit.").format(location))
	place = frappe.db.get_value(SL, location, ["level", "building", "disabled"], as_dict=True)
	if not place or place.disabled or place.building not in access.buildings(warehouse=doc.set_warehouse):
		frappe.throw(_("{0} is not a location you can use here.").format(location))
	if place.level != "Bin" and (place.level != "Slot" or frappe.db.exists(SL, {"parent_storage_location": location})):
		frappe.throw(_("{0} is not a bin.").format(location))


def _count_one(access, doc, d, location, groups):
	item = frappe.db.get_value("Item", d.item_code, ["is_stock_item", "has_variants", "item_group"], as_dict=True)
	if not item or not item.is_stock_item or item.has_variants:
		frappe.throw(_("{0} is not a stock item.").format(d.item_code))
	if groups is not None and item.item_group not in groups:
		frappe.throw(_("{0} is not in the item group {1} of this audit.").format(d.item_code, doc.desire_item_group))
	qty = num(d.qty)
	if qty < 0 or qty > 10**9:
		frappe.throw(_("Enter a quantity of 0 or more."))
	kind, lot = ledger.lot_type(d.item_code), (d.lot or "").strip()
	mapping._check_lots(access, d.item_code)
	key = {"audit": doc.name, "kind": "Count", "item_code": d.item_code, "void": 0}
	if kind:
		field = "item_code" if kind == "Serial No" else "item"
		if not lot or frappe.db.get_value(kind, lot, field) != d.item_code:
			frappe.throw(_("Scan the {0} of {1}.").format(_(kind), d.item_code))
		if kind == "Serial No":
			if qty > 1:
				frappe.throw(_("A serial number is counted once."))
			if qty:
				# one piece can only be in one place: the last scan is right
				frappe.db.set_value(COUNT, {**key, "lot": lot}, "void", 1)
			d.mode = "set"
	else:
		lot = ""
	if d.mode == "set":
		frappe.db.set_value(COUNT, {**key, "lot": lot, "storage_location": location or ["is", "not set"]}, "void", 1)
	_insert(doc, "Count", location, d.item_code, lot, qty, d.client_id)


def _insert(doc, kind, location, item_code=None, lot="", qty=0, client_id=None):
	system = free = 0
	if item_code and doc.sa_ledger:
		where = {"item_code": item_code, "warehouse": doc.set_warehouse, "lot": lot}
		if location:
			system = sum(frappe.get_all(BAL, {**where, "storage_location": location}, pluck="qty"))
		if frappe.db.exists(IL, {"item_code": item_code, "warehouse": doc.set_warehouse}):
			free = ledger.unassigned(item_code, doc.set_warehouse).get(lot, 0)
		else:
			free = ledger.warehouse_qty(item_code, doc.set_warehouse, ledger.lot_type(item_code), {lot} if lot else None, lock=False).get(lot, 0)
	elif item_code:
		free = ledger.warehouse_qty(item_code, doc.set_warehouse, ledger.lot_type(item_code), {lot} if lot else None, lock=False).get(lot, 0)
	ledger._insert(
		COUNT, audit=doc.name, kind=kind, storage_location=location or None, item_code=item_code, lot=lot, qty=qty, void=0,
		system_qty=num(system), free_qty=num(free), user=frappe.session.user, counted_on=now_datetime(), client_id=client_id,
	)  # fmt: skip


def listed(name):
	"""The rows of the form in the order they were added"""
	return frappe.get_all(
		COUNT, {"audit": name, "kind": LISTED, "void": 0}, ["name", "item_code", "lot", "storage_location"], order_by="creation, idx, name"
	)


def location_paths(names):
	"""{location: {building, floor, slot, bin, type}} with the names people use"""
	rows = frappe.get_all(SL, {"name": ["in", list(names) or [""]]}, ["name", "building", "floor", "slot", "bin", "location_type as type"])
	title = dict(frappe.get_all(SL, {"level": "Building"}, ["name", "location_name"], as_list=True))
	return {d.name: {"building": title.get(d.building, d.building), "floor": d.floor, "slot": d.slot, "bin": d.bin, "type": d.type} for d in rows}


def _item_info(names):
	info = {d.name: d for d in frappe.get_all("Item", {"name": ["in", list(names) or [""]]}, ["name", "item_name", "stock_uom", "item_group", "description", "brand", "valuation_rate"])}  # fmt: skip
	for d in frappe.get_all("Item Barcode", {"parent": ["in", list(names) or [""]]}, ["parent", "barcode"], order_by="idx"):
		info[d.parent].setdefault("barcode", d.barcode)
	return info


def _bin(access, doc, location):
	"""One bin: what should be in it and what was counted"""
	counts, done = _counted(doc, location)
	expected = _expected(doc, location) if location else {}
	info = _item_info({k[0] for k in (*counts, *expected)})
	sees = _sees(access, doc) and doc.sa_ledger
	rows = []
	for key in sorted({*counts, *expected}, key=lambda k: (info[k[0]].item_name, k[1])):
		c, item = counts.get(key), info[key[0]]
		row = {"item_code": key[0], "item_name": item.item_name, "lot": key[1], "barcode": item.get("barcode"), "stock_uom": item.stock_uom, "counted": c.qty if c else None, "by": _names(c.users) if c else "", "expected": key in expected, "lot_type": ledger.lot_type(key[0])}  # fmt: skip
		if sees:
			row["system"] = c.system if c else expected.get(key, 0)
		rows.append(row)
	return {"location": location, "rows": rows, "done": bool(done.get(location)), "done_by": _names([done[location].user]) if location in done else ""}


@frappe.whitelist()
def batches(profile, name, item_code):
	"""Batches to choose from; without quantities, so a blind count stays blind"""
	_open(profile, name, COUNTER)
	return frappe.get_all("Batch", {"item": item_code, "disabled": 0}, pluck="name", order_by="creation desc", limit=200)


@frappe.whitelist()
def open_bin(profile, name, location=None):
	access, doc = _open(profile, name)
	return _bin(access, doc, location or "")


@frappe.whitelist(methods=["POST"])
def bin_done(profile, name, location, undo=0):
	"""Everything in this bin was counted: what should be here and was not scanned counts as 0."""
	_lock(name)
	access, doc = _open(profile, name, COUNTER, status="Counting")
	_check_place(access, doc, location, _scope(doc))
	if not location:
		frappe.throw(_("Scan the bin first."))
	counts, done = _counted(doc, location)
	if cint(undo):
		frappe.db.set_value(COUNT, {"audit": name, "kind": "Bin Done", "storage_location": location}, "void", 1)
	elif location not in done:
		for item_code, lot, place in _expected(doc, location):
			if (item_code, lot, place) not in counts:
				_insert(doc, "Count", place, item_code, lot, 0)
		_insert(doc, "Bin Done", location)
	return _bin(access, doc, location)


@frappe.whitelist()
def overview(profile, name):
	"""The audit with its bins and their progress"""
	access, doc = _open(profile, name)
	out = {
		"name": doc.name, "status": doc.sa_status, "company": doc.company, "warehouse": doc.set_warehouse, "purpose": doc.purpose, "scope": doc.sa_scope or (_("{0} bins").format(doc.sa_bins) if doc.sa_bins else None),
		"item_group": doc.desire_item_group, "blind": bool(doc.sa_blind), "ledger": bool(doc.sa_ledger), "remarks": doc.remarks, "posting_date": doc.posting_date,
		"owner": _names([doc.owner]), "table": bool(doc.sa_table), "sees": _sees(access, doc), "money": access.can("See Stock Value"), "currency": doc.currency,
		"reconciliation": doc.sa_reconciliation, "not_counted": doc.sa_not_counted, "docstatus": doc.docstatus, "bins": [], "no_bin": 0,
	}  # fmt: skip
	if doc.sa_status != "Counting":
		return out
	counts, done = _counted(doc)
	expected, bins = _expected(doc), {}
	if doc.sa_table:
		rows = {(d.item_code, d.lot or "", d.storage_location or "") for d in listed(name)}
		out["waiting"] = len(rows - set(counts))
		expected = {}
	for key in {*expected, *counts}:
		if not key[2]:
			out["no_bin"] += key in expected and key not in counts
			continue
		b = bins.setdefault(key[2], {"name": key[2], "items": 0, "counted": 0})
		b["items"] += 1
		b["counted"] += key in counts
	for place in {*done, *(_scope(doc) if doc.sa_bins else ())}:
		bins.setdefault(place, {"name": place, "items": 0, "counted": 0})
	order = {d.name: d for d in frappe.get_all(SL, {"name": ["in", list(bins) or [""]]}, ["name", "lft", "floor", "slot", "bin"])}
	for name, b in bins.items():
		place = order.get(name) or frappe._dict(lft=0)
		b.update(done=name in done, by=_names([done[name].user]) if name in done else "", floor=place.floor, lft=place.lft)
	out["bins"] = sorted(bins.values(), key=lambda b: b["lft"])
	return out


# ---------------------------------------------------------------- comparing
def _compare(doc, elsewhere=None):
	"""(rows, remaining): one row per item and bin with the difference, and what still has to be counted. In the form
	only its own rows have to be counted; other stock of the same items goes into the list `elsewhere`."""
	counts, _done = _counted(doc)
	expected = _expected(doc)
	whole = not _part(doc)
	mine_only = {(d.item_code, d.lot or "", d.storage_location or "") for d in listed(doc.name)} if doc.sa_table else None
	pieces = {}
	for item_code, lot, place in {*counts, *expected}:
		pieces.setdefault((item_code, lot), set()).add(place)
	homes = {}
	for d in frappe.get_all(IL, {"warehouse": doc.set_warehouse, "disabled": 0, **({"item_code": ["in", doc.flags.sa_items]} if doc.flags.sa_items else {})}, ["item_code", "storage_location"]):
		homes.setdefault(d.item_code, set()).add(d.storage_location)
	moves = _moves_since(doc) if doc.sa_ledger else {}
	rows, remaining = [], []

	for (item_code, lot), places in pieces.items():
		mine = {p: counts[item_code, lot, p] for p in sorted(places) if (item_code, lot, p) in counts}
		pending = [p for p in places if p and p not in mine and (item_code, lot, p) in expected]
		remaining += [frappe._dict(item_code=item_code, lot=lot, location=p, system=expected[item_code, lot, p], found=0) for p in pending]
		no_bin = mine.pop("", None)
		found = num(sum(c.qty for c in mine.values()))
		last = max([*mine.values(), *([no_bin] if no_bin else [])], key=lambda c: c.last, default=None)
		free = last.free if last else expected.get((item_code, lot, ""), 0)
		here = []
		for place, c in mine.items():
			home = homes.get(item_code)
			notes = [
				_("Not a bin of this item") if c.qty and home and place not in home else "",
				_("Counted by {0} people").format(len(c.users)) if len(c.users) > 1 else "",
				_("Stock moved while it was counted") if any(c.first < t <= c.last for t in moves.get((item_code, lot, place), ())) else "",
			]
			here.append(_row(item_code, lot, place, c.system if doc.sa_ledger else 0, c, [n for n in notes if n]))
		surplus = num(found - sum(d.system for d in here))
		in_no_bin = no_bin.qty if no_bin else 0

		full = whole if mine_only is None or not doc.sa_ledger else (item_code, lot, "") in mine_only
		if not full:
			# what is too much here may be the stock that nobody had put into a bin yet
			if surplus > EPS and free > EPS:
				here.append(_row(item_code, lot, "", min(surplus, free), None, [_("Was Unassigned")]))
			if mine_only is not None and free - max(surplus, 0) > EPS:
				remaining.append(frappe._dict(item_code=item_code, lot=lot, location="", system=free, found=num(max(surplus, 0))))
		elif no_bin or (not pending and surplus >= free - EPS) or (not doc.sa_ledger and mine and not pending):
			if abs(free) > EPS or no_bin:
				if not doc.sa_ledger and here and not no_bin:
					here[0].system = num(free)
				else:
					here.append(_row(item_code, lot, "", free, no_bin, [_("In no bin")] if doc.sa_ledger else []))
		else:
			if (item_code, lot, "") in expected or abs(free) > EPS:
				if doc.sa_ledger or not pending:
					remaining.append(frappe._dict(item_code=item_code, lot=lot, location="", system=free, found=num(max(surplus, 0) + in_no_bin)))
			if doc.sa_ledger and surplus > EPS and free > EPS:
				here.append(_row(item_code, lot, "", min(surplus, free), None, [_("Was Unassigned")]))
			elif not doc.sa_ledger:
				# without a quantity per bin, an item that is not completely counted says nothing
				here = []
		rows += here
	for d in rows:
		d.diff = num(d.qty - d.system)
	if mine_only is not None:
		if elsewhere is not None:
			elsewhere += [d for d in remaining if (d.item_code, d.lot, d.location) not in mine_only]
		remaining = [d for d in remaining if (d.item_code, d.lot, d.location) in mine_only]
	return rows, remaining


def _row(item_code, lot, location, system, c, notes):
	return frappe._dict(
		item_code=item_code, lot=lot, location=location, system=num(system), qty=c.qty if c else 0, by=_names(c.users) if c else "",
		on=c.last if c else None, note=", ".join(notes),
	)  # fmt: skip


def _moves_since(doc):
	out = {}
	for d in frappe.get_all(
		ledger.LOG, {"warehouse": doc.set_warehouse, "creation": [">=", doc.creation], **({"item_code": ["in", doc.flags.sa_items]} if doc.flags.sa_items else {})}, ["item_code", "lot", "storage_location", "creation"]
	):
		out.setdefault((d.item_code, d.lot or "", d.storage_location), []).append(d.creation)
	return out


def _rates(doc, items):
	"""{item: (rate of the price list, valuation rate)}"""
	names = list(items) or [""]
	value = {
		d.item_code: d.valuation_rate
		for d in frappe.get_all("Bin", {"warehouse": doc.set_warehouse, "item_code": ["in", names]}, ["item_code", "valuation_rate"])
	}
	price = {}
	if doc.selling_price_list:
		today = now_datetime().date()
		for d in frappe.get_all(
			"Item Price", {"price_list": doc.selling_price_list, "item_code": ["in", names]},
			["item_code", "price_list_rate", "uom", "valid_from", "valid_upto"], order_by="valid_from, modified",
		):  # fmt: skip
			if (d.valid_from and d.valid_from > today) or (d.valid_upto and d.valid_upto < today) or (d.uom and d.uom != items[d.item_code].stock_uom):
				continue
			price[d.item_code] = d.price_list_rate
	out = {}
	for name in items:
		cost = flt(value.get(name)) or flt(items[name].valuation_rate)
		out[name] = (flt(price.get(name)) or cost, cost)
	return out


@frappe.whitelist()
def remaining(profile, name):
	access, doc = _open(profile, name, status="Counting")
	rows = _compare(doc)[1]
	info, sees = _item_info({d.item_code for d in rows}), _sees(access, doc)
	for d in rows:
		d.item_name, d.stock_uom = info[d.item_code].item_name, info[d.item_code].stock_uom
		if not sees or d.system is None:
			d.system = None
			d.found = None
	return sorted(rows, key=lambda d: (d.location or "~", d.item_name))


@frappe.whitelist()
def review(profile, name):
	"""Differences per item and bin: worked out while counting, as saved after submitting"""
	access, doc = _open(profile, name, LEAD, "Reconcile Audits")
	money = access.can("See Stock Value")
	if doc.docstatus:
		rows = [
			frappe._dict(
				item_code=d.item_code, lot=d.get("lot"), location=d.get("storage_location"), system=d.actual_qty, qty=d.qty, diff=num(d.qty - d.actual_qty),
				by=d.get("counted_by"), on=d.get("counted_on"), note=d.get("sa_note"), item_name=d.item_name, stock_uom=d.stock_uom, value=d.valuation_amount_difference,
			)
			for d in doc.items
		]  # fmt: skip
		left = doc.sa_not_counted
	else:
		rows, rest = _compare(doc)
		info = _item_info({d.item_code for d in rows})
		rates = _rates(doc, info)
		for d in rows:
			item = info[d.item_code]
			d.update(item_name=item.item_name, stock_uom=item.stock_uom, value=flt(d.diff * rates[d.item_code][1], 2))
		left = len(rest)
	if not money:
		for d in rows:
			d.value = None
	per_item = {}
	for d in rows:
		per_item[d.item_code] = num(per_item.get(d.item_code, 0) + d.diff)
	return {
		"rows": sorted(rows, key=lambda d: (d.item_name, d.lot or "", d.location or "~")), "remaining": left, "items": len(per_item),
		"short": sum(v < -EPS for v in per_item.values()), "over": sum(v > EPS for v in per_item.values()),
		"value": flt(sum(d.value for d in rows), 2) if money else None,
	}  # fmt: skip


@frappe.whitelist(methods=["POST"])
def recount(profile, name, rows):
	"""rows: [{item_code, lot, location}] go back to what has to be counted; the old counts are kept as replaced"""
	_lock(name)
	_acc, doc = _open(profile, name, LEAD, status="Counting")
	rows = frappe.parse_json(rows) or []
	for d in rows:
		place = d.get("location") or ["is", "not set"]
		frappe.db.set_value(COUNT, {"audit": doc.name, "kind": "Count", "item_code": d["item_code"], "lot": d.get("lot") or "", "storage_location": place}, "void", 1)  # fmt: skip
		if d.get("location"):
			frappe.db.set_value(COUNT, {"audit": doc.name, "kind": "Bin Done", "storage_location": place}, "void", 1)
	return len(rows)


@frappe.whitelist(methods=["POST"])
def not_there(profile, name, rows):
	"""The chosen remaining rows were looked for and not found: they count as 0."""
	_lock(name)
	_acc, doc = _open(profile, name, COUNTER, LEAD, status="Counting")
	open_rows = {(d.item_code, d.lot, d.location) for d in _compare(doc)[1]}
	n = 0
	for d in frappe.parse_json(rows) or []:
		key = (d["item_code"], d.get("lot") or "", d.get("location") or "")
		if key in open_rows:
			_insert(doc, "Count", key[2], key[0], key[1], 0)
			n += 1
	return n


# ---------------------------------------------------------------- finishing
@frappe.whitelist(methods=["POST"])
def submit(profile, name, rest="leave"):
	"""rest: what was not counted is left as it is ("leave") or counts as 0 ("zero")"""
	_lock(name)
	_acc, doc = _open(profile, name, LEAD, status="Counting")
	left = _compare(doc)[1]
	if rest == "zero":
		for d in left:
			_insert(doc, "Count", d.location, d.item_code, d.lot, 0)
	rows, left = _compare(doc)
	# the form keeps the order of its rows
	row_no = {(d.item_code, d.lot or "", d.storage_location or ""): i for i, d in enumerate(listed(name))} if doc.sa_table else {}
	if not rows:
		frappe.throw(_("Nothing was counted completely yet."))
	info = _item_info({d.item_code for d in (*rows, *left)})
	rates = _rates(doc, info)
	order = dict(frappe.get_all(SL, {"name": ["in", list({d.location for d in rows if d.location}) or [""]]}, ["name", "lft"], as_list=True))
	paths = location_paths({d.location for d in (*rows, *left) if d.location})
	doc.set("items", [])
	doc.set("remaining_items", [])
	for d in sorted(rows, key=lambda d: (row_no.get((d.item_code, d.lot, d.location), 10**9), order.get(d.location, 10**9), info[d.item_code].item_name, d.lot)):
		item, (rate, cost) = info[d.item_code], rates[d.item_code]
		doc.append("items", {
			"barcode": item.get("barcode"), "item_code": d.item_code, "item_name": item.item_name, "description": item.description, "item_group": item.item_group, "brand": item.brand,
			"stock_uom": item.stock_uom, "qty": d.qty, "stock_qty": d.qty, "warehouse": doc.set_warehouse, "actual_qty": d.system, "quantity_difference": str(d.diff),
			"rate": rate, "amount": flt(d.qty * rate, 2), "amount_difference": flt(d.diff * rate, 2), "valuation_rate": cost, "valuation_amount": flt(d.qty * cost, 2),
			"valuation_amount_difference": flt(d.diff * cost, 2), "storage_location": d.location or None, "lot": d.lot, "sa_note": d.note[:140], "counted_by": d.by[:140], "counted_on": d.on,
			"has_item_scanned": 1, **{f"sa_{k}": v for k, v in (paths.get(d.location) or {}).items()},
		})  # fmt: skip
	for d in sorted(left, key=lambda d: (d.location or "~", d.item_code, d.lot)):
		item, (rate, cost) = info[d.item_code], rates[d.item_code]
		doc.append("remaining_items", {
			"item_code": d.item_code, "item_name": item.item_name, "item_group": item.item_group, "warehouse": doc.set_warehouse, "actual_qty": d.system or 0, "qty": 0,
			"valuation_rate": cost, "amount": flt((d.system or 0) * cost, 2), "storage_location": d.location or None, "lot": d.lot,
		})  # fmt: skip
	for field, of in (("total_qty", "qty"), ("grand_total", "amount"), ("difference_amount", "amount_difference"), ("total_valuation_amount", "valuation_amount"), ("valuation_difference_amount", "valuation_amount_difference")):  # fmt: skip
		doc.set(field, flt(sum(flt(d.get(of)) for d in doc.items), 2 if field != "total_qty" else 6))
	differs = any(abs(d.diff) > EPS for d in rows)
	doc.sa_status = "To Reconcile" if doc.purpose == "Stock Reconciliation" and differs else "Completed"
	doc.reconciled = int(doc.sa_status == "Completed" and doc.purpose == "Stock Reconciliation")
	doc.sa_not_counted = len(left)
	doc.flags.stockawesome = doc.flags.ignore_mandatory = doc.flags.ignore_permissions = True
	doc.submit()
	_note_count(doc)
	return doc.sa_status


def _note_count(doc):
	"""Last Counted on the item locations"""
	found = {}
	for d in doc.items:
		if d.storage_location:
			f = found.setdefault((d.item_code, d.storage_location), [0, d.counted_on])
			f[0] = num(f[0] + d.qty)
	for d in frappe.get_all(IL, {"warehouse": doc.set_warehouse}, ["name", "item_code", "storage_location"]):
		if (d.item_code, d.storage_location) in found:
			qty, on = found[d.item_code, d.storage_location]
			frappe.db.set_value(IL, d.name, {"last_counted_qty": qty, "last_counted_on": on}, update_modified=False)


@frappe.whitelist(methods=["POST"])
def reconcile(profile, name, submit=0):
	"""Makes the Stock Reconciliation of ERPNext from the differences and the quantity of this moment."""
	_acc, doc = _open(profile, name, "Reconcile Audits", status="To Reconcile")
	# the audit is a right of the profile, but a posting to stock and accounts also needs the right in ERPNext
	for ptype in ("create", "write", *(("submit",) if cint(submit) else ())):
		if not frappe.has_permission(SR, ptype):
			frappe.throw(_("You also need the permission to {0} a Stock Reconciliation in ERPNext, for example with the role Stock Manager.").format(_(ptype)), frappe.PermissionError)
	warehouse, changes = doc.set_warehouse, _changes(name)
	ledger.begin(changes, warehouse)
	if frappe.db.sql("select sa_status from `tabStock Audit` where name = %s for update", name)[0][0] != "To Reconcile":
		frappe.throw(_("Somebody else is reconciling this audit."))
	info = _item_info(changes)
	rates, items = _rates(doc, info), []
	for item_code, lots in sorted(changes.items()):
		real = {lot: d["real"] for lot, d in lots.items() if abs(d["real"]) > EPS}
		if not real:
			continue
		kind = ledger.lot_type(item_code)
		now = ledger.warehouse_qty(item_code, warehouse, kind)
		row = {"item_code": item_code, "warehouse": warehouse, "use_serial_batch_fields": 1 if kind else 0}
		if rates[item_code][1]:
			row["valuation_rate"] = rates[item_code][1]
		if kind == "Serial No":
			serials = {lot for lot in now if lot} - {lot for lot, qty in real.items() if qty < 0} | {lot for lot, qty in real.items() if qty > 0}
			items.append({**row, "qty": len(serials), "serial_no": "\n".join(sorted(serials))})
		elif kind == "Batch":
			items += [{**row, "batch_no": lot, "qty": max(num(now.get(lot, 0) + qty), 0)} for lot, qty in real.items()]
		else:
			items.append({**row, "qty": max(num(now[""] + real[""]), 0)})
	if not items:
		# the warehouse is right, only the bins are not
		_set(name, "Reconciled", reconciled=1)
		_after_commit(lambda: set_bins(name, (SA, name)))
		return {"status": "Reconciled"}

	from erpnext.stock.doctype.stock_reconciliation.stock_reconciliation import get_difference_account

	reco = frappe.get_doc(
		{
			"doctype": SR, "company": doc.company, "purpose": "Stock Reconciliation", "set_posting_time": 1, "posting_date": now_datetime().date(),
			"posting_time": now_datetime().strftime("%H:%M:%S.%f"), "set_warehouse": warehouse, REFERENCE: name, "items": items,
			"expense_account": get_difference_account("Stock Reconciliation", doc.company), "cost_center": frappe.get_cached_value("Company", doc.company, "cost_center"),
		}
	)  # fmt: skip
	reco.flags.stockawesome = reco.flags.ignore_permissions = True
	reco.insert(ignore_permissions=True)
	_set(name, "Reconciliation Draft", sa_reconciliation=reco.name)
	if cint(submit):
		reco.flags.ignore_permissions = True
		reco.submit()
	status = frappe.db.get_value(SA, name, "sa_status")
	# ERPNext submits a long reconciliation in the background
	return {"status": status, "reconciliation": reco.name, "queued": bool(cint(submit) and status != "Reconciled")}


@frappe.whitelist(methods=["POST"])
def close(profile, name):
	"""Differences are known and stay as they are."""
	_lock(name)
	_acc, doc = _open(profile, name, "Reconcile Audits", status="To Reconcile")
	_set(doc.name, "Closed")


@frappe.whitelist(methods=["POST"])
def cancel(profile, name):
	_lock(name)
	_acc, doc = _open(profile, name, LEAD)
	if doc.docstatus != 1 or (doc.sa_status in ("Reconciliation Draft", "Reconciled") and doc.sa_reconciliation):
		frappe.throw(_("Cancel or delete the Stock Reconciliation {0} first.").format(doc.sa_reconciliation or ""))
	undo = doc.sa_status == "Reconciled"
	doc.flags.stockawesome = doc.flags.ignore_permissions = True
	doc.cancel()
	_set(name, "Cancelled", reconciled=0)
	if undo:
		_after_commit(lambda: set_bins(name, (SA, name), undo=True))


@frappe.whitelist(methods=["POST"])
def delete(profile, name):
	_lock(name)
	_acc, doc = _open(profile, name, LEAD, status="Counting")
	frappe.db.delete(COUNT, {"audit": name})
	frappe.delete_doc(SA, doc.name, ignore_permissions=True, flags={"stockawesome": True})


@frappe.whitelist()
def lot_type(profile, name, item_code):
	_open(profile, name, COUNTER)
	return ledger.lot_type(item_code) if frappe.db.exists("Item", item_code) else ""
