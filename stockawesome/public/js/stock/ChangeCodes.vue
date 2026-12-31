<template>
	<Modal :title="__('Change Codes of {0}', [row.name])" :width="640" @close="$emit('close')">
		<div class="sa-form2">
			<label><span>{{ __("Short Code") }}</span><input :value="code" class="sa-input" maxlength="20" data-autofocus @input="code = $event.target.value = clean($event.target.value); p = null" /></label>
			<label v-if="row.level === 'Building'"><span>{{ __("Series") }}</span><input v-model="pattern" class="sa-input" @input="p = null" /></label>
		</div>
		<p class="sa-warn">{{ __("Everything inside gets a new code too. Print new labels afterwards: the old ones no longer scan.") }}</p>
		<template v-if="p">
			<p class="sa-note">{{ __("{0} locations change", [p.count]) }}<template v-if="p.count > p.changes.length">, {{ __("the first {0} are shown", [p.changes.length]) }}</template></p>
			<div class="sa-scroll tall"><table class="sa-plain still"><thead><tr><th>{{ __("Now") }}</th><th>{{ __("New") }}</th></tr></thead><tbody><tr v-for="c in p.changes" :key="c[0]"><td class="code">{{ c[0] }}</td><td class="code"><b>{{ c[1] }}</b></td></tr></tbody></table></div>
		</template>
		<template #footer>
			<button class="sa-btn" @click="$emit('close')">{{ __("Cancel") }}</button>
			<button v-if="!p" class="sa-btn primary" :disabled="busy || !changed" @click="run('preview_codes')">{{ __("Preview") }}</button>
			<button v-else class="sa-btn success" :disabled="busy || !p.count" @click="run('change_codes')">{{ __("Confirm and change {0} codes", [p.count]) }}</button>
		</template>
	</Modal>
</template>
<script setup>
import { computed, ref, shallowRef } from "vue";
import Modal from "./Modal.vue";
import { alert, call, clean } from "./utils.js";
const props = defineProps({ boot: Object, row: Object });
const emit = defineEmits(["close", "done"]);
const code = ref(props.row.code);
const pattern = ref(props.row.code_pattern || "");
const p = shallowRef(null);
const busy = ref(false);
const changed = computed(() => code.value && (code.value !== props.row.code || pattern.value !== (props.row.code_pattern || "")));
async function run(method) {
	if (busy.value) return;
	busy.value = true;
	try {
		const args = { profile: props.boot.profile.name, name: props.row.name, code: code.value, pattern: pattern.value || undefined };
		const r = await call(`locations.${method}`, args, { post: true, freeze: method === "change_codes", freeze_message: __("Changing codes...") });
		if (method === "preview_codes") return (p.value = r);
		alert(__("{0} codes changed", [r.count]));
		emit("done");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
</script>
