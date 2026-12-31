<template>
	<svg ref="svg" class="sa-plan" :class="{ panning }" :viewBox="view_box" role="group" :aria-label="__('Floor plan')" v-on="on" @pointerover="over" @pointerleave="$emit('hover', '', null)">
		<defs>
			<pattern id="sa-hatch-red" width=".3" height=".3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width=".1" height=".3" class="h-red" /></pattern>
			<pattern id="sa-hatch-amber" width=".3" height=".3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width=".1" height=".3" class="h-amber" /></pattern>
			<pattern id="sa-hatch-other" width=".24" height=".24" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect width=".05" height=".24" class="h-other" /></pattern>
		</defs>
		<PlanMarks :marks="marks" />
		<g v-for="s in slots" :key="s.name" class="slot" :class="{ on: s.name === slot }" :data-slot="s.name" tabindex="0" role="button" :aria-label="label(s)" @keydown.enter="$emit('pick', s.bins[0])">
			<rect class="body" :x="s.x" :y="s.y" :width="s.w" :height="s.d" rx=".06" />
			<g v-for="c in cells(s)" :key="c.name" :data-bin="c.name" :class="['bin', `l-${bins[c.name].tone || bins[c.name].level}`, { off: faded(c.name), lit: lit && lit.has(c.name), chosen: c.name === chosen, flash: flash.has(c.name) }]">
				<rect class="room" :x="c.x" :y="c.y" :width="c.w" :height="c.d" rx=".04" />
				<rect v-if="bins[c.name].level !== 'Empty'" class="load" :x="c.x" :width="c.w" rx=".04" :y="c.y + c.d * (1 - part(bins[c.name]))" :height="c.d * part(bins[c.name])" />
				<rect v-if="bins[c.name].status !== 'Active' || bins[c.name].other" class="mark" :x="c.x" :y="c.y" :width="c.w" :height="c.d" :fill="`url(#sa-hatch-${bins[c.name].status === 'Blocked' ? 'red' : bins[c.name].status === 'Quarantine' ? 'amber' : 'other'})`" />
				<path v-if="bins[c.name].below" class="below" :d="`M${c.x + c.w} ${c.y}h${-Math.min(c.w, c.d) * 0.34}l${Math.min(c.w, c.d) * 0.34} ${Math.min(c.w, c.d) * 0.34}z`" />
				<PlanText v-if="c.w * v.k > 26 && c.d * v.k > 16" :x="c.x + c.w / 2" :y="c.y + c.d / 2" :size="Math.min(12 / v.k, c.w * 0.42)">{{ codes[c.name] }}</PlanText>
			</g>
			<PlanText v-if="s.side !== 'none' && s.w * v.k > 20" class="code" :x="s.x + s.w / 2" :y="s.side === 'above' ? s.y - font * 0.62 : s.y + s.d + font * 0.62" :size="font">{{ s.code }}</PlanText>
		</g>
		<slot :k="v.k" />
	</svg>
</template>
<script setup>
import { computed, ref } from "vue";
import PlanMarks from "./PlanMarks.vue";
import PlanText from "./PlanText.vue";
import { bounds, cells } from "./layout.js";
import { use_view } from "./view.js";
const props = defineProps({ slots: Array, marks: Array, bins: Object, codes: Object, chosen: String, slot: String, lit: Object, off: Object, flash: Object });
const emit = defineEmits(["pick", "hover"]);
const svg = ref(null);
const { v, size, view_box, panning, fit, zoom, center, on } = use_view(svg, {
	box: () => bounds([...props.slots, ...props.marks], 1),
	click: (e, target) => {
		const bin = target.closest("[data-bin]");
		const slot = target.closest("[data-slot]");
		emit("pick", bin ? bin.dataset.bin : slot ? props.slots.find((s) => s.name === slot.dataset.slot).bins[0] : "");
	},
});
// readable at every zoom, but not bigger than the slot
const font = computed(() => Math.min(0.5, 13 / v.k));
const part = (b) => (b.fill === null ? 1 : 0.12 + b.fill * 0.88);
const faded = (name) => (props.lit && !props.lit.has(name)) || props.off.has(props.bins[name].tone || props.bins[name].level);
const label = (s) => `${s.name}: ${s.bins.map((n) => `${props.codes[n]} ${__(props.bins[n].level)}`).join(", ")}`;
function over(e) {
	if (e.pointerType === "touch" || panning.value) return;
	const bin = e.target.closest && e.target.closest("[data-bin]");
	emit("hover", bin ? bin.dataset.bin : "", e);
}
// up: the part of the picture below is covered by the panel of a phone
function look_at(name, up) {
	const s = props.slots.find((x) => x.bins.includes(name));
	if (s) center(s.x + s.w / 2, s.y + s.d / 2 + (up ? (size.h / Math.max(v.k, 45)) * 0.36 : 0), 45);
}
defineExpose({ fit, zoom, look_at });
</script>
