<template>
	<div>
		<div class="sa-card sa-headbar sa-sticky">
			<button v-if="r" class="sa-iconbtn" :title="__('Choose other documents')" @click="back"><Icon name="prev" /></button>
			<h2>{{ __("Pick Routes") }}<small v-if="r">&nbsp; {{ docs.length === 1 ? docs[0][1] : __("{0} documents", [docs.length]) }}</small></h2>
			<template v-if="r"><span class="sa-chip" :class="left ? 'blue' : 'green'">{{ __("{0} of {1} picked", [total - left, total]) }}</span><span class="sa-grow" /><button class="sa-btn" @click="print"><Icon name="print" /><span class="hide-s">{{ __("Print") }}</span></button></template>
			<template v-else><button v-if="picked.size" class="sa-btn success" :disabled="busy" @click="make"><Icon name="route" />{{ __("Make route for {0}", [picked.size]) }}</button><div class="sa-search"><Icon name="search" /><input v-model="q" type="search" :placeholder="__('Search or scan: number, customer, phone')" :aria-label="__('Search')" @keydown.enter="scan_doc" /></div><button class="sa-iconbtn" :title="__('Refresh')" @click="load_docs"><Icon name="refresh" /></button></template>
		</div>

		<template v-if="!r">
			<div class="sa-card sa-filters two"><PlaceBar :boot="boot" /></div>
			<div v-if="!place.warehouse" class="sa-card sa-empty"><h2>{{ __("Choose a warehouse") }}</h2></div>
			<div v-else class="sa-card">
				<p class="sa-note">{{ __("Choose one document, or several to pick them in one walk. The stock itself changes when the document is submitted in ERPNext.") }}</p>
				<div class="sa-scroll"><table class="sa-plain">
					<thead><tr><th class="tick" /><th>{{ __("Document") }}</th><th>{{ __("For") }}</th><th class="r">{{ __("Lines") }}</th><th class="hide-s">{{ __("Created") }}</th></tr></thead>
					<tbody v-if="list"><tr v-for="d in list" :key="d.name" @click="toggle(d)"><td class="tick"><input type="checkbox" :checked="picked.has(d.name)" :aria-label="d.name" @click.stop="toggle(d)" /></td><td>{{ d.name }}<small class="block">{{ __(d.doctype) }}</small></td><td>{{ d.partner }}</td><td class="r">{{ d.lines }}</td><td class="hide-s">{{ when(d.creation) }}</td></tr>
						<tr v-if="!list.length"><td class="none" colspan="5">{{ q ? __("Nothing matches") : __("Nothing to pick from this warehouse") }}</td></tr></tbody>
				</table></div>
			</div>
		</template>

		<div v-else class="sa-split">
			<div class="sa-card">
				<input v-model="code" class="sa-input" :placeholder="__('Scan an item to tick it')" :aria-label="__('Scan an item to tick it')" @keydown.enter="scan" />
				<p v-for="m in r.missing" :key="m.item_code + m.lot + m.doc" class="sa-warn">{{ __("{0}: {1} missing in the warehouse", [`${m.item_name} ${m.lot}`.trim(), `${qty(m.qty)} ${m.stock_uom}`]) }}</p>
				<div v-if="here.length > 1" class="sa-tabs"><button v-for="x in here" :key="x.name" :class="{ on: floor === x.name }" @click="floor = x.name">{{ x.title }}<em>{{ x.n }}</em></button></div>
				<p v-if="route && route.stops.length" class="sa-note">{{ __("{0} m to walk", [Math.round(route.metres)]) }}<template v-if="route.before > route.metres * 1.02"> · {{ __("{0} m less than in the order of the bin codes", [Math.round(route.before - route.metres)]) }}</template></p>
				<template v-if="route"><template v-for="s in route.stops" :key="s.no"><div v-for="p in s.picks" :key="p.key" class="sa-stopline" :class="{ done: done.has(p.key) }" @click="light = p.location"><span class="sa-stopno">{{ s.no }}</span><div><b>{{ p.location }}</b><small>{{ p.item_name }} · {{ p.item_code }}{{ p.lot ? ` · ${p.lot}` : "" }}</small><small v-if="docs.length > 1">{{ for_docs(p) }}</small></div><span class="big">{{ qty(p.qty) }} <small>{{ p.stock_uom }}</small></span><input type="checkbox" :checked="done.has(p.key)" :aria-label="p.location" @click.stop="tick(p)" /></div></template></template>
				<template v-if="r.loose.length"><p class="sa-note">{{ __("In no bin yet. Look where goods come in:") }}</p><div v-for="p in r.loose" :key="p.key" class="sa-stopline" :class="{ done: done.has(p.key) }"><span /><div><b>{{ p.item_name }}</b><small>{{ p.item_code }}{{ p.lot ? ` · ${p.lot}` : "" }}</small><small v-if="docs.length > 1">{{ for_docs(p) }}</small></div><span class="big">{{ qty(p.qty) }} <small>{{ p.stock_uom }}</small></span><input type="checkbox" :checked="done.has(p.key)" :aria-label="p.item_name" @click.stop="tick(p)" /></div></template>
				<p v-if="!left" class="sa-note"><b>{{ __("Everything is picked.") }}</b> <template v-for="d in docs" :key="d[1]"><a :href="doc_link(d[0], d[1])" target="_blank">{{ d[1] }}</a>&nbsp; </template></p>
			</div>
			<FloorStage v-if="f" ref="stage" :slots="slots" :marks="f.marks" :bins="bins" :codes="codes" :chosen="light" :lit="lit" :over="over" :theme="theme" :d3="!!boot.profile.live_3d" @pick="(n) => (light = n)" />
			<div v-else class="sa-stage" />
		</div>
	</div>
</template>
<script setup>
import { computed, reactive, ref, shallowRef, watch } from "vue";
import FloorStage from "./FloorStage.vue";
import Icon from "./Icon.vue";
import PlaceBar from "./PlaceBar.vue";
import { use_floor } from "./floor.js";
import { corners } from "./route.js";
import { alert, call, doc_link, qty, remember, when } from "./utils.js";
const props = defineProps({ boot: Object, theme: String });
defineEmits(["go"]);
const { profile, place, floors, floor, f, slots, bins, codes, slot_of, ground } = use_floor(props.boot);

// ------------------------------------------------------------- the documents
const list = shallowRef(null);
const q = ref("");
const picked = reactive(new Map());
const busy = ref(false);
let seq = 0;
async function load_docs() {
	if (!place.warehouse) return (list.value = null);
	const mine = ++seq;
	const rows = await call("picking.documents", { profile, warehouse: place.warehouse, txt: q.value.trim() });
	if (mine === seq) list.value = rows;
}
load_docs();
let timer;
watch(q, () => {
	clearTimeout(timer);
	timer = setTimeout(load_docs, 300);
});
watch(() => place.warehouse, () => ((r.value = null), picked.clear(), load_docs()));
const toggle = (d) => (picked.has(d.name) ? picked.delete(d.name) : picked.set(d.name, d.doctype));
async function scan_doc() {
	clearTimeout(timer);
	await load_docs();
	const hit = list.value.find((d) => d.name.toLowerCase() === q.value.trim().toLowerCase());
	if (!hit) return;
	picked.set(hit.name, hit.doctype);
	q.value = "";
}

// ------------------------------------------------------------- the route
const r = shallowRef(null);
const docs = ref([]);
const done = reactive(new Set());
const light = ref("");
const store = computed(() => `picked:${docs.value.map((d) => d[1]).sort().join(",")}`);
async function make() {
	busy.value = true;
	try {
		docs.value = [...picked].map(([name, doctype]) => [doctype, name]);
		const x = await call("picking.picks", { profile, warehouse: place.warehouse, docs: JSON.stringify(docs.value) }, { post: true });
		[...x.stops, ...x.loose].forEach((s) => (s.key = [s.location, s.item_code, s.lot, s.qty].join("|")));
		done.clear();
		(remember(store.value) || []).forEach((k) => done.add(k));
		light.value = "";
		r.value = x;
		remember("pick_open", { warehouse: place.warehouse, docs: docs.value });
		if (x.stops.length && !x.stops.some((s) => s.floor === floor.value)) floor.value = x.stops[0].floor;
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
function back() {
	r.value = null;
	remember("pick_open", null);
	load_docs();
}
// after a reload, e.g. of a phone that was asleep, go on with the same route
const open = remember("pick_open");
if (open && open.docs && open.warehouse === place.warehouse) {
	open.docs.forEach(([doctype, name]) => picked.set(name, doctype));
	make();
}
const here = computed(() => floors.value.map((x) => ({ ...x, n: r.value.stops.filter((s) => s.floor === x.name).length })).filter((x) => x.n));
const route = computed(() => {
	if (!r.value || !ground.value || !f.value || f.value.name !== floor.value) return null;
	const g = ground.value;
	const mine = r.value.stops.filter((s) => slot_of.value[s.location]);
	const at = mine.map((s) => g.stand(slot_of.value[s.location]));
	const order = g.order(at);
	return {
		metres: g.length(order), before: g.length([...new Set(at)]), start: g.point(g.start),
		lines: g.line(order).map((l) => corners(l.map((i) => g.point(i)))),
		stops: order.map((i, n) => ({ no: n + 1, ...g.point(i), picks: mine.filter((_s, k) => at[k] === i) })),
	};
});
const over = computed(() => (route.value && route.value.stops.length ? { lines: route.value.lines, start: route.value.start, stops: route.value.stops.map((s) => ({ x: s.x, y: s.y, text: String(s.no), done: s.picks.every((p) => done.has(p.key)) })) } : {}));
const lit = computed(() => new Set(r.value ? r.value.stops.filter((s) => !done.has(s.key)).map((s) => s.location) : []));
const total = computed(() => r.value.stops.length + r.value.loose.length);
const left = computed(() => [...r.value.stops, ...r.value.loose].filter((s) => !done.has(s.key)).length);
const for_docs = (p) => Object.entries(p.docs).map(([n, v]) => `${n}: ${qty(v)}`).join(", ");
function tick(p) {
	if (done.has(p.key)) done.delete(p.key);
	else done.add(p.key);
	remember(store.value, [...done]);
}
const in_order = () => [...(route.value ? route.value.stops.flatMap((s) => s.picks) : []), ...r.value.stops.filter((s) => s.floor !== floor.value), ...r.value.loose];
const code = ref("");
function scan() {
	const t = code.value.trim().toLowerCase();
	code.value = "";
	if (!t) return;
	const open = in_order().filter((p) => !done.has(p.key));
	const bin = open.find((p) => p.location.toLowerCase() === t);
	if (bin) return (light.value = bin.location);
	const same = (p) => [p.item_code, p.lot, ...p.barcodes].some((x) => x && x.toLowerCase() === t);
	// the bin that was scanned before the item comes first
	const hit = open.find((p) => same(p) && p.location === light.value) || open.find(same);
	if (!hit) return alert(__("{0} is not on this list any more", [frappe.utils.escape_html(t)]), "red");
	tick(hit);
	light.value = hit.location;
	alert(__("{0}: {1}", [frappe.utils.escape_html(hit.item_name), `${qty(hit.qty)} ${hit.stock_uom}`]));
}
function print() {
	const esc = frappe.utils.escape_html;
	const numbers = new Map((route.value ? route.value.stops : []).flatMap((s) => s.picks.map((p) => [p.key, s.no])));
	const rows = in_order().map((p) => `<tr><td>${numbers.get(p.key) || ""}</td><td><b>${esc(p.location || __("In no bin"))}</b></td><td>${esc(p.item_name)}<br><small>${esc(p.item_code)} ${esc(p.lot || "")}</small></td><td class="n">${qty(p.qty)} ${esc(p.stock_uom)}</td><td>${docs.value.length > 1 ? esc(for_docs(p)) : ""}</td><td class="box"></td></tr>`).join("");
	const w = window.open("", "_blank");
	if (!w) return alert(__("The browser blocked the print window"), "red");
	w.document.write(`<title>${esc(__("Pick list"))}</title><style>body{font:12px sans-serif;margin:18px}table{width:100%;border-collapse:collapse}td,th{border:1px solid #999;padding:5px 7px;text-align:left;vertical-align:top}thead{display:table-header-group}.n{text-align:right;white-space:nowrap}.box{width:26px}</style><h2>${esc(__("Pick list"))} · ${esc(place.warehouse)}</h2><p>${esc(docs.value.map((d) => d[1]).join(", "))}</p><table><thead><tr><th>#</th><th>${esc(__("Location"))}</th><th>${esc(__("Item"))}</th><th>${esc(__("Qty"))}</th><th>${esc(__("For"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`);
	w.document.close();
	w.focus();
	w.print();
}
</script>
