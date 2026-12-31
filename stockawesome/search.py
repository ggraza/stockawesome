"""One way of searching for the whole app.

Every word that was typed must be found, in any order, and as any part of any field: `trad 7 p` finds `786 TRADER AP`.
The words may be in different fields, e.g. one in the name and one in the phone number of a supplier.
"""

import re

import frappe
from frappe.utils import cint
from pypika import Case

from stockawesome.profile import Access

SL = "Storage Location"
NUMBER = re.compile(r"phone|mobile|cell|whats|fax|tax|ntn|cnic|gst|strn|vat|alias", re.I)
MORE = re.compile(r"phone|mobile|cell|whats|fax|tax.?id|ntn|cnic|gstin|strn|vat|alias|email|city", re.I)


def words(txt):
	return (txt or "").split()[:8]


def _like(word):
	return "%" + re.sub(r"([\\%_])", r"\\\1", word) + "%"


def digits(word):
	"""A phone or tax number without what people put between the digits, and without 0 or +92 in front, so that
	0300-1234567, 03001234567 and +92 300 1234567 are the same. '' = not a number"""
	if not re.fullmatch(r"[\d()+\-./]+", word):
		return ""
	out = re.sub(r"\D", "", word)
	if word.startswith("+92") or (out.startswith("92") and len(out) == 12) or out.startswith("0092"):
		out = out[4:] if out.startswith("0092") else out[2:]
	elif out.startswith("0") and len(out) >= 4:
		out = out[1:]
	return out if len(out) >= 3 else ""


def _plain(field):
	for sign in " -()+./":
		field = frappe.qb.functions("REPLACE", field, sign, "")
	return field


def _any(conditions):
	out = None
	for c in conditions:
		out = c if out is None else out | c
	return out


def ranked(q, typed, code, title):
	"""What has the words in its name or code comes first, and of these what begins with the first word"""
	if not typed:
		return q.orderby(title)
	named = None
	for w in typed:
		hit = code.like(_like(w)) | title.like(_like(w))
		named = hit if named is None else named & hit
	first = _like(typed[0])[1:]
	exact = code == " ".join(typed)
	starts = code.like(first) | title.like(first)
	return q.orderby(Case().when(exact, 0).when(named & starts, 1).when(named, 2).else_(3)).orderby(title)


# ---------------------------------------------------------------- items
def item_hit(item, word, location=None):
	"""A word in the code, name, barcode, group, brand or the part number of a supplier; or in the location"""
	like = _like(word)
	bar, part = frappe.qb.DocType("Item Barcode"), frappe.qb.DocType("Item Supplier")
	hits = [item[f].like(like) for f in ("name", "item_name", "item_group", "brand")]
	hits.append(item.name.isin(frappe.qb.from_(bar).select(bar.parent).where(bar.barcode.like(like))))
	hits.append(item.name.isin(frappe.qb.from_(part).select(part.parent).where(part.supplier_part_no.like(like))))
	if location is not None:
		sl = frappe.qb.DocType(SL).as_("found_place")
		hits.append(location.isin(places_query(sl).select(sl.name).where(place_hit(sl, word))))
	return _any(hits)


def items_with(word):
	item = frappe.qb.DocType("Item")
	return {r[0] for r in frappe.qb.from_(item).select(item.name).where(item_hit(item, word)).run()}


def items(txt, limit=20):
	item, typed = frappe.qb.DocType("Item"), words(txt)
	q = (
		frappe.qb.from_(item)
		.select(item.name.as_("item_code"), item.item_name, item.item_group, item.stock_uom)
		.where((item.is_stock_item == 1) & (item.has_variants == 0) & (item.disabled == 0))
		.limit(limit)
	)
	for w in typed:
		q = q.where(item_hit(item, w))
	return ranked(q, typed, item.name, item.item_name).run(as_dict=True)


# ---------------------------------------------------------------- storage locations
def places_query(sl):
	house = frappe.qb.DocType(SL).as_("found_building")
	return frappe.qb.from_(sl).left_join(house).on(house.name == sl.building)


def place_hit(sl, word):
	like, house = _like(word), frappe.qb.DocType(SL).as_("found_building")
	return _any([sl[f].like(like) for f in ("name", "location_name", "floor", "slot", "bin", "location_type")] + [house.location_name.like(like)])


def locations(txt, buildings, limit=20, bins=False, only=None):
	sl, typed = frappe.qb.DocType(SL).as_("found_place"), words(txt)
	house, child = frappe.qb.DocType(SL).as_("found_building"), frappe.qb.DocType(SL).as_("found_child")
	q = places_query(sl).select(
		sl.name, sl.level, sl.location_name, sl.floor, sl.slot, sl.bin, sl.location_type, sl.status, house.location_name.as_("building")
	).where((sl.disabled == 0) & sl.building.isin(list(buildings) or [""]))  # fmt: skip
	if only is not None:
		q = q.where(sl.name.isin(list(only) or [""]))
	if bins:
		# what stock can be put in: bins, and slots that have none
		parents = frappe.qb.from_(child).select(child.parent_storage_location).where(child.level == "Bin")
		q = q.where((sl.level == "Bin") | ((sl.level == "Slot") & sl.name.notin(parents)))
	for w in typed:
		q = q.where(place_hit(sl, w))
	if typed:
		# a Slot before its bins, when the words fit both
		q = q.orderby(Case().when(sl.name == " ".join(typed), 0).else_(1))
	return q.orderby(sl.lft).limit(limit).run(as_dict=True)


def _about(d):
	return " · ".join(str(x) for x in dict.fromkeys([frappe._(d.level), d.building, d.floor if d.level != "Building" else "", frappe._(d.location_type or "") if d.level in ("Slot", "Bin") else ""]) if x)


# ---------------------------------------------------------------- suppliers and customers
def party_fields(doctype):
	"""Name, tax id, phone, e-mail, the search fields of the doctype, and own fields such as NTN, CNIC or WhatsApp"""
	meta = frappe.get_meta(doctype)
	names = [doctype.lower() + "_name", doctype.lower() + "_group", "alias", "tax_id", "mobile_no", "email_id", *meta.get_search_fields()]
	names += [d.fieldname for d in meta.fields if d.fieldtype in ("Data", "Phone") and (MORE.search(d.fieldname) or MORE.search(d.label or ""))]
	own = {d.fieldname for d in meta.fields if not cint(d.permlevel) and not d.get("is_virtual") and d.fieldtype in ("Data", "Phone", "Link", "Select", "Small Text", "Int")}
	return [n for n in dict.fromkeys(names) if n in own and frappe.db.has_column(doctype, n)]


def _contacts(kind, doctype, word):
	"""Suppliers (customers) that have a Contact or an Address with this word"""
	link, main = frappe.qb.DocType("Dynamic Link"), frappe.qb.DocType(kind)
	like, number = _like(word), digits(word)
	fields = ("first_name", "last_name", "phone", "mobile_no", "email_id") if kind == "Contact" else ("address_title", "city", "phone", "email_id", "address_line1", "address_line2")
	hits = [main[f].like(like) for f in fields]
	if number:
		hits += [_plain(main[f]).like(f"%{number}%") for f in fields if f in ("phone", "mobile_no")]
	if kind == "Contact":
		more = frappe.qb.DocType("Contact Phone")
		hit = more.phone.like(like)
		if number:
			hit |= _plain(more.phone).like(f"%{number}%")
		hits.append(main.name.isin(frappe.qb.from_(more).select(more.parent).where(hit)))
	return (
		frappe.qb.from_(link).join(main).on(main.name == link.parent).select(link.link_name)
		.where((link.parenttype == kind) & (link.link_doctype == doctype) & _any(hits))
	)  # fmt: skip


def party_hit(doctype, table, word, fields):
	like, number = _like(word), digits(word)
	hits = [table.name.like(like)] + [table[f].like(like) for f in fields]
	if number:
		hits += [_plain(table[f]).like(f"%{number}%") for f in fields if NUMBER.search(f)]
	hits += [table.name.isin(_contacts(kind, doctype, word)) for kind in ("Contact", "Address")]
	return _any(hits)


def parties(doctype, txt, limit=20):
	table, typed, fields = frappe.qb.DocType(doctype), words(txt), party_fields(doctype)
	title = table[doctype.lower() + "_name"]
	q = frappe.qb.from_(table).select(table.name).where(table.disabled == 0)
	for w in typed:
		q = q.where(party_hit(doctype, table, w, fields))
	found = [r[0] for r in ranked(q, typed, table.name, title).limit(limit * 10).run()]
	# only what this user may see in ERPNext
	show = [f for f in (doctype.lower() + "_name", doctype.lower() + "_group", "mobile_no", "tax_id") if f in fields]
	rows = {d.name: d for d in frappe.get_list(doctype, filters={"name": ["in", found or [""]]}, fields=["name", *show], limit=0)}
	out = [rows[n] for n in found if n in rows][:limit]
	phones = _phones(doctype, [d.name for d in out if not d.get("mobile_no")])
	return [
		{
			"value": d.name, "label": d[show[0]] or d.name,
			"description": " · ".join(str(x) for x in (d.name if d.name != d[show[0]] else "", d.get(doctype.lower() + "_group"), d.get("mobile_no") or phones.get(d.name), d.get("tax_id")) if x),
		}
		for d in out
	]  # fmt: skip


def _phones(doctype, names):
	link, main = frappe.qb.DocType("Dynamic Link"), frappe.qb.DocType("Contact")
	if not names:
		return {}
	rows = (
		frappe.qb.from_(link).join(main).on(main.name == link.parent).select(link.link_name, main.mobile_no, main.phone)
		.where((link.parenttype == "Contact") & (link.link_doctype == doctype) & link.link_name.isin(names)).orderby(main.is_primary_contact)
	).run()  # fmt: skip
	return {name: mobile or phone for name, mobile, phone in rows if mobile or phone}


# ---------------------------------------------------------------- the choose boxes of the screen
@frappe.whitelist()
def choose(profile, doctype, txt="", warehouse=None):
	"""[{value, label, description}]"""
	access = Access(profile)
	if doctype == "Supplier":
		return parties(doctype, txt)
	if doctype == SL:
		frappe.has_permission(SL, throw=True)
		return [{"value": d.name, "label": d.name, "description": _about(d)} for d in locations(txt, access.buildings(warehouse=warehouse or None))]
	if doctype == "Item Group":
		group, typed = frappe.qb.DocType(doctype), words(txt)
		q = frappe.qb.from_(group).select(group.name)
		for w in typed:
			q = q.where(group.name.like(_like(w)) | group.parent_item_group.like(_like(w)))
		found = [r[0] for r in ranked(q, typed, group.name, group.name).limit(200).run()]
		rows = {d.name: d for d in frappe.get_list(doctype, filters={"name": ["in", found or [""]]}, fields=["name", "parent_item_group"], limit=0)}
		return [{"value": n, "label": n, "description": rows[n].parent_item_group or ""} for n in found if n in rows][:20]
	frappe.throw(frappe._("Not a valid choice."))


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def location_link(doctype, txt, searchfield, start, page_len, filters):
	"""Links to a Storage Location in the forms of the desk are searched in the same way"""
	sl, typed = frappe.qb.DocType(SL).as_("found_place"), words(txt)
	allowed = None
	if typed:
		q = places_query(sl).select(sl.name)
		for w in typed:
			q = q.where(place_hit(sl, w))
		allowed = [r[0] for r in q.run()]
	f = [[SL, k, *(v if isinstance(v, list | tuple) else ("=", v))] for k, v in filters.items()] if isinstance(filters, dict) else list(filters or [])
	if allowed is not None:
		f.append([SL, "name", "in", allowed or [""]])
	return frappe.get_list(SL, filters=f, fields=["name", "location_name", "level", "floor"], order_by="lft", start=cint(start), limit=cint(page_len) or 20, as_list=True)
