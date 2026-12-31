<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky">
			<h2>{{ __("Replenish") }} <small v-if="d">{{ __("{0} bins", [d.total]) }}</small></h2>
			<button v-if="ready.length" class="sa-btn success" :disabled="busy" @click="save(ready)"><Icon name="check" />{{ __("Confirm {0} bins", [ready.length]) }}</button>
			<div class="sa-search"><Icon name="search" /><input v-model="q" type="search" :placeholder="__('Search or scan an item or bin')" :aria-label="__('Search')" /></div>
			<button v-if="d && d.rows.length" class="sa-btn" @click="save_file"><Icon name="download" /><span class="hide-s">{{ __("Pick list") }}</span></button>
			<button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button>
		</div>
		<div class="sa-card sa-filters two"><PlaceBar :boot="boot" /></div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="!d" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<div v-else-if="!d.rows.length" class="sa-card sa-empty"><h2>{{ q ? __("Nothing matches") : __("No bin is below its Min Qty") }}</h2><p>{{ __("Give items a Min and Max Qty on the Item Locations screen.") }}</p></div>
		<template v-else>
			<p class="sa-note">{{ __("Fills a bin up to its Max Qty: first with stock that is in no bin, then from the other bins of the item. Change what you need, move the goods, then confirm.") }}</p>
			<div v-for="r in d.rows" :key="r.item_code + r.location" class="sa-card sa-put">
				<div class="head"><div><b>{{ r.location }}</b><small>{{ r.item_name }} · {{ r.item_code }}</small></div><span class="sa-chip" :class="r.qty > 0 ? 'orange' : 'red'">{{ __("{0} of {1}", [qty(r.qty), `${qty(r.max || r.min)} ${r.stock_uom}`]) }}</span></div>
				<div v-for="(l, i) in r.lines" :key="i" class="sa-from"><span class="code">{{ l.source || __("Unassigned") }}<small v-if="l.lot"> · {{ l.lot }}</small></span><input v-model="l.qty" type="number" min="0" step="any" class="sa-input num" :disabled="r.lot_type === 'Serial No'" :aria-label="__('Qty from {0}', [l.source || __('Unassigned')])" /><button class="sa-iconbtn" :title="__('Remove line')" @click="r.lines.splice(i, 1)"><Icon name="close" /></button></div>
				<div class="foot"><small :class="{ bad: !r.lines.length }">{{ !r.lines.length ? __("No stock of it elsewhere in this warehouse") : r.missing > 0 ? __("{0} more would fit, but there is no more stock", [qty(r.missing)]) : "" }}</small><button v-if="r.lines.length" class="sa-btn small primary" :disabled="busy || !lines(r).length" @click="save([r])">{{ __("Confirm") }}</button></div>
			</div>
			<p v-if="d.total > d.rows.length" class="sa-note">{{ __("The first {0} of {1}", [d.rows.length, d.total]) }}</p>
		</template>
	</div>
</template>
<script setup>
import { computed, ref, watch } from "vue";
import Icon from "./Icon.vue";
import PlaceBar from "./PlaceBar.vue";
import { alert, call, qty, use_place } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["go"]);
const profile = props.boot.profile.name;
const { place } = use_place(props.boot);
const d = ref(null);
const q = ref("");
const busy = ref(false);
let seq = 0;
async function load() {
	if (!place.warehouse) return (d.value = null);
	const mine = ++seq;
	const r = await call("insight.replenish_list", { profile, warehouse: place.warehouse, txt: q.value });
	if (mine === seq) d.value = r;
}
load();
let timer;
watch(q, () => {
	clearTimeout(timer);
	timer = setTimeout(load, 300);
});
watch(() => place.warehouse, () => ((d.value = null), load()));
const lines = (r) => r.lines.filter((l) => Number(l.qty) > 0);
const ready = computed(() => (d.value ? d.value.rows.filter((r) => lines(r).length) : []));
async function save(rows) {
	if (busy.value) return;
	busy.value = true;
	try {
		const all = rows.flatMap((r) => lines(r).map((l) => ({ item_code: r.item_code, source: l.source, target: r.location, lot: l.lot, qty: l.qty })));
		const n = await call("insight.replenish", { profile, warehouse: place.warehouse, lines: JSON.stringify(all) }, { post: true, freeze: rows.length > 5 });
		alert(__("Bins filled up: {0}", [n]));
		await load();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
// sorted by where to go first
function save_file() {
	const rows = d.value.rows.flatMap((r) => lines(r).map((l) => [l.source || __("Unassigned"), r.item_code, r.item_name, l.lot, l.qty, r.stock_uom, r.location])).sort((a, b) => a[0].localeCompare(b[0]));
	frappe.tools.downloadify([["From", "Item Code", "Item Name", "Batch or Serial No", "Qty", "UOM", "To"], ...rows], null, `Replenish ${place.warehouse}`);
}
</script>
