"""Stock Audit, Stock Audit Item and Stock Audit Remaining.

These doctypes may exist already, made on the site or by another app, with audits in them. So this app does not
ship them as its own: where one exists, only the missing fields below are added and nothing is changed or removed.
Where none exists, it is created from stock_audit.json, the same layout.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from stockawesome.help import FIELDS as HELP_FIELDS

PRINT_FORMAT = "Stock Audit by Location"
LAYOUT = ("Section Break", "Column Break", "Tab Break", "HTML")
RO = {"read_only": 1, "no_copy": 1}
FIELDS = {
	"Stock Audit Item": [
		{"fieldname": "sa_section", "fieldtype": "Section Break", "label": "StockAwesome"},
		{"fieldname": "storage_location", "fieldtype": "Link", "options": "Storage Location", "label": "Storage Location", "in_list_view": 1, "columns": 1},
		{"fieldname": "lot", "fieldtype": "Data", "label": "Batch or Serial No"},
		{"fieldname": "sa_building", "fieldtype": "Data", "label": "Building"},
		{"fieldname": "sa_floor", "fieldtype": "Data", "label": "Floor"},
		{"fieldname": "sa_slot", "fieldtype": "Data", "label": "Slot"},
		{"fieldname": "sa_bin", "fieldtype": "Data", "label": "Bin"},
		{"fieldname": "sa_type", "fieldtype": "Data", "label": "Location Type"},
		{"fieldname": "sa_note", "fieldtype": "Data", "label": "Note"},
		{"fieldname": "sa_column", "fieldtype": "Column Break"},
		{"fieldname": "counted_by", "fieldtype": "Data", "label": "Counted By"},
		{"fieldname": "counted_on", "fieldtype": "Datetime", "label": "Counted On"},
	],
	"Stock Audit Remaining": [
		{"fieldname": "sa_section", "fieldtype": "Section Break", "label": "StockAwesome"},
		{"fieldname": "storage_location", "fieldtype": "Link", "options": "Storage Location", "label": "Storage Location", "in_list_view": 1},
		{"fieldname": "lot", "fieldtype": "Data", "label": "Batch or Serial No"},
	],
	"Stock Audit": [
		{"fieldname": "sa_section", "fieldtype": "Section Break", "label": "StockAwesome", "collapsible": 1},
		{"fieldname": "sa_status", "fieldtype": "Select", "label": "Audit Status", "in_standard_filter": 1, "allow_on_submit": 1,
			"options": "\nCounting\nTo Reconcile\nReconciliation Draft\nReconciled\nCompleted\nClosed\nCancelled"},
		{"fieldname": "sa_profile", "fieldtype": "Link", "options": "Stock Profile", "label": "Stock Profile"},
		{"fieldname": "sa_scope", "fieldtype": "Link", "options": "Storage Location", "label": "Only this Location"},
		{"fieldname": "sa_bins", "fieldtype": "Int", "label": "Bins of the Cycle Count"},
		{"fieldname": "sa_table", "fieldtype": "Check", "label": "Counted in the Form"},
		{"fieldname": "sa_blind", "fieldtype": "Check", "label": "Blind Count"},
		{"fieldname": "sa_column", "fieldtype": "Column Break"},
		{"fieldname": "sa_ledger", "fieldtype": "Check", "label": "With Quantity per Bin"},
		{"fieldname": "sa_reconciliation", "fieldtype": "Link", "options": "Stock Reconciliation", "label": "Stock Reconciliation", "allow_on_submit": 1},
		{"fieldname": "sa_not_counted", "fieldtype": "Int", "label": "Not Counted"},
	],
}  # fmt: skip
RECONCILIATION = [
	{"fieldname": "custom_source_doc_reference", "fieldtype": "Link", "options": "Stock Audit", "label": "Stock Audit",
		"insert_after": "purpose", "read_only": 1, "no_copy": 1, "search_index": 1},
]  # fmt: skip


def make():
	with open(frappe.get_app_path("stockawesome", "setup", "stock_audit.json")) as f:
		layouts = {d["name"]: d for d in json.load(f)}
	for name in FIELDS:
		try:
			if not frappe.db.exists("DocType", name):
				_create(layouts[name])
			_add_fields(name, FIELDS[name])
		except Exception:
			_report(name)
	try:
		# last, because everything after a tab belongs to the tab
		_add_fields("Stock Audit", HELP_FIELDS)
	except Exception:
		_report("Stock Audit, Help")
	try:
		_add_print_format()
	except Exception:
		_report(PRINT_FORMAT)
	try:
		_add_fields("Stock Reconciliation", RECONCILIATION)
	except Exception:
		_report("Stock Reconciliation")


def _add_print_format():
	"""Once; after that it belongs to the site and can be changed there"""
	if frappe.db.exists("Print Format", PRINT_FORMAT):
		return
	with open(frappe.get_app_path("stockawesome", "setup", "stock_audit_print.html")) as f:
		html = f.read()
	frappe.get_doc(
		{"doctype": "Print Format", "name": PRINT_FORMAT, "doc_type": "Stock Audit", "module": "StockAwesome", "standard": "No", "custom_format": 1, "print_format_type": "Jinja", "html": html}
	).insert(ignore_permissions=True)  # fmt: skip


def _report(name):
	frappe.clear_messages()
	frappe.log_error(title=f"StockAwesome: could not prepare {name}")
	print(f"StockAwesome: could not prepare {name}. See Error Log. The Stock Audit screen needs it.")


def _create(layout):
	doc = frappe.get_doc({"doctype": "DocType", "module": "StockAwesome", "custom": 1, "engine": "InnoDB", **layout})
	doc.permissions = [d for d in doc.permissions if frappe.db.exists("Role", d.role)]
	if not doc.istable:
		roles = {d.role for d in doc.permissions}
		for role, more in (("System Manager", {"delete": 1, "export": 1}), ("Stock Manager", {"export": 1}), ("Stock User", {})):
			if role not in roles:
				doc.append("permissions", {"role": role, "read": 1, "report": 1, "print": 1, "email": 1, "share": 1, **more})
	doc.links = [d for d in doc.links if d.link_doctype != "Stock Reconciliation"]  # its field does not exist yet
	doc.flags.ignore_links = True
	doc.insert(ignore_permissions=True)


def _add_fields(name, fields):
	meta = frappe.get_meta(name, cached=False)
	missing = [df for df in fields if not meta.has_field(df["fieldname"])]
	if not missing:
		return
	if all(df["fieldtype"] in ("Section Break", "Column Break") for df in missing):
		return
	if meta.custom:
		doc = frappe.get_doc("DocType", name)
		for df in missing:
			doc.append("fields", {**df, **(RO if df["fieldtype"] not in LAYOUT else {})})
		# the Help tab stays the last one
		doc.fields.sort(key=lambda d: d.fieldname in (f["fieldname"] for f in HELP_FIELDS))
		for i, d in enumerate(doc.fields, 1):
			d.idx = i
		doc.flags.ignore_links = True
		doc.save(ignore_permissions=True)
	else:
		after = [d.fieldname for d in meta.fields if d.fieldname not in [f["fieldname"] for f in HELP_FIELDS]][-1]
		out = []
		for df in missing:
			out.append({"insert_after": after, **df, **(RO if df["fieldtype"] not in LAYOUT else {})})
			after = df["fieldname"]
		create_custom_fields({name: out}, ignore_validate=True)
	frappe.clear_cache(doctype=name)


def ready():
	"""False when the doctypes could not be prepared."""
	return all(frappe.db.exists("DocType", n) and frappe.get_meta(n).has_field("sa_status" if n == "Stock Audit" else "storage_location") for n in FIELDS)
