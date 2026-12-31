"""The Help tab on the forms of the desk: what a doctype is for, and how to use it.

Every form has an HTML field `sa_help`; public/js/stockawesome_help.bundle.js fills it with `get`. To change a text,
change it here. HELP: {doctype: {scene, purpose, steps: [title, text], cards: [title, text]}}
"""

import frappe
from frappe import _

FIELD = "sa_help"
FIELDS = [
	{"fieldname": "sa_help_tab", "fieldtype": "Tab Break", "label": "Help"},
	{"fieldname": FIELD, "fieldtype": "HTML", "label": "Help", "print_hide": 1},
]


def N(text):
	"""Marks a text for translation; it is translated when it is shown"""
	return text


HELP = {
	"Stock Profile": {
		"scene": "profile",
		"purpose": N("Decides who may do what on the StockAwesome screen, in which companies and warehouses, and which parts of the app are switched on."),
		"title": N("Set up a profile"),
		"steps": [
			(N("General"), N("Choose the default company, and the companies and warehouses this profile may use. No warehouse means all warehouses of these companies.")),
			(N("Users"), N("Add each user with an access level: Viewer, Counter, Storekeeper, Supervisor or Manager. An exception allows or denies one feature to one user.")),
			(N("Features"), N("Switch a feature on or off, and tick the levels that may use it. Here are also the switches for the Location Ledger, the audits, the camera, the Live View and the alerts.")),
			(N("Locations"), N("Set the series, such as MS-GF-A01-L2, and the defaults. Save, then press Auto Create Locations.")),
			(N("Look"), N("Choose the theme and menus users start with, and whether they may choose their own.")),
		],
		"cards": [
			(N("Off means off"), N("A feature that is switched off stays off for everybody, also for users with an exception. The server checks it, not only the screen.")),
			(N("Two profiles, one warehouse"), N("They need the same settings for Location Ledger, Batch and Serial Items and Incoming Stock, because a sale knows its warehouse but not a profile.")),
			(N("Outside the screen"), N("System Manager and Stock Manager can also use the standard forms, whatever the profile says. Do not give storekeepers these roles.")),
		],
	},
	"Storage Location": {
		"scene": "rack",
		"purpose": N("The places in your store, in four levels: Building, Floor, Slot and Bin. One tree serves all companies and warehouses."),
		"title": N("Make and use locations"),
		"steps": [
			(N("Building first"), N("Give it a name and a short code, such as Main Store and MS. Then add floors, slots and bins below it.")),
			(N("Or all at once"), N("Auto Create on the StockAwesome screen makes hundreds of slots and bins in one step. It can be undone.")),
			(N("Code"), N("The code of a location is made from the levels above it: MS-GF-A01-L2 is Main Store, Ground Floor, slot A01, bin L2.")),
			(N("Print labels"), N("Print QR or barcode labels from the screen and stick them on the bins. Then a scan finds the bin.")),
			(N("Status"), N("A Blocked bin gets no new stock. Quarantine marks a bin whose stock must be checked. Disabled hides a location that is no longer used.")),
		],
		"cards": [
			(N("Allowed In"), N("Set on the building. Empty means every company and warehouse can use it. Otherwise only those in the list.")),
			(N("Capacity"), N("How many pieces fit into a slot or bin. The Live View uses it to show how full the bin is.")),
			(N("Changing a code"), N("Use Change Codes on the screen. It renames the location and everything below it, also in the stock and the audits.")),
		],
	},
	"Item Location": {
		"scene": "pin",
		"purpose": N("Says in which bin an item lies, for one company and warehouse, with its minimum and maximum quantity there."),
		"title": N("Give an item its place"),
		"steps": [
			(N("Warehouse and item"), N("Choose the company, the warehouse and the item.")),
			(N("Storage Location"), N("Choose the bin. Type any words in any order, for example: a01 l2.")),
			(N("Is Primary"), N("Tick it for the main bin of the item. Stock is taken from it first, and new stock is proposed for it first.")),
			(N("Min and Max"), N("Below Min Qty the bin appears under Alerts and Replenish. Max Qty limits what Put Away proposes.")),
		],
		"cards": [
			(N("Many at once"), N("On the StockAwesome screen, Item Locations adds rows by scanning, gives an item all bins of a slot, and imports rows from Excel.")),
			(N("Bin Qty"), N("Comes from the Location Ledger and cannot be typed. Use Put Away, Move or a Stock Audit to change it.")),
			(N("One item, many bins"), N("An item can have as many bins as you need. Each bin is one Item Location.")),
		],
	},
	"StockAwesome Settings": {
		"scene": "brand",
		"purpose": N("Your own name and logo instead of StockAwesome. For the whole site."),
		"title": N("White label"),
		"steps": [
			(N("Brand Name"), N("Replaces StockAwesome in the menu, the browser tab and on the apps screen.")),
			(N("Brand Logo"), N("A square PNG or SVG with a transparent background looks best. Without a logo the Brand Prefix is shown in a coloured box.")),
			(N("Logo Width"), N("16 to 160 pixels. Use a larger width for a wide logo.")),
			(N("Reload"), N("Users see the new brand after they reload the page.")),
		],
		"cards": [
			(N("Themes and layout"), N("The defaults are on each Stock Profile, tab Look. Users change their own under My Settings; those choices are in the list Stock User Preference.")),
			(N("What stays the same"), N("The app itself is still called stockawesome in bench, in the address and in the names of its settings.")),
		],
	},
	"Stock User Preference": {
		"scene": "brand",
		"purpose": N("The look that one user has chosen under My Settings: theme, template, menus and hidden buttons."),
		"title": N("How it is used"),
		"steps": [
			(N("Made by itself"), N("A row appears when a user saves a look under My Settings. There is no need to add one by hand.")),
			(N("Blank"), N("A blank field means the default of the Stock Profile.")),
			(N("Start again"), N("Delete the row, and the user has the look of the profile again.")),
		],
		"cards": [(N("Switch it off"), N("On the Stock Profile, tab Look, untick: Users may choose their own look."))],
	},
	"Storage Location Log": {
		"scene": "sheets",
		"purpose": N("A record of every large change to the locations: created, codes changed, deleted or undone, by whom and when."),
		"title": N("How to read it"),
		"steps": [
			(N("Action"), N("Create, Change Codes, Delete or Undo.")),
			(N("Locations"), N("How many locations the step has touched.")),
			(N("Details"), N("What was asked for, or the old and new codes.")),
		],
		"cards": [
			(N("Undo"), N("A Create step can be undone on the dashboard of the StockAwesome screen. Locations that are in use stay.")),
			(N("Read only"), N("The app writes these rows. They cannot be changed.")),
		],
	},
	"Location Balance": {
		"scene": "boxes",
		"purpose": N("The quantity of each item in each bin right now, for every batch and serial number."),
		"title": N("How to read it"),
		"steps": [
			(N("One row"), N("An item, a warehouse, a bin and its quantity. Items with batch or serial numbers have a row for each of them.")),
			(N("Unassigned"), N("Stock in the warehouse that is in none of these rows is Unassigned. It waits on the Put Away screen.")),
			(N("Where it comes from"), N("Each change of a row is explained by a Location Ledger Entry.")),
		],
		"cards": [
			(N("Always equal"), N("All bins together plus Unassigned are the warehouse quantity of ERPNext.")),
			(N("Read only"), N("To correct a quantity, move the stock on the screen or make a Stock Audit.")),
		],
	},
	"Location Stock Total": {
		"scene": "boxes",
		"purpose": N("The warehouse quantity up to which the Location Ledger has worked. It is a helper of the app."),
		"title": N("How it is used"),
		"steps": [
			(N("After each document"), N("The ledger compares this quantity with the stock of ERPNext, and books the difference into or out of the bins.")),
			(N("Every hour"), N("A job looks for differences that were missed and catches up.")),
		],
		"cards": [(N("Do not change"), N("There is nothing to do here. The row is made and changed by the app only."))],
	},
	"Location Ledger Entry": {
		"scene": "sheets",
		"purpose": N("The history of every bin: what came in, went out, was moved or counted, with the document and the user."),
		"title": N("How to read it"),
		"steps": [
			(N("Type"), N("Stock In, Stock Out and Cancelled come from ERPNext documents. Put Away, Move and Take Out come from the screen. Count comes from a Stock Audit.")),
			(N("Qty and Bin Qty After"), N("What was added or taken, and what was in the bin afterwards.")),
			(N("From / To"), N("The other bin of a move.")),
			(N("Document"), N("The sale, purchase or entry that has changed the stock.")),
		],
		"cards": [
			(N("Not accounting"), N("A move between bins changes nothing in ERPNext: no Stock Entry and no accounting entry.")),
			(N("Find a mistake"), N("Filter by item or bin, newest first. The first row with a wrong Bin Qty After shows what happened.")),
		],
	},
	"Stock Audit Count": {
		"scene": "audit",
		"purpose": N("Every single scan of a Stock Audit: who counted what, where, how many and when. The proof behind an audit."),
		"title": N("How to read it"),
		"steps": [
			(N("Kind"), N("Count is a scan. Listed is a row of the Stock Audit form. Bin Done and Bin To Count belong to Audits by Bin.")),
			(N("Counted Qty"), N("What this scan has added. All scans of an item in a bin together are its counted quantity.")),
			(N("Replaced"), N("This scan does not count any more, because the item was counted again or its row was removed. It is kept as a record.")),
			(N("At that moment"), N("The quantity the system had when the item was scanned. So stock may move while you count.")),
		],
		"cards": [(N("Read only"), N("Scans are made on the StockAwesome screen. A scan that arrives twice is counted once."))],
	},
	"Stock Audit": {
		"scene": "audit",
		"purpose": N("Compares what is really on the shelf with what ERPNext says, and corrects the stock with a Stock Reconciliation."),
		"title": N("From count to correction"),
		"steps": [
			(N("Start"), N("Open the StockAwesome screen, Stock Audit, and press New Audit. Choose the warehouse and scan the first item.")),
			(N("Count"), N("Each scan opens a popup with the existing quantity and the new total. Or add many items by Item Group, Supplier or Storage Location. Several people can count at once.")),
			(N("Check"), N("Differences shows what is short or over. Tick what looks wrong and let it be counted again.")),
			(N("Submit"), N("Closes the count. What was not counted stays as it is, or counts as 0: you choose.")),
			(N("Reconcile"), N("Makes a Stock Reconciliation, as a draft or submitted. What was bought or sold since the count is taken into account.")),
		],
		"cards": [
			(N("Minus is a shortage"), N("Difference = Physical Qty - System Qty.")),
			(N("Blind Count"), N("Counters do not see the system quantity, so they really count.")),
			(N("Surprise Audit"), N("Only shows the differences. It never changes stock.")),
			(N("Count on the screen"), N("Audits of the StockAwesome screen are counted, submitted and reconciled there. This form shows the result.")),
		],
	},
}

# boxes (x, y, z, width, depth, height, colour), back to front
BLUE, SKY, AMBER, GREEN, GREY = "blue", "sky", "amber", "green", "grey"
_BASE = (0, 0, 0, 6, 6, 0.35, GREY)
SCENES = {
	"profile": [_BASE, (1, 1, 0.35, 4, 4, 0.8, BLUE), (1.4, 1.4, 1.15, 3.2, 3.2, 0.8, SKY), (1.9, 1.9, 1.95, 2.2, 2.2, 0.8, GREEN), (2.4, 2.4, 2.75, 1.2, 1.2, 0.8, AMBER)],
	"rack": [_BASE, (0.4, 1.4, 0.35, 5.2, 2.6, 0.18, BLUE), (0.7, 1.8, 0.53, 1.3, 1.6, 1, AMBER), (2.3, 1.8, 0.53, 1.3, 1.6, 0.7, SKY), (3.9, 1.8, 0.53, 1.3, 1.6, 1.1, GREEN),
		(0.4, 1.4, 2, 5.2, 2.6, 0.18, BLUE), (0.7, 1.8, 2.18, 1.3, 1.6, 0.8, GREEN), (2.3, 1.8, 2.18, 1.3, 1.6, 1.1, AMBER), (3.9, 1.8, 2.18, 1.3, 1.6, 0.6, SKY)],
	"pin": [_BASE, (0.6, 0.6, 0.35, 2, 2, 1.1, SKY), (3.4, 0.6, 0.35, 2, 2, 0.7, SKY), (0.6, 3.4, 0.35, 2, 2, 0.6, SKY), (3.2, 3.2, 0.35, 2.3, 2.3, 1.9, AMBER)],
	"brand": [_BASE, (0.7, 0.7, 0.35, 2, 2, 2.4, BLUE), (3.3, 0.7, 0.35, 2, 2, 1.7, SKY), (0.7, 3.3, 0.35, 2, 2, 1.2, GREEN), (3.3, 3.3, 0.35, 2, 2, 0.7, AMBER)],
	"sheets": [_BASE, *[(0.9 + i % 2 * 0.25, 0.9, 0.35 + i * 0.42, 4, 4, 0.3, (BLUE, SKY, GREEN, AMBER)[i % 4]) for i in range(6)]],
	"boxes": [_BASE, (0.7, 0.7, 0.35, 2.1, 2.1, 1.5, AMBER), (3.2, 0.7, 0.35, 2.1, 2.1, 1.5, SKY), (0.7, 0.7, 1.85, 2.1, 2.1, 1.2, GREEN), (0.7, 3.2, 0.35, 2.1, 2.1, 1.1, BLUE), (3.2, 3.2, 0.35, 2.1, 2.1, 0.8, AMBER)],
	"audit": [_BASE, (0.6, 0.6, 0.35, 2.2, 2.2, 2, SKY), (3.2, 0.6, 0.35, 2.2, 2.2, 1.3, BLUE), (0.6, 3.2, 0.35, 2.2, 2.2, 0.9, GREEN), (3.1, 3.1, 0.35, 2.4, 2.4, 0.5, AMBER)],
}  # fmt: skip


def _scene(name):
	"""A small 3D picture, drawn from boxes"""

	def at(x, y, z):
		return f"{(x - y) * 8.66:.1f},{(x + y) * 5 - z * 11:.1f}"

	out = []
	for x, y, z, w, d, h, colour in SCENES[name]:
		X, Y, Z = x + w, y + d, z + h
		faces = (
			("left", [(x, Y, z), (X, Y, z), (X, Y, Z), (x, Y, Z)]),
			("right", [(X, y, z), (X, Y, z), (X, Y, Z), (X, y, Z)]),
			("top", [(x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z)]),
		)
		out += [f'<polygon class="{colour} {side}" points="{" ".join(at(*p) for p in points)}"/>' for side, points in faces]
	return f'<svg viewBox="-56 -46 112 112" aria-hidden="true">{"".join(out)}</svg>'


@frappe.whitelist()
def get(doctype):
	"""HTML of the Help tab"""
	if doctype not in HELP:
		return ""
	frappe.has_permission(doctype, "read", throw=True)
	d = HELP[doctype]
	return frappe.render_template(
		"stockawesome/templates/includes/help.html",
		{"name": _(doctype), "purpose": _(d["purpose"]), "title": _(d["title"]), "steps": [(_(a), _(b)) for a, b in d["steps"]], "cards": [(_(a), _(b)) for a, b in d["cards"]], "scene": _scene(d["scene"])},
	)  # fmt: skip
