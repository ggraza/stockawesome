<template>
	<div class="sa-modal-back" @mousedown.self="solid || $emit('close')">
		<div ref="box" class="sa-modal" :style="{ maxWidth: width + 'px' }" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1">
			<header>
				<h3>{{ title }}</h3>
				<button class="sa-iconbtn" :title="__('Close')" @click="$emit('close')"><Icon name="close" /></button>
			</header>
			<div class="sa-modal-body"><slot /></div>
			<footer v-if="$slots.footer"><slot name="footer" /></footer>
		</div>
	</div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Icon from "./Icon.vue";
// solid: a click beside it does not throw away what was typed
defineProps({ title: String, solid: Boolean, width: { type: Number, default: 860 } });
const emit = defineEmits(["close"]);
const box = ref(null);
const back_to = document.activeElement;
// on the window: a button that disappears takes the focus out of the popup
const on_esc = (e) => e.key === "Escape" && !e.defaultPrevented && emit("close");
window.addEventListener("keydown", on_esc);
onBeforeUnmount(() => window.removeEventListener("keydown", on_esc));
onMounted(() => (box.value.querySelector("[data-autofocus]") || box.value).focus());
onBeforeUnmount(() => back_to && back_to.isConnected && back_to.focus());
</script>
