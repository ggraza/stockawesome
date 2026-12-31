<template>
	<div class="sa-lookup">
		<input ref="el" class="sa-input" autocomplete="off" role="combobox" :aria-expanded="open" :disabled="disabled" :placeholder="placeholder || HINT[doctype]" :value="open ? text : label || modelValue || ''"
			@focus="start" @click="start" @input="typed" @blur="stop" @keydown="on_key" />
		<button v-if="modelValue && !disabled && !required" class="sa-lookup-x" tabindex="-1" :title="__('Clear')" @mousedown.prevent="pick(null)"><Icon name="close" /></button>
		<ul v-if="open" class="sa-lookup-list">
			<li v-for="(o, i) in options" :key="o.value" :class="{ on: i === at }" @mousedown.prevent="pick(o)" @mouseenter="at = i">
				<b>{{ o.label || o.value }}</b><small v-if="o.description">{{ o.description }}</small>
			</li>
			<li v-if="!options.length" class="none">{{ loading ? __("Searching...") : __("No match") }}</li>
		</ul>
	</div>
</template>
<script setup>
import { ref } from "vue";
import Icon from "./Icon.vue";
import { call, switches } from "./utils.js";
const props = defineProps({ doctype: String, modelValue: String, label: String, warehouse: String, disabled: Boolean, required: Boolean, placeholder: String });
const emit = defineEmits(["pick"]);
const HINT = { Supplier: __("Name, phone, tax ID ..."), "Storage Location": __("Any words, e.g. A01 L2") };
const el = ref(null);
const open = ref(false);
const loading = ref(false);
const text = ref("");
const options = ref([]);
const at = ref(0);
let timer, seq = 0;
let enter_waiting = false; // Enter pressed before the search answered: take the first result when it does

function search() {
	const mine = ++seq;
	clearTimeout(timer);
	loading.value = true;
	call("search.choose", { profile: switches.profile, doctype: props.doctype, txt: text.value, warehouse: props.warehouse || undefined })
		.then((r) => {
			if (mine !== seq) return;
			options.value = r || [];
			at.value = 0;
			if (enter_waiting && open.value && options.value.length) pick(options.value[0]);
			enter_waiting = false;
		})
		.finally(() => mine === seq && (loading.value = false));
}
function start() {
	if (open.value || props.disabled) return;
	text.value = "";
	options.value = [];
	open.value = true;
	search();
}
function typed(e) {
	text.value = e.target.value;
	open.value = true;
	loading.value = true;
	enter_waiting = false;
	clearTimeout(timer);
	timer = setTimeout(search, 200);
}
function stop() {
	open.value = false;
}
function pick(o) {
	open.value = false;
	emit("pick", o ? o.value : null, o ? o.label || o.value : null);
}
function on_key(e) {
	if (!open.value) {
		if (e.key === "ArrowDown") start();
		return;
	}
	const n = options.value.length;
	if (e.key === "ArrowDown" && n) at.value = (at.value + 1) % n;
	else if (e.key === "ArrowUp" && n) at.value = (at.value + n - 1) % n;
	else if (e.key === "Enter") loading.value ? (enter_waiting = true) : n && pick(options.value[at.value]);
	else if (e.key === "Escape") open.value = false;
	else return;
	e.preventDefault();
}
defineExpose({ focus: () => el.value.focus() });
</script>
