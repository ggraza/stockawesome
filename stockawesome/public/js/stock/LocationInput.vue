<template>
	<div class="sa-lookup">
		<input ref="el" class="sa-input" autocomplete="off" role="combobox" :aria-expanded="open" :aria-label="__('Location')" :placeholder="placeholder || __('Scan or choose a location')" :value="open ? text : modelValue"
			@focus="start" @click="start" @input="typed" @blur="open = false" @keydown="on_key" />
		<ul v-if="open" class="sa-lookup-list">
			<li v-for="(o, i) in options" :key="o.name" :class="{ on: i === at }" @mousedown.prevent="pick(o)" @mouseenter="at = i"><b>{{ o.name }}</b><small>{{ hint(o) }}</small></li>
			<li v-if="!options.length" class="none">{{ __("No location matches") }}</li>
		</ul>
	</div>
</template>
<script setup>
import { computed, ref } from "vue";
import { alert, finder } from "./utils.js";
// first: names to show at the top, e.g. where the item is already; slots: also slots that have bins (for All Bins)
const props = defineProps({ modelValue: String, places: Array, first: { type: Array, default: () => [] }, slots: Boolean, placeholder: String });
const emit = defineEmits(["update:modelValue", "enter"]);
const el = ref(null);
const open = ref(false);
const text = ref("");
const at = ref(0);
const usable = computed(() => (props.places || []).filter((p) => (props.slots || !p.group) && p.status !== "Blocked"));
const options = computed(() => {
	const fits = finder(text.value);
	const hits = usable.value.filter((p) => fits(p.name, p.title, p.floor, p.slot, p.bin, p.type));
	if (props.first.length) hits.sort((a, b) => props.first.includes(b.name) - props.first.includes(a.name));
	return hits.slice(0, 30);
});
const hint = (o) => [props.first.includes(o.name) ? __("Has this item") : "", o.group ? __("Slot, all bins") : "", o.title, o.floor, o.status !== "Active" ? __(o.status) : ""].filter(Boolean).join(" · ");
function start() {
	if (open.value) return;
	text.value = "";
	at.value = 0;
	open.value = true;
}
function typed(e) {
	text.value = e.target.value;
	at.value = 0;
	open.value = true;
}
function pick(o) {
	open.value = false;
	emit("update:modelValue", o.name);
}
function on_key(e) {
	if (e.key === "Enter") {
		e.preventDefault();
		const code = text.value.trim().toUpperCase();
		if (!open.value || (!code && props.modelValue)) {
			open.value = false;
			return props.modelValue && emit("enter");
		}
		const exact = usable.value.find((p) => p.name.toUpperCase() === code);
		const o = exact || (code && options.value[at.value]);
		if (o) {
			pick(o);
			emit("enter");
		} else if (code) {
			alert(__("{0} is not a location you can use here", [frappe.utils.escape_html(code)]), "orange");
			el.value.select();
		}
		return;
	}
	const n = options.value.length;
	if (e.key === "ArrowDown" && open.value && n) at.value = (at.value + 1) % n;
	else if (e.key === "ArrowUp" && open.value && n) at.value = (at.value + n - 1) % n;
	else if (e.key === "Escape" && open.value) open.value = false;
	else return;
	e.preventDefault();
	e.stopPropagation();
}
defineExpose({ focus: () => el.value.focus() });
</script>
