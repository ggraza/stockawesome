<template>
	<Modal solid :title="step === 1 ? __('Auto Create Locations') : __('Check and confirm')" :width="920" @close="$emit('close')">
		<form v-if="step === 1" @submit.prevent="next">
			<div class="sa-form2">
				<label><span>{{ __("Building") }} <em>*</em></span><input v-model="f.building_name" class="sa-input" maxlength="100" data-autofocus @input="auto_code('building')" /></label>
				<label><span>{{ __("Building Code") }} <em>*</em></span><input :value="f.building_code" class="sa-input" maxlength="20" @input="set_code('building', $event)" /></label>
				<label><span>{{ __("Floor") }} <em>*</em></span><input v-model="f.floor_name" class="sa-input" maxlength="100" @input="auto_code('floor')" /></label>
				<label><span>{{ __("Floor Code") }} <em>*</em></span><input :value="f.floor_code" class="sa-input" maxlength="20" @input="set_code('floor', $event)" /></label>
				<label class="wide"><span>{{ __("Slots") }} <em>*</em></span><input v-model="f.slots" class="sa-input" placeholder="A-H, X, Y, Z" /><small>{{ __("Letters, ranges or your own codes: A-H, X, Y, Z or A01-A12 or A01, A02, B01") }}</small></label>
				<label><span>{{ __("Positions per Slot Letter") }}</span><input v-model.number="f.positions" type="number" min="0" max="99" class="sa-input" /><small>{{ __("3 = A01, A02, A03. 0 = letters only: A, B, C") }}</small></label>
				<label><span>{{ __("Slot Number Digits") }}</span><select v-model="f.digits" class="sa-input"><option value="1">1 (A1)</option><option value="2">2 (A01)</option><option value="3">3 (A001)</option></select></label>
				<div class="field"><span>{{ __("Bins per Slot") }}</span>
					<div class="sa-seg"><button v-for="n in [3, 4, 5]" :key="n" type="button" :class="{ on: f.bins === n }" :aria-pressed="f.bins === n" @click="f.bins = n">{{ n }}</button><input v-model.number="f.bins" type="number" min="1" max="30" class="sa-input" :aria-label="__('Bins per Slot')" /></div>
				</div>
				<label><span>{{ __("Bin Prefix") }}</span><input :value="f.prefix" class="sa-input" maxlength="5" @input="f.prefix = $event.target.value = clean($event.target.value)" /><small>{{ __("L = L1, L2, L3") }}</small></label>
				<label><span>{{ __("Type") }}</span><select v-model="f.location_type" class="sa-input"><option value="Rack">{{ __("Rack") }}</option><option value="Floor Area">{{ __("Floor Area") }}</option></select></label>
				<label><span>{{ __("Series") }}</span><input v-model="f.pattern" class="sa-input" /><small>{{ __("For a new building. An existing building keeps its own series.") }}</small></label>
				<div class="field wide"><span>{{ __("Allowed In") }}</span>
					<div v-for="(a, i) in f.allowed_in" :key="i" class="sa-inline">
						<Choose v-model="a.company" :options="boot.companies.map((c) => c.name)" :label="__('Company')" @change="a.warehouse = ''" />
						<Choose v-model="a.warehouse" :all="__('All warehouses')" :options="warehouses(a.company)" :label="__('Warehouse')" />
						<button type="button" class="sa-iconbtn" :title="__('Remove')" @click="f.allowed_in.splice(i, 1)"><Icon name="trash" /></button>
					</div>
					<div class="sa-inline"><small>{{ f.allowed_in.length ? __("Only these can use a new building.") : __("Every company and warehouse can use it.") }}</small><button type="button" class="sa-btn small" @click="f.allowed_in.push({ company: boot.profile.company, warehouse: '' })"><Icon name="plus" />{{ __("Limit") }}</button></div>
				</div>
			</div>
			<div class="sa-example">{{ __("Example") }}: <b>{{ example }}</b></div>
			<button type="submit" hidden />
		</form>

		<template v-else>
			<div class="sa-tiles mini">
				<div v-for="t in tiles" :key="t[0]" class="sa-tile"><span>{{ __(t[0]) }}</span><b>{{ t[1] }}</b></div>
			</div>
			<p class="sa-note"><b>{{ f.building_name }}</b> ({{ f.building_code }}) › <b>{{ f.floor_name }}</b> ({{ f.floor_code }}) · {{ __("From {0} to {1}", [p.first, p.last]) }}</p>
			<p v-if="p.building_exists && p.pattern !== f.pattern" class="sa-warn">{{ __("This building exists already and keeps its series {0}.", [p.pattern]) }}</p>
			<p v-if="p.existing" class="sa-warn">{{ __("{0} locations exist already and are skipped.", [p.existing]) }}</p>
			<p class="sa-note">{{ __("You can change every slot and its bins here before creating.") }}</p>
			<div class="sa-scroll tall"><table class="sa-plain still">
				<thead><tr><th>{{ __("Slot") }}</th><th>{{ __("Bins") }}</th><th class="hide-s">{{ __("First code") }}</th><th /></tr></thead>
				<tbody>
					<tr v-for="(s, i) in slots" :key="s.key">
						<td class="slot"><input :value="s.code" class="sa-input" maxlength="20" :aria-label="__('Slot')" @input="s.code = $event.target.value = clean($event.target.value); edited()" /></td>
						<td><input v-model="s.bins" class="sa-input" :aria-label="__('Bins of {0}', [s.code])" @input="edited" /></td>
						<td class="hide-s nw code">{{ first_code(s) }}<span v-if="exists.has(first_code(s))" class="sa-chip">{{ __("Exists") }}</span></td>
						<td class="r"><button class="sa-iconbtn" :title="__('Remove')" @click="slots.splice(i, 1); edited()"><Icon name="trash" /></button></td>
					</tr>
				</tbody>
			</table></div>
			<button class="sa-btn small" @click="add_slot"><Icon name="plus" />{{ __("Add slot") }}</button>
		</template>

		<template #footer>
			<button class="sa-btn" @click="step === 1 ? $emit('close') : (step = 1)">{{ step === 1 ? __("Cancel") : __("Back") }}</button>
			<button v-if="step === 1" class="sa-btn primary" :disabled="busy || !ready" @click="next">{{ __("Preview") }}</button>
			<button v-else-if="changed" class="sa-btn primary" :disabled="busy || !slots.length" @click="check">{{ __("Check changes") }}</button>
			<button v-else class="sa-btn success" :disabled="busy || !total" @click="create"><Icon name="check" />{{ __("Confirm and create {0} locations", [total]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, reactive, ref, shallowRef } from "vue";
import Choose from "./Choose.vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { alert, call, clean, LEVELS, location_id, short_code } from "./utils.js";
const props = defineProps({ boot: Object });
const emit = defineEmits(["close", "done"]);
const d = props.boot.profile;
const f = reactive({
	building_name: "Main Store", building_code: "MS", floor_name: "Ground Floor", floor_code: "GF",
	slots: d.default_slots || "", positions: d.default_positions, digits: d.slot_digits || "2", bins: d.default_bins || 3, prefix: d.bin_prefix || "",
	location_type: "Rack", pattern: d.code_pattern, allowed_in: [],
});
const step = ref(1);
const busy = ref(false);
const changed = ref(false);
const slots = ref([]);
const p = shallowRef(null);
let key = 0;

// the code follows the name until somebody types a code
const own = { building: false, floor: false };
const auto_code = (what) => !own[what] && (f[`${what}_code`] = short_code(f[`${what}_name`]));
function set_code(what, e) {
	f[`${what}_code`] = e.target.value = clean(e.target.value);
	own[what] = !!f[`${what}_code`];
}
const warehouses = (company) => (props.boot.companies.find((c) => c.name === company) || { warehouses: [] }).warehouses;
const ready = computed(() => f.building_name.trim() && f.building_code && f.floor_name.trim() && f.floor_code && f.slots.trim() && f.bins > 0 && f.pattern.trim());
const example = computed(() => {
	const first = clean((f.slots.split(/[,;-]/)[0] || "A").trim()) || "A";
	const slot = f.positions > 0 && !/\d$/.test(first) ? first + "1".padStart(Number(f.digits), "0") : first;
	return location_id(f.pattern, [f.building_code || "?", f.floor_code || "?", slot, `${f.prefix}2`]);
});
const bins_of = (s) => s.bins.split(/[,;\s]+/).map(clean).filter(Boolean);
const first_code = (s) => location_id(p.value.pattern, [f.building_code, f.floor_code, s.code, bins_of(s)[0]].filter(Boolean));
const exists = computed(() => new Set(p.value.exists));
const total = computed(() => LEVELS.reduce((n, l) => n + p.value.new[l], 0));
const tiles = computed(() => [["New buildings", p.value.new.Building], ["New floors", p.value.new.Floor], ["New slots", p.value.new.Slot], ["New bins", p.value.new.Bin]]);
const spec = () => JSON.stringify({ ...f, slots: slots.value.map((s) => ({ code: s.code, bins: bins_of(s) })) });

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
const ask = async () => {
	p.value = await call("locations.preview", { profile: d.name, spec: spec() }, { post: true });
	changed.value = false;
};
const next = () =>
	ready.value &&
	run(async () => {
		const rows = await call("locations.suggest", { profile: d.name, slots: f.slots, positions: f.positions || 0, bins: f.bins, digits: f.digits, prefix: f.prefix });
		slots.value = rows.map((s) => ({ key: ++key, code: s.code, bins: s.bins.join(", ") }));
		await ask();
		step.value = 2;
	});
const check = () => run(ask);
const edited = () => (changed.value = true);
function add_slot() {
	const last = slots.value[slots.value.length - 1];
	slots.value.push({ key: ++key, code: "", bins: last ? last.bins : `${f.prefix}1` });
	edited();
}
const create = () =>
	run(async () => {
		const r = await call("locations.create", { profile: d.name, spec: spec() }, { post: true, freeze: true, freeze_message: __("Creating locations...") });
		alert(__("{0} locations created in {1}", [r.count, r.building]));
		emit("done", r);
	});
</script>
