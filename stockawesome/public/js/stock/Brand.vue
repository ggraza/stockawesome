<template>
	<img v-if="brand.logo" class="sa-logo" :src="brand.logo" :style="{ width: (small ? Math.min(brand.width, 34) : brand.width) + 'px' }" alt="" />
	<b v-else-if="brand.prefix || small" class="sa-prefix">{{ brand.prefix || brand.name.slice(0, 1) }}</b>
	<template v-if="plain">{{ brand.name }}</template>
	<div v-else-if="!small" class="txt">{{ brand.name }}<slot /></div>
</template>
<script setup>
defineProps({ brand: Object, small: Boolean, plain: Boolean });
</script>
