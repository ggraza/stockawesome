<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky"><h2>{{ __("Analysis") }}</h2><div class="sa-seg"><button v-for="t in TABS" :key="t[0]" :class="{ on: tab === t[0] }" :aria-pressed="tab === t[0]" @click="$emit('go', 'analysis', t[0])">{{ __(t[1]) }}</button></div></div>
		<div class="sa-card sa-filters"><PlaceBar :boot="boot" /><label><span>{{ __("Floor") }}</span><Choose v-model="floor" :options="floors.map((x) => ({ value: x.name, label: `${x.building} · ${x.title}` }))" :label="__('Floor')" /></label>
			<label v-if="tab !== 'replay'"><span>{{ __("Period") }}</span><select v-model.number="days" class="sa-input"><option v-for="n in [7, 30, 90, 180, 365]" :key="n" :value="n">{{ __("Last {0} days", [n]) }}</option></select></label>
			<label v-else><span>{{ __("From") }}</span><select v-model="since" class="sa-input"><option v-for="s in SINCE" :key="s[0]" :value="s[0]">{{ __(s[1]) }}</option></select></label></div>
		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="!f" class="sa-card sa-empty">{{ floors.length ? __("Loading...") : __("No floor here yet") }}</div>
		<template v-else>
			<div v-if="tab === 'replay' && story" class="sa-card sa-timebar"><button class="sa-iconbtn" :title="playing ? __('Pause') : __('Play')" :disabled="!story.events.length" @click="playing ? stop() : play()"><Icon :name="playing ? 'pause' : 'play'" /></button><b>{{ at ? when(story.events[at - 1][0]) : __("Start") }}</b><input v-model.number="at" type="range" min="0" :max="story.events.length" :aria-label="__('Time')" @input="stop" /><span>{{ at }} / {{ story.events.length }}</span><div class="sa-seg"><button v-for="s in [1, 5, 25]" :key="s" :class="{ on: speed === s }" @click="speed = s">{{ s }}x</button></div></div>
			<div class="sa-split study">
				<div class="sa-card">
					<div v-if="loading">{{ __("Loading...") }}</div>
					<template v-else-if="tab === 'traffic' && traffic">
						<p class="sa-note">{{ __("The walks of {0} documents, each on the shortest way from the start and back. {1} m on average.", [traffic.trips, Math.round(traffic.mean)]) }}</p>
						<div v-for="(s, i) in traffic.spots" :key="i" class="sa-stopline" @click="light = s.bin"><span class="sa-stopno">{{ i + 1 }}</span><div><b>{{ __("Near {0}", [s.name]) }}</b><small>{{ __("{0} % of all walks", [Math.round((s.n / traffic.trips) * 100)]) }}</small></div><span class="big">{{ s.n }}</span></div>
						<p v-if="!traffic.trips" class="sa-note">{{ __("Nothing was taken from the bins of this floor in this period.") }}</p>
						<p v-else class="sa-note">{{ __("The way in front of the start is left out, because every walk passes there. If an aisle is crowded, bring its busiest items somewhere else with Slotting.") }}</p>
					</template>
					<template v-else-if="tab === 'replay' && story">
						<p v-if="!story.events.length" class="sa-note">{{ __("Nothing moved on this floor in this time.") }}</p>
						<div v-for="e in recent" :key="e.i" class="sa-event"><b>{{ story.names[e[2]] || e[2] }}</b> {{ e[3] > 0 ? "+" : "" }}{{ qty(e[3]) }} · {{ e[1] }}<small>{{ when(e[0]) }} · {{ __(e[4]) }}{{ e[5] ? ` · ${e[5]}` : "" }}</small></div>
						<p class="sa-note">{{ __("How full a bin was is judged by the Max Qty and Capacity of today.") }}</p>
					</template>
					<template v-else-if="tab === 'slotting' && advice">
						<p class="sa-note">{{ advice.length ? __("Items that are picked often should lie near the start. These changes together save up to {0} m of walking in {1} days like the last.", [qty(Math.round(advice.reduce((t, a) => t + a.saves, 0))), days]) : __("No change would save much. The items lie well, or nothing was picked yet.") }}</p>
						<div v-for="a in advice" :key="a.from.name" class="sa-advice" :class="{ on: pair && pair.from.name === a.from.name }" @click="pair = a"><b>{{ a.from.item_name }}</b> {{ a.from.name }} → {{ a.to.name }}
							<small class="block">{{ a.to.item_code ? __("changes places with {0}", [a.to.item_name]) : __("this bin is free") }} · {{ __("{0} picks", [a.from.picks]) }} · {{ __("{0} m instead of {1} m from the start", [Math.round(a.to.far), Math.round(a.from.far)]) }}</small>
							<div class="sa-inline"><span class="sa-chip green">{{ __("saves up to {0} m", [qty(Math.round(a.saves))]) }}</span><button v-if="may_move" class="sa-btn small" :disabled="busy" @click.stop="swap(a)"><Icon name="swap" />{{ __("Done, change it") }}</button></div></div>
					</template>
				</div>
				<FloorStage :slots="slots" :marks="f.marks" :bins="shown" :codes="codes" :chosen="light" :lit="lit" :flash="flash" :over="over" :theme="theme" :d3="!!boot.profile.live_3d" @pick="(n) => (light = n)" />
			</div>
		</template>
	</div>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import Choose from "./Choose.vue";
import FloorStage from "./FloorStage.vue";
import Icon from "./Icon.vue";
import PlaceBar from "./PlaceBar.vue";
import { use_floor } from "./floor.js";
import { advise, level } from "./route.js";
import { alert, call, confirm, qty, when } from "./utils.js";
const props = defineProps({ boot: Object, code: String, theme: String });
defineEmits(["go"]);
const TABS = [["traffic", "Aisle Traffic"], ["replay", "Replay"], ["slotting", "Slotting"]];
const SINCE = [["1", "24 hours ago"], ["3", "3 days ago"], ["7", "7 days ago"], ["30", "30 days ago"], ["90", "90 days ago"]];
const tab = computed(() => (TABS.some((t) => t[0] === props.code) ? props.code : "traffic"));
const { profile, place, floors, floor, f, slots, bins, codes, slot_of, ground, load } = use_floor(props.boot);
const may_move = props.boot.can["Move and Put Away"] && props.boot.can["Edit Item Locations"];
const days = ref(30);
const since = ref("7");
const loading = ref(false);
const busy = ref(false);
const light = ref("");
let seq = 0;

async function study() {
	const mine = ++seq;
	stop();
	traffic.value = story.value = advice.value = pair.value = null;
	light.value = "";
	flash.value = new Set();
	if (!f.value) return;
	loading.value = true;
	const args = { profile, warehouse: place.warehouse, floor: f.value.name };
	try {
		if (tab.value === "traffic") {
			const list = await call("picking.trips", { ...args, days: days.value });
			if (mine === seq) traffic.value = await count(list, mine);
		} else if (tab.value === "replay") {
			const start = frappe.datetime.add_days(frappe.datetime.now_datetime(), -Number(since.value));
			const r = await call("picking.replay", { ...args, start: String(start).length > 10 ? start : `${start} ${frappe.datetime.now_time()}` });
			if (mine !== seq) return;
			story.value = r;
			at.value = 0;
		} else {
			const r = await call("picking.slotting", { ...args, days: days.value });
			if (mine !== seq) return;
			const g = ground.value;
			const known = Object.fromEntries(Object.entries(r.bins).filter(([n]) => slot_of.value[n]));
			advice.value = advise(known, r.free.filter((n) => slot_of.value[n]), (n) => g.metres(g.start, g.stand(slot_of.value[n])));
		}
	} catch (e) {
		// Frappe has shown the message
	} finally {
		if (mine === seq) loading.value = false;
	}
}
watch([f, tab, days, since], study);

// ------------------------------------------------------------- traffic
const traffic = shallowRef(null);
async function count(list, mine) {
	const g = ground.value;
	const n = new Map();
	let metres = 0;
	for (let i = 0; i < list.length; i++) {
		const order = g.order(list[i].filter((b) => slot_of.value[b]).map((b) => g.stand(slot_of.value[b])));
		metres += g.length(order);
		new Set(g.line(order).flat()).forEach((c) => n.set(c, (n.get(c) || 0) + 1));
		// let the browser breathe
		if (i % 40 === 39) await new Promise((r) => setTimeout(r));
		if (mine !== seq) return null;
	}
	const start = g.point(g.start);
	const far = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
	const cells = [...n].map(([c, v]) => ({ ...g.point(c), size: g.step, n: v })).filter((c) => far(c, start) > 3);
	const top = Math.max(1, ...cells.map((c) => c.n));
	cells.forEach((c) => (c.share = c.n / top));
	const spots = [];
	for (const c of [...cells].sort((a, b) => b.n - a.n)) {
		if (spots.every((s) => far(s, c) > 5)) {
			const near = slots.value.reduce((best, s) => (far({ x: s.x + s.w / 2, y: s.y + s.d / 2 }, c) < far({ x: best.x + best.w / 2, y: best.y + best.d / 2 }, c) ? s : best));
			spots.push({ ...c, name: near.code, bin: near.bins[0] });
		}
		if (spots.length === 6) break;
	}
	return { trips: list.length, mean: list.length ? metres / list.length : 0, cells, spots };
}

// ------------------------------------------------------------- replay
const story = shallowRef(null);
const at = ref(0);
const speed = ref(1);
const playing = ref(false);
const flash = shallowRef(new Set());
const until = ["low_until", "mid_until", "high_until"].map((k) => props.boot.profile[k] / 100);
let timer;
let now = { at: -1, state: {} };
const shown = computed(() => {
	if (tab.value !== "replay" || !story.value) return bins.value;
	const s = story.value;
	if (now.of !== s || now.at > at.value) now = { of: s, at: 0, state: JSON.parse(JSON.stringify(s.state)) };
	for (; now.at < at.value; now.at++) {
		const [, bin, item, n] = s.events[now.at];
		const b = (now.state[bin] = now.state[bin] || {});
		b[item] = Math.round(((b[item] || 0) + n) * 1e6) / 1e6;
		if (b[item] <= 0) delete b[item];
	}
	return Object.fromEntries(Object.entries(bins.value).map(([n, b]) => [n, { ...b, ...level(now.state[n], s.limits[n], s.capacity[n], until), below: 0 }]));
});
const recent = computed(() => story.value.events.slice(Math.max(0, at.value - 12), at.value).map((e, i) => Object.assign([...e], { i })).reverse());
function play() {
	if (at.value >= story.value.events.length) at.value = 0;
	playing.value = true;
	const step = () => {
		const n = Math.min(speed.value, story.value.events.length - at.value);
		flash.value = new Set(story.value.events.slice(at.value, at.value + n).map((e) => e[1]));
		at.value += n;
		if (at.value >= story.value.events.length) return stop();
		timer = setTimeout(step, 600);
	};
	step();
}
function stop() {
	clearTimeout(timer);
	playing.value = false;
}
onBeforeUnmount(stop);

// ------------------------------------------------------------- slotting
const advice = shallowRef(null);
const pair = shallowRef(null);
async function swap(a) {
	const text = a.to.item_code ? __("Did you put {0} into {1}, and {2} into {3}? Their Min and Max go with them.", [a.from.item_name, a.to.name, a.to.item_name, a.from.name]) : __("Did you put {0} into {1}? Its Min and Max go with it.", [a.from.item_name, a.to.name]);
	if (!(await confirm(frappe.utils.escape_html(text)))) return;
	busy.value = true;
	try {
		await call("picking.swap", { profile, warehouse: place.warehouse, item_code: a.from.item_code, source: a.from.name, target: a.to.name }, { post: true });
		alert(__("{0} is in {1} now", [frappe.utils.escape_html(a.from.item_name), a.to.name]));
		await load();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
const lit = computed(() => (tab.value === "slotting" && pair.value ? new Set([pair.value.from.name, pair.value.to.name]) : null));
const over = computed(() => {
	const start = ground.value ? ground.value.point(ground.value.start) : undefined;
	return tab.value === "traffic" && traffic.value ? { cells: traffic.value.cells, start } : tab.value === "slotting" ? { start } : {};
});
</script>
