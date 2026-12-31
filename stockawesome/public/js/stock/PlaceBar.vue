<template>
	<label><span>{{ __("Company") }} <em>*</em></span><Choose :model-value="place.company" :options="boot.companies.map((c) => c.name)" :label="__('Company')" @change="set_company" /></label>
	<label><span>{{ __("Warehouse") }} <em>*</em></span><Choose :model-value="place.warehouse" :options="warehouses()" :label="__('Warehouse')" @change="set_warehouse" /></label>
</template>
<script setup>
import Choose from "./Choose.vue";
import { use_place } from "./utils.js";
const props = defineProps({ boot: Object });
const { place, warehouses, set_company, set_warehouse } = use_place(props.boot);
</script>
