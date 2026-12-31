<template>
	<g class="sa-marks">
		<g v-for="(m, i) in marks" :key="m.id || i" :data-mark="m.id" :class="[m.kind.toLowerCase(), { picked: picked && picked.has(m.id) }]">
			<rect :x="m.x" :y="m.y" :width="m.w" :height="m.d" :rx="m.kind === 'Area' ? 0.1 : 0.02" />
			<PlanText v-if="m.text && m.kind !== 'Wall'" :x="m.x + m.w / 2" :y="m.kind === 'Area' ? m.y + m.d / 2 : m.y - 0.4" :size="0.5">{{ m.text }}</PlanText>
		</g>
	</g>
</template>
<script setup>
import PlanText from "./PlanText.vue";
defineProps({ marks: Array, picked: Object });
</script>
