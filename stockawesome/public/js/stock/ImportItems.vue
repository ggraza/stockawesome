<template>
	<Modal solid :title="__('Import Item Locations into {0}', [warehouse])" :width="860" @close="$emit('close')">
		<template v-if="!result">
			<p class="sa-note">{{ __("Copy the rows in Excel and paste them here, or choose a CSV file. Columns: Item Code or Barcode, Location, Primary (Yes), Min Qty, Max Qty. A heading row is skipped.") }}</p>
			<textarea v-model="text" class="sa-input sa-paste" rows="12" data-autofocus :placeholder="'ITEM-001\tMS-GF-A01-L2\tYes\t5\t50'" :aria-label="__('Rows')" />
			<div class="sa-inline"><label class="sa-btn small"><Icon name="up" />{{ __("CSV file") }}<input type="file" accept=".csv,.txt,text/csv" hidden @change="read" /></label><small>{{ __("{0} rows", [rows.length]) }}</small></div>
		</template>
		<template v-else>
			<div class="sa-tiles mini"><div class="sa-tile"><span>{{ __("Ready") }}</span><b>{{ good.length }}</b></div><div class="sa-tile"><span>{{ __("With an error") }}</span><b>{{ result.length - good.length }}</b></div></div>
			<p v-if="good.length < result.length" class="sa-warn">{{ __("Rows with an error are left out. Go back to correct them.") }}</p>
			<div class="sa-scroll tall"><table class="sa-plain still"><thead><tr><th class="r">{{ __("Row") }}</th><th>{{ __("Item") }}</th><th>{{ __("Location") }}</th><th>{{ __("Result") }}</th></tr></thead>
				<tbody><tr v-for="r in sorted" :key="r.row"><td class="r">{{ r.row }}</td><td>{{ r.item }}<small v-if="r.item_name && r.item_name !== r.item" class="block">{{ r.item_name }}</small></td><td class="code">{{ r.location }}</td><td><span class="sa-chip wrap" :class="r.ok ? 'green' : 'red'">{{ r.what }}</span></td></tr></tbody>
			</table></div>
		</template>
		<template #footer>
			<button class="sa-btn" @click="result ? (result = null) : $emit('close')">{{ result ? __("Back") : __("Cancel") }}</button>
			<button v-if="!result" class="sa-btn primary" :disabled="busy || !rows.length" @click="run(0)">{{ __("Check {0} rows", [rows.length]) }}</button>
			<button v-else class="sa-btn success" :disabled="busy || !good.length" @click="run(1)">{{ __("Save {0} rows", [good.length]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { alert, call } from "./utils.js";
const props = defineProps({ boot: Object, warehouse: String });
const emit = defineEmits(["close", "done"]);
const text = ref("");
const result = shallowRef(null);
const busy = ref(false);
const rows = computed(() => {
	const tabs = text.value.includes("\t");
	const lines = tabs ? text.value.split(/\r?\n/).map((l) => l.split("\t")) : text.value.trim() ? frappe.utils.csv_to_array(text.value) : [];
	const out = lines.map((c) => c.map((v) => String(v ?? "").trim())).filter((c) => c.some(Boolean));
	if (out.length && /^(item|barcode|sku)/i.test(out[0][0]) && /^(location|storage|bin)/i.test(out[0][1] || "")) out.shift();
	return out.map(([item, location, primary, min, max]) => ({ item, location, primary, min, max }));
});
const good = computed(() => result.value.filter((r) => r.ok));
const sorted = computed(() => [...result.value].sort((a, b) => a.ok - b.ok || a.row - b.row));
async function read(e) {
	const file = e.target.files[0];
	if (file) text.value = await file.text();
}
async function run(save) {
	if (busy.value) return;
	busy.value = true;
	try {
		// only the rows that passed the check are saved
		const send = save ? good.value.map((r) => rows.value[r.row - 1]) : rows.value;
		const r = await call("mapping.import_rows", { profile: props.boot.profile.name, warehouse: props.warehouse, rows: JSON.stringify(send), save }, { post: true, freeze: true });
		if (!save) return (result.value = r);
		const n = r.filter((x) => x.ok).length;
		alert(n < r.length ? __("{0} rows saved, {1} not", [n, r.length - n]) : __("{0} rows saved", [n]), n < r.length ? "orange" : "green");
		emit("done");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
