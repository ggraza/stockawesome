frappe.ui.form.on("Item Location", {
	setup(frm) {
		frm.set_query("warehouse", () => ({ filters: { is_group: 0, ...(frm.doc.company ? { company: frm.doc.company } : {}) } }));
		frm.set_query("item_code", () => ({ filters: { is_stock_item: 1, has_variants: 0, disabled: 0 } }));
		frm.set_query("storage_location", () => ({ filters: { level: ["in", ["Bin", "Slot"]], disabled: 0 } }));
	},
	refresh(frm) {
		frm.add_custom_button(__("Open StockAwesome"), () => frappe.set_route("stock-awesome", "items"));
	},
});
