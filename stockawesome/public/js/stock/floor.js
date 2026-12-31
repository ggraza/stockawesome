import { computed, ref, shallowRef, watch } from "vue";
import { placed } from "./layout.js";
import { Floor } from "./route.js";
import { call, remember, use_place } from "./utils.js";

// A floor of the chosen warehouse with its bins, for the screens that study it.
export function use_floor(boot, wanted) {
	const profile = boot.profile.name;
	const { place } = use_place(boot);
	const floors = shallowRef([]);
	const name = ref("");
	const f = shallowRef(null);
	const slots = shallowRef([]);
	const bins = shallowRef({});
	const codes = shallowRef({});
	const slot_of = computed(() => Object.fromEntries(slots.value.flatMap((s) => s.bins.map((b) => [b, s]))));
	const ground = computed(() => (f.value ? new Floor(slots.value, f.value.marks) : null));
	let seq = 0;
	async function load_floors() {
		f.value = null;
		floors.value = place.warehouse ? await call("live.floors", { profile, warehouse: place.warehouse }) : [];
		const has = (n) => floors.value.some((x) => x.name === n);
		const pick = [wanted && wanted(), name.value, remember("live_floor")].find(has) || (floors.value[0] || {}).name || "";
		if (pick === name.value) load();
		else name.value = pick;
	}
	async function load() {
		if (!name.value || !place.warehouse) return (f.value = null);
		const mine = ++seq;
		const r = await call("live.floor", { profile, warehouse: place.warehouse, floor: name.value });
		if (mine !== seq) return;
		const state = {};
		const short = {};
		r.slots.forEach((s) => {
			s.bins.forEach((b) => ((state[b.name] = b), (short[b.name] = b.code)));
			s.bins = s.bins.map((b) => b.name);
		});
		bins.value = state;
		codes.value = short;
		slots.value = placed(r.slots);
		f.value = r;
	}
	watch(() => place.warehouse, load_floors, { immediate: true });
	watch(name, load);
	return { profile, place, floors, floor: name, f, slots, bins, codes, slot_of, ground, load };
}
