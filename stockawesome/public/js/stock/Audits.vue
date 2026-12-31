<template>
	<AuditView v-if="code" :key="code === made ? 'new' : code" :boot="boot" :name="code" :table="form" @back="$emit('go', page)" @open="(name) => ((made = ''), $emit('go', page, name))" @born="(name) => ((made = name), $emit('go', page, name))" />
	<div v-else>
		<div class="sa-card sa-headbar sa-sticky">
			<h2>{{ form || !boot.profile.audit_form ? __("Stock Audit") : __("Audits by Bin") }} <small v-if="d">{{ d.total }}</small></h2>
			<button v-if="lead" class="sa-btn primary" @click="form ? $emit('go', page, 'new') : (create = true)"><Icon name="plus" />{{ __("New Audit") }}</button>
			<button v-if="lead && boot.profile.use_location_ledger" class="sa-btn" @click="$emit('go', 'cycle')"><Icon name="clock" />{{ __("Cycle Counts") }}</button>
			<div class="sa-search"><Icon name="search" /><input v-model="find" type="search" :placeholder="__('Search')" :aria-label="__('Search')" /></div>
			<div class="sa-seg"><button v-for="s in SHOW" :key="s[0]" :class="{ on: status === s[0] }" :aria-pressed="status === s[0]" @click="status = s[0]; start = 0; load()">{{ __(s[1]) }}</button></div>
			<button class="sa-iconbtn" :title="__('Refresh')" @click="load"><Icon name="refresh" /></button>
		</div>
		<div class="sa-card sa-listbox tree" :class="{ busy }">
			<table class="sa-list">
				<thead><tr><th>{{ __("Audit") }}</th><th>{{ __("Status") }}</th><th>{{ __("Warehouse") }}</th><th class="hide-s">{{ __("Part") }}</th><th class="hide-s">{{ __("Purpose") }}</th><th class="hide-s">{{ __("Date") }}</th><th v-if="boot.can['See Stock Value']" class="r hide-s">{{ __("Value Difference") }}</th><th class="hide-s">{{ __("Started By") }}</th></tr></thead>
				<tbody v-if="d">
					<tr v-for="r in d.rows" :key="r.name">
						<td class="code"><a v-if="r.ours" href="#" @click.prevent="$emit('go', form && !r.sa_table && !r.docstatus && boot.profile.audit_bins ? 'audits' : page, r.name)">{{ r.name }}</a><a v-else :href="doc_link('Stock Audit', r.name)" target="_blank">{{ r.name }} <Icon name="link" class="sa-ext" /></a><small v-if="r.remarks" class="block">{{ r.remarks }}</small></td>
						<td><span class="sa-chip" :class="AUDIT_COLOR[r.status]">{{ __(r.status) }}</span></td><td>{{ r.warehouse }}</td>
						<td class="hide-s">{{ r.ours ? [r.scope || (r.bins ? __("{0} bins", [r.bins]) : ""), r.item_group].filter(Boolean).join(" · ") || __("Whole warehouse") : r.item_group || "" }}</td><td class="hide-s">{{ __(r.purpose || "") }}</td><td class="hide-s">{{ day(r.posting_date) }}</td>
						<td v-if="boot.can['See Stock Value']" class="r hide-s">{{ r.value !== null && r.docstatus ? money(r.value) : "" }}</td><td class="hide-s">{{ r.owner }}</td>
					</tr>
					<tr v-if="!d.rows.length"><td class="none" colspan="8">{{ find ? __("Nothing matches") : status ? __("No open audit") : __("No audits yet") }}</td></tr>
				</tbody>
			</table>
		</div>
		<div v-if="d && d.total > 50" class="sa-pager"><button class="sa-btn small" :disabled="!start" @click="start -= 50; load()">{{ __("Previous") }}</button><span>{{ start + 1 }} - {{ Math.min(start + 50, d.total) }} / {{ d.total }}</span><button class="sa-btn small" :disabled="start + 50 >= d.total" @click="start += 50; load()">{{ __("Next") }}</button></div>

		<Modal v-if="create" solid :title="__('New Audit')" :width="640" @close="create = false">
			<form class="sa-form2" @submit.prevent="save">
				<PlaceBar :boot="boot" />
				<label><span>{{ __("Purpose") }}</span><select v-model="n.purpose" class="sa-input"><option value="Stock Reconciliation">{{ __("Stock Reconciliation") }}</option><option value="Surprise Audit">{{ __("Surprise Audit") }}</option></select><small>{{ n.purpose === "Surprise Audit" ? __("Only shows the differences. Stock does not change.") : __("The differences can be corrected in ERPNext afterwards.") }}</small></label>
				<label class="sa-toggle line"><span>{{ __("Blind Count") }}</span><input type="checkbox" role="switch" :checked="n.blind" @change="n.blind = $event.target.checked" /></label>
				<label v-if="boot.profile.use_location_ledger"><span>{{ __("Only this building, floor, slot or bin") }}</span><Lookup doctype="Storage Location" :warehouse="place.warehouse" :model-value="n.scope" :placeholder="__('Whole warehouse')" @pick="(v) => (n.scope = v || '')" /></label>
				<label><span>{{ __("Only this Item Group") }}</span><Lookup doctype="Item Group" :model-value="n.item_group" :placeholder="__('All')" @pick="(v) => (n.item_group = v || '')" /></label>
				<label class="wide"><span>{{ __("Remarks") }}</span><input v-model="n.remarks" class="sa-input" maxlength="140" /></label>
				<button type="submit" hidden />
			</form>
			<template #footer><button class="sa-btn" @click="create = false">{{ __("Cancel") }}</button><button class="sa-btn success" :disabled="busy || !place.warehouse" @click="save">{{ __("Start") }}</button></template>
		</Modal>
	</div>
</template>
<script setup>
import { reactive, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import Lookup from "./Lookup.vue";
import Modal from "./Modal.vue";
import PlaceBar from "./PlaceBar.vue";
import AuditView from "./AuditView.vue";
import { AUDIT_COLOR, call, day, doc_link, money, use_place } from "./utils.js";
const props = defineProps({ boot: Object, code: String, form: Boolean });
const emit = defineEmits(["go"]);
// form: the audits with a table of items; without it those that are counted bin by bin
const page = props.form ? "stock-audit" : "audits";
const made = ref("");
const profile = props.boot.profile.name;
const lead = props.boot.can["Start and Submit Audits"];
const { place } = use_place(props.boot);
const SHOW = [["Open", "Open"], ["", "All"]];
const status = ref("Open");
const start = ref(0);
const find = ref("");
let timer;
watch(find, () => {
	clearTimeout(timer);
	timer = setTimeout(() => ((start.value = 0), load()), 300);
});
const d = shallowRef(null);
const busy = ref(false);
const create = ref(false);
const n = reactive({ purpose: "Stock Reconciliation", blind: !!props.boot.profile.blind_count, scope: "", item_group: "", remarks: "" });
async function load() {
	busy.value = true;
	try {
		d.value = await call("audit.list_audits", { profile, start: start.value, status: status.value || undefined, table: props.form ? 1 : 0, txt: find.value });
	} finally {
		busy.value = false;
	}
}
watch(() => props.code, (c) => c || load(), { immediate: true });
async function save() {
	if (busy.value || !place.warehouse) return;
	busy.value = true;
	try {
		const name = await call("audit.start", { profile, warehouse: place.warehouse, purpose: n.purpose, scope: n.scope || undefined, item_group: n.item_group || undefined, blind: n.blind ? 1 : 0, remarks: n.remarks }, { post: true });
		create.value = false;
		Object.assign(n, { scope: "", item_group: "", remarks: "" });
		emit("go", "audits", name);
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
