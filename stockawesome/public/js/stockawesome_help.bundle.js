// Fills the Help tab on the forms of StockAwesome. The texts are in help.py
const texts = {};
$(document).on("form-refresh", async (e, frm) => {
	const field = frm && frm.fields_dict && frm.fields_dict.sa_help;
	if (!field || field.sa_filled) return;
	field.sa_filled = true;
	texts[frm.doctype] = texts[frm.doctype] || frappe.call({ method: "stockawesome.help.get", args: { doctype: frm.doctype }, type: "GET" }).then((r) => r.message || "");
	try {
		field.$wrapper.html(await texts[frm.doctype]);
	} catch (err) {
		delete texts[frm.doctype];
		field.sa_filled = false;
	}
});
