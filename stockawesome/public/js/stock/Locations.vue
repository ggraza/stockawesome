<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky">
			<h2>{{ __("Storage Locations") }} <small v-if="rows">{{ __("{0} bins", [shown_bins]) }}</small></h2>
			<button v-if="can['Auto Create Locations']" class="sa-btn primary" @click="$emit('auto')"><Icon name="wand" />{{ __("Auto Create") }}</button>
			<button v-if="can['Add and Edit Locations']" class="sa-btn" @click="edit = { level: 'Building' }"><Icon name="plus" />{{ __("Building") }}</button>
			<div class="sa-search"><Icon name="search" /><input v-model="q" type="search" :placeholder="__('Scan or search a location')" :aria-label="__('Search')" @keydown.enter="scanned" /></div>
			<button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button>
		</div>
		<div class="sa-card sa-filters">
			<label><span>{{ __("Company") }}</span><Choose v-model="company" :all="__('All')" :options="boot.companies.map((c) => c.name)" :label="__('Company')" @change="warehouse = ''; load()" /></label>
			<label><span>{{ __("Warehouse") }}</span><Choose v-model="warehouse" :all="__('All')" :options="warehouses" :label="__('Warehouse')" @change="load" /></label>
			<label><span>{{ __("Building") }}</span><Choose v-model="building" :all="__('All')" :options="buildings.map((b) => ({ value: b.name, label: b.location_name }))" :label="__('Building')" /></label>
			<label><span>{{ __("Status") }}</span><select v-model="status" class="sa-input"><option value="">{{ __("All") }}</option><option v-for="s in ['Active', 'Blocked', 'Quarantine', 'Disabled']" :key="s" :value="s">{{ __(s) }}</option></select></label>
			<div class="lv"><span>{{ __("Open to") }}</span><div class="sa-seg"><button v-for="(l, i) in LEVELS" :key="l" @click="open_to(i)">{{ __(l) }}</button></div></div>
		</div>

		<div v-if="chosen.size" class="sa-card sa-bulk-bar">
			<b>{{ __("{0} selected", [chosen.size]) }}</b>
			<button v-if="can['Print Labels']" class="sa-btn primary" @click="labels = [...chosen]"><Icon name="print" />{{ __("Print Labels") }}</button>
			<template v-if="can['Add and Edit Locations']">
				<button v-for="s in ['Active', 'Blocked', 'Quarantine']" :key="s" class="sa-btn" @click="set('status', s)">{{ __(s) }}</button>
				<button class="sa-btn" @click="set('disabled', 1)">{{ __("Disable") }}</button><button class="sa-btn" @click="set('disabled', 0)">{{ __("Enable") }}</button>
			</template>
			<button v-if="can['Delete Locations']" class="sa-btn danger" @click="remove([...chosen])"><Icon name="trash" />{{ __("Delete") }}</button>
			<span class="sa-grow" /><button class="sa-btn" @click="chosen.clear()">{{ __("Clear") }}</button>
		</div>

		<div v-if="!rows" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<div v-else-if="!rows.length" class="sa-card sa-empty">
			<h2>{{ __("No locations yet") }}</h2>
			<p>{{ can["Auto Create Locations"] ? __("Create a building with its floor, slots and bins in one step.") : __("Ask your administrator to create the locations.") }}</p>
			<button v-if="can['Auto Create Locations']" class="sa-btn primary" @click="$emit('auto')"><Icon name="wand" />{{ __("Auto Create Locations") }}</button>
		</div>
		<div v-else class="sa-card sa-listbox tree" :class="{ busy }">
			<table class="sa-list">
				<thead><tr>
					<th class="tick"><input type="checkbox" :checked="all_on" :aria-label="__('Select all shown')" @change="tick_all" /></th>
					<th>{{ __("Location") }}</th><th class="hide-s">{{ __("Level") }}</th><th class="code">{{ __("Code") }}</th><th class="hide-s">{{ __("Type") }}</th><th>{{ __("Status") }}</th><th class="hide-s">{{ __("Allowed In") }}</th><th class="act">{{ __("Action") }}</th>
				</tr></thead>
				<tbody>
					<tr v-for="r in page" :key="r.name" :class="{ off: r.disabled }">
						<td class="tick"><input type="checkbox" :checked="chosen.has(r.name)" :aria-label="r.name" @change="tick(r, $event.target.checked)" /></td>
						<td><div class="node" :style="{ paddingLeft: LEVELS.indexOf(r.level) * step + 'px' }">
							<button v-if="kids[r.name]" class="twist" :class="{ open: is_open(r) }" :aria-expanded="is_open(r)" :title="r.location_name" @click="toggle(r)"><Icon name="next" /></button><i v-else class="twist" />
							<span><b>{{ r.location_name }}</b><small v-if="kids[r.name]">{{ kids[r.name] }}</small></span>
						</div></td>
						<td class="hide-s">{{ __(r.level) }}</td><td class="code">{{ r.name }}</td><td class="hide-s">{{ __(r.location_type) }}</td>
						<td><span class="sa-chip" :class="r.disabled ? '' : STATUS_COLOR[r.status]">{{ r.disabled ? __("Disabled") : __(r.status) }}</span></td>
						<td class="hide-s">{{ r.level === "Building" ? limits(r) : "" }}</td>
						<td class="act"><button class="sa-iconbtn" :title="__('Actions')" aria-haspopup="menu" @click.stop="open_menu($event, r)"><Icon name="dots" /></button></td>
					</tr>
					<tr v-if="!visible.length"><td class="none" colspan="8">{{ __("No location matches") }}</td></tr>
				</tbody>
			</table>
			<button v-if="visible.length > limit" class="sa-btn more" @click="limit += 500">{{ __("Show more ({0} left)", [visible.length - limit]) }}</button>
		</div>

		<div v-if="menu" class="sa-menu" role="menu" :style="menu.style">
			<button v-if="can['View Item Locations']" @click="$emit('go', 'find', menu.row.name)">{{ __("Items in it") }}</button>
			<button v-if="can['Add and Edit Locations']" @click="edit = menu.row">{{ __("Edit") }}</button>
			<button v-if="can['Add and Edit Locations'] && menu.row.level !== 'Bin'" @click="edit = { level: below(menu.row), parent: menu.row.name }">{{ __("Add {0}", [__(below(menu.row))]) }}</button>
			<button v-if="can['Change Location Codes']" @click="recode = menu.row">{{ __("Change Codes") }}</button>
			<button v-if="can['Print Labels']" @click="labels = bins_in(menu.row)">{{ menu.row.level === "Bin" ? __("Print Label") : __("Print Labels of all Bins") }}</button>
			<button v-if="can['Delete Locations']" class="bad" @click="remove([menu.row.name])">{{ __("Delete") }}</button>
			<button v-if="!can['Add and Edit Locations'] && !can['Change Location Codes'] && !can['Print Labels'] && !can['Delete Locations']" disabled>{{ __("View only") }}</button>
		</div>
		<LocationForm v-if="edit" :boot="boot" :row="edit" @close="edit = null" @saved="saved" />
		<ChangeCodes v-if="recode" :boot="boot" :row="recode" @close="recode = null" @done="recoded" />
		<Labels v-if="labels" :boot="boot" :names="labels" @close="labels = null" />
	</div>
</template>
<script setup>
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from "vue";
import Choose from "./Choose.vue";
import Icon from "./Icon.vue";
import LocationForm from "./LocationForm.vue";
import ChangeCodes from "./ChangeCodes.vue";
import Labels from "./Labels.vue";
import { alert, call, confirm, LEVELS, remember, STATUS_COLOR, finder } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["auto", "go"]);
const can = props.boot.can;
const profile = props.boot.profile.name;
const rows = shallowRef(null);
const busy = ref(false);
const q = ref("");
const kept = remember(`filter:${profile}`) || {};
const company = ref(props.boot.companies.some((c) => c.name === kept.company) ? kept.company : "");
const warehouses = computed(() => props.boot.companies.filter((c) => !company.value || c.name === company.value).flatMap((c) => c.warehouses));
const warehouse = ref(warehouses.value.includes(kept.warehouse) ? kept.warehouse : "");
const building = ref("");
const status = ref("");
const closed = reactive(new Set());
const chosen = reactive(new Set());
const limit = ref(500);
const menu = ref(null);
const edit = ref(null);
const recode = ref(null);
const labels = ref(null);
const step = window.innerWidth < 700 ? 12 : 26;

let seq = 0;
async function load() {
	const mine = ++seq;
	remember(`filter:${profile}`, { company: company.value, warehouse: warehouse.value });
	busy.value = true;
	try {
		const r = await call("locations.list_locations", { profile, company: company.value, warehouse: warehouse.value });
		if (mine !== seq) return;
		const first = !rows.value;
		rows.value = r;
		const names = new Set(r.map((d) => d.name));
		[...chosen].forEach((n) => names.has(n) || chosen.delete(n));
		if (building.value && !names.has(building.value)) building.value = "";
		// many slots: start with the slots closed
		if (first && r.length > 60) open_to(2);
	} finally {
		if (mine === seq) busy.value = false;
	}
}
load();

const by_name = computed(() => Object.fromEntries(rows.value.map((r) => [r.name, r])));
const buildings = computed(() => (rows.value || []).filter((r) => r.level === "Building"));
const kids = computed(() => {
	const n = {};
	rows.value.forEach((r) => r.parent && (n[r.parent] = (n[r.parent] || 0) + 1));
	return n;
});
const searching = computed(() => !!(q.value.trim() || status.value));
const visible = computed(() => {
	const list = rows.value.filter((r) => !building.value || r.building === building.value);
	if (searching.value) {
		const fits = finder(q.value);
		const hit = (r) => {
			if (status.value && (r.disabled ? "Disabled" : r.status) !== status.value) return false;
			return fits(r.name, r.location_name, (by_name.value[r.building] || {}).location_name, r.floor, r.slot, r.bin, r.location_type);
		};
		// a match, and the way to it
		const show = new Set();
		list.filter(hit).forEach((r) => {
			for (let d = r; d && !show.has(d.name); d = by_name.value[d.parent]) show.add(d.name);
		});
		return list.filter((r) => show.has(r.name));
	}
	// rows come parents first, so one look at the parent is enough
	const shut = new Set();
	return list.filter((r) => {
		if (closed.has(r.name) || shut.has(r.parent) || closed.has(r.parent)) shut.add(r.name);
		return !shut.has(r.parent) && !closed.has(r.parent);
	});
});
const page = computed(() => visible.value.slice(0, limit.value));
const shown_bins = computed(() => rows.value.filter((r) => r.level === "Bin" && (!building.value || r.building === building.value)).length);
watch([q, status, building], () => (limit.value = 500));

const is_open = (r) => searching.value || !closed.has(r.name);
const toggle = (r) => (closed.has(r.name) ? closed.delete(r.name) : closed.add(r.name));
function open_to(i) {
	q.value = status.value = "";
	closed.clear();
	rows.value.forEach((r) => LEVELS.indexOf(r.level) >= i && r.level !== "Bin" && closed.add(r.name));
}
const inside = (r) => rows.value.filter((d) => d.lft >= r.lft && d.rgt <= r.rgt);
const bins_in = (r) => inside(r).filter((d) => d.level === "Bin").map((d) => d.name);
// a tick on a building, floor or slot takes everything inside along
const tick = (r, on) => inside(r).forEach((d) => (on ? chosen.add(d.name) : chosen.delete(d.name)));
const all_on = computed(() => visible.value.length > 0 && visible.value.every((r) => chosen.has(r.name)));
function tick_all(e) {
	const list = searching.value || building.value ? visible.value : rows.value;
	list.forEach((r) => (e.target.checked ? chosen.add(r.name) : chosen.delete(r.name)));
}
const below = (r) => LEVELS[LEVELS.indexOf(r.level) + 1];
const limits = (r) => (r.allowed_in.length ? r.allowed_in.map((a) => a.warehouse || a.company).join(", ") : __("All"));
function scanned() {
	const r = rows.value.find((d) => d.name.toUpperCase() === q.value.trim().toUpperCase());
	if (r && can["Add and Edit Locations"]) edit.value = r;
	else if (!r && q.value.trim()) !visible.value.length && alert(__("No location {0}", [frappe.utils.escape_html(q.value.trim())]), "orange");
}

function open_menu(e, row) {
	const box = e.currentTarget.getBoundingClientRect();
	menu.value = { row, style: { left: `${Math.max(6, box.right - 200)}px`, top: `${Math.min(box.bottom + 4, window.innerHeight - 220)}px` } };
}
const close_menu = () => (menu.value = null);
window.addEventListener("click", close_menu);
window.addEventListener("scroll", close_menu, true);
onBeforeUnmount(() => {
	window.removeEventListener("click", close_menu);
	window.removeEventListener("scroll", close_menu, true);
});

async function set(field, value) {
	busy.value = true;
	try {
		const n = await call("locations.set_values", { profile, names: JSON.stringify([...chosen]), field, value }, { post: true, freeze: true });
		alert(__("{0} locations changed", [n]));
		await load();
	} catch (e) {
		busy.value = false;
	}
}
async function remove(names) {
	const count = new Set(names.flatMap((n) => inside(by_name.value[n]).map((d) => d.name))).size;
	if (!(await confirm(__("Delete {0} locations, with everything inside them? Locations that are in use stay. This cannot be undone.", [count])))) return;
	const r = await call("locations.delete", { profile, names: JSON.stringify(names) }, { post: true, freeze: true });
	alert(r.kept.length ? __("{0} deleted. {1} are in use and stay.", [r.deleted, r.kept.length]) : __("{0} locations deleted", [r.deleted]), r.kept.length ? "orange" : "green");
	load();
}
function saved() {
	edit.value = null;
	load();
}
function recoded() {
	recode.value = null;
	chosen.clear();
	closed.clear();
	rows.value = null;
	load();
}
</script>
