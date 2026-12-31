<template>
	<div class="sa-lookup" :class="{ cam: may_scan }">
		<input ref="el" class="sa-input" autocomplete="off" role="combobox" :aria-expanded="open" :placeholder="placeholder || __('Scan or search an item')" :value="open ? text : item ? item.item_code : text"
			@focus="$event.target.select()" @input="typed" @blur="open = false" @keydown="on_key" />
		<button v-if="item || text" type="button" class="sa-lookup-x" tabindex="-1" :title="__('Clear')" @mousedown.prevent="clear"><Icon name="close" /></button>
		<button v-if="may_scan" type="button" class="sa-lookup-cam" :class="{ on: camera }" tabindex="-1" :title="__('Scan with the camera')" :aria-label="__('Scan with the camera')" @mousedown.prevent @click="camera = !camera"><Icon name="camera" /></button>
		<CameraScan v-if="camera" :keep="keep" @code="from_camera" @close="camera = false" />
		<ul v-if="open" class="sa-lookup-list">
			<li v-for="(o, i) in options" :key="o.place || o.item_code" :class="{ on: i === at }" @mousedown.prevent="pick(o)" @mouseenter="at = i"><template v-if="o.place"><b>{{ o.place }}</b><small><Icon name="pin" />{{ o.about }}</small></template><template v-else><b>{{ o.item_name }}</b><small>{{ o.item_code }} · {{ o.item_group }}</small></template></li>
			<li v-if="!options.length" class="none">{{ loading ? __("Searching...") : __("No item found") }}</li>
		</ul>
	</div>
</template>
<script setup>
import { computed, ref } from "vue";
import CameraScan from "./CameraScan.vue";
import Icon from "./Icon.vue";
import { alert, call, switches } from "./utils.js";
const props = defineProps({ profile: String, warehouse: String, item: Object, placeholder: String, places: Boolean, keep: Boolean });
// pick: an item; place: the code of a location was scanned (with `places`)
const emit = defineEmits(["pick", "place"]);
const el = ref(null);
// keep: the camera stays open for the next code
const camera = ref(false);
const may_scan = computed(() => switches.camera && !props.item);
const open = ref(false);
const loading = ref(false);
const text = ref("");
const options = ref([]);
const at = ref(-1);
let timer;
let seq = 0;
let first = 0;
const find = (txt) => call("mapping.search_items", { profile: props.profile, txt, warehouse: props.warehouse || undefined, places: props.places ? 1 : 0 });
function typed(e) {
	if (text.value.length < 2) first = Date.now();
	text.value = e.target.value;
	clearTimeout(timer);
	seq++;
	at.value = -1;
	if (props.item) emit("pick", null);
	if (text.value.trim().length < 2) return (open.value = false);
	loading.value = true;
	timer = setTimeout(async () => {
		// so fast is only a scanner, one that sends no Enter
		if (text.value.trim().length >= 6 && Date.now() - 250 - first < text.value.length * 30) return scan(text.value.trim());
		const mine = ++seq;
		const r = await find(text.value);
		if (mine !== seq) return;
		loading.value = false;
		options.value = r;
		open.value = document.activeElement === el.value;
	}, 250);
}
function pick(o) {
	clearTimeout(timer);
	seq++;
	open.value = false;
	text.value = "";
	if (o && o.place) return emit("place", o.place);
	emit("pick", o);
}
function clear() {
	pick(null);
	el.value.focus();
}
const from_camera = (code) => {
	if (!props.keep) camera.value = false;
	return scan(code);
};
// a code from a scanner or the camera: ask for exactly this code first
async function scan(code) {
	clearTimeout(timer);
	seq++;
	const r = await call("mapping.resolve", { profile: props.profile, code, warehouse: props.warehouse || undefined });
	if (r.kind === "item") return pick({ ...r, scanned: code });
	if (r.kind === "location" && props.places) {
		text.value = "";
		open.value = false;
		return emit("place", r.name);
	}
	const found = await find(code);
	if (found.length === 1) return pick({ ...found[0], scanned: code });
	text.value = code;
	options.value = found;
	open.value = found.length > 0;
	at.value = found.length ? 0 : -1;
	if (!found.length) {
		alert(__("Nothing found for {0}", [frappe.utils.escape_html(code)]), "orange");
		if (!camera.value) el.value.select();
	}
}
async function on_key(e) {
	if (e.key === "ArrowDown" && open.value && options.value.length) at.value = (at.value + 1) % options.value.length;
	else if (e.key === "ArrowUp" && open.value && options.value.length) at.value = (at.value + options.value.length - 1) % options.value.length;
	else if (e.key === "Escape" && open.value) open.value = false;
	else if (e.key === "Enter" && !props.item && text.value.trim()) {
		e.preventDefault();
		if (open.value && at.value >= 0) return pick(options.value[at.value]);
		return scan(text.value.trim());
	} else return;
	e.preventDefault();
	e.stopPropagation();
}
defineExpose({ focus: () => camera.value || el.value.focus() });
</script>
