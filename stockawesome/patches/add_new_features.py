import frappe


def execute():
	"""Features added by an update get their default access levels in the profiles that exist already."""
	for name in frappe.get_all("Stock Profile", pluck="name"):
		doc = frappe.get_doc("Stock Profile", name)
		doc.set_features()
		doc.flags.ignore_validate = True
		doc.save(ignore_permissions=True)
