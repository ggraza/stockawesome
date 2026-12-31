<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky"><h2>{{ __("Cycle Counts") }} <small v-if="d">{{ __("{0} of {1} bins due", [d.due, d.bins]) }}</small></h2><div class="sa-search small"><Icon name="search" /><input v-model="find" type="search" :placeholder="__('Search')" :aria-label="__('Search')" /></div><button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button></div>
		<div class="sa-card sa-filters two"><PlaceBar :boot="boot" /></div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="!d" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<template v-else>
			<div class="sa-kinds"><button v-for="(c, k) in d.classes" :key="k" :class="{ on: only === k, some: c.due }" :aria-pressed="only === k" @click="only = only === k ? '' : k"><span>{{ __("{0} bins, every {1} days", [k, c.days]) }}</span><b>{{ c.due }}</b> <small>{{ __("of {0} due", [c.bins]) }}</small></button></div>
			<div class="sa-card">
				<p class="sa-note">{{ __("A: the items with 80 % of what goes out by value. B: the next 15 %. C: the rest. So the important bins are counted often, and the warehouse never has to close for a count.") }}</p>
				<div class="sa-takebar"><label class="tick">{{ __("Take the first") }}<input v-model.number="take" type="number" min="1" max="500" class="sa-input" @change="choose" /></label><label class="tick"><input v-model="blind" type="checkbox" />{{ __("Blind Count") }}</label><button class="sa-btn success" :disabled="busy || !picked.size" @click="start">{{ __("Start count of {0} bins", [picked.size]) }}</button></div>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th class="tick" /><th>{{ __("Location") }}</th><th>{{ __("Class") }}</th><th class="r hide-s">{{ __("Items") }}</th><th>{{ __("Last Counted") }}</th><th /></tr></thead>
					<tbody><tr v-for="r in rows" :key="r.location"><td class="tick"><input v-if="!r.audit" type="checkbox" :checked="picked.has(r.location)" :aria-label="r.location" @change="$event.target.checked ? picked.add(r.location) : picked.delete(r.location)" /></td><td class="code"><a href="#" @click.prevent="$emit('go', 'find', r.location)">{{ r.location }}</a></td><td><span class="sa-class" :class="r.klass">{{ r.klass }}</span></td><td class="r hide-s">{{ r.items }}</td><td>{{ r.never ? __("never") : day(r.last) }}</td><td><a v-if="r.audit" href="#" @click.prevent="$emit('go', page, r.audit)">{{ r.audit }}</a><span v-else-if="r.late > 0" class="sa-chip orange">{{ __("{0} days late", [r.late]) }}</span></td></tr>
						<tr v-if="!rows.length"><td class="none" colspan="6">{{ __("No bin is due") }}</td></tr></tbody>
				</table></div>
				<p v-if="d.due > d.rows.length" class="sa-note">{{ __("The first {0} of {1}", [d.rows.length, d.due]) }}</p>
			</div>
		</template>
	</div>
</template>
<script setup>
import { computed, reactive, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import PlaceBar from "./PlaceBar.vue";
import { call, day, finder, remember, use_place } from "./utils.js";
const props = defineProps({ boot: Object });
const emit = defineEmits(["go"]);
const profile = props.boot.profile.name;
const page = props.boot.profile.audit_bins ? "audits" : "stock-audit";
const { place } = use_place(props.boot);
const d = shallowRef(null);
const only = ref("");
const find = ref("");
const take = ref(remember("cycle_take") || 20);
const blind = ref(!!props.boot.profile.blind_count);
const busy = ref(false);
const picked = reactive(new Set());
const rows = computed(() => d.value.rows.filter((r) => (!only.value || r.klass === only.value) && finder(find.value)(r.location, r.klass, r.audit)));
function choose() {
	remember("cycle_take", take.value);
	picked.clear();
	rows.value.filter((r) => !r.audit).slice(0, Math.max(take.value || 0, 0)).forEach((r) => picked.add(r.location));
}
async function load() {
	if (!place.warehouse) return (d.value = null);
	d.value = await call("insight.cycle", { profile, warehouse: place.warehouse });
	choose();
}
load();
watch([only, find], choose);
watch(() => place.warehouse, () => ((d.value = null), load()));
async function start() {
	busy.value = true;
	try {
		const name = await call(props.boot.profile.audit_bins ? "audit.start" : "sheet.start", { profile, warehouse: place.warehouse, blind: blind.value ? 1 : 0, bins: JSON.stringify([...picked]), remarks: __("Cycle count of {0} bins", [picked.size]) }, { post: true });
		emit("go", page, name);
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
