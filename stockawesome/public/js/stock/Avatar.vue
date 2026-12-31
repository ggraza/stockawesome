<template>
	<img v-if="me.image && !broken" class="sa-avatar" :src="me.image" alt="" @error="broken = true" />
	<span v-else class="sa-avatar" aria-hidden="true">{{ initials }}</span>
</template>
<script setup>
import { computed, ref, watch } from "vue";
const props = defineProps({ me: Object });
const broken = ref(false);
watch(() => props.me.image, () => (broken.value = false));
const initials = computed(() => (props.me.full_name || "?").split(/\s+/).slice(0, 2).map((w) => [...w][0] || "").join("").toUpperCase());
</script>
