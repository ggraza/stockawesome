frappe.ui.form.on("Stock Profile", {
	setup(frm) {
		const companies = () => (frm.doc.companies || []).map((d) => d.company).concat(frm.doc.company).filter(Boolean);
		frm.set_query("warehouse", "warehouses", () => ({ filters: { company: ["in", companies()] } }));
		frm.set_query("user", "exceptions", () => ({ filters: { name: ["in", (frm.doc.users || []).map((d) => d.user)] } }));
	},
	async onload(frm) {
		if (!frm.is_new() || (frm.doc.features || []).length) return;
		const r = await frappe.call("stockawesome.profile.default_features");
		frm.clear_table("features");
		r.message.forEach((row) => frm.add_child("features", row));
		frm.refresh_field("features");
	},
	refresh(frm) {
		// the list is fixed: only the ticks change
		const grid = frm.get_field("features").grid;
		grid.cannot_add_rows = true;
		grid.cannot_delete_rows = true;
		grid.refresh();
		if (frm.is_new()) return;
		frm.add_custom_button(__("Open StockAwesome"), () => frappe.set_route("stock-awesome"));
		if (frm.perm[0] && frm.perm[0].write) frm.add_custom_button(__("Auto Create Locations"), () => frm.trigger("auto_create"));
	},
	async auto_create(frm) {
		if (frm.is_new() || frm.is_dirty()) {
			frappe.msgprint(__("Save the profile first."));
			return;
		}
		await frappe.require(["stockawesome.bundle.css", "stockawesome.bundle.js"]);
		frappe.StockAwesome.auto_create(frm.doc.name);
	},
});
