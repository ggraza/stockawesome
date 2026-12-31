frappe.ui.form.on("Storage Location", {
	setup(frm) {
		const above = { Floor: "Building", Slot: "Floor", Bin: "Slot" };
		frm.set_query("parent_storage_location", () => ({ filters: { level: above[frm.doc.level] || "" } }));
		frm.set_query("warehouse", "allowed_in", (doc, cdt, cdn) => ({ filters: { company: locals[cdt][cdn].company } }));
	},
	refresh(frm) {
		frm.add_custom_button(__("Open StockAwesome"), () => frappe.set_route("stock-awesome", "locations"));
	},
});
