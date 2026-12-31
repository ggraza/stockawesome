<template>
	<Modal solid :title="row.name ? row.name : __('New {0}', [__(row.level)])" :width="620" @close="$emit('close')">
		<form class="sa-form2" @submit.prevent="save">
			<p v-if="!row.name && row.parent" class="sa-note wide">{{ __("Inside {0}", [row.parent]) }}</p>
			<label><span>{{ __("Name") }}<em v-if="row.level === 'Building' || row.level === 'Floor'"> *</em></span><input v-model="f.location_name" class="sa-input" maxlength="100" data-autofocus @input="!own && !row.name && named && (f.code = short_code(f.location_name))" /></label>
			<label><span>{{ __("Short Code") }} <em v-if="!row.name">*</em></span><input :value="f.code" class="sa-input" maxlength="20" :disabled="!!row.name" @input="f.code = $event.target.value = clean($event.target.value); own = true" /><small v-if="row.name">{{ __("Use Change Codes to change it") }}</small></label>
			<label><span>{{ __("Type") }}</span><select v-model="f.location_type" class="sa-input"><option value="Rack">{{ __("Rack") }}</option><option value="Floor Area">{{ __("Floor Area") }}</option></select></label>
			<label><span>{{ __("Status") }}</span><select v-model="f.status" class="sa-input"><option v-for="s in ['Active', 'Blocked', 'Quarantine']" :key="s" :value="s">{{ __(s) }}</option></select></label>
			<label><span>{{ __("Order") }}</span><input v-model.number="f.sequence" type="number" min="0" class="sa-input" /></label>
			<label v-if="['Slot', 'Bin'].includes(row.level)"><span>{{ __("Capacity") }}</span><input v-model.number="f.capacity" type="number" min="0" step="any" class="sa-input" /><small>{{ __("Pieces that fit, all items together. 0 = go by Max Qty") }}</small></label>
			<label class="sa-toggle line"><span>{{ __("Disabled") }}</span><input type="checkbox" role="switch" :checked="!!f.disabled" @change="f.disabled = $event.target.checked ? 1 : 0" /></label>
			<div v-if="row.level === 'Building'" class="field wide"><span>{{ __("Allowed In") }}</span>
				<div v-for="(a, i) in f.allowed_in" :key="i" class="sa-inline">
					<Choose v-model="a.company" :options="companies(a)" :label="__('Company')" @change="a.warehouse = ''" />
					<Choose v-model="a.warehouse" :all="__('All warehouses')" :options="warehouses(a)" :label="__('Warehouse')" />
					<button type="button" class="sa-iconbtn" :title="__('Remove')" @click="f.allowed_in.splice(i, 1)"><Icon name="trash" /></button>
				</div>
				<div class="sa-inline"><small>{{ f.allowed_in.length ? __("Only these can use the building.") : __("Every company and warehouse can use it.") }}</small><button type="button" class="sa-btn small" @click="f.allowed_in.push({ company: boot.profile.company, warehouse: '' })"><Icon name="plus" />{{ __("Limit") }}</button></div>
			</div>
			<label class="wide"><span>{{ __("Remarks") }}</span><textarea v-model="f.remarks" class="sa-input" rows="2" /></label>
			<button type="submit" hidden />
		</form>
		<template #footer><button class="sa-btn" @click="$emit('close')">{{ __("Cancel") }}</button><button class="sa-btn success" :disabled="busy || !f.code || (named && !f.location_name.trim())" @click="save">{{ __("Save") }}</button></template>
	</Modal>
</template>
<script setup>
import { reactive, ref } from "vue";
import Choose from "./Choose.vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { alert, call, clean, short_code } from "./utils.js";
const props = defineProps({ boot: Object, row: Object });
const emit = defineEmits(["close", "saved"]);
const r = props.row;
const named = ["Building", "Floor"].includes(r.level);
const own = ref(false);
const busy = ref(false);
const mine = new Set(props.boot.companies.map((c) => c.name));
const f = reactive({
	location_name: r.location_name || "", code: r.code || "", location_type: r.location_type || "Rack", status: r.status || "Active",
	sequence: r.sequence || 0, capacity: r.capacity || 0, disabled: r.disabled || 0, remarks: r.remarks || "",
	// the server keeps the rows of companies outside this profile
	allowed_in: (r.allowed_in || []).filter((a) => mine.has(a.company)).map((a) => ({ company: a.company, warehouse: a.warehouse || "" })),
});
const companies = () => [...mine];
const warehouses = (a) => [...new Set([...(props.boot.companies.find((c) => c.name === a.company) || { warehouses: [] }).warehouses, a.warehouse].filter(Boolean))];
async function save() {
	if (busy.value || !f.code) return;
	busy.value = true;
	try {
		const location = { ...f, name: r.name, level: r.level, parent: r.parent };
		if (r.level !== "Building") delete location.allowed_in;
		const name = await call("locations.save", { profile: props.boot.profile.name, location: JSON.stringify(location) }, { post: true });
		alert(__("Saved {0}", [name]));
		emit("saved");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
