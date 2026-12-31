<template>
	<div>
		<div class="sa-card sa-headbar">
			<h2>{{ __("Dashboard") }}</h2>
			<span class="sa-grow" />
			<button v-if="boot.can['Auto Create Locations']" class="sa-btn primary" @click="$emit('auto')"><Icon name="wand" />{{ __("Auto Create Locations") }}</button>
			<button v-if="boot.can['Live View']" class="sa-btn" @click="$emit('go', 'live')"><Icon name="cube" />{{ __("Live View") }}</button>
			<button v-if="boot.can['View Item Locations']" class="sa-btn" @click="$emit('go', 'find')"><Icon name="search" />{{ __("Find and Move") }}</button>
			<button v-if="boot.can['View Locations']" class="sa-btn" @click="$emit('go', 'locations')"><Icon name="box" />{{ __("Storage Locations") }}</button>
		</div>
		<div v-if="!boot.can['View Locations']" class="sa-card sa-empty">{{ __("Your access level has no features yet. Ask your administrator.") }}</div>
		<template v-else-if="d">
			<div class="sa-tiles">
				<button v-for="t in tiles" :key="t[0]" class="sa-tile" @click="$emit('go', t[2] || 'locations')"><span>{{ __(t[0]) }}</span><b>{{ t[1] }}</b></button>
			</div>
			<div class="sa-card">
				<h3 class="sa-h3">{{ __("Last changes") }}</h3>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th>{{ __("Action") }}</th><th>{{ __("Building") }}</th><th class="r">{{ __("Locations") }}</th><th>{{ __("User") }}</th><th>{{ __("When") }}</th><th /></tr></thead>
					<tbody>
						<tr v-for="l in d.logs" :key="l.name">
							<td class="nw">{{ __(l.action) }}</td><td>{{ l.building }}</td><td class="r">{{ l.count }}</td><td>{{ l.user }}</td><td class="nw">{{ when(l.creation) }}</td>
							<td class="r">
								<span v-if="l.undone" class="sa-chip">{{ __("Undone") }}</span>
								<button v-else-if="l.action === 'Create' && boot.can['Auto Create Locations']" class="sa-btn small" @click="undo(l)"><Icon name="undo" />{{ __("Undo") }}</button>
							</td>
						</tr>
						<tr v-if="!d.logs.length"><td class="none" colspan="6">{{ __("Nothing yet. Start with Auto Create Locations.") }}</td></tr>
					</tbody>
				</table></div>
			</div>
		</template>
	</div>
</template>
<script setup>
import { computed, shallowRef } from "vue";
import Icon from "./Icon.vue";
import { alert, call, confirm, when } from "./utils.js";
const props = defineProps({ boot: Object });
defineEmits(["go", "auto"]);
const d = shallowRef(null);
const load = () => props.boot.can["View Locations"] && call("locations.dashboard", { profile: props.boot.profile.name }).then((r) => (d.value = r));
load();
const tiles = computed(() => [
	["Buildings", d.value.levels.Building], ["Floors", d.value.levels.Floor], ["Slots", d.value.levels.Slot], ["Bins", d.value.levels.Bin],
	...(d.value.items ? [["Items with Location", d.value.items.items, "items"]] : []), ...(d.value.items && d.value.items.below_min !== null ? [["Below Min", d.value.items.below_min, props.boot.can["See Alerts"] ? "alerts" : "items"]] : []),
	...(d.value.audits !== null ? [["Open Audits", d.value.audits, props.boot.profile.audit_form ? "stock-audit" : props.boot.profile.audit_bins ? "audits" : ""]] : []),
	["Blocked or Quarantine Bins", d.value.blocked], ["Disabled", d.value.disabled],
]);
async function undo(l) {
	if (!(await confirm(__("Delete the {0} locations created in this step? Locations that are in use stay.", [l.count])))) return;
	const r = await call("locations.undo", { profile: props.boot.profile.name, log: l.name }, { post: true, freeze: true });
	alert(r.kept.length ? __("{0} deleted. {1} are in use and stay.", [r.deleted, r.kept.length]) : __("{0} locations deleted", [r.deleted]), r.kept.length ? "orange" : "green");
	load();
}
</script>
