<template>
	<Modal solid :title="source ? __('Move from {0}', [source]) : __('Put away')" :width="600" @close="$emit('close')">
		<div v-if="!s" class="sa-empty">{{ __("Loading...") }}</div>
		<template v-else>
			<p class="sa-note"><b>{{ s.item_name }}</b> · {{ s.item_code }} · {{ __("{0} here", [`${qty(available)} ${s.stock_uom}`]) }}</p>
			<div class="sa-form2">
				<div class="field wide"><span>{{ __("To") }} <em>*</em></span><LocationInput ref="box" v-model="target" :places="places.filter((p) => p.name !== source)" :first="s.bins.map((b) => b.storage_location)" @enter="qty_box && qty_box.focus()" /></div>
				<label v-if="!s.lot_type"><span>{{ __("Qty") }} ({{ s.stock_uom }})</span><input ref="qty_box" v-model="n" type="number" min="0" step="any" class="sa-input" @keydown.enter.prevent="save" /></label>
				<label :class="{ wide: s.lot_type }"><span>{{ __("Remarks") }}</span><input v-model="remarks" class="sa-input" maxlength="140" /></label>
				<div v-if="s.lot_type" class="field wide"><span>{{ __(s.lot_type) }}</span>
					<div class="sa-scroll tall"><table class="sa-plain still"><tbody><tr v-for="l in lots" :key="l.lot"><td class="tick"><input v-model="l.on" type="checkbox" :aria-label="l.lot" /></td><td>{{ l.lot }}</td><td class="r">{{ qty(l.qty) }}</td><td v-if="s.lot_type === 'Batch'" class="qty"><input v-model="l.move" type="number" min="0" step="any" class="sa-input" :disabled="!l.on" :aria-label="__('Qty of {0}', [l.lot])" /></td></tr></tbody></table></div>
				</div>
			</div>
			<p v-if="room !== null && moving > room" class="sa-warn">{{ __("This bin has room for {0} more until its maximum.", [qty(Math.max(room, 0))]) }}</p>
		</template>
		<template #footer>
			<button v-if="source" class="sa-btn" :disabled="busy || !moving || moving > available" :title="__('Take it out of the bin without a new location')" @click="save(null)">{{ __("Make Unassigned") }}</button>
			<span class="sa-grow" />
			<button class="sa-btn" @click="$emit('close')">{{ __("Cancel") }}</button>
			<button class="sa-btn success" :disabled="busy || !target || !moving || moving > available" @click="save">{{ __("Move {0}", [qty(moving)]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, nextTick, ref, shallowRef } from "vue";
import LocationInput from "./LocationInput.vue";
import Modal from "./Modal.vue";
import { alert, call, qty } from "./utils.js";
const props = defineProps({ boot: Object, warehouse: String, places: Array, item_code: String, source: String, start: Number });
const emit = defineEmits(["close", "done"]);
const s = shallowRef(null);
const target = ref("");
const n = ref("");
const remarks = ref("");
const lots = ref([]);
const busy = ref(false);
const box = ref(null);
const qty_box = ref(null);
const profile = props.boot.profile.name;
call("mapping.item_stock", { profile, warehouse: props.warehouse, item_code: props.item_code }).then((r) => {
	s.value = r;
	const here = props.source ? r.bins.find((b) => b.storage_location === props.source)?.lots || [] : r.unassigned;
	lots.value = here.map((l) => ({ ...l, on: here.length === 1, move: l.qty }));
	n.value = Math.min(props.start || available.value, available.value) || "";
	nextTick(() => box.value.focus());
});
const available = computed(() => lots.value.reduce((t, l) => t + l.qty, 0));
const moving = computed(() => (!s.value ? 0 : s.value.lot_type ? lots.value.filter((l) => l.on).reduce((t, l) => t + (Number(l.move) || 0), 0) : Number(n.value) || 0));
const room = computed(() => {
	const b = s.value && s.value.bins.find((x) => x.storage_location === target.value);
	return b && b.max_qty ? b.max_qty - b.bin_qty : null;
});
async function save(to) {
	const goal = to === null ? null : target.value;
	if (busy.value || !moving.value || (to !== null && !goal)) return;
	busy.value = true;
	try {
		const list = s.value.lot_type ? lots.value.filter((l) => l.on && Number(l.move) > 0).map((l) => ({ lot: l.lot, qty: l.move })) : [{ qty: n.value }];
		await call("mapping.move", { profile, warehouse: props.warehouse, item_code: props.item_code, lots: JSON.stringify(list), source: props.source, target: goal, remarks: remarks.value }, { post: true });
		alert(goal ? __("{0} moved to {1}", [qty(moving.value), goal]) : __("{0} is Unassigned now", [qty(moving.value)]));
		emit("done");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
