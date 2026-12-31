<template>
	<Modal :title="__('Columns')" :width="460" @close="$emit('close')">
		<p class="sa-note">{{ __("Tick what you want to see and move it with the arrows, or drag the headings in the table.") }}</p>
		<ul class="sa-collist">
			<li v-for="(c, i) in cols.available" :key="c.f">
				<label><input type="checkbox" :checked="c.always || !cols.hidden[c.f]" :disabled="c.always" @change="cols.show(c, $event.target.checked)" />{{ __(c.label) }}</label>
				<button class="sa-iconbtn" :disabled="!i" :title="__('Move left')" @click="cols.step(i, -1)"><Icon name="down" class="up" /></button>
				<button class="sa-iconbtn" :disabled="i === cols.available.length - 1" :title="__('Move right')" @click="cols.step(i, 1)"><Icon name="down" /></button>
			</li>
		</ul>
		<template #footer><button class="sa-btn" @click="cols.reset()">{{ __("Standard layout") }}</button><button class="sa-btn primary" @click="$emit('close')">{{ __("Done") }}</button></template>
	</Modal>
</template>
<script setup>
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
defineProps({ cols: Object });
defineEmits(["close"]);
</script>
