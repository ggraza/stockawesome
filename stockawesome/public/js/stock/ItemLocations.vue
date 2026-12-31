<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky">
			<h2>{{ __("Item Locations") }} <small v-if="d">{{ total }}</small></h2>
			<button v-if="can['Import Item Locations'] && place.warehouse" class="sa-btn" @click="importing = true"><Icon name="up" />{{ __("Import") }}</button>
			<button v-if="place.warehouse && d && d.rows.length" class="sa-btn" @click="save_file"><Icon name="download" />{{ __("Export") }}</button>
			<div class="sa-search"><Icon name="search" /><input v-model="q" type="search" :placeholder="__('Any words: item, barcode, group, bin')" :aria-label="__('Search')" /></div>
			<button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button>
		</div>
		<div class="sa-card sa-filters six">
			<PlaceBar :boot="boot" />
			<label><span>{{ __("Building") }}</span><Choose v-model="f.building" :all="__('All')" :options="buildings" :label="__('Building')" @change="f.floor = f.slot = ''" /></label>
			<label><span>{{ __("Floor") }}</span><Choose v-model="f.floor" :all="__('All')" :options="floors" :label="__('Floor')" @change="f.slot = ''" /></label>
			<label><span>{{ __("Slot") }}</span><Choose v-model="f.slot" :all="__('All')" :options="slots" :label="__('Slot')" /></label>
			<label><span>{{ __("Item Group") }}</span><Lookup doctype="Item Group" :model-value="f.item_group" @pick="(v) => (f.item_group = v || '')" /></label>
			<label><span>{{ __("Show") }}</span><select v-model="f.show" class="sa-input"><option v-for="s in SHOW" :key="s[0]" :value="s[0]">{{ __(s[1]) }}</option></select></label>
		</div>

		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2><p>{{ __("Item locations are kept per company and warehouse.") }}</p></div>
		<template v-else>
			<form v-if="can['Edit Item Locations']" class="sa-card sa-entry" @submit.prevent="add">
				<label class="grow"><span>{{ __("Item") }}</span><ItemInput ref="item_box" :profile="profile" :warehouse="place.warehouse" :item="n.item" @pick="picked" /></label>
				<label class="grow"><span>{{ n.all_bins ? __("Slot") : __("Location") }}</span><LocationInput ref="place_box" v-model="n.location" :places="choices" :slots="n.all_bins" @enter="min_box.focus()" /></label>
				<label class="num"><span>{{ __("Min Qty") }}</span><input ref="min_box" v-model="n.min_qty" type="number" min="0" step="any" class="sa-input" @keydown.enter.prevent="max_box.focus()" /></label>
				<label class="num"><span>{{ __("Max Qty") }}</span><input ref="max_box" v-model="n.max_qty" type="number" min="0" step="any" class="sa-input" /></label>
				<label class="tick"><input v-model="n.is_primary" type="checkbox" />{{ __("Primary") }}</label>
				<label v-if="boot.profile.allow_all_bins" class="tick" :title="__('One row for every bin of the slot')"><input v-model="n.all_bins" type="checkbox" @change="n.location = ''" />{{ __("All Bins") }}</label>
				<button class="sa-btn primary" :disabled="busy || !n.item || !n.location"><Icon name="plus" />{{ __("Add") }}</button>
				<small v-if="n.item" class="what">{{ n.item.item_name }}</small>
			</form>

			<div v-if="chosen.size" class="sa-card sa-bulk-bar">
				<b>{{ __("{0} selected", [chosen.size]) }}</b>
				<button class="sa-btn danger" @click="remove([...chosen])"><Icon name="trash" />{{ __("Remove") }}</button>
				<span class="sa-grow" /><button class="sa-btn" @click="chosen.clear()">{{ __("Clear") }}</button>
			</div>

			<div class="sa-card sa-listbox tree" :class="{ busy: loading }">
				<table class="sa-list">
					<thead><tr>
						<th v-if="edit && !without" class="tick"><input type="checkbox" :checked="all_on" :aria-label="__('Select all shown')" @change="tick_all" /></th>
						<th v-for="c in columns" :key="c.f" :class="c.cls"><button v-if="c.sort" class="sort can" @click="sort(c.f)">{{ __(c.label) }}<span v-if="order.f === c.f">{{ order.down ? " ↓" : " ↑" }}</span></button><template v-else>{{ __(c.label) }}</template></th>
						<th class="act">{{ __("Action") }}</th>
					</tr></thead>
					<tbody v-if="d">
						<tr v-for="r in d.rows" :key="r.name || r.item_code" :class="{ off: r.disabled }">
							<td v-if="edit && !without" class="tick"><input type="checkbox" :checked="chosen.has(r.name)" :aria-label="r.item_code" @change="$event.target.checked ? chosen.add(r.name) : chosen.delete(r.name)" /></td>
							<td><a href="#" @click.prevent="$emit('go', 'find', r.item_code)">{{ r.item_name }}</a><small class="block">{{ r.item_code }}<span v-if="r.barcode && r.barcode !== r.item_code" class="hide-s"> · {{ r.barcode }}</span></small></td>
							<td class="hide-s">{{ r.item_group }}</td>
							<template v-if="!without">
								<td class="code"><a href="#" @click.prevent="$emit('go', 'find', r.storage_location)">{{ r.storage_location }}</a> <span v-if="r.status !== 'Active'" class="sa-chip" :class="STATUS_COLOR[r.status]">{{ __(r.status) }}</span></td>
								<td class="hide-s">{{ r.slot }}</td><td class="hide-s">{{ r.bin }}</td>
								<td class="mid"><button v-if="edit && !r.is_primary && !r.disabled" class="sa-star" :title="__('Make primary')" @click="change(r, { is_primary: 1 })"><Icon name="star" /></button><span v-else-if="r.is_primary" class="sa-star on" :title="__('Primary')"><Icon name="star" /></span></td>
								<td v-for="k in ['min_qty', 'max_qty']" :key="k" class="num hide-s"><input v-if="edit" class="sa-input" type="number" min="0" step="any" :value="r[k] || ''" :aria-label="k === 'min_qty' ? __('Min Qty') : __('Max Qty')" @change="change(r, { [k]: Number($event.target.value) || 0 }, $event)" /><template v-else>{{ r[k] ? qty(r[k]) : "" }}</template></td>
								<td v-if="ledger" class="r"><b :class="level(r)">{{ qty(r.bin_qty) }}</b></td>
							</template>
							<td class="r" :class="{ 'hide-s': !without }">{{ qty(r.warehouse_qty) }}</td>
							<td v-if="!without" class="hide-s">{{ r.last_counted_on ? `${qty(r.last_counted_qty)} · ${when(r.last_counted_on)}` : "" }}</td>
							<td class="act">
								<button v-if="without" class="sa-iconbtn" :disabled="!edit" :title="__('Give it a location')" @click="give(r)"><Icon name="plus" /></button>
								<template v-else>
									<button v-if="may_move" class="sa-iconbtn" :title="__('Move')" @click="moving = { item_code: r.item_code, source: r.storage_location }"><Icon name="swap" /></button>
									<button class="sa-iconbtn" :title="__('History')" @click="past = { item_code: r.item_code, location: r.storage_location }"><Icon name="clock" /></button>
									<button v-if="edit" class="sa-iconbtn hide-s" :title="__('Remove')" @click="remove([r.name])"><Icon name="trash" /></button>
								</template>
							</td>
						</tr>
						<tr v-if="!d.rows.length"><td class="none" :colspan="columns.length + 2">{{ empty }}</td></tr>
					</tbody>
				</table>
			</div>
			<div v-if="d && d.total > d.page" class="sa-pager">
				<button class="sa-btn small" :disabled="!start" @click="start -= d.page; load()">{{ __("Previous") }}</button>
				<span>{{ start + 1 }} - {{ Math.min(start + d.page, d.total) }} / {{ d.total }}</span>
				<button class="sa-btn small" :disabled="start + d.page >= d.total" @click="start += d.page; load()">{{ __("Next") }}</button>
			</div>
		</template>
		<ImportItems v-if="importing" :boot="boot" :warehouse="place.warehouse" @close="importing = false" @done="importing = false; load()" />
		<MoveStock v-if="moving" :boot="boot" :warehouse="place.warehouse" :places="places" v-bind="moving" @close="moving = null" @done="moving = null; load()" />
		<History v-if="past" :boot="boot" :warehouse="place.warehouse" v-bind="past" @close="past = null" />
	</div>
</template>
<script setup>
import { computed, nextTick, reactive, ref, shallowRef, watch } from "vue";
import Choose from "./Choose.vue";
import Icon from "./Icon.vue";
import Lookup from "./Lookup.vue";
import PlaceBar from "./PlaceBar.vue";
import ItemInput from "./ItemInput.vue";
import LocationInput from "./LocationInput.vue";
import ImportItems from "./ImportItems.vue";
import MoveStock from "./MoveStock.vue";
import History from "./History.vue";
import { alert, call, confirm, qty, STATUS_COLOR, use_place, when } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["go"]);
const can = props.boot.can;
const profile = props.boot.profile.name;
const ledger = !!props.boot.profile.use_location_ledger;
const edit = !!can["Edit Item Locations"];
const may_move = ledger && can["Move and Put Away"];
const { place } = use_place(props.boot);
const SHOW = [["", "All"], ["without", "Without location"], ...(ledger ? [["below_min", "Below Min"], ["over_max", "Over Max"], ["empty", "Empty bins"]] : []), ["disabled", "Disabled"]];

const f = reactive({ building: "", floor: "", slot: "", item_group: "", show: "" });
const q = ref("");
const order = reactive({ f: "item_name", down: false });
const start = ref(0);
const d = shallowRef(null);
const places = shallowRef([]);
const loading = ref(false);
const busy = ref(false);
const chosen = reactive(new Set());
const importing = ref(false);
const moving = ref(null);
const past = ref(null);
const without = computed(() => f.show === "without");
const columns = computed(() => [
	{ f: "item_name", label: "Item", sort: true }, { f: "item_group", label: "Item Group", cls: "hide-s" },
	...(without.value ? [] : [
		{ f: "storage_location", label: "Location", sort: true }, { f: "slot", label: "Slot", cls: "hide-s" }, { f: "bin", label: "Bin", cls: "hide-s" }, { f: "is_primary", label: "Primary", cls: "mid" },
		{ f: "min_qty", label: "Min Qty", cls: "r hide-s" }, { f: "max_qty", label: "Max Qty", cls: "r hide-s" }, ...(ledger ? [{ f: "bin_qty", label: "Bin Qty", cls: "r", sort: true }] : []),
	]),
	{ f: "warehouse_qty", label: "Warehouse Qty", cls: without.value ? "r" : "r hide-s", sort: !without.value },
	...(without.value ? [] : [{ f: "last_counted_on", label: "Last Counted", cls: "hide-s", sort: true }]),
]);
const total = computed(() => (without.value ? __("{0} items", [d.value.total]) : __("{0} rows", [d.value.total])));
const empty = computed(() => (without.value ? __("Every item with stock here has a location") : q.value || Object.values(f).some(Boolean) ? __("Nothing matches these filters") : __("No item locations in this warehouse yet")));
const level = (r) => (r.min_qty && r.bin_qty < r.min_qty ? "low" : r.max_qty && r.bin_qty > r.max_qty ? "high" : "");

const uniq = (list) => [...new Set(list.filter(Boolean))];
const buildings = computed(() => uniq(places.value.map((p) => p.building)));
const floors = computed(() => uniq(places.value.filter((p) => !f.building || p.building === f.building).map((p) => p.floor)));
const slots = computed(() => uniq(places.value.filter((p) => (!f.building || p.building === f.building) && (!f.floor || p.floor === f.floor)).map((p) => p.slot)));
const choices = computed(() => (n.all_bins ? places.value.filter((p) => p.group) : places.value));

const query = () => ({ profile, warehouse: place.warehouse, filters: JSON.stringify({ ...f, txt: q.value }), sort_by: order.f, sort_order: order.down ? "desc" : "asc" });
let seq = 0;
async function load() {
	if (!place.warehouse) return;
	const mine = ++seq;
	loading.value = true;
	try {
		const r = await call("mapping.list_rows", { ...query(), start: start.value });
		if (mine !== seq) return;
		d.value = r;
		chosen.clear();
	} finally {
		if (mine === seq) loading.value = false;
	}
}
const reload = () => {
	start.value = 0;
	load();
};
let timer;
watch(q, () => {
	clearTimeout(timer);
	timer = setTimeout(reload, 300);
});
watch(f, reload);
async function load_places() {
	places.value = place.warehouse ? await call("mapping.places", { profile, warehouse: place.warehouse }) : [];
}
watch(() => place.warehouse, () => {
	d.value = null;
	n.location = "";
	const changed = f.building || f.floor || f.slot;
	Object.assign(f, { building: "", floor: "", slot: "" });
	load_places();
	if (!changed) reload();
});
function sort(name) {
	order.down = order.f === name && !order.down;
	order.f = name;
	reload();
}
const all_on = computed(() => !!d.value && d.value.rows.length > 0 && d.value.rows.every((r) => chosen.has(r.name)));
const tick_all = (e) => d.value.rows.forEach((r) => (e.target.checked ? chosen.add(r.name) : chosen.delete(r.name)));

// ------------------------------------------------------------- the entry row
const n = reactive({ item: null, location: "", min_qty: "", max_qty: "", is_primary: false, all_bins: false });
const item_box = ref(null);
const place_box = ref(null);
const min_box = ref(null);
const max_box = ref(null);
load_places();
load();
function picked(o) {
	n.item = o;
	if (o) nextTick(() => place_box.value.focus());
}
function give(r) {
	f.show === "without" && (n.item = r);
	nextTick(() => place_box.value.focus());
}
async function add() {
	if (busy.value || !n.item || !n.location) return;
	busy.value = true;
	try {
		const c = await call("mapping.add", { profile, warehouse: place.warehouse, item_code: n.item.item_code, location: n.location, all_bins: n.all_bins ? 1 : 0, is_primary: n.is_primary ? 1 : 0, min_qty: n.min_qty || 0, max_qty: n.max_qty || 0 }, { post: true });
		alert(c > 1 ? __("{0} bins added for {1}", [c, n.item.item_name]) : __("{0} is in {1}", [n.item.item_name, n.location]));
		Object.assign(n, { item: null, location: "", min_qty: "", max_qty: "", is_primary: false });
		load();
		nextTick(() => item_box.value.focus());
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
async function change(r, values, e) {
	try {
		await call("mapping.update", { profile, names: JSON.stringify([r.name]), values: JSON.stringify(values) }, { post: true });
		if ("is_primary" in values) load();
		else Object.assign(r, values);
		alert(__("Saved"));
	} catch (err) {
		if (e) e.target.value = r[Object.keys(values)[0]] || "";
	}
}
async function remove(names) {
	if (!(await confirm(__("Remove {0} item locations? The stock in the warehouse does not change. A bin that still has the item cannot be removed.", [names.length])))) return;
	await call("mapping.remove", { profile, names: JSON.stringify(names) }, { post: true, freeze: true });
	alert(__("Removed"));
	load();
}
async function save_file() {
	const r = await call("mapping.list_rows", { ...query(), export: 1 }, { freeze: true });
	const head = without.value ? ["Item Code", "Item Name", "Warehouse Qty"] : ["Item Code", "Location", "Primary", "Min Qty", "Max Qty", "Item Name", "Bin Qty", "Warehouse Qty"];
	const rows = r.rows.map((x) => (without.value ? [x.item_code, x.item_name, x.warehouse_qty] : [x.item_code, x.storage_location, x.is_primary ? "Yes" : "", x.min_qty || "", x.max_qty || "", x.item_name, ledger ? x.bin_qty : "", x.warehouse_qty]));
	frappe.tools.downloadify([head, ...rows], null, `Item Locations ${place.warehouse}`);
}
</script>
