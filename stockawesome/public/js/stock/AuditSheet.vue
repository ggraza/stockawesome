<template>
	<div>
		<details class="sa-card sa-sheethead" :open="fresh || !small">
				<summary>{{ [warehouse, __(fresh ? n.purpose : audit.purpose)].filter(Boolean).join(" · ") }}</summary>
			<div class="sa-fields">
				<template v-if="fresh"><PlaceBar :boot="boot" /></template>
				<template v-else><label><span>{{ __("Company") }}</span><input class="sa-input" disabled :value="audit.company" /></label><label><span>{{ __("Warehouse") }}</span><input class="sa-input" disabled :value="audit.warehouse" /></label></template>
				<label><span>{{ __("Purpose") }}</span><select v-if="fresh" v-model="n.purpose" class="sa-input"><option value="Stock Reconciliation">{{ __("Stock Reconciliation") }}</option><option value="Surprise Audit">{{ __("Surprise Audit") }}</option></select><input v-else class="sa-input" disabled :value="__(audit.purpose)" /></label>
				<label><span>{{ __("Date") }}</span><input class="sa-input" disabled :value="day(audit.posting_date || frappe.datetime.get_today())" /></label>
				<label><span>{{ __("Remarks") }}</span><input v-model="n.remarks" class="sa-input" maxlength="140" :disabled="!may_edit" @change="head({ remarks: n.remarks })" /></label>
				<label class="sa-toggle"><span>{{ __("Blind Count") }}</span><input type="checkbox" role="switch" :checked="n.blind" :disabled="!may_edit" :title="__('Counters do not see the system quantity')" @change="n.blind = $event.target.checked; head({ blind: n.blind ? 1 : 0 })" /></label>
			</div>
		</details>

		<template v-if="editable">
			<details class="sa-card sa-addbox" :open="add_open" @toggle="remember('sheet_add', $event.target.open)">
				<summary>{{ __("Add many items") }} <small>{{ __("by Item Group, Supplier or Storage Location") }}</small></summary>
				<div class="row">
					<label><span>{{ __("Item Group") }}</span><Lookup doctype="Item Group" :model-value="f.item_group" @pick="(v) => (f.item_group = v || '')" /></label>
					<label><span>{{ __("Supplier") }}</span><Lookup doctype="Supplier" :model-value="f.supplier" @pick="(v) => (f.supplier = v || '')" /></label>
					<label><span>{{ __("Storage Location") }}</span><Lookup doctype="Storage Location" :warehouse="warehouse" :model-value="f.location" @pick="(v) => (f.location = v || '')" /></label>
					<label class="tick"><input v-model="f.with_stock" type="checkbox" />{{ __("Only with stock") }}</label>
					<button class="sa-btn primary" :disabled="busy || !(f.item_group || f.supplier || f.location)" @click="add_items"><Icon name="plus" />{{ __("Add Items") }}</button>
				</div>
			</details>
			<div class="sa-card sa-scanbar">
				<ItemInput ref="box" places keep :profile="profile" :warehouse="warehouse" :placeholder="__('Scan or search an item, or scan a bin to count in it')" @pick="item" @place="open" />
				<label class="tick"><input v-model="ask_qty" type="checkbox" @change="remember('ask_qty', ask_qty)" />{{ __("Ask quantity") }}</label>
				<span v-if="here" class="sa-chip blue herebin">{{ __("Counting in {0}", [here]) }}<button :title="__('Leave this bin')" @click="here = null; focus()"><Icon name="close" /></button></span>
				<span v-if="queue.length" class="sa-chip" :class="offline ? 'red' : 'orange'">{{ offline ? __("No connection. {0} counts wait on this device", [queue.length]) : __("Saving {0}", [queue.length]) }}</span>
			</div>
		</template>

		<div class="sa-card">
			<div class="sa-gridbar">
				<div class="sa-seg"><button v-for="s in SHOW" :key="s[0]" :class="{ on: show === s[0] }" :aria-pressed="show === s[0]" @click="show = s[0]; limit = STEP">{{ __(s[1]) }} <small>{{ s[2](rows) }}</small></button></div>
				<input v-model="find" class="sa-input filter" :placeholder="__('Filter the table')" :aria-label="__('Filter the table')" @input="limit = STEP" />
				<span class="sa-grow" />
				<button class="sa-iconbtn" :title="__('Columns')" @click="choosing = true"><Icon name="columns" /></button>
			</div>
			<div ref="grid" class="sa-gridbox sheet" @keydown.enter="next_line">
				<table class="sa-grid" :style="{ width: cols.total + ROW + (editable ? ACT : 0) + 'px' }">
					<colgroup><col :style="{ width: ROW + 'px' }" /><col v-for="c in cols.columns" :key="c.f" :style="{ width: cols.width(c) + 'px' }" /><col v-if="editable" :style="{ width: ACT + 'px' }" /></colgroup>
					<thead><tr><th class="sr">{{ small ? "#" : __("Row") }}</th>
						<th v-for="c in cols.columns" :key="c.f" :class="cols.head_class(c)" draggable="true" @dragstart="cols.drag($event, c)" @dragend="cols.drag_end()" @dragover="cols.drag_over($event, c)" @drop.prevent="cols.drop(c)">{{ __(c.label) }}<i class="grip" draggable="true" @dragstart.prevent.stop @mousedown.prevent="cols.resize($event, c)" /></th>
						<th v-if="editable" class="act">{{ small ? "" : __("Action") }}</th></tr></thead>
					<tbody>
						<tr v-for="r in view" :key="r.key" :data-key="r.key" :class="{ last: r.key === last, auto: r.auto, wait: r.qty === null }">
							<td class="sr">{{ r.no || "" }}</td>
							<td v-for="c in cols.columns" :key="c.f" :class="cell(c, r)">
								<input v-if="c.f === 'qty' && editable && !r.auto" type="text" inputmode="decimal" data-qty :value="r.qty === null ? '' : qty(r.qty)" :placeholder="__('Open')" :aria-label="__('Physical Qty') + ' ' + r.item_name" @focus="$event.target.select()" @change="typed(r, $event)" />
								<button v-else-if="c.place && editable && !r.auto" class="link" :title="__('Change the location')" @click="move = { row: r, to: r.location }">{{ text(c, r) || (c.f === "location" ? __("In no bin") : "") }}</button>
								<button v-else-if="c.f === 'item_name' && editable && !r.auto" class="link" :title="__('Add quantity')" @click="row_dialog(r)">{{ r.item_name }}</button>
								<span v-else :title="text(c, r)">{{ text(c, r) }}</span>
							</td>
							<td v-if="editable" class="act"><button v-if="!r.auto" class="del" :title="__('Remove row')" @click="remove(r)"><Icon name="trash" /></button></td>
						</tr>
						<tr v-if="!view.length"><td class="none" :colspan="cols.columns.length + 2">{{ !loaded ? __("Loading...") : rows.length ? __("No row matches") : editable ? __("Scan the first item, or add many items at once.") : __("No items") }}</td></tr>
					</tbody>
					<tfoot><tr><td class="sr" /><td v-for="c in cols.columns" :key="c.f" class="r">{{ c.sum ? sum(c) : "" }}</td><td v-if="editable" class="act" /></tr></tfoot>
				</table>
			</div>
			<button v-if="hits.length > limit" class="sa-btn small more" @click="limit += STEP * 2">{{ __("Show more ({0} of {1})", [limit, hits.length]) }}</button>
		</div>

		<div v-if="elsewhere.length && editable" class="sa-card">
			<div class="sa-inline"><small>{{ __("ERPNext has more stock of these items in places that are not in the table. It stays as it is. Add it, if it has to be counted too.") }}</small><button class="sa-btn small" :disabled="busy" @click="add_rows(elsewhere)">{{ __("Add all ({0})", [elsewhere.length]) }}</button></div>
			<div class="sa-scroll"><table class="sa-plain still"><thead><tr><th>{{ __("Item") }}</th><th>{{ __("Location") }}</th><th class="r">{{ __("System Qty") }}</th><th /></tr></thead>
				<tbody><tr v-for="r in elsewhere.slice(0, 20)" :key="r.item_code + r.lot + r.location"><td>{{ r.item_name }}<small class="block">{{ r.item_code }}<template v-if="r.lot"> · {{ r.lot }}</template></small></td><td class="code">{{ r.location || __("In no bin") }}</td><td class="r">{{ r.system === null ? "" : qty(r.system) }}<small v-if="r.found" class="block">{{ __("{0} of it found in the bins", [qty(r.found)]) }}</small></td><td class="r"><button class="sa-btn small" :disabled="busy" @click="add_rows([r])">{{ __("Add") }}</button></td></tr></tbody></table></div>
		</div>

		<ScanDialog v-if="q" :ask="q" :places="places" :count="count_of" @save="set" @close="shut" />
		<ColumnsDialog v-if="choosing" :cols="cols" @close="choosing = false" />
		<Modal v-if="move" solid :title="__('Change the location')" :width="440" @close="move = null">
			<p class="sa-note">{{ __("Row {0}", [move.row.no]) }} · {{ move.row.item_name }}</p>
			<div class="sa-field"><span>{{ __("Storage Location") }}</span><LocationInput v-model="move.to" :places="places" :placeholder="__('In no bin')" @enter="relocate" /></div>
			<template #footer><button class="sa-btn" @click="move = null">{{ __("Cancel") }}</button><button v-if="move.row.location" class="sa-btn" @click="move.to = ''; relocate()">{{ __("In no bin") }}</button><button class="sa-btn success" :disabled="busy || !move.to || move.to === move.row.location" @click="relocate">{{ __("Save") }}</button></template>
		</Modal>
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from "vue";
import ColumnsDialog from "./ColumnsDialog.vue";
import Icon from "./Icon.vue";
import ItemInput from "./ItemInput.vue";
import LocationInput from "./LocationInput.vue";
import Lookup from "./Lookup.vue";
import Modal from "./Modal.vue";
import PlaceBar from "./PlaceBar.vue";
import ScanDialog from "./ScanDialog.vue";
import { use_columns } from "./columns.js";
import { use_queue } from "./queue.js";
import { alert, call, confirm, day, finder, money, qty, remember, use_place, when } from "./utils.js";
const props = defineProps({ boot: Object, audit: Object, active: Boolean });
const emit = defineEmits(["changed", "born"]);
const frappe = window.frappe;
const profile = props.boot.profile.name;
const can = props.boot.can;
const { place } = use_place(props.boot);
const name = ref(props.audit.name);
const fresh = computed(() => !name.value);
const warehouse = computed(() => (fresh.value ? place.warehouse : props.audit.warehouse));
const counting = computed(() => fresh.value || props.audit.status === "Counting");
const editable = computed(() => counting.value && can["Count Stock"]);
const may_edit = computed(() => counting.value && can["Start and Submit Audits"]);
const n = reactive({ purpose: "Stock Reconciliation", blind: fresh.value ? !!props.boot.profile.blind_count : !!props.audit.blind, remarks: props.audit.remarks || "" });
const at = () => ({ profile, name: name.value });
const busy = ref(false);

// ------------------------------------------------------------- the audit begins with its first row
let making = null;
function ensure() {
	if (name.value) return Promise.resolve();
	if (!warehouse.value) return Promise.reject(alert(__("Choose a warehouse"), "orange"));
	making = making || call("sheet.start", { profile, warehouse: warehouse.value, purpose: n.purpose, blind: n.blind ? 1 : 0, remarks: n.remarks }, { post: true }).then((r) => {
		name.value = r;
		emit("born", r);
	}).finally(() => (making = null));
	return making;
}
const head = (values) => fresh.value || call("sheet.save_head", { ...at(), ...values }, { post: true }).then(() => (emit("changed"), load())).catch(() => {});
async function run(fn) {
	if (busy.value) return;
	busy.value = true;
	try {
		await fn();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
const post = async (method, args) => take(await call(`sheet.${method}`, { ...at(), ...args }, { post: true, freeze: true }));

// ------------------------------------------------------------- the rows
const key_of = (r) => [r.item_code, r.lot || "", r.location || ""].join("|");
const rows = shallowRef([]);
const elsewhere = shallowRef([]);
const loaded = ref(fresh.value);
const last = ref("");
function take(r) {
	const add = r.rows.map((x) => ({ ...x, key: key_of(x) }));
	const merge = (old, more) => (r.items ? [...old.filter((x) => !r.items.includes(x.item_code)), ...more] : more);
	rows.value = merge(rows.value, add).sort((a, b) => (a.no || 1e9) - (b.no || 1e9));
	elsewhere.value = merge(elsewhere.value, r.elsewhere);
	loaded.value = true;
	return r;
}
let saves = 0;
async function load() {
	if (!name.value) return;
	const before = saves;
	const r = await call("sheet.table", at());
	// a scan was saved meanwhile: that answer is newer
	if (before === saves) take(r);
}
load();
// others are counting too
const timer = setInterval(() => counting.value && name.value && !document.hidden && props.active && !queue.value.length && !(document.activeElement && document.activeElement.dataset.qty !== undefined) && load().catch(() => {}), 15000);
onBeforeUnmount(() => clearInterval(timer));
watch(() => props.audit.status, () => load());

const { queue, offline, add, waiting } = use_queue({
	name: () => name.value,
	save: (entries) => call("sheet.put", { ...at(), entries: JSON.stringify(entries) }, { post: true }),
	saved(r) {
		saves++;
		take(r);
		emit("changed");
		nextTick(show_last);
	},
});
// {row, qty, no}: the row in the table, with what is still being saved
function count_of(item_code, lot, location) {
	const key = [item_code, lot || "", location || ""].join("|");
	const row = rows.value.find((r) => r.key === key && !r.auto);
	let sum = row ? row.qty : null;
	for (const e of queue.value) if (key_of(e) === key) sum = e.mode === "set" ? e.qty : (sum || 0) + e.qty;
	return { row, qty: sum, no: row ? row.no : rows.value.reduce((m, r) => Math.max(m, r.no || 0), 0) + 1 };
}
function show_last() {
	const i = hits.value.findIndex((r) => r.key === last.value);
	if (i < 0) return;
	if (i >= limit.value) limit.value = i + 20;
	nextTick(() => {
		const tr = grid.value && [...grid.value.querySelectorAll("tr[data-key]")].find((x) => x.dataset.key === last.value);
		if (tr) grid.value.scrollTop = tr.offsetTop - grid.value.clientHeight / 2;
	});
}

// ------------------------------------------------------------- scanning
const box = ref(null);
const here = ref(null); // the bin that was scanned: everything goes there until another one is scanned
const q = shallowRef(null);
const ask_qty = ref(remember("ask_qty") ?? true);
const places = shallowRef([]);
const focus = () => nextTick(() => props.active && box.value && !q.value && box.value.focus());
watch(() => props.active, (on) => on && focus());
nextTick(focus);
watch(warehouse, async (w) => (places.value = w && editable.value ? await call("mapping.places", { profile, warehouse: w }) : []), { immediate: true });
function open(location) {
	const p = places.value.find((x) => x.name === location);
	if (!p || p.group) return alert(__("{0} is not a bin you can use here", [frappe.utils.escape_html(location)]), "orange");
	here.value = location;
	alert(__("Counting in {0}", [location]), "blue");
	focus();
}
async function item(o) {
	if (!o || q.value) return;
	try {
		await ensure();
	} catch (e) {
		return;
	}
	const l = await call("sheet.look", { ...at(), item_code: o.item_code, lot: o.lot || "" });
	const location = here.value !== null ? here.value : l.location;
	const factor = Number(o.factor) || 1;
	if (l.lot_type === "Serial No") {
		if (!o.lot) return alert(__("Scan the serial number of {0}", [frappe.utils.escape_html(o.item_name)]), "orange");
		return set({ item_code: o.item_code, lot: o.lot, location, qty: 1, mode: "set" });
	}
	const need_batch = l.lot_type === "Batch" && !o.lot;
	if (!ask_qty.value && !need_batch) return set({ item_code: o.item_code, lot: o.lot || "", location, qty: factor, mode: "add" });
	q.value = { item: o, code: o.scanned, lot: o.lot || "", location, factor, uom: o.uom || o.stock_uom, need_batch, batches: l.batches, bins: l.bins };
}
async function row_dialog(r) {
	if (r.lot_type === "Serial No") return set({ ...pick(r), qty: r.qty ? 0 : 1, mode: "set" });
	const l = await call("sheet.look", { ...at(), item_code: r.item_code, lot: r.lot });
	q.value = { item: r, code: r.barcode, lot: r.lot, location: r.location, factor: 1, uom: r.stock_uom, need_batch: false, batches: [], bins: l.bins };
}
const pick = (r) => ({ item_code: r.item_code, lot: r.lot || "", location: r.location || "" });
function set(entry) {
	last.value = key_of(entry);
	add(entry);
	shut();
}
function shut() {
	q.value = null;
	focus();
}
function typed(r, e) {
	const v = Number(e.target.value.trim().replace(/,/g, ""));
	if (e.target.value.trim() === "" || !(v >= 0) || (r.lot_type === "Serial No" && v > 1)) return (e.target.value = r.qty === null ? "" : qty(r.qty));
	if (v === r.qty) return;
	last.value = "";
	add({ ...pick(r), qty: v, mode: "set" });
}
function next_line(e) {
	if (e.target.dataset.qty === undefined) return;
	e.preventDefault();
	const all = [...grid.value.querySelectorAll("[data-qty]")];
	const next = all[all.indexOf(e.target) + 1];
	next ? next.focus() : box.value.focus();
}

// ------------------------------------------------------------- many rows, and changes to one
const f = reactive({ item_group: "", supplier: "", location: "", with_stock: true });
const small = window.innerWidth <= 700;
const add_open = remember("sheet_add") ?? !small;
const add_items = () =>
	run(async () => {
		await ensure();
		const r = await post("add_items", { ...f, with_stock: f.with_stock ? 1 : 0 });
		alert(r.added ? __("{0} rows added", [r.added]) : __("Nothing to add"), r.added ? "green" : "orange");
		if (r.busy) alert(__("{0} rows were left out, another open audit counts them.", [r.busy]), "orange");
		emit("changed");
		focus();
	});
const add_rows = (list) => run(async () => (await post("add_rows", { rows: JSON.stringify(list.map(pick)) }), emit("changed")));
const remove = (r) =>
	run(async () => {
		if (r.qty !== null && !(await confirm(__("Remove row {0}, {1}? What was counted is removed too.", [r.no, frappe.utils.escape_html(r.item_name)])))) return;
		await post("remove", { rows: JSON.stringify([pick(r)]) });
		emit("changed");
	});
const move = ref(null);
const relocate = () =>
	run(async () => {
		const { row, to } = move.value;
		await post("relocate", { row: JSON.stringify(pick(row)), location: to || "" });
		last.value = key_of({ ...row, location: to });
		move.value = null;
	});

// ------------------------------------------------------------- the table on the screen
const COLUMNS = [
	{ f: "barcode", label: "Barcode", w: 108 }, { f: "item_code", label: "Item Code", w: 92 }, { f: "item_name", label: "Item Name", w: 184, always: true },
	{ f: "item_group", label: "Item Group", w: 120, off: true }, { f: "brand", label: "Brand", w: 100, off: true }, { f: "supplier", label: "Supplier", w: 140, off: true },
	{ f: "building", label: "Building", w: 90, place: true }, { f: "floor", label: "Floor", w: 98, place: true }, { f: "slot", label: "Slot", w: 46, place: true }, { f: "bin", label: "Bin", w: 46, place: true }, { f: "type", label: "Type", w: 62 },
	{ f: "location", label: "Storage Location", w: 130, place: true, off: true }, { f: "lot", label: "Batch or Serial No", w: 110 },
	{ f: "qty", label: "Physical Qty", w: 82, num: qty, sum: true, always: true }, { f: "stock_uom", label: "UOM", w: 50 }, { f: "system", label: "System Qty", w: 76, num: qty, sum: true, sees: true }, { f: "diff", label: "Difference", w: 82, num: qty, sum: true, sees: true },
	{ f: "rate", label: "Rate", w: 82, num: money, money: true }, { f: "amount", label: "Amount", w: 96, num: money, sum: true, money: true }, { f: "valuation_rate", label: "Valuation Rate", w: 90, num: money, money: true, off: true }, { f: "value", label: "Value Difference", w: 100, num: money, sum: true, money: true, sees: true },
	{ f: "by", label: "Counted By", w: 120 }, { f: "on", label: "Counted On", w: 140, off: true }, { f: "note", label: "Note", w: 170 },
];
// on a phone: what is needed while counting first, the rest by scrolling
const PHONE = { item_name: 98, qty: 56, location: 117 };
const defs = small ? [...Object.keys(PHONE).map((f) => ({ ...COLUMNS.find((c) => c.f === f), w: PHONE[f], off: false })), ...COLUMNS.filter((c) => !PHONE[c.f])] : COLUMNS;
const ROW = small ? 30 : 52, ACT = small ? 34 : 46;
const grid = ref(null);
const choosing = ref(false);
const lots = computed(() => rows.value.some((r) => r.lot));
const cols = use_columns({ table: small ? "sheet_phone" : "sheet", defs, box: grid, may_show: (c) => (!c.money || can["See Stock Value"]) && (!c.sees || fresh.value || props.audit.sees) && (c.f !== "lot" || lots.value) });
const text = (c, r) => (c.f === "building" && !r.location ? __("In no bin") : c.f === "on" ? when(r.on) : c.num ? (r[c.f] === null || r[c.f] === undefined ? "" : (c.f === "diff" && r.diff > 0 ? "+" : "") + c.num(r[c.f])) : r[c.f] || "");
const cell = (c, r) => ({ r: !!c.num, ro: !(editable.value && !r.auto && (c.f === "qty" || c.place || c.f === "item_name")), strong: c.f === "qty", neg: ["diff", "value"].includes(c.f) && r[c.f] < 0, pos: ["diff", "value"].includes(c.f) && r[c.f] > 0 });
const STEP = 150;
const limit = ref(STEP);
const find = ref("");
const show = ref("");
const real = (r) => !r.auto;
const SHOW = [["", "All", (l) => l.filter(real).length], ["open", "Not Counted", (l) => l.filter((r) => real(r) && r.qty === null).length], ["done", "Counted", (l) => l.filter((r) => real(r) && r.qty !== null).length], ...(props.audit.sees || fresh.value ? [["diff", "Differences", (l) => l.filter((r) => r.diff).length]] : [])];
const hits = computed(() => {
	const fits = finder(find.value);
	return rows.value.filter((r) => (show.value === "" || (show.value === "open" ? real(r) && r.qty === null : show.value === "done" ? real(r) && r.qty !== null : !!r.diff)) && fits(r.item_code, r.item_name, r.barcode, r.item_group, r.brand, r.supplier, r.lot, r.location, r.building, r.floor, r.slot, r.bin, r.type, r.by, r.note));
});
const view = computed(() => hits.value.slice(0, limit.value));
const sum = (c) => c.num(hits.value.reduce((t, r) => t + (Number(r[c.f]) || 0), 0));
defineExpose({ open, waiting: () => waiting.value, reload: load });
</script>
