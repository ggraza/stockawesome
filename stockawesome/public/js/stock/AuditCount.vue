<template>
	<div class="sa-count">
		<div class="sa-card sa-scanbar">
			<ItemInput ref="box" places keep :profile="boot.profile.name" :warehouse="audit.warehouse" :placeholder="here === null ? __('Scan a bin') : __('Scan an item, or the next bin')" @pick="item" @place="open" />
			<label class="tick"><input v-model="ask_qty" type="checkbox" @change="remember('ask_qty', ask_qty)" />{{ __("Ask quantity") }}</label>
			<span v-if="queue.length" class="sa-chip" :class="offline ? 'red' : 'orange'">{{ offline ? __("No connection. {0} counts wait on this device", [queue.length]) : __("Saving {0}", [queue.length]) }}</span>
		</div>

		<div v-if="here !== null" class="sa-card sa-binbox">
			<div class="sa-docline"><h3>{{ here || __("Without bin") }}</h3><span v-if="b && b.done" class="sa-chip green">{{ __("Done by {0}", [b.done_by]) }}</span><span class="sa-grow" />
				<template v-if="here && b"><button v-if="!b.done" class="sa-btn success" :disabled="busy || queue.length > 0" @click="done(0)"><Icon name="check" />{{ __("Bin done") }}</button><button v-else class="sa-btn" :disabled="busy" @click="done(1)">{{ __("Not done yet") }}</button></template>
				<button v-if="next" class="sa-btn" @click="open(next.name)">{{ __("Next") }}: {{ next.name }}</button></div>
			<div class="sa-scroll"><table class="sa-plain">
				<thead><tr><th>{{ __("Item") }}</th><th class="r">{{ __("Counted") }}</th><th v-if="audit.sees && audit.ledger && here" class="r">{{ __("System") }}</th><th class="hide-s">{{ __("Counted By") }}</th></tr></thead>
				<tbody v-if="b"><tr v-for="r in b.rows" :key="r.item_code + r.lot" :class="{ on: last === r.item_code + r.lot }" tabindex="0" @click="change(r)" @keydown.enter="change(r)"><td>{{ r.item_name }} <span v-if="here && !r.expected" class="sa-chip blue">{{ __("Not expected here") }}</span><small class="block">{{ r.item_code }}<template v-if="r.lot"> · {{ r.lot }}</template></small></td><td class="r"><b v-if="r.counted !== null">{{ qty(r.counted) }}</b><span v-else class="sa-chip">{{ __("Open") }}</span></td><td v-if="audit.sees && audit.ledger && here" class="r">{{ qty(r.system) }}</td><td class="hide-s">{{ r.by }}</td></tr>
					<tr v-if="!b.rows.length"><td class="none" colspan="4">{{ here ? __("Nothing is expected in this bin. Scan what is there, or press Bin done.") : __("Scan items that lie in no bin.") }}</td></tr></tbody>
			</table></div>
		</div>

		<div class="sa-card">
			<div class="sa-inline"><small>{{ __("Bins of this audit. Any other bin can be scanned too.") }}</small><button v-if="!audit.scope" class="sa-btn small" @click="open('')">{{ __("Count without bin") }}</button></div>
			<div class="sa-bins"><button v-for="x in audit.bins" :key="x.name" :class="{ done: x.done, some: !x.done && x.counted, on: x.name === here }" :title="x.by ? __('Done by {0}', [x.by]) : ''" @click="open(x.name)"><b>{{ x.name }}</b><small>{{ x.counted }} / {{ x.items }}</small></button></div>
			<p v-if="!audit.bins.length" class="sa-note">{{ __("No stock is assigned to a bin here. Scan a bin and count what is in it.") }}</p>
		</div>

		<Modal v-if="q" solid :title="q.item.item_name" :width="440" @close="shut">
			<form @submit.prevent="save('add')">
				<p class="sa-note">{{ q.item.item_code }} · {{ here || __("Without bin") }}</p>
				<label v-if="q.need_batch" class="sa-field"><span>{{ __("Batch") }} <em>*</em></span><input v-model="q.lot" class="sa-input big" list="sa-batches" :data-autofocus="true" /><datalist id="sa-batches"><option v-for="x in q.batches" :key="x" :value="x" /></datalist></label>
				<p v-else-if="q.lot" class="sa-note"><b>{{ q.lot }}</b></p>
				<label class="sa-field"><span>{{ q.factor !== 1 ? `${q.uom} (${qty(q.factor)} ${q.item.stock_uom})` : `${__("Quantity")} (${q.item.stock_uom})` }}</span><input ref="num" v-model="q.qty" type="number" min="0" step="any" inputmode="decimal" class="sa-input big" :data-autofocus="q.need_batch ? undefined : true" /></label>
				<p v-if="q.counted !== null" class="sa-note">{{ __("Counted so far: {0}. Add puts more on top, Replace starts again.", [qty(q.counted)]) }}</p>
				<button type="submit" hidden />
			</form>
			<template #footer><button class="sa-btn" @click="shut">{{ __("Cancel") }}</button><button v-if="q.counted !== null" class="sa-btn" :disabled="!valid" @click="save('set')">{{ __("Replace") }}</button><button class="sa-btn success" :disabled="!valid" @click="save('add')">{{ q.counted !== null ? __("Add") : __("Save") }}</button></template>
		</Modal>
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import ItemInput from "./ItemInput.vue";
import Modal from "./Modal.vue";
import { use_queue } from "./queue.js";
import { alert, call, confirm, qty, remember } from "./utils.js";
const props = defineProps({ boot: Object, audit: Object, active: Boolean });
const emit = defineEmits(["changed"]);
const at = { profile: props.boot.profile.name, name: props.audit.name };
const here = ref(null); // the open bin; "" = without bin
const b = shallowRef(null);
const box = ref(null);
const busy = ref(false);
const last = ref("");
const ask_qty = ref(remember("ask_qty") ?? true);
const next = computed(() => {
	const list = props.audit.bins;
	const i = list.findIndex((x) => x.name === here.value);
	return [...list.slice(i + 1), ...list.slice(0, Math.max(i, 0))].find((x) => !x.done);
});
const focus = () => nextTick(() => props.active && box.value && !q.value && box.value.focus());
watch(() => props.active, (on) => on && focus());
nextTick(focus);

async function open(location) {
	here.value = location;
	b.value = null;
	last.value = "";
	focus();
	const r = await call("audit.open_bin", { ...at, location });
	if (here.value === r.location) b.value = r;
}
async function done(undo) {
	const open = undo ? 0 : b.value.rows.filter((r) => r.counted === null).length;
	if (open && !(await confirm(__("{0} items of this bin were not counted. Count them as 0?", [open])))) return focus();
	busy.value = true;
	try {
		b.value = await call("audit.bin_done", { ...at, location: here.value, undo }, { post: true });
		if (!undo) alert(__("{0} is done", [here.value]));
		emit("changed");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
		focus();
	}
}

// ------------------------------------------------------------- one count
const q = ref(null);
const num = ref(null);
const valid = computed(() => q.value && q.value.qty !== "" && Number(q.value.qty) >= 0 && (!q.value.need_batch || (q.value.lot || "").trim()));
const row_of = (code, lot) => b.value && b.value.rows.find((r) => r.item_code === code && r.lot === (lot || ""));
async function item(o) {
	if (!o) return;
	if (here.value === null) {
		if (props.audit.bins.length || props.audit.scope) return alert(__("Scan the bin first"), "orange");
		here.value = "";
	}
	// found by name: ask the server for batch and serial
	const i = o.kind ? o : { ...o, factor: 1 };
	const kind = await lot_type(i.item_code);
	if (kind === "Serial No" && !i.lot) return alert(__("Scan the serial number of {0}", [frappe.utils.escape_html(i.item_name)]), "orange");
	if (kind === "Serial No") return send({ item_code: i.item_code, lot: i.lot, qty: 1, mode: "set" });
	const need_batch = kind === "Batch" && !i.lot;
	if (!ask_qty.value && !need_batch) return send({ item_code: i.item_code, lot: i.lot || "", qty: i.factor || 1, mode: "add" });
	const row = need_batch ? null : row_of(i.item_code, i.lot);
	q.value = { item: i, lot: i.lot || "", need_batch, batches: [], factor: i.factor || 1, uom: i.uom, qty: "", counted: row ? row.counted : null };
	if (need_batch) q.value.batches = await call("audit.batches", { ...at, item_code: i.item_code });
}
function change(r) {
	if (r.lot_type === "Serial No") {
		if (r.counted) return send({ item_code: r.item_code, lot: r.lot, qty: 0, mode: "set" });
		return send({ item_code: r.item_code, lot: r.lot, qty: 1, mode: "set" });
	}
	q.value = { item: r, lot: r.lot, need_batch: false, batches: [], factor: 1, uom: r.stock_uom, qty: "", counted: r.counted };
}
const types = {};
async function lot_type(code) {
	if (!(code in types)) types[code] = await call("audit.lot_type", { ...at, item_code: code });
	return types[code];
}
function shut() {
	q.value = null;
	focus();
}
function save(mode) {
	if (!valid.value) return;
	const x = q.value;
	send({ item_code: x.item.item_code, lot: (x.lot || "").trim(), qty: Number(x.qty) * x.factor, mode });
	shut();
}

// ------------------------------------------------------------- saving
const { queue, offline, add } = use_queue({
	name: () => props.audit.name,
	together: (a, b) => a.location === b.location,
	save: (entries) => call("audit.count", { ...at, entries: JSON.stringify(entries) }, { post: true }),
	saved(r) {
		if (r && r.location === here.value) b.value = r;
		emit("changed");
	},
});
function send(entry) {
	last.value = entry.item_code + (entry.lot || "");
	add({ ...entry, location: here.value });
}
defineExpose({ open, waiting: () => queue.value.length > 0, reload: () => here.value !== null && open(here.value) });
</script>
