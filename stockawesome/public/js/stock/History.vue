<template>
	<Modal :title="[__('History'), item_code, location].filter(Boolean).join(' · ')" :width="900" @close="$emit('close')">
		<div class="sa-scroll tall"><table class="sa-plain still">
			<thead><tr><th>{{ __("When") }}</th><th>{{ __("What") }}</th><th v-if="!item_code">{{ __("Item") }}</th><th v-if="!location">{{ __("Location") }}</th><th class="r">{{ __("Qty") }}</th><th class="r">{{ __("Bin Qty After") }}</th><th>{{ __("From / To") }}</th><th class="hide-s">{{ __("User") }}</th></tr></thead>
			<tbody>
				<tr v-for="(r, i) in rows" :key="i"><td class="nw">{{ when(r.creation) }}</td><td>{{ __(r.entry_type) }}<small v-if="r.remarks" class="block">{{ r.remarks }}</small></td><td v-if="!item_code">{{ r.item_code }}</td><td v-if="!location" class="code">{{ r.storage_location }}</td><td class="r" :class="r.qty < 0 ? 'minus' : 'plus'">{{ r.qty > 0 ? "+" : "" }}{{ qty(r.qty) }}<small v-if="r.lot" class="block">{{ r.lot }}</small></td><td class="r">{{ qty(r.balance) }}</td><td><a v-if="r.voucher_no" :href="doc_link(r.voucher_type, r.voucher_no)" target="_blank">{{ r.voucher_no }}</a><template v-else>{{ r.other_location || (["Put Away", "Take Out"].includes(r.entry_type) ? __("Unassigned") : "") }}</template></td><td class="hide-s">{{ r.user }}</td></tr>
				<tr v-if="rows && !rows.length"><td class="none" colspan="8">{{ __("Nothing has moved here yet") }}</td></tr>
			</tbody>
		</table></div>
		<button v-if="more" class="sa-btn small" @click="load">{{ __("Show more") }}</button>
	</Modal>
</template>
<script setup>
import { ref } from "vue";
import Modal from "./Modal.vue";
import { call, doc_link, qty, when } from "./utils.js";
const props = defineProps({ boot: Object, warehouse: String, item_code: String, location: String });
defineEmits(["close"]);
const rows = ref(null);
const more = ref(false);
async function load() {
	const r = await call("mapping.history", { profile: props.boot.profile.name, warehouse: props.warehouse, item_code: props.item_code, location: props.location, start: rows.value ? rows.value.length : 0 });
	rows.value = [...(rows.value || []), ...r];
	more.value = r.length === 50;
}
load();
</script>
