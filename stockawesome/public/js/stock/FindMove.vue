<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky"><h2>{{ may_move ? __("Find and Move") : __("Find") }}</h2><span class="sa-grow" /><button v-if="item || spot" class="sa-btn" @click="past = true"><Icon name="clock" />{{ __("History") }}</button></div>
		<div class="sa-card sa-filters three"><PlaceBar :boot="boot" />
			<label class="grow"><span>{{ __("Item or location") }}</span><ItemInput ref="box" places :profile="profile" :warehouse="place.warehouse" :placeholder="__('Scan or search an item, or scan a location')" @pick="(o) => o && $emit('go', 'find', o.item_code)" @place="(name) => $emit('go', 'find', name)" /></label>
		</div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="loading" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<div v-else-if="!item && !spot" class="sa-card sa-empty"><h2>{{ code ? __("Nothing found for {0}", [code]) : __("Scan something") }}</h2><p>{{ __("An item shows its bins. A bin, slot or floor shows its items.") }}</p></div>

		<template v-else-if="item">
			<div class="sa-card">
				<div class="sa-docline"><h3>{{ item.item_name }}</h3><span class="sa-chip">{{ item.item_code }}</span><span v-if="item.lot_type" class="sa-chip blue">{{ __(item.lot_type) }}</span></div>
				<div class="sa-tiles mini">
					<div class="sa-tile"><span>{{ __("In the warehouse") }}</span><b>{{ qty(item.warehouse_qty) }} <small>{{ item.stock_uom }}</small></b></div>
					<template v-if="item.tracked"><div class="sa-tile"><span>{{ __("In bins") }}</span><b>{{ qty(in_bins) }}</b></div><div class="sa-tile" :class="{ warn: item.unassigned_qty }"><span>{{ __("Unassigned") }}</span><b>{{ qty(item.unassigned_qty) }}</b><button v-if="may_move && item.unassigned_qty > 0" class="sa-btn small primary" @click="moving = { item_code: item.item_code }">{{ __("Put away") }}</button></div></template>
				</div>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th>{{ __("Location") }}</th><th class="hide-s">{{ __("Floor") }}</th><th>{{ __("Primary") }}</th><th class="r hide-s">{{ __("Min") }}</th><th class="r hide-s">{{ __("Max") }}</th><th v-if="item.tracked" class="r">{{ __("Bin Qty") }}</th><th /></tr></thead>
					<tbody>
						<tr v-for="b in item.bins" :key="b.name"><td class="code"><a href="#" @click.prevent="$emit('go', 'find', b.storage_location)">{{ b.storage_location }}</a> <span v-if="b.status !== 'Active'" class="sa-chip" :class="STATUS_COLOR[b.status]">{{ __(b.status) }}</span><small v-if="item.lot_type && b.lots.length" class="block">{{ lots(b) }}</small></td><td class="hide-s">{{ b.floor }}</td><td><span v-if="b.is_primary" class="sa-star on"><Icon name="star" /></span></td><td class="r hide-s">{{ b.min_qty ? qty(b.min_qty) : "" }}</td><td class="r hide-s">{{ b.max_qty ? qty(b.max_qty) : "" }}</td><td v-if="item.tracked" class="r"><b>{{ qty(b.bin_qty) }}</b></td><td class="r"><button v-if="may_move && b.bin_qty > 0" class="sa-btn small" @click="moving = { item_code: item.item_code, source: b.storage_location }"><Icon name="swap" />{{ __("Move") }}</button></td></tr>
						<tr v-if="!item.bins.length"><td class="none" colspan="7">{{ __("This item has no location in this warehouse yet") }}</td></tr>
					</tbody>
				</table></div>
				<p v-if="!item.tracked && ledger" class="sa-note">{{ __("The Location Ledger does not follow batch and serial items in this warehouse.") }}</p>
			</div>
		</template>

		<div v-else class="sa-card">
			<div class="sa-docline"><h3>{{ spot.name }}</h3><span class="sa-chip">{{ __(spot.level) }}</span><span class="sa-chip" :class="STATUS_COLOR[spot.status]">{{ __(spot.status) }}</span><span class="sa-grow" />
				<button v-if="may_move && spot.items.some((i) => i.bin_qty > 0) && ['Bin', 'Slot'].includes(spot.level) && single" class="sa-btn" @click="all = true"><Icon name="swap" />{{ __("Move everything") }}</button></div>
			<div class="sa-scroll"><table class="sa-plain still">
				<thead><tr><th>{{ __("Item") }}</th><th v-if="!single">{{ __("Location") }}</th><th>{{ __("Primary") }}</th><th class="r hide-s">{{ __("Min") }}</th><th class="r hide-s">{{ __("Max") }}</th><th v-if="ledger" class="r">{{ __("Bin Qty") }}</th><th /></tr></thead>
				<tbody>
					<tr v-for="r in spot.items" :key="r.name"><td><a href="#" @click.prevent="$emit('go', 'find', r.item_code)">{{ r.item_name }}</a><small class="block">{{ r.item_code }}</small></td><td v-if="!single" class="code"><a href="#" @click.prevent="$emit('go', 'find', r.storage_location)">{{ r.storage_location }}</a></td><td><span v-if="r.is_primary" class="sa-star on"><Icon name="star" /></span></td><td class="r hide-s">{{ r.min_qty ? qty(r.min_qty) : "" }}</td><td class="r hide-s">{{ r.max_qty ? qty(r.max_qty) : "" }}</td><td v-if="ledger" class="r"><b>{{ qty(r.bin_qty) }}</b> <small>{{ r.stock_uom }}</small></td><td class="r"><button v-if="may_move && r.bin_qty > 0" class="sa-btn small" @click="moving = { item_code: r.item_code, source: r.storage_location }"><Icon name="swap" />{{ __("Move") }}</button></td></tr>
					<tr v-if="!spot.items.length"><td class="none" colspan="7">{{ __("No item belongs here in this warehouse") }}</td></tr>
				</tbody>
			</table></div>
		</div>

		<MoveStock v-if="moving" :boot="boot" :warehouse="place.warehouse" :places="places" v-bind="moving" @close="moving = null" @done="moving = null; load()" />
		<Modal v-if="all" solid :title="__('Move everything from {0}', [spot.name])" :width="480" @close="all = false">
			<LocationInput v-model="goal" :places="places.filter((p) => p.name !== spot.name)" />
			<p class="sa-note">{{ __("{0} items of {1} move to the new location.", [spot.items.filter((i) => i.bin_qty > 0).length, place.warehouse]) }}</p>
			<template #footer><button class="sa-btn" @click="all = false">{{ __("Cancel") }}</button><button class="sa-btn success" :disabled="busy || !goal" @click="move_all">{{ __("Move everything") }}</button></template>
		</Modal>
		<History v-if="past" :boot="boot" :warehouse="place.warehouse" :item_code="item ? item.item_code : undefined" :location="spot ? spot.name : undefined" @close="past = false" />
	</div>
</template>
<script setup>
import { computed, onMounted, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import PlaceBar from "./PlaceBar.vue";
import ItemInput from "./ItemInput.vue";
import LocationInput from "./LocationInput.vue";
import MoveStock from "./MoveStock.vue";
import History from "./History.vue";
import { alert, call, qty, STATUS_COLOR, use_place } from "./utils.js";
const props = defineProps({ boot: Object, code: String });
defineEmits(["go"]);
const profile = props.boot.profile.name;
const ledger = !!props.boot.profile.use_location_ledger;
const may_move = ledger && props.boot.can["Move and Put Away"];
const { place } = use_place(props.boot);
const box = ref(null);
const item = shallowRef(null);
const spot = shallowRef(null);
const places = shallowRef([]);
const loading = ref(false);
const busy = ref(false);
const moving = ref(null);
const all = ref(false);
const goal = ref("");
const past = ref(false);
const in_bins = computed(() => item.value.bins.reduce((t, b) => t + b.bin_qty, 0));
const single = computed(() => spot.value.level === "Bin" || (spot.value.level === "Slot" && !places.value.some((p) => p.parent === spot.value.name)));
const lots = (b) => b.lots.slice(0, 6).map((l) => (item.value.lot_type === "Batch" ? `${l.lot}: ${qty(l.qty)}` : l.lot)).join(", ") + (b.lots.length > 6 ? ` +${b.lots.length - 6}` : "");
let seq = 0;
async function load() {
	const mine = ++seq;
	if (!props.code || !place.warehouse) return (item.value = spot.value = null);
	if (!item.value && !spot.value) loading.value = true;
	const at = { profile, warehouse: place.warehouse };
	try {
		const r = await call("mapping.resolve", { ...at, code: props.code });
		const i = r.kind === "item" ? await call("mapping.item_stock", { ...at, item_code: r.item_code }) : null;
		const s = r.kind === "location" ? await call("mapping.location_stock", { ...at, location: r.name }) : null;
		if (mine !== seq) return;
		item.value = i;
		spot.value = s;
	} finally {
		if (mine === seq) loading.value = false;
	}
}
const load_places = async () => (places.value = place.warehouse ? await call("mapping.places", { profile, warehouse: place.warehouse }) : []);
watch(() => props.code, () => {
	moving.value = null;
	all.value = past.value = false;
	load();
});
watch(() => place.warehouse, () => (load(), load_places()));
load();
load_places();
onMounted(() => props.code || box.value.focus());
async function move_all() {
	busy.value = true;
	try {
		const n = await call("mapping.move_all", { profile, warehouse: place.warehouse, source: spot.value.name, target: goal.value }, { post: true });
		alert(__("{0} items moved to {1}", [n, goal.value]));
		all.value = false;
		goal.value = "";
		load();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
