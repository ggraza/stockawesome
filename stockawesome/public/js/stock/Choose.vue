<template>
	<div class="sa-lookup sa-choose">
		<input ref="el" class="sa-input" autocomplete="off" role="combobox" :aria-expanded="open" :aria-label="label" :placeholder="open ? shown || __('Type to search') : placeholder || __('Choose')" :value="open ? text : shown"
			@focus="start" @click="start" @input="typed" @blur="open = false" @keydown="on_key" />
		<Icon name="down" class="caret" />
		<ul v-if="open" class="sa-lookup-list">
			<li v-for="(o, i) in hits" :key="o.value" :class="{ on: i === at }" @mousedown.prevent="pick(o)" @mouseenter="at = i"><b>{{ o.label }}</b></li>
			<li v-if="!hits.length" class="none">{{ __("No match") }}</li>
		</ul>
	</div>
</template>
<script setup>
import { computed, nextTick, ref } from "vue";
import Icon from "./Icon.vue";
import { finder } from "./utils.js";
// A list to choose from, like a select box, that is searched by any words in any order.
// options: names or {value, label}; all: the name of the empty choice
const props = defineProps({ modelValue: String, options: Array, all: String, placeholder: String, label: String });
const emit = defineEmits(["update:modelValue", "change"]);
const el = ref(null);
const open = ref(false);
const text = ref("");
const at = ref(0);
const list = computed(() => [...(props.all ? [{ value: "", label: props.all }] : []), ...(props.options || []).map((o) => (typeof o === "object" ? o : { value: o, label: o }))]);
const shown = computed(() => (list.value.find((o) => o.value === (props.modelValue || "")) || { label: props.modelValue || "" }).label);
const hits = computed(() => {
	const fits = finder(text.value);
	return list.value.filter((o) => fits(o.label, o.value)).slice(0, 200);
});
function start() {
	if (open.value) return;
	text.value = "";
	open.value = true;
	at.value = Math.max(hits.value.findIndex((o) => o.value === (props.modelValue || "")), 0);
	nextTick(show);
}
const show = () => {
	const li = el.value && el.value.parentElement.querySelectorAll(".sa-lookup-list li")[at.value];
	li && li.scrollIntoView({ block: "nearest" });
};
function typed(e) {
	text.value = e.target.value;
	open.value = true;
	at.value = 0;
}
function pick(o) {
	open.value = false;
	if (o.value === (props.modelValue || "")) return;
	emit("update:modelValue", o.value);
	emit("change", o.value);
}
function on_key(e) {
	const n = hits.value.length;
	if (!open.value) {
		if (e.key !== "ArrowDown") return;
		start();
	} else if (e.key === "ArrowDown" && n) at.value = (at.value + 1) % n;
	else if (e.key === "ArrowUp" && n) at.value = (at.value + n - 1) % n;
	else if (e.key === "Enter") n && pick(hits.value[at.value]);
	else if (e.key === "Escape") open.value = false;
	else return;
	e.preventDefault();
	e.stopPropagation();
	nextTick(show);
}
defineExpose({ focus: () => el.value.focus() });
</script>
