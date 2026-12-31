"""White label, look (theme and layout), guide, and the "My Settings" popup of the signed-in user.

Everything here is about the session user only: no endpoint takes a user name.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint
from frappe.utils.password import check_password

from stockawesome.profile import Access, user_profiles

APP_NAME = "StockAwesome"
APP_LOGO = "/assets/stockawesome/images/stockawesome.svg"
# setting: (field of the user preference, field of the profile, label in the log)
LOOK = {
	"theme": ("theme", "default_theme", "Theme"),
	"template": ("template", "default_template", "Template"),
	"sidebar": ("sidebar_style", "default_sidebar", "Sidebar"),
	"navbar": ("navbar_style", "default_navbar", "Navbar"),
}
FALLBACK = {"theme": "Default", "template": "Modern", "sidebar": "Dark", "navbar": "Light"}
BUTTONS = ("dark", "guide", "fullscreen", "name", "desk")
PREFERENCE = "Stock User Preference"


# ---------------------------------------------------------------- white label
def brand():
	doc = frappe.get_cached_doc("StockAwesome Settings")
	return {
		"name": doc.brand_name or APP_NAME,
		"prefix": doc.brand_prefix or "",
		"logo": doc.brand_logo or ("" if doc.brand_prefix or doc.brand_name else APP_LOGO),
		"width": cint(doc.logo_width) or 32,
	}


def extend_bootinfo(bootinfo):
	"""The name and logo on the desk. The app keeps its own name inside, so nothing else changes."""
	if not frappe.db.exists("DocType", "StockAwesome Settings"):
		return  # updated files, not migrated yet
	doc = frappe.get_cached_doc("StockAwesome Settings")
	for app in bootinfo.get("app_data") or []:
		if app.get("app_name") == "stockawesome":
			app["app_title"] = doc.brand_name or app.get("app_title")
			app["app_logo_url"] = doc.brand_logo or app.get("app_logo_url")
	for icon in bootinfo.get("desktop_icons") or []:
		if icon.get("app") == "stockawesome" and icon.get("icon_type") == "App":
			icon["label"] = doc.brand_name or icon.get("label")
			icon["logo_url"] = doc.brand_logo or icon.get("logo_url")


# ---------------------------------------------------------------- look
def options():
	meta = frappe.get_meta("Stock Profile")
	return {key: meta.get_field(field).options.split("\n") for key, (_own, field, _label) in LOOK.items()}


def _preference():
	name = frappe.db.exists(PREFERENCE, frappe.session.user)
	return frappe.get_doc(PREFERENCE, name) if name else None


def look(profile_doc=None):
	"""What the screen looks like for this user: own choice, else the profile, else the app."""
	mine = _preference()
	may_change = bool(not profile_doc or profile_doc.allow_look_change)
	default = {key: (profile_doc and profile_doc.get(field)) or FALLBACK[key] for key, (_own, field, _label) in LOOK.items()}
	own = {key: (mine.get(field) if mine and may_change else None) for key, (field, _default, _label) in LOOK.items()}
	return {
		**{key: own[key] or default[key] for key in LOOK},
		"default": default,
		"may_change": may_change,
		"hidden": [b for b in (mine.hidden_buttons or "").split(",") if b in BUTTONS] if mine else [],
	}


@frappe.whitelist(methods=["POST"])
def save_look(profile, look, reset=0):
	"""`look` holds only what the user changed; reset goes back to the defaults of the profile."""
	access = Access(profile)
	values = frappe.parse_json(look) or {}
	wanted = {key: values[key] for key in LOOK if key in values}
	if (wanted or cint(reset)) and not access.doc.allow_look_change:
		frappe.throw(_("Your Stock Profile does not allow another look."), frappe.PermissionError)
	allowed = options()
	for key, value in wanted.items():
		if value not in allowed[key]:
			frappe.throw(_("Not a valid choice: {0}").format(frappe.utils.escape_html(str(value))))

	doc = _preference() or frappe.get_doc({"doctype": PREFERENCE, "user": frappe.session.user})
	if cint(reset):
		doc.update({field: None for field, _default, _label in LOOK.values()})
	doc.update({LOOK[key][0]: value for key, value in wanted.items()})
	if "hidden" in values:
		doc.hidden_buttons = ",".join(b for b in BUTTONS if b in values["hidden"])
	# users have no permission on this list; they can only reach their own record, through here
	doc.save(ignore_permissions=True)

	return globals()["look"](access.doc)


# ---------------------------------------------------------------- my settings
def me():
	doc = frappe.get_cached_doc("User", frappe.session.user)
	return {"user": doc.name, "email": doc.email, "full_name": doc.full_name or doc.name, "image": doc.user_image}


@frappe.whitelist()
def my_account():
	doc = frappe.get_doc("User", frappe.session.user)
	return {
		**{f: doc.get(f) for f in ("first_name", "middle_name", "last_name", "mobile_no", "username", "user_image", "email")},
		"language": doc.language or frappe.db.get_single_value("System Settings", "language") or "en",
		"languages": frappe.get_all(
			"Language", {"enabled": 1}, ["name as code", "language_name as label"], order_by="language_name"
		),
	}


@frappe.whitelist(methods=["POST"])
def save_account(first_name, middle_name=None, last_name=None, mobile_no=None, user_image=None):
	doc = frappe.get_doc("User", frappe.session.user)
	first_name = (first_name or "").strip()
	if not first_name:
		frappe.throw(_("Enter your first name."))
	user_image = user_image or None
	if user_image and user_image != doc.user_image:
		# only a picture this user has just uploaded, not any address
		if not user_image.startswith("/files/") or not frappe.utils.is_image(user_image) or not frappe.db.exists(
			"File", {"file_url": user_image, "owner": frappe.session.user, "is_private": 0}
		):
			frappe.throw(_("Upload the picture first. It has to be a public image file."))
	doc.update(
		{
			"first_name": first_name,
			"middle_name": (middle_name or "").strip(),
			"last_name": (last_name or "").strip(),
			"mobile_no": (mobile_no or "").strip(),
			"user_image": user_image,
		}
	)
	# only these five fields, only on the own account
	doc.save(ignore_permissions=True)
	return me()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def change_password(old_password, new_password, logout_others=0):
	user = frappe.session.user
	try:
		check_password(user, old_password)
	except frappe.AuthenticationError:
		frappe.clear_messages()
		# not an AuthenticationError: the desk would take that for an expired session
		frappe.throw(_("The current password is not right."))
	if old_password == new_password:
		frappe.throw(_("The new password is the same as the old one."))
	doc = frappe.get_doc("User", user)
	doc.new_password = new_password  # User checks the password policy
	doc.logout_all_sessions = cint(logout_others)
	doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def set_language(language):
	if not frappe.db.exists("Language", {"name": language, "enabled": 1}):
		frappe.throw(_("This language is not available."))
	doc = frappe.get_doc("User", frappe.session.user)
	doc.language = language
	doc.save(ignore_permissions=True)


# ---------------------------------------------------------------- guide
@frappe.whitelist()
def guide(part="user", profile=None):
	"""HTML of the guide on the screen. The forms of the desk have their own texts in help.py."""
	setup = Access(profile).doc if profile in user_profiles() else frappe._dict()
	return frappe.render_template("stockawesome/templates/includes/guide.html", {"p": setup, "brand": brand()["name"], "app": APP_NAME})
