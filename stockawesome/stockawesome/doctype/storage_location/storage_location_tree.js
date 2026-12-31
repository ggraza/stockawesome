frappe.treeview_settings["Storage Location"] = {
	breadcrumb: "Stock",
	title: __("Storage Location"),
	get_tree_root: false,
	root_label: __("All Storage Locations"),
	get_tree_nodes: "stockawesome.locations.get_children",
	disable_add_node: true,
	menu_items: [
		{ label: __("Open StockAwesome"), action: () => frappe.set_route("stock-awesome", "locations"), condition: "true" },
	],
};
