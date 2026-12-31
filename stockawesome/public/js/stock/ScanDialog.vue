<template>
	<Modal solid :title="__('Enter Item Details (Row #{0})', [no])" :width="520" @close="$emit('close')">
		<form class="sa-scanform" @submit.prevent="save('add')">
			<label><span>{{ __("Scan Barcode") }}</span><input class="sa-input" disabled :value="q.code || q.item.barcode || q.item.item_code" /></label>
			<label><span>{{ __("Row No") }}</span><input class="sa-input" disabled :value="row ? no : __('{0} (new)', [no])" /></label>
			<label class="wide"><span>{{ __("Item") }}</span><input class="sa-input" disabled :value="q.item.item_name === q.item.item_code ? q.item.item_code : `${q.item.item_code}: ${q.item.item_name}`" /></label>
			<div class="wide field"><span>{{ __("Storage Location") }}</span>
				<div class="sa-lookup"><LocationInput v-model="q.location" :places="places" :first="q.bins.map((b) => b.name)" :placeholder="__('In no bin')" @enter="num.focus()" /><button v-if="q.location" type="button" class="sa-lookup-x" tabindex="-1" :title="__('In no bin')" @click="q.location = ''"><Icon name="close" /></button></div>
				<small v-if="where">{{ where }}</small></div>
			<label v-if="q.need_batch" class="wide"><span>{{ __("Batch") }} <em>*</em></span><input v-model.trim="q.lot" class="sa-input" list="sa-batches2" :data-autofocus="true" @keydown.enter.prevent="num.focus()" /><datalist id="sa-batches2"><option v-for="x in q.batches" :key="x" :value="x" /></datalist></label>
			<label v-else-if="q.lot" class="wide"><span>{{ __("Batch or Serial No") }}</span><input class="sa-input" disabled :value="q.lot" /></label>
			<label :class="{ wide: system === null }"><span>{{ __("Existing Qty") }}</span><input class="sa-input" disabled :value="qty(existing)" /></label>
			<label v-if="system !== null"><span>{{ __("System Qty") }}</span><input class="sa-input" disabled :value="qty(system)" /></label>
			<label class="wide"><span>{{ q.factor !== 1 ? __("Add Qty in {0} (1 = {1} {2})", [q.uom, qty(q.factor), q.item.stock_uom]) : __("Add Qty ({0})", [q.item.stock_uom]) }} <em>*</em></span><input ref="num" v-model="q.qty" type="text" inputmode="decimal" autocomplete="off" class="sa-input big" :data-autofocus="q.need_batch ? undefined : true" /></label>
			<div class="wide total" aria-live="polite"><span>{{ __("Total Physical Qty") }}</span><b>{{ qty(total) }} <small>{{ q.item.stock_uom }}</small></b></div>
			<button type="submit" hidden />
		</form>
		<template #footer><button class="sa-btn" @click="$emit('close')">{{ __("Cancel") }}</button><button v-if="existing" class="sa-btn" :disabled="!valid" :title="__('The total becomes what you typed, the existing quantity is replaced')" @click="save('set')">{{ __("Replace") }}</button><button class="sa-btn success" :disabled="!valid" @click="save('add')">{{ __("Set") }}</button></template>
	</Modal>
</template>
<script setup>
import { computed, reactive, ref } from "vue";
import Icon from "./Icon.vue";
import LocationInput from "./LocationInput.vue";
import Modal from "./Modal.vue";
import { alert, qty } from "./utils.js";
// count(item_code, lot, location): {row, qty, no} from the table, with what is still being saved
const props = defineProps({ ask: Object, places: Array, count: Function });
const emit = defineEmits(["save", "close"]);
const q = reactive({ qty: "", ...props.ask });
const num = ref(null);
const found = computed(() => props.count(q.item.item_code, q.lot, q.location));
const row = computed(() => found.value.row);
const no = computed(() => found.value.no);
const existing = computed(() => found.value.qty || 0);
const bin = computed(() => q.bins.find((b) => b.name === q.location));
const system = computed(() => (row.value && row.value.system !== null && row.value.system !== undefined ? row.value.system : bin.value && bin.value.qty !== undefined && !q.lot ? bin.value.qty : null));
const where = computed(() => (bin.value && bin.value.primary ? __("Primary bin of this item") : q.location && !bin.value ? __("Not a bin of this item so far") : ""));
const typed = computed(() => (String(q.qty).trim() === "" ? NaN : Number(String(q.qty).trim().replace(",", "."))));
const total = computed(() => existing.value + (typed.value || 0) * q.factor);
const valid = computed(() => typed.value >= 0 && (!q.need_batch || q.lot));
function save(mode) {
	if (/^\d{7,}$/.test(String(q.qty).trim())) {
		// the scanner was used while the popup was open
		q.qty = "";
		return alert(__("That was a barcode, not a quantity. Enter the quantity first, then scan the next item."), "orange");
	}
	if (!valid.value) return num.value.focus();
	emit("save", { item_code: q.item.item_code, lot: q.lot || "", location: q.location || "", qty: typed.value * q.factor, mode });
}
</script>
