frappe.pages["stock-awesome"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: "StockAwesome",
		single_column: true,
		hide_sidebar: true,
		hide_dock: true,
	});
	frappe.dom.freeze(__("Loading..."));
	frappe
		.require(["stockawesome.bundle.css", "stockawesome.bundle.js"])
		.then(() => {
			wrapper.stock = new frappe.StockAwesome(wrapper);
			wrapper.stock.show();
		})
		.catch((e) => {
			console.error(e);
			frappe.msgprint(__("Could not load StockAwesome. Run bench build --app stockawesome and reload."));
		})
		.finally(() => frappe.dom.unfreeze());
};

frappe.pages["stock-awesome"].on_page_show = function (wrapper) {
	wrapper.stock && wrapper.stock.show();
};
