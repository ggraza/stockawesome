# StockAwesome

Storage locations (Building > Floor > Slot > Bin) for ERPNext v16, on one screen that looks like ProcureAwesome.
A **Stock Profile** decides who may do what.

Version 0.7.1 has: Stock Profile, Storage Location, Auto Create, Change Codes, bin labels, **Item Location** with Min / Max and import,
the **Location Ledger** (live quantity per bin), **Put Away**, **Find and Move**, **Stock Audit** and the **Live View** in 2D and 3D with a floor plan editor,
**heatmaps**, a **TV mode**, **Alerts**, **Replenish**, **Cycle Counts**, **Pick Routes** and **Analysis** (aisle traffic, replay, slotting).
The app reads the stock of ERPNext. The only document that changes it is the Stock Reconciliation of an audit, made on request.

## Install

Back up first, and try it on a copy of the live site.

From the zip file: unzip it in your home folder, then make it a git folder, which bench needs:

```bash
cd ~/stockawesome && git init -b version-16 && git add . && git commit -m "StockAwesome 0.1.0"
```

Or push that folder to your own GitHub repository and use its address below.

```bash
cd ~/frappe-bench
bench --site <site> backup --with-files
bench get-app <git address of the app, or the folder ~/stockawesome>
bench --site <site> install-app stockawesome
bench build --app stockawesome
bench --site <site> clear-cache
bench restart
```

Then:
1. Create a **Stock Profile**, add the users and their access level, and save.
2. Press **Auto Create Locations**, on the profile or on the screen.
3. Open **StockAwesome** from the apps screen, or go to `/desk/stock-awesome`. Users need the role Stock User or Stock Manager.

## Update

```bash
cd ~/frappe-bench/apps/stockawesome && git pull      # or: unzip -o ~/stockawesome.zip -d ~/frappe-bench/apps
cd ~/frappe-bench
bench --site <site> migrate
bench build --app stockawesome
bench restart
```

## Location Ledger

Switched on or off per Stock Profile. It works for the warehouses of that profile, so two profiles with the same warehouse need the same setting.

- Only items with an Item Location are followed. When an item gets its first location, its whole stock is Unassigned.
- Warehouse quantity (ERPNext) = all bins + Unassigned, always.
- **In:** Unassigned, or the primary bin (*Incoming Stock goes to*). **Out:** primary bin, other active bins, blocked or quarantine bins, Unassigned.
  **Cancelled:** back to the same bins. **Batch and serial items:** each batch or serial number has its own quantity per bin (switch on the profile).
- It works right after ERPNext has saved the document, in a transaction of its own. It can never stop a sale; a fault goes to the Error Log.
- An hourly job (and saving the profile) catches up with whatever was missed, so the scheduler must be on.

## Search

Every search box and every filter follows one rule: **all words, in any order, as any part of any field**. `trad 7 p` finds `786 TRADER AP`.

- **Supplier:** name, ID, group, tax ID, phone, e-mail, search fields, own fields such as NTN, CNIC or WhatsApp, and the linked Contacts and Addresses. `0300-7654321`, `03007654321` and `+92 300 7654321` are the same number.
- **Item:** code, name, barcode, item group, brand and supplier part number.
- **Storage Location:** code, name, building, floor, slot, bin and type. In the desk too, for all links to a Storage Location.
- The rules are in `search.py` and `finder` in `utils.js`.

## Help tabs

Every form of the app has a tab *Help* with its purpose and how to use it. The texts are in `help.py`. On Stock Audit two fields are added at the end of the form.

## Stock Audit

There are two ways to count. Both save in the same doctypes and are reconciled in the same way. Each is a switch on the Stock Profile.

| Screen | Switch | For |
|---|---|---|
| **Stock Audit** (`/stock-audit`) | Stock Audit Form | A table of items like a Purchase Receipt, with Building, Floor, Slot, Bin and Type |
| **Audits by Bin** (`/audits`) | Audits by Bin | Bin after bin, for a whole warehouse or a part of it |

The form:

- A scan opens a popup: Barcode, Row No, Item, Storage Location, Existing Qty, Add Qty, Total Physical Qty. **Set** adds, **Replace** starts again. With *Ask quantity* off every scan adds 1.
- *Add many items* adds rows by Item Group, Supplier and / or Storage Location. Supplier: Item Supplier, the default supplier, and submitted Purchase Receipts and Invoices.
- Scan a bin label and everything goes into that bin, until the next one is scanned. Otherwise the primary bin of the item is proposed.
- **Only the rows of the table are corrected.** More stock of these items in other places is listed under the table, and stays as it is unless it is added. What is found in a bin beyond its system quantity is first taken from the Unassigned stock of the item.
- The same item in the same location cannot be in two open audits that reconcile. A switch cannot be turned off while such an audit is still being counted.
- Every row is an entry of kind *Listed* in Stock Audit Count, its scans are entries of kind *Count*. Up to 5000 rows.

**Camera:** the button in the scan box opens the camera of the phone or tablet (switch *Scan with the Camera*). Browsers allow it on **https** only. It uses the scanner library that Frappe brings along.

- Uses the doctypes Stock Audit, Stock Audit Item and Stock Audit Remaining. **Where they exist, only fields are added; layouts, scripts and audits stay.** Where not, they are created.
- One audit covers a warehouse, a part of it (needs the Location Ledger) or an Item Group. Two open audits cannot cover the same stock.
- Several people count at once. Every scan is a row in *Stock Audit Count*, saved immediately; a scan that arrives twice counts once.
- **Difference = Counted - System at the moment of the scan**, so stock may move during the count. A shortage is negative. Audits made with the older form keep their own signs.
- *Bin done*: what is expected in the bin and was not counted is 0. What is not counted at all stays as it is, or counts as 0, chosen at Submit.
- **Reconcile** makes a Stock Reconciliation with quantity now + difference. After its submit each bin gets its own difference, and *Last Counted* is filled at Submit of the audit.
  Above 100 rows ERPNext submits it in the background, so the workers must run. The user also needs the ERPNext permission for Stock Reconciliation.
- Audits of this screen are submitted, cancelled and reconciled here only; the older *Create Stock Reconciliation* button works for older audits.
- Print Format *Stock Audit by Location* belongs to the site and can be changed.

## Live View

- Levels: *Capacity* of the bin (all items together); without it the average of quantity / Max Qty of its items; with neither, *Stock*. The limits (35, 70, 95 %) and the 3D switch are on the profile.
- Colours come from the theme (`live_colors` in `themes.js`), the same for 2D and 3D.
- Live: after each commit the codes of the changed bins go out over the socket.io of Frappe, to users who may read Storage Location. The screen then asks for these bins, and the profile is checked again.
  Without socket.io it reloads every 20 seconds.
- Floor plan: position and size of each slot in metres on Storage Location, walls, doors and areas on the floor. Slots that were never placed are shown in rows by letter.
- 3D uses the parts of three.js that are needed, in `public/js/vendor` (MIT), loaded only when 3D is opened. No extra install.

## Heatmaps, Alerts, Replenish, Cycle Counts

All of it needs the Location Ledger. Nothing is stored: every answer is worked out from the bins as they are now (`insight.py`).

- **Heatmaps:** Movement (times taken from a bin; ledger entries, so it starts with the first day of the ledger), Not Moved, Last Counted, Stock Value (needs *See Stock Value*), Batch Expiry.
- **Classes:** A = the items with the first 80 % of the outgoing value of 180 days, B = the next 15 %, C = the rest. Kept for 6 hours. A bin has the class of its best item.
- **Cycle Counts:** due after 30 / 90 / 180 days (on the profile). A count is a Stock Audit with a list of bins; these are rows of kind *Bin To Count* in Stock Audit Count.
- **Replenish:** Unassigned, then reserve bins, then other primary bins, each down to its own Min Qty. Blocked and Quarantine bins and expired batches are left alone.
- **Daily summary:** a Notification Log for each user of the profile who may see alerts. Off by default; needs the scheduler.
- **TV:** `/desk/stock-awesome/tv`, uses the warehouse and 2D or 3D chosen last in that browser.

## Pick Routes and Analysis

- **Documents:** Pick List, Sales Order (submitted, not delivered), and drafts of Delivery Note, Sales Invoice (Update Stock) and Stock Entry. At most 25 in one walk. The read permission of ERPNext applies.
- **Bins:** the order of `ledger.bins`, so a submit takes the stock from the bins that were on the route, unless other documents were submitted in between. A test checks this.
- **Walk:** worked out in the browser (`route.js`): a grid of about half a metre, shortest ways around racks and walls, then nearest next stop improved by 2-opt and by moving single stops. Start is the first *Door* of the floor plan, else the front corner.
- **Aisle Traffic** and **Slotting** use the Stock Out entries of the Location Ledger, so they start with the first day of the ledger. Traffic shows the shortest walks, not where people really walked.
- **Replay** works backwards from the bins of now; how full a bin was is judged by the Max Qty and Capacity of today.

## Series

Default `{building}-{floor}-{slot}-{bin}` = `MS-GF-A01-L2`. Set it on the profile, or in the Auto Create popup.
The four words stay in this order; what is before, between and after them is free (letters, numbers, space, `.` `_` `-`), with a separator between two words.
Each building keeps the series it was created with. **Change Codes** on a building changes it later, for everything inside and for every link.

## Access

| Feature | Viewer | Counter | Storekeeper | Supervisor | Manager |
|---|---|---|---|---|---|
| View Locations | x | x | x | x | x |
| Print Labels | | | x | x | x |
| Add and Edit Locations | | | | x | x |
| Auto Create Locations | | | | | x |
| Change Location Codes | | | | | x |
| Delete Locations | | | | | x |
| View Item Locations | x | x | x | x | x |
| Edit Item Locations | | | x | x | x |
| Move and Put Away | | | x | x | x |
| Import Item Locations | | | | x | x |
| Count Stock | | x | x | x | x |
| Start and Submit Audits | | | | x | x |
| Reconcile Audits | | | | | x |
| See Stock Value | | | | | x |
| Live View | x | x | x | x | x |
| Edit Floor Plan | | | | x | x |
| Heatmaps | | | | x | x |
| TV Mode | x | x | x | x | x |
| See Alerts | | | x | x | x |
| Replenish | | | x | x | x |
| Pick Routes | | | x | x | x |
| Analysis | | | | x | x |

These are the defaults. Each feature can be switched off, each tick changed, and single users allowed or denied. The server checks every call.
The profile governs this screen only: System Manager and Stock Manager can also use the standard Storage Location form.

## Tests

```bash
bench --site <test site> run-tests --app stockawesome
```

Use a test site: the tests delete all storage locations and item locations.
