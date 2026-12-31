import { reactive, shallowReactive } from "vue";

export function call(method, args, opts = {}) {
	return Promise.resolve(
		frappe.call({ method: `stockawesome.${method}`, args, type: opts.post ? "POST" : "GET", freeze: !!opts.freeze, freeze_message: opts.freeze_message })
	).then((r) => r.message);
}
// buttons the user switched off under My Settings; App.vue fills this in
export const hidden = shallowReactive(new Set());

// what the Stock Profile allows on every screen; App.vue fills this in
export const switches = reactive({ camera: false, profile: "" });

// The search of the whole app: every word must be in one of the texts, in any order and as any part of it
export function finder(typed) {
	const words = String(typed || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
	return (...texts) => {
		const text = texts.filter(Boolean).join(" ").toLowerCase();
		return words.every((w) => text.includes(w));
	};
}

export function alert(message, indicator = "green") {
	frappe.show_alert({ message, indicator }, 5);
}
export function confirm(message) {
	return new Promise((resolve) => frappe.confirm(message, () => resolve(true), () => resolve(false)));
}
export function remember(key, value) {
	try {
		const id = `stockawesome:${frappe.session.user}:${key}`;
		if (value === undefined) return JSON.parse(localStorage.getItem(id));
		localStorage.setItem(id, JSON.stringify(value));
	} catch (e) {
		// private window: the choice lasts until reload
	}
	return null;
}
export const open_desk = (doctype, name) =>
	window.open(name ? frappe.utils.get_form_link(doctype, name) : `/desk/${frappe.router.slug(doctype)}`, "_blank");

export const LEVELS = ["Building", "Floor", "Slot", "Bin"];
export const STATUS_COLOR = { Active: "green", Blocked: "red", Quarantine: "orange" };

// the same rule as series.py: the code of a floor or slot is the first part of the series
export function location_id(pattern, codes) {
	const tokens = LEVELS.map((l) => `{${l.toLowerCase()}}`);
	let out = pattern;
	if (codes.length < 4) {
		const token = tokens[codes.length - 1];
		out = pattern.slice(0, pattern.indexOf(token) + token.length);
	}
	codes.forEach((c, i) => (out = out.replace(tokens[i], () => c)));
	return out;
}
export const clean = (code) => String(code || "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 20);
// Main Store -> MS, Ground Floor -> GF, Store -> STO
export function short_code(name) {
	const words = String(name || "").toUpperCase().split(/[^A-Z0-9]+/).filter(Boolean);
	return (words.length > 1 ? words.map((w) => w[0]).join("") : (words[0] || "").slice(0, 3)).slice(0, 6);
}

// a quantity without trailing zeros
export function qty(v) {
	const n = Number(v) || 0;
	const decimals = Math.min((String(+n.toFixed(4)).split(".")[1] || "").length, 4);
	return format_number(n, null, decimals);
}
export const when = (v) => (v ? frappe.datetime.str_to_user(String(v).slice(0, 19)) : "");
export const doc_link = (doctype, name) => frappe.utils.get_form_link(doctype, name);

// the company and warehouse chosen last, the same on all screens
const place = reactive({ profile: "", company: "", warehouse: "" });
export function use_place(boot) {
	const p = boot.profile;
	if (place.profile !== p.name) {
		const kept = remember(`place:${p.name}`) || {};
		const company = boot.companies.find((c) => c.name === kept.company) || boot.companies.find((c) => c.name === p.company) || boot.companies[0];
		Object.assign(place, { profile: p.name, company: company.name, warehouse: company.warehouses.includes(kept.warehouse) ? kept.warehouse : company.default_warehouse || "" });
	}
	const of = (name) => boot.companies.find((c) => c.name === name) || { warehouses: [] };
	const keep = () => remember(`place:${p.name}`, { company: place.company, warehouse: place.warehouse });
	return {
		place,
		warehouses: () => of(place.company).warehouses,
		set_company(name) {
			Object.assign(place, { company: name, warehouse: of(name).default_warehouse || "" });
			keep();
		},
		set_warehouse(name) {
			place.warehouse = name;
			keep();
		},
	};
}

export const day = (v) => (v ? frappe.datetime.str_to_user(String(v).slice(0, 10)) : "");
export const money = (v) => format_number(Number(v) || 0, null, 2);
export const AUDIT_COLOR = { Counting: "blue", "To Reconcile": "orange", "Reconciliation Draft": "orange", Reconciled: "green", Completed: "green", Cancelled: "red", Submitted: "blue" };
