<template>
	<div class="sa-stage">
		<Plan2D v-if="mode === '2D'" ref="plan" :slots="slots" :marks="marks" :bins="bins" :codes="codes" :chosen="chosen" :lit="lit" :off="NONE" :flash="flash || NONE" @pick="(n) => $emit('pick', n)" @hover="hover">
			<template #default="{ k }">
				<g v-if="over.cells" class="steps"><rect v-for="(c, i) in over.cells" :key="i" :class="`t${c.share < 0.34 ? 0 : c.share < 0.67 ? 1 : 2}`" :x="c.x - c.size / 2" :y="c.y - c.size / 2" :width="c.size" :height="c.size" /></g>
				<path v-for="(l, i) in over.lines || []" :key="'l' + i" class="walk" :d="`M${l.map((p) => `${p.x} ${p.y}`).join('L')}`" />
				<circle v-if="over.start" class="begin" :cx="over.start.x" :cy="over.start.y" :r="Math.max(0.3, 7 / k)" />
				<g v-for="s in over.stops || []" :key="'s' + s.text" class="stop" :class="{ done: s.done }"><circle :cx="s.x" :cy="s.y" :r="Math.max(0.36, 10 / k)" /><PlanText :x="s.x" :y="s.y" :size="Math.max(0.42, 11 / k)">{{ s.text }}</PlanText></g>
			</template>
		</Plan2D>
		<div v-else ref="el" class="sa-3d" />
		<div class="sa-zoom"><button class="sa-iconbtn" :title="__('Zoom in')" @click="zoom(true)"><Icon name="plus" /></button><button class="sa-iconbtn" :title="__('Zoom out')" @click="zoom(false)"><Icon name="minus" /></button><button class="sa-iconbtn" :title="__('Show all')" @click="fit"><Icon name="full" /></button></div>
		<div v-if="d3" class="sa-seg sa-mode"><button v-for="m in ['2D', '3D']" :key="m" :class="{ on: mode === m }" :aria-pressed="mode === m" @click="set(m)">{{ m }}</button></div>
		<div v-if="tip" class="sa-tip" :style="tip.style"><b>{{ tip.name }}</b><span v-if="bins[tip.name]">{{ __(bins[tip.name].level === "Stock" ? "In use" : bins[tip.name].level) }}</span></div>
		<slot />
	</div>
</template>
<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from "vue";
import Icon from "./Icon.vue";
import Plan2D from "./Plan2D.vue";
import PlanText from "./PlanText.vue";
import { live_colors } from "./themes.js";
import { alert } from "./utils.js";
const props = defineProps({ slots: Array, marks: Array, bins: Object, codes: Object, chosen: { type: String, default: "" }, lit: Object, flash: Object, over: { type: Object, default: () => ({}) }, theme: String, d3: Boolean });
const emit = defineEmits(["pick"]);
const NONE = new Set();
const mode = ref("2D");
const plan = ref(null);
const el = ref(null);
const tip = ref(null);
let scene = null;
const view = () => (mode.value === "2D" ? plan.value : scene);
const zoom = (nearer) => view() && view().zoom(mode.value === "2D" ? (nearer ? 1.3 : 1 / 1.3) : nearer ? 0.75 : 1.33);
const fit = () => view() && view().fit();
async function set(m) {
	mode.value = m;
	tip.value = null;
	close();
	if (m !== "3D") return;
	if (!frappe.StockAwesome3D) await frappe.require("stockawesome3d.bundle.js");
	await nextTick();
	if (!el.value || scene) return;
	try {
		scene = new frappe.StockAwesome3D(el.value, { pick: (n) => emit("pick", n), hover });
	} catch (e) {
		console.error(e);
		mode.value = "2D";
		return alert(__("This device cannot show 3D. Here is the 2D plan."), "orange");
	}
	scene.set_theme(live_colors(props.theme));
	draw();
}
function draw() {
	if (!scene) return;
	scene.over = props.over;
	scene.set_floor(props.slots, props.marks, props.bins);
	scene.show(props.lit, NONE);
	scene.select(props.chosen);
}
function close() {
	if (scene) scene.dispose();
	scene = null;
}
onBeforeUnmount(close);
watch(() => props.slots, () => {
	if (scene) scene.seen = false;
	draw();
	nextTick(() => plan.value && plan.value.fit());
});
watch(() => props.bins, () => scene && scene.update(props.bins, props.flash ? [...props.flash] : undefined));
watch(() => props.over, () => scene && scene.overlay(props.over));
watch(() => props.lit, () => scene && scene.show(props.lit, NONE));
watch(() => props.chosen, () => scene && scene.select(props.chosen));
watch(() => props.theme, (t) => scene && scene.set_theme(live_colors(t)));
function hover(name, e) {
	if (!name || !e) return (tip.value = null);
	const box = (el.value || (plan.value && plan.value.$el)).getBoundingClientRect();
	tip.value = { name, style: { top: `${e.clientY - box.top + 14}px`, left: `${Math.min(e.clientX - box.left + 14, box.width - 150)}px` } };
}
defineExpose({ look_at: (n) => view() && view().look_at(n) });
</script>
