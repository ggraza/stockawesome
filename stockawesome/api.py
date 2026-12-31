import frappe

from stockawesome import account
from stockawesome.profile import FEATURES, Access, user_profiles


@frappe.whitelist()
def get_boot(profile=None):
	profiles = user_profiles()
	common = {"brand": account.brand(), "me": account.me(), "look_options": account.options()}
	if not profiles:
		return {
			**common, "look": account.look(), "profiles": [],
			"can_create_profile": frappe.has_permission("Stock Profile", "create"),
		}  # fmt: skip
	return {**common, "profiles": profiles, **_of_profile(Access(profile if profile in profiles else profiles[0]))}


@frappe.whitelist()
def setup_boot(profile):
	"""For the Auto Create popup on the Stock Profile form."""
	return _of_profile(Access(profile))


def _of_profile(access):
	doc = access.doc
	fields = (
		"company", "code_pattern", "slot_digits", "default_slots", "default_positions", "default_bins", "bin_prefix",
		"label_size", "label_code",
		"blind_count", "use_location_ledger", "allow_all_bins", "allow_batch_serial", "incoming_to",
		"live_3d", "low_until", "mid_until", "high_until", "audit_form", "audit_bins", "camera_scan", "tv_seconds", "expiry_days", "cycle_a", "cycle_b", "cycle_c",
	)  # fmt: skip
	return {
		"look": account.look(doc),
		"profile": {"name": doc.name, "level": access.level, **{f: doc.get(f) for f in fields}},
		"can": {feature: access.can(feature) for feature in FEATURES},
		"companies": [
			{"name": c, "warehouses": access.warehouses[c], "default_warehouse": access.default_warehouse(c)}
			for c in access.companies
		],
		"label_sizes": frappe.get_meta("Stock Profile").get_field("label_size").options.split("\n"),
	}
