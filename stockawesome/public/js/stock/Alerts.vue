<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky"><h2>{{ __("Alerts") }}</h2><div class="sa-search small"><Icon name="search" /><input v-model="find" type="search" :placeholder="__('Search')" :aria-label="__('Search')" /></div><button v-if="rows && rows.length" class="sa-btn" @click="save_file"><Icon name="download" /><span class="hide-s">{{ __("Export") }}</span></button><button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button></div>
		<div class="sa-card sa-filters two"><PlaceBar :boot="boot" /></div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="!n" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<template v-else>
			<div class="sa-kinds"><button v-for="k in KINDS" :key="k[0]" :class="{ on: kind === k[0], some: n[k[0]], bad: n[k[0]] && k[2] }" :aria-pressed="kind === k[0]" @click="$emit('go', 'alerts', k[0])"><span>{{ __(k[0]) }}</span><b>{{ n[k[0]] }}</b></button></div>
			<div v-if="kind" class="sa-card">
				<div class="sa-inline"><small>{{ __(info[1]) }}</small><button v-if="next && boot.can[next[2]] && n[kind]" class="sa-btn small primary" @click="$emit('go', next[1])">{{ __(next[0]) }}</button></div>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th v-if="kind !== 'Unassigned'">{{ __("Location") }}</th><th v-if="kind === 'Count Due'">{{ __("Class") }}</th><th v-else>{{ __("Item") }}</th><th v-if="kind === 'Expiring'">{{ __("Batch") }}</th><th v-if="kind !== 'Count Due'" class="r">{{ __("Qty") }}</th><th v-if="['Below Min', 'Over Max'].includes(kind)" class="r">{{ kind === "Below Min" ? __("Min") : __("Max") }}</th><th v-if="kind === 'Blocked Stock'">{{ __("Status") }}</th><th v-if="['Expiring', 'Count Due'].includes(kind)">{{ kind === "Expiring" ? __("Expires") : __("Last Counted") }}</th></tr></thead>
					<tbody v-if="rows"><tr v-for="(r, i) in hits" :key="i">
						<td v-if="kind !== 'Unassigned'" class="code"><a href="#" @click.prevent="$emit('go', 'find', r.location)">{{ r.location }}</a></td>
						<td v-if="kind === 'Count Due'"><span class="sa-class" :class="r.klass">{{ r.klass }}</span></td>
						<td v-else><template v-if="r.item_code"><a href="#" @click.prevent="$emit('go', 'find', r.item_code)">{{ r.item_name }}</a><small class="block">{{ r.item_code }}</small></template><template v-else>{{ __("More than the capacity of the bin") }}</template></td>
						<td v-if="kind === 'Expiring'">{{ r.lot }}</td><td v-if="kind !== 'Count Due'" class="r"><b>{{ qty(r.qty) }}</b> <small>{{ r.uom }}</small></td><td v-if="['Below Min', 'Over Max'].includes(kind)" class="r">{{ qty(r.limit) }}</td>
						<td v-if="kind === 'Blocked Stock'"><span class="sa-chip" :class="STATUS_COLOR[r.status]">{{ __(r.status) }}</span></td>
						<td v-if="kind === 'Expiring'">{{ day(r.date) }} <span class="sa-chip" :class="r.days < 0 ? 'red' : 'orange'">{{ r.days < 0 ? __("expired") : __("{0} days", [r.days]) }}</span></td>
						<td v-if="kind === 'Count Due'">{{ r.date ? day(r.date) : __("never") }}<span v-if="r.days > 0" class="sa-chip orange">{{ __("{0} days late", [r.days]) }}</span></td>
					</tr><tr v-if="!hits.length"><td class="none" colspan="6">{{ rows.length ? __("Nothing matches") : __("Nothing here. All good.") }}</td></tr></tbody>
				</table></div>
				<p v-if="rows && total > rows.length" class="sa-note">{{ __("The first {0} of {1}", [rows.length, total]) }}</p>
			</div>
		</template>
	</div>
</template>
<script setup>
import { computed, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import PlaceBar from "./PlaceBar.vue";
import { call, day, finder, qty, STATUS_COLOR, use_place } from "./utils.js";
const props = defineProps({ boot: Object, code: String });
defineEmits(["go"]);
const profile = props.boot.profile.name;
const { place } = use_place(props.boot);
// name, what it means, serious
const KINDS = [
	["Below Min", "Bins with less of an item than its Min Qty.", true], ["Expiring", "Batches in the bins that expire soon or have expired.", true], ["Blocked Stock", "Stock in bins that are Blocked or in Quarantine."],
	["Over Max", "Bins with more than the Max Qty of an item, or more than their Capacity."], ["Unassigned", "Items that have a location, with stock that is in no bin yet."], ["Count Due", "Bins whose last count is too long ago."],
];
const NEXT = { "Below Min": ["Replenish", "replenish", "Replenish"], Unassigned: ["Put Away", "put-away", "Move and Put Away"], "Count Due": ["Cycle Counts", "cycle", "Start and Submit Audits"] };
const n = shallowRef(null);
const rows = shallowRef(null);
const total = ref(0);
const find = ref("");
const hits = computed(() => {
	const fits = finder(find.value);
	return rows.value.filter((r) => fits(r.location, r.item_code, r.item_name, r.lot, r.status, r.klass));
});
const kind = computed(() => (KINDS.some((k) => k[0] === props.code) ? props.code : n.value ? (KINDS.find((k) => n.value[k[0]]) || KINDS[0])[0] : ""));
const info = computed(() => KINDS.find((k) => k[0] === kind.value));
const next = computed(() => NEXT[kind.value]);
let seq = 0;
async function load() {
	if (!place.warehouse) return (n.value = null);
	n.value = await call("insight.alerts", { profile, warehouse: place.warehouse });
	load_rows();
}
async function load_rows() {
	rows.value = null;
	const mine = ++seq;
	if (!kind.value || !place.warehouse) return;
	const r = await call("insight.alerts", { profile, warehouse: place.warehouse, kind: kind.value });
	if (mine !== seq) return;
	rows.value = r.rows;
	total.value = r.total;
}
load();
watch(() => place.warehouse, () => ((n.value = null), load()));
watch(() => props.code, () => n.value && load_rows());
function save_file() {
	const keys = [...new Set(rows.value.flatMap((r) => Object.keys(r)))];
	frappe.tools.downloadify([keys, ...hits.value.map((r) => keys.map((k) => r[k] ?? ""))], null, `${kind.value} ${place.warehouse}`);
}
</script>
