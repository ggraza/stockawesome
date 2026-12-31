<template>
	<div class="sa-live" :class="{ tv }">
		<div v-if="tv" class="sa-tvbar">
			<div><b>{{ f ? f.title : "" }}</b><small>{{ [here.building, place.warehouse].filter(Boolean).join(" · ") }}</small></div>
			<i v-if="floors.length > 1" class="dots"><u v-for="x in floors" :key="x.name" :class="{ on: x.name === floor }" /></i>
			<span class="sa-grow" />
			<span v-for="a in tv_alerts" :key="a[0]" class="sa-chip orange">{{ __(a[0]) }} <b>{{ a[1] }}</b></span>
			<time>{{ clock }}</time>
			<button class="sa-iconbtn" :title="__('Leave TV mode')" @click="leave_tv"><Icon name="close" /></button>
		</div>
		<div v-else class="sa-card sa-livebar">
			<Choose v-if="boot.companies.length > 1" :model-value="place.company" :options="boot.companies.map((c) => c.name)" :label="__('Company')" @change="set_company" />
			<Choose :model-value="place.warehouse" :options="warehouses()" :placeholder="__('Choose a warehouse')" :label="__('Warehouse')" @change="set_warehouse" />
			<Choose v-if="floors.length" :model-value="floor" :options="floors.map((x) => ({ value: x.name, label: `${x.building} · ${x.title} (${x.slots})` }))" :label="__('Floor')" @change="(v) => $emit('go', 'live', v)" />
			<div v-if="may_3d && !editing" class="sa-seg"><button v-for="m in ['2D', '3D']" :key="m" :class="{ on: mode === m }" :aria-pressed="mode === m" @click="set_mode(m)">{{ m }}</button></div>
			<select v-if="!editing && f && ledger && boot.can.Heatmaps" class="sa-input" :aria-label="__('Colour by')" :value="heat" @change="set_heat($event.target.value)"><option value="">{{ __("Colour: how full") }}</option><option v-for="h in heats" :key="h" :value="h">{{ __("Colour: {0}", [__(h).toLowerCase()]) }}</option></select>
			<select v-if="!editing && heat === 'Movement'" v-model.number="days" class="sa-input" :aria-label="__('Period')" @change="load_heat"><option v-for="n in [7, 30, 90, 180, 365]" :key="n" :value="n">{{ __("{0} days", [n]) }}</option></select>
			<input v-if="!editing && boot.can['View Item Locations'] && f" v-model="txt" class="sa-input find" type="search" :placeholder="__('Scan or search an item or bin')" @input="search_soon" @keydown.enter="search" />
			<span class="sa-grow" />
			<button v-if="f && !editing && boot.can['TV Mode']" class="sa-iconbtn hide-s" :title="__('TV mode: full screen for a monitor on the wall')" @click="enter_tv"><Icon name="tv" /></button>
			<button v-if="f && !editing && boot.can['Edit Floor Plan']" class="sa-iconbtn" :title="__('Edit floor plan')" @click="edit"><Icon name="edit" /></button>
			<button v-if="f && !editing" class="sa-iconbtn hide-s" :title="__('Refresh')" @click="load()"><Icon name="refresh" /></button>
		</div>

		<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
		<div v-else-if="ready && !floors.length" class="sa-card sa-empty"><h2>{{ __("No floor here yet") }}</h2><p>{{ __("Make a building with floors, slots and bins first, with Auto Create Locations.") }}</p></div>
		<div v-else-if="!f" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<PlanEditor v-else-if="editing" :key="f.name + f.version" :profile="profile" :floor="f" :start="slots" @close="editing = false; load()" @saved="saved" />

		<template v-else>
			<div class="sa-levels">
				<button v-for="l in levels" :key="l.name" :class="{ off: off.has(l.name) }" :aria-pressed="!off.has(l.name)" :title="off.has(l.name) ? __('Show') : __('Fade out')" @click="toggle(l.name)"><i :class="`l-${l.name}`" />{{ __(l.label || l.name) }} <b>{{ l.n }}</b></button>
				<span v-if="below && !tv" class="sa-chip orange">{{ __("Below Min: {0}", [below]) }}</span>
				<template v-if="found"><span class="sa-chip blue">{{ found_text }}</span><button v-for="x in found.floors" :key="x.name" class="sa-btn small" @click="$emit('go', 'live', x.name)">{{ x.title }}: {{ x.bins }}</button><button class="sa-btn small" @click="clear">{{ __("Clear") }}</button></template>
				<span class="sa-grow" /><span class="sa-pulse" :class="{ on: online }" :title="online ? __('Changes show by themselves') : __('No live connection. The view reloads every 20 seconds.')"><i />{{ online ? __("Live") : __("Every 20 s") }}</span>
			</div>
			<div class="sa-stage">
				<Plan2D v-if="mode === '2D'" ref="plan" :key="'2' + f.name" :slots="slots" :marks="f.marks" :bins="shown" :codes="codes" :chosen="chosen" :slot="slot && slot.name" :lit="lit" :off="off" :flash="flash" @pick="pick" @hover="hover" />
				<div v-else ref="stage3" class="sa-3d"><div v-if="!scene" class="sa-empty">{{ __("Loading...") }}</div></div>
				<div v-if="!tv" class="sa-zoom"><button class="sa-iconbtn" :title="__('Zoom in')" @click="view().zoom(mode === '2D' ? 1.3 : 0.75)"><Icon name="plus" /></button><button class="sa-iconbtn" :title="__('Zoom out')" @click="view().zoom(mode === '2D' ? 1 / 1.3 : 1.33)"><Icon name="minus" /></button><button class="sa-iconbtn" :title="__('Show all')" @click="view().fit()"><Icon name="full" /></button><button v-if="mode === '3D'" class="sa-iconbtn" :title="__('From above')" @click="scene.fit(true)"><Icon name="map" /></button></div>
				<div v-if="tip" class="sa-tip" :style="tip.style"><b>{{ tip.name }}</b><span>{{ about(tip.name) }}</span></div>
				<p v-if="!slots.length" class="sa-hint">{{ __("This floor has no slots yet.") }}</p>
				<p v-else-if="unknown && !heat && !tv" class="sa-hint">{{ __("Bins in the colour of Stock hold something, but nobody has said how much fits. Give them a Capacity, or their items a Max Qty.") }}</p>
			</div>

			<aside v-if="slot" class="sa-binpanel">
				<header><div><b>{{ slot.name }}</b><small v-if="slot.title !== slot.code">{{ slot.title }}</small></div><button class="sa-iconbtn" :title="__('Close')" @click="pick('')"><Icon name="close" /></button></header>
				<div class="stack"><button v-for="n in [...slot.bins].reverse()" :key="n" :class="{ on: n === chosen }" @click="pick(n)"><span>{{ codes[n] }}</span><i><u :class="`l-${bins[n].level}`" :style="{ width: (bins[n].level === 'Empty' ? 0 : bins[n].fill === null ? 100 : 4 + bins[n].fill * 96) + '%' }" /></i><em>{{ short(bins[n]) }}</em></button></div>
				<div class="about"><span class="sa-chip" :class="STATUS_COLOR[bins[chosen].status]">{{ __(bins[chosen].status) }}</span><span class="sa-chip">{{ about(chosen) }}</span><span v-if="bins[chosen].other" class="sa-chip">{{ __("Another warehouse has stock here") }}</span></div>
				<label v-if="ledger && boot.can['Add and Edit Locations']" class="cap"><span>{{ __("Capacity") }}</span><input class="sa-input" type="number" min="0" step="any" :value="bins[chosen].capacity || ''" :placeholder="__('Not set')" @change="set_capacity" /></label>
				<template v-if="boot.can['View Item Locations']">
					<table v-if="content" class="sa-plain still"><tbody>
						<tr v-for="r in content" :key="r.name"><td><a href="#" @click.prevent="$emit('go', 'find', r.item_code)">{{ r.item_name }}</a><small class="block">{{ r.item_code }}<template v-if="r.max_qty"> · {{ __("Max {0}", [qty(r.max_qty)]) }}</template></small></td><td v-if="ledger" class="r"><b>{{ qty(r.bin_qty) }}</b> <small>{{ r.stock_uom }}</small></td><td v-if="may_move" class="r"><button v-if="r.bin_qty > 0" class="sa-iconbtn" :title="__('Move')" @click="move(r)"><Icon name="swap" /></button></td></tr>
						<tr v-if="!content.length"><td class="none">{{ __("No item belongs here in this warehouse") }}</td></tr>
					</tbody></table>
					<button class="sa-btn small" @click="$emit('go', 'find', chosen)">{{ __("Open in Find and Move") }}</button>
				</template>
			</aside>
		</template>
		<MoveStock v-if="moving" :boot="boot" :warehouse="place.warehouse" :places="places" v-bind="moving" @close="moving = null" @done="moving = null; news([chosen], true)" />
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowReactive, shallowRef, watch } from "vue";
import Choose from "./Choose.vue";
import Icon from "./Icon.vue";
import MoveStock from "./MoveStock.vue";
import Plan2D from "./Plan2D.vue";
import PlanEditor from "./PlanEditor.vue";
import { placed } from "./layout.js";
import { live_colors } from "./themes.js";
import { alert, call, confirm, qty, remember, STATUS_COLOR, use_place } from "./utils.js";
const props = defineProps({ boot: Object, code: String, theme: String, tv: Boolean });
const emit = defineEmits(["go"]);
const profile = props.boot.profile.name;
const ledger = !!props.boot.profile.use_location_ledger;
const may_move = ledger && props.boot.can["Move and Put Away"];
const may_3d = !!props.boot.profile.live_3d;
const { place, warehouses, set_company, set_warehouse } = use_place(props.boot);

// ------------------------------------------------------------- the floor
const floors = shallowRef([]);
const ready = ref(false);
const f = shallowRef(null);
const slots = shallowRef([]);
const bins = shallowRef({}); // {code: state}, replaced as a whole
const codes = shallowRef({});
const editing = ref(false);
const tv_floor = ref("");
const buildings = computed(() => {
	const out = new Map();
	floors.value.forEach((x) => out.set(x.building, [...(out.get(x.building) || []), x]));
	return [...out].map(([name, list]) => ({ name, floors: list }));
});
const floor = computed(() => {
	const has = (n) => floors.value.some((x) => x.name === n);
	const last = remember("live_floor");
	if (props.tv && has(tv_floor.value)) return tv_floor.value;
	return has(props.code) ? props.code : has(last) ? last : floors.value.length ? floors.value[0].name : "";
});
const here = computed(() => floors.value.find((x) => x.name === floor.value) || {});
let seq = 0;
async function load_floors() {
	f.value = null;
	ready.value = false;
	editing.value = false;
	if (!place.warehouse) return (floors.value = []);
	const before = floor.value;
	floors.value = await call("live.floors", { profile, warehouse: place.warehouse });
	ready.value = true;
	if (floor.value && floor.value === before) load();
}
async function saved() {
	await load(true);
	editing.value = false;
	draw3(true);
}
async function load(after_edit) {
	if (!floor.value || !place.warehouse) return;
	const mine = ++seq;
	const r = await call("live.floor", { profile, warehouse: place.warehouse, floor: floor.value });
	if (mine !== seq || (editing.value && after_edit !== true)) return;
	const same = f.value && f.value.name === r.name;
	const state = {};
	const names = {};
	const before = bins.value;
	r.slots.forEach((s) => {
		s.bins.forEach((b) => ((state[b.name] = b), (names[b.name] = b.code)));
		s.bins = s.bins.map((b) => b.name);
	});
	if (!same) {
		chosen.value = "";
		off.clear();
	} else if (chosen.value && !state[chosen.value]) chosen.value = "";
	const plan = JSON.stringify([r.slots, r.marks]);
	const news = same && plan === drawn;
	bins.value = state;
	codes.value = names;
	if (!news) {
		drawn = plan;
		slots.value = placed(r.slots);
	}
	f.value = r;
	remember("live_floor", r.name);
	if (heat.value) load_heat();
	if (news) show(Object.keys(state).filter((n) => different(before[n], state[n])));
	else {
		draw3(!same || after_edit === true);
		if (same) nextTick(() => plan.value && plan.value.fit());
	}
	if (txt.value && !same) search();
}
let drawn = "";
const different = (a, b) => !a || ["level", "fill", "qty", "status", "below", "items", "other", "capacity"].some((k) => a[k] !== b[k]);
watch(() => place.warehouse, load_floors, { immediate: true });
watch(floor, () => load());

// ------------------------------------------------------------- live
const online = ref(false);
const flash = shallowReactive(new Set());
const waiting = new Set();
let timer;
let all = false;
function on_news(d) {
	if (!f.value || editing.value) return;
	const names = (d && d.locations) || [];
	if (!names.length || names.some((n) => n === f.value.name || slots.value.some((s) => s.name === n && s.bins[0] !== n))) all = true;
	news(names);
}
function news(names, now) {
	names.forEach((n) => bins.value[n] && waiting.add(n));
	if (!all && !waiting.size) return;
	clearTimeout(timer);
	timer = setTimeout(fetch_news, now ? 0 : 350);
}
async function fetch_news() {
	const names = [...waiting];
	waiting.clear();
	if (all) {
		all = false;
		return load();
	}
	const mine = seq;
	const r = await call("live.bins", { profile, warehouse: place.warehouse, floor: f.value.name, names: JSON.stringify(names) }, { post: true });
	if (mine !== seq || editing.value) return;
	const changed = Object.keys(r).filter((n) => bins.value[n] && different(bins.value[n], r[n]));
	bins.value = { ...bins.value, ...Object.fromEntries(changed.map((n) => [n, { ...bins.value[n], ...r[n] }])) };
	show(changed);
}
function show(changed) {
	if (!changed.length) return;
	flash.clear();
	nextTick(() => changed.forEach((n) => flash.add(n)));
	setTimeout(() => changed.forEach((n) => flash.delete(n)), 1600);
	if (scene.value) scene.value.update(shown.value, changed);
	if (heat.value) load_heat();
	if (chosen.value && changed.some((n) => n === chosen.value)) load_content();
	if (found.value) search();
}
const rt = frappe.realtime;
const linked = () => {
	online.value = !!(rt && rt.socket && rt.socket.connected);
	if (online.value) rt.doctype_subscribe("Storage Location");
};
const cut = () => (online.value = false);
let polls = 0;
const poll = setInterval(() => {
	if (document.hidden || editing.value || !f.value) return;
	// with the live connection only now and then, for what never sends news
	if (!online.value || ++polls % 9 === 0) load().catch(() => {});
}, 20000);
const seen = () => !document.hidden && !editing.value && f.value && load();
onMounted(() => {
	document.addEventListener("visibilitychange", seen);
	if (!rt || !rt.socket) return;
	rt.on("stockawesome_live", on_news);
	rt.socket.on("connect", linked);
	rt.socket.on("disconnect", cut);
	linked();
});
onBeforeUnmount(() => {
	clearInterval(poll);
	clearTimeout(timer);
	document.removeEventListener("visibilitychange", seen);
	if (rt && rt.socket) {
		rt.off("stockawesome_live", on_news);
		rt.socket.off("connect", linked);
		rt.socket.off("disconnect", cut);
		if (rt.socket.connected) rt.doctype_unsubscribe("Storage Location");
	}
	if (scene.value) scene.value.dispose();
});

// ------------------------------------------------------------- 2D and 3D
const phone = window.matchMedia("(max-width: 700px), (pointer: coarse) and (max-width: 1000px)").matches;
const mode = ref(!may_3d ? "2D" : (!phone && remember("live_mode")) || "2D");
const plan = ref(null);
const stage3 = ref(null);
const scene = shallowRef(null);
const view = () => (mode.value === "2D" ? plan.value : scene.value) || { zoom() {}, fit() {}, look_at() {} };
function set_mode(m) {
	mode.value = m;
	tip.value = null;
	if (!phone) remember("live_mode", m);
	draw3();
}
async function draw3(new_floor) {
	if (scene.value && (mode.value !== "3D" || editing.value || !stage3.value || !stage3.value.contains(scene.value.renderer.domElement))) {
		scene.value.dispose();
		scene.value = null;
	}
	if (mode.value !== "3D" || editing.value || !f.value) return;
	if (!frappe.StockAwesome3D) await frappe.require("stockawesome3d.bundle.js");
	await nextTick();
	if (!stage3.value || mode.value !== "3D") return;
	if (!scene.value) {
		try {
			scene.value = new frappe.StockAwesome3D(stage3.value, { pick, hover });
		} catch (e) {
			console.error(e);
			mode.value = "2D";
			return alert(__("This device cannot show 3D. Here is the 2D plan."), "orange");
		}
		scene.value.set_theme(live_colors(props.theme));
	} else if (new_floor) scene.value.seen = false;
	scene.value.set_floor(slots.value, f.value.marks, shown.value);
	scene.value.spin(props.tv);
	scene.value.show(lit.value, new Set(off));
	scene.value.select(chosen.value);
}
watch(() => props.theme, (t) => scene.value && scene.value.set_theme(live_colors(t)));
function edit() {
	editing.value = true;
	pick("");
	draw3();
}

// ------------------------------------------------------------- levels
const LEVELS = ["Empty", "Low", "Mid", "High", "Full", "Stock"];
const off = reactive(new Set());
const levels = computed(() => {
	if (heat.value) {
		const n = [0, 0, 0, 0, 0];
		Object.values(shown.value).forEach((b) => n[b.tone[1]]++);
		const text = (warm.value && warm.value.legend) || [];
		return n.map((x, i) => ({ name: `H${i}`, n: x, label: range(text[i]) })).filter((l, i) => l.n || text[i]);
	}
	const n = {};
	Object.values(bins.value).forEach((b) => (n[b.level] = (n[b.level] || 0) + 1));
	return LEVELS.filter((l) => (l === "Stock" ? n[l] : ledger || l === "Empty")).map((l) => ({ name: l, n: n[l] || 0, label: l === "Stock" && !ledger ? "Has items" : l }));
});
const below = computed(() => Object.values(bins.value).filter((b) => b.below).length);
const unknown = computed(() => ledger && Object.values(bins.value).some((b) => b.level === "Stock") && !slot.value);
const toggle = (l) => (off.has(l) ? off.delete(l) : off.add(l));
const short = (b) => (b.level === "Empty" ? __("Empty") : b.fill === null ? (b.qty === null ? b.items : qty(b.qty)) : `${Math.round(b.fill * 100)}%`);
function about(name) {
	const b = bins.value[name];
	if (!b) return "";
	const parts = [...(heat.value ? [heat_text(name)] : []), __(b.level === "Stock" ? "In use" : b.level)];
	if (b.fill !== null && b.level !== "Empty") parts.push(`${Math.round(b.fill * 100)}%`);
	parts.push(__(b.items === 1 ? "{0} item" : "{0} items", [b.items]));
	if (b.below) parts.push(__("below Min"));
	if (b.status !== "Active") parts.push(__(b.status));
	return parts.join(" · ");
}

// ------------------------------------------------------------- heatmaps
const HEATS = ["Movement", "Not Moved", "Last Counted", "Stock Value", "Batch Expiry"];
const heats = HEATS.filter((h) => (h !== "Stock Value" || props.boot.can["See Stock Value"]) && (h !== "Batch Expiry" || props.boot.profile.allow_batch_serial));
const heat = ref("");
const days = ref(30);
const warm = shallowRef(null);
const shown = computed(() => {
	if (!heat.value) return bins.value;
	const of = (warm.value && warm.value.bins) || {};
	return Object.fromEntries(Object.entries(bins.value).map(([n, b]) => [n, { ...b, tone: `H${of[n] ? of[n].tone : 0}` }]));
});
let heat_seq = 0;
async function load_heat() {
	const mine = ++heat_seq;
	const kind = heat.value;
	if (!kind || !f.value) return (warm.value = null);
	const r = await call("insight.heat", { profile, warehouse: place.warehouse, floor: f.value.name, kind, days: days.value });
	if (mine !== heat_seq) return;
	warm.value = r;
	if (scene.value) scene.value.update(shown.value);
}
async function set_heat(kind) {
	heat.value = kind;
	warm.value = null;
	off.clear();
	await load_heat();
	if (!kind && scene.value) scene.value.update(shown.value);
}
const amount = (v) => (heat.value === "Stock Value" ? format_number(v, null, 0) : qty(v));
const words = (t) => (heat.value === "Movement" ? __("{0} times", [t]) : `${t} ${warm.value.unit}`);
const range = (t) => (Array.isArray(t) ? words(`${t[0] === t[1] ? amount(t[0]) : `${amount(t[0])} - ${amount(t[1])}`}`) : t || __("empty"));
function heat_text(name) {
	const d = warm.value && warm.value.bins[name];
	if (!d) return __("nothing");
	if (heat.value === "Movement") return __("taken from {0} times", [d.value]);
	if (heat.value === "Stock Value") return `${amount(d.value)} ${warm.value.unit}`;
	if (heat.value === "Batch Expiry") return d.value < 0 ? __("expired {0} days ago", [-d.value]) : __("expires in {0} days", [d.value]);
	if (d.value === null) return heat.value === "Last Counted" ? __("never counted") : __("no movement known");
	return heat.value === "Last Counted" ? __("counted {0} days ago", [d.value]) : __("last moved {0} days ago", [d.value]);
}

// ------------------------------------------------------------- TV mode
const clock = ref("");
const tv_alerts = shallowRef([]);
let tv_timers = [];
let awake;
function enter_tv() {
	document.documentElement.requestFullscreen && document.documentElement.requestFullscreen().catch(() => {});
	emit("go", "tv");
}
function leave_tv() {
	if (document.fullscreenElement) document.exitFullscreen();
	emit("go", "live");
}
const tick = () => (clock.value = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
async function count_alerts() {
	if (!ledger || !props.boot.can["See Alerts"] || !place.warehouse) return;
	const r = await call("insight.alerts", { profile, warehouse: place.warehouse }).catch(() => null);
	if (r) tv_alerts.value = Object.entries(r).filter((x) => x[1]).slice(0, 4);
}
const tv_key = (e) => e.key === "Escape" && leave_tv();
const stay_awake = () => navigator.wakeLock && !document.hidden && navigator.wakeLock.request("screen").then((l) => (awake = l)).catch(() => {});
onMounted(() => {
	if (!props.tv) return;
	tick();
	count_alerts();
	stay_awake();
	tv_timers = [setInterval(tick, 5000), setInterval(count_alerts, 60000), setInterval(next_floor, Math.max(props.boot.profile.tv_seconds || 20, 5) * 1000)];
	window.addEventListener("keydown", tv_key);
	document.addEventListener("visibilitychange", stay_awake);
});
function next_floor() {
	const i = floors.value.findIndex((x) => x.name === floor.value);
	if (floors.value.length > 1) tv_floor.value = floors.value[(i + 1) % floors.value.length].name;
}
onBeforeUnmount(() => {
	tv_timers.forEach(clearInterval);
	window.removeEventListener("keydown", tv_key);
	document.removeEventListener("visibilitychange", stay_awake);
	if (awake) awake.release().catch(() => {});
});

// ------------------------------------------------------------- search
const txt = ref("");
const found = shallowRef(null);
const lit = computed(() => (found.value ? new Set(Object.keys(found.value.bins)) : null));
const found_text = computed(() => {
	const n = Object.keys(found.value.bins).length;
	if (!found.value.items.length) return __("Nothing found");
	return `${found.value.items.slice(0, 2).join(", ")}${found.value.items.length > 2 ? "..." : ""}: ${__(n === 1 ? "{0} bin here" : "{0} bins here", [n])}`;
});
let soon;
const search_soon = () => {
	clearTimeout(soon);
	soon = setTimeout(search, 400);
};
let asked = "";
async function search() {
	clearTimeout(soon);
	const t = txt.value.trim();
	if (t.length < 2) return (found.value = null), (asked = "");
	const code = t.toUpperCase();
	const bin = bins.value[code] ? code : (slots.value.find((s) => s.name === code) || { bins: [] }).bins[0];
	if (bin) {
		found.value = null;
		pick(bin);
		return view().look_at(bin);
	}
	const r = await call("live.find", { profile, warehouse: place.warehouse, floor: f.value.name, txt: t });
	if (t !== txt.value.trim()) return;
	const first = asked !== t + floor.value;
	asked = t + floor.value;
	found.value = r;
	const names = Object.keys(r.bins);
	if (first && names.length === 1) view().look_at(names[0]);
}
function clear() {
	txt.value = "";
	found.value = null;
}
watch([lit, () => [...off]], () => scene.value && scene.value.show(lit.value, new Set(off)));

// ------------------------------------------------------------- one bin
const chosen = ref("");
const slot = computed(() => (chosen.value ? slots.value.find((s) => s.bins.includes(chosen.value)) : null));
const content = shallowRef(null);
const tip = ref(null);
function pick(name) {
	chosen.value = name || "";
	tip.value = null;
	if (scene.value) scene.value.select(chosen.value);
	content.value = null;
	load_content();
	if (name && phone && mode.value === "2D") nextTick(() => plan.value && plan.value.look_at(name, true));
}
async function load_content() {
	const name = chosen.value;
	if (!name || !props.boot.can["View Item Locations"]) return;
	const r = await call("mapping.location_stock", { profile, warehouse: place.warehouse, location: name });
	if (name === chosen.value) content.value = r.items;
}
function hover(name, e) {
	if (!name || !e) return (tip.value = null);
	const box = (stage3.value || document.querySelector(".sa-stage")).getBoundingClientRect();
	const right = e.clientX - box.left > box.width - 220;
	tip.value = { name, style: { top: `${e.clientY - box.top + 14}px`, ...(right ? { right: `${box.right - e.clientX + 12}px` } : { left: `${e.clientX - box.left + 14}px` }) } };
}
async function set_capacity(e) {
	const name = chosen.value;
	const others = slot.value.bins.filter((n) => n !== name);
	const value = Math.max(Number(e.target.value) || 0, 0);
	const every = others.length && (await confirm(__("Use capacity {0} for all {1} bins of {2}? No = only {3}.", [qty(value), others.length + 1, slot.value.name, name])));
	const names = every ? [name, ...others] : [name];
	try {
		await call("locations.set_values", { profile, names: JSON.stringify(names), field: "capacity", value }, { post: true });
		news(names, true);
	} catch (err) {
		// Frappe has shown the message
	}
}
const moving = ref(null);
const places = shallowRef([]);
async function move(r) {
	if (!places.value.length) places.value = await call("mapping.places", { profile, warehouse: place.warehouse });
	moving.value = { item_code: r.item_code, source: r.storage_location };
}
watch(() => place.warehouse, () => (places.value = []));
</script>
