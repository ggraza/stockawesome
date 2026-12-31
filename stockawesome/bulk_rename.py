"""Renames many records of one doctype at once.

Does what frappe.model.rename_doc does for the links to a record, with one query per link field
instead of one round per record: 600 locations take seconds instead of minutes.
"""

import frappe
from frappe.model.dynamic_links import get_dynamic_link_map
from frappe.model.rename_doc import get_link_fields

CHUNK = 500


def bulk_rename(doctype, changes):
	"""changes: [(old name, new name)]; no new name may exist already"""
	if not changes:
		return
	new_name = dict(changes)
	meta = frappe.get_meta(doctype)

	for field in get_link_fields(doctype):
		if field["issingle"]:
			value = frappe.db.get_single_value(field["parent"], field["fieldname"], cache=False)
			if value in new_name:
				frappe.db.set_single_value(field["parent"], field["fieldname"], new_name[value])
		else:
			_replace(field["parent"], field["fieldname"], changes)

	dynamic = {(df.parent, df.fieldname, df.options) for df in get_dynamic_link_map().get(doctype, [])}
	dynamic |= {("File", "attached_to_name", "attached_to_doctype"), ("Version", "docname", "ref_doctype")}
	for parent, field, type_field in dynamic:
		link_meta = frappe.get_meta(parent)
		if link_meta.is_virtual:
			continue
		if link_meta.issingle:
			single = frappe.db.get_singles_dict(parent)
			if single.get(type_field) == doctype and single.get(field) in new_name:
				frappe.db.set_single_value(parent, field, new_name[single[field]])
		else:
			_replace(parent, field, changes, type_field, doctype)

	for df in meta.get_table_fields():
		_replace(df.options, "parent", changes, "parenttype", doctype)
	_replace(doctype, "name", changes)

	for old, new in changes:
		frappe.clear_document_cache(doctype, old)
		frappe.clear_document_cache(doctype, new)


def _replace(table, field, changes, type_field=None, doctype=None):
	table, field = frappe.qb.DocType(table), field
	for i in range(0, len(changes), CHUNK):
		part = changes[i : i + CHUNK]
		column = table[field]
		case = frappe.qb.terms.Case()
		for old, new in part:
			case = case.when(column == old, new)
		query = frappe.qb.update(table).set(column, case.else_(column)).where(column.isin([old for old, _new in part]))
		if type_field:
			query = query.where(table[type_field] == doctype)
		query.run()
