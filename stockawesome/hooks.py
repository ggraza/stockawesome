app_name = "stockawesome"
app_title = "StockAwesome"
app_publisher = "G2Virtu"
app_description = "Storage locations, item locations and stock audit on one fast screen"
app_email = "info@g2virtu.com"
app_license = "gpl-3.0"

required_apps = ["erpnext"]

app_logo_url = "/assets/stockawesome/images/stockawesome.svg"
app_home = "/desk/stock-awesome"

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "stockawesome.check_app_permission",
	}
]

# white label: the name and logo of StockAwesome Settings on the desk
extend_bootinfo = "stockawesome.account.extend_bootinfo"
ignore_links_on_delete = ["Stock User Preference", "Storage Location Log", "Location Ledger Entry", "Location Stock Total"]

# The Location Ledger follows the stock of ERPNext and never changes it
after_install = "stockawesome.setup.stock_audit.make"
after_migrate = "stockawesome.setup.stock_audit.make"

# the Help tab of the forms
app_include_js = "stockawesome_help.bundle.js"

# links to a Storage Location in the desk find any word in any order
standard_queries = {"Storage Location": "stockawesome.search.location_link"}

doc_events = {
	"Stock Audit": {
		"validate": "stockawesome.audit.guard",
		"before_submit": "stockawesome.audit.guard",
		"before_cancel": "stockawesome.audit.guard",
		"on_trash": "stockawesome.audit.guard",
	},
	"Stock Reconciliation": {
		"validate": "stockawesome.audit.guard_reconciliation",
		"on_submit": "stockawesome.audit.on_reconciliation",
		"on_cancel": "stockawesome.audit.on_reconciliation",
		"on_trash": "stockawesome.audit.on_reconciliation",
	},
	"Stock Ledger Entry": {"on_submit": "stockawesome.ledger.on_stock_ledger_entry"},
	"Warehouse": {
		"on_update": "stockawesome.ledger.clear_settings",
		"after_rename": "stockawesome.ledger.clear_settings",
		"on_trash": "stockawesome.ledger.clear_settings",
	},
}
scheduler_events = {"hourly_long": ["stockawesome.ledger.sync_all"], "daily": ["stockawesome.insight.daily_summary"]}
