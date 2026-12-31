<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky">
			<h2>{{ __("Put Away") }} <small v-if="d">{{ __("{0} items", [d.total]) }}</small></h2>
			<button v-if="ready.length" class="sa-btn success" :disabled="busy" @click="save(ready)"><Icon name="check" />{{ __("Confirm {0} items", [ready.length]) }}</button>
			<div class="sa-search"><Icon name="search" /><input v-model="q" type="search" :placeholder="__('Search or scan an item')" :aria-label="__('Search')" /></div>
			<button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button>
		</div>
		<div class="sa-card sa-filters three"><PlaceBar :boot="boot" /><label><span>{{ __("Item Group") }}</span><Lookup doctype="Item Group" :model-value="group" @pick="(v) => { group = v || ''; load(); }" /></label></div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="!d" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<div v-else-if="!d.rows.length" class="sa-card sa-empty"><h2>{{ q || group ? __("Nothing matches") : __("Everything is in a bin") }}</h2><p>{{ __("Stock that comes in and has no bin yet is shown here.") }}</p></div>
		<template v-else>
			<p class="sa-note">{{ __("The location is a proposal: the primary bin up to its maximum, then other bins of the item. Change what you need, then confirm.") }}</p>
			<div v-for="r in d.rows" :key="r.item_code" class="sa-card sa-put">
				<div class="head"><div><b>{{ r.item_name }}</b><small>{{ r.item_code }}</small></div><span class="sa-chip orange">{{ qty(r.free) }} {{ r.stock_uom }}</span></div>
				<div v-for="(l, i) in r.lines" :key="l.key" class="line" :class="{ lot: r.lot_type }">
					<span v-if="r.lot_type" class="lotname">{{ l.lot }}</span>
					<LocationInput v-model="l.location" :places="places" />
					<input v-model="l.qty" type="number" min="0" step="any" class="sa-input num" :disabled="r.lot_type === 'Serial No'" :aria-label="__('Qty')" />
					<button v-if="r.lot_type !== 'Serial No'" class="sa-iconbtn" :title="__('Another location for the rest')" @click="split(r, i)"><Icon name="plus" /></button>
					<button class="sa-iconbtn" :title="__('Remove line')" @click="r.lines.splice(i, 1)"><Icon name="close" /></button>
				</div>
				<div class="foot"><small :class="{ bad: over(r) }">{{ over(r) ? __("More than is unassigned") : left(r) ? __("{0} stay unassigned", [qty(left(r))]) : "" }}</small><button v-if="!r.lines.length" class="sa-btn small" @click="r.lines.push({ key: ++key, lot: '', location: '', qty: r.free })">{{ __("Add line") }}</button><button class="sa-btn small primary" :disabled="busy || !fits(r)" @click="save([r])">{{ __("Confirm") }}</button></div>
			</div>
			<div v-if="d.total > d.page" class="sa-pager"><button class="sa-btn small" :disabled="!start" @click="start -= d.page; load()">{{ __("Previous") }}</button><span>{{ start + 1 }} - {{ Math.min(start + d.page, d.total) }} / {{ d.total }}</span><button class="sa-btn small" :disabled="start + d.page >= d.total" @click="start += d.page; load()">{{ __("Next") }}</button></div>
		</template>
	</div>
</template>
<script setup>
import { computed, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import Lookup from "./Lookup.vue";
import LocationInput from "./LocationInput.vue";
import PlaceBar from "./PlaceBar.vue";
import { alert, call, qty, use_place } from "./utils.js";
const props = defineProps({ boot: Object });
const profile = props.boot.profile.name;
const { place } = use_place(props.boot);
const d = ref(null);
const places = shallowRef([]);
const q = ref("");
const group = ref("");
const start = ref(0);
const busy = ref(false);
let key = 0;
let seq = 0;
async function load() {
	if (!place.warehouse) return (d.value = null);
	const mine = ++seq;
	const r = await call("mapping.put_away_list", { profile, warehouse: place.warehouse, txt: q.value, item_group: group.value, start: start.value });
	if (mine !== seq) return;
	r.rows.forEach((x) => x.lines.forEach((l) => (l.key = ++key)));
	d.value = r;
}
const load_places = async () => (places.value = place.warehouse ? await call("mapping.places", { profile, warehouse: place.warehouse }) : []);
load();
load_places();
let timer;
watch(q, () => {
	clearTimeout(timer);
	timer = setTimeout(() => ((start.value = 0), load()), 300);
});
watch(() => place.warehouse, () => {
	d.value = null;
	start.value = 0;
	load();
	load_places();
});
const placed = (r) => r.lines.filter((l) => l.location && Number(l.qty) > 0);
const left = (r) => Math.max(0, +(r.free - placed(r).reduce((t, l) => t + Number(l.qty), 0)).toFixed(6));
const over = (r) => placed(r).reduce((t, l) => t + Number(l.qty), 0) > r.free + 0.000001;
const fits = (r) => placed(r).length > 0 && !over(r);
const ready = computed(() => (d.value ? d.value.rows.filter(fits) : []));
function split(r, i) {
	const l = r.lines[i];
	r.lines.splice(i + 1, 0, { key: ++key, lot: l.lot, location: "", qty: left(r) || "" });
}
async function save(rows) {
	if (busy.value) return;
	busy.value = true;
	try {
		const lines = rows.flatMap((r) => placed(r).map((l) => ({ item_code: r.item_code, lot: l.lot, location: l.location, qty: l.qty })));
		await call("mapping.put_away", { profile, warehouse: place.warehouse, lines: JSON.stringify(lines) }, { post: true, freeze: rows.length > 5 });
		alert(__("{0} items put away", [rows.length]));
		await load();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
