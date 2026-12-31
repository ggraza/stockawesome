<template>
	<div>
		<div v-if="!o" class="sa-card sa-empty">{{ __("Loading...") }}</div>
		<template v-else>
			<div class="sa-card sa-headbar sa-sticky">
				<button class="sa-iconbtn" :title="__('All audits')" @click="$emit('back')"><Icon name="prev" /></button>
				<h2>{{ o.name || __("New Stock Audit") }}</h2><span class="sa-chip" :class="AUDIT_COLOR[o.status]">{{ __(o.status) }}</span>
				<div v-if="o.table && near" class="sa-nav hide-s"><button v-for="a in ARROWS" :key="a[0]" class="sa-iconbtn" :title="__(a[1])" :disabled="!near[a[0]] || near[a[0]] === o.name" @click="$emit('open', near[a[0]])"><Icon :name="a[0]" /></button></div>
				<span class="sa-grow" />
				<button v-if="o.table && o.name && lead" class="sa-btn" @click="$emit('open', 'new')"><Icon name="plus" /><span class="hide-s">{{ __("New") }}</span></button>
				<button v-if="counting && lead && o.name" class="sa-btn success" @click="ask_submit"><Icon name="check" />{{ __("Submit") }}</button>
				<button v-if="o.status === 'To Reconcile' && boss" class="sa-btn success" @click="ask = 'reconcile'"><Icon name="check" />{{ __("Reconcile") }}</button>
				<button v-if="o.status === 'To Reconcile' && boss" class="sa-btn" @click="close">{{ __("Close without") }}</button>
				<a v-if="o.reconciliation" class="sa-btn" :href="doc_link('Stock Reconciliation', o.reconciliation)" target="_blank">{{ o.reconciliation }} <Icon name="link" class="sa-ext" /></a>
				<button v-if="o.docstatus === 1" class="sa-btn" @click="print"><Icon name="print" /><span class="hide-s">{{ __("Print") }}</span></button>
				<button v-if="lead && counting && o.name" class="sa-btn danger" @click="drop('delete')"><Icon name="trash" /></button>
				<button v-if="lead && o.docstatus === 1 && !['Reconciliation Draft'].includes(o.status) && !(o.status === 'Reconciled' && o.reconciliation)" class="sa-btn danger" @click="drop('cancel')">{{ __("Cancel") }}</button>
			</div>
			<div v-if="!o.table" class="sa-card sa-auditinfo">
				<span><small>{{ __("Warehouse") }}</small>{{ o.warehouse }}</span><span><small>{{ __("Part") }}</small>{{ [o.scope, o.item_group].filter(Boolean).join(" · ") || __("Whole warehouse") }}</span><span><small>{{ __("Purpose") }}</small>{{ __(o.purpose) }}</span><span class="hide-s"><small>{{ __("Started By") }}</small>{{ o.owner }}</span>
				<span v-if="o.blind && counting"><small>{{ __("Blind Count") }}</small>{{ o.sees ? __("Counters see no system quantity") : __("Yes") }}</span>
				<div v-if="counting && o.bins.length" class="sa-bar"><small>{{ __("{0} of {1} bins done", [done_bins, o.bins.length]) }}</small><i><b :style="{ width: (done_bins / o.bins.length) * 100 + '%' }" /></i></div>
			</div>
			<div v-if="tabs.length > 1" class="sa-tabs" role="tablist"><button v-for="t in tabs" :key="t[0]" role="tab" :aria-selected="tab === t[0]" :class="{ on: tab === t[0] }" @click="tab = t[0]">{{ __(t[1]) }}<em v-if="t[2]">{{ t[2] }}</em></button></div>

			<AuditSheet v-if="o.table" v-show="tab === 'count'" ref="counter" :boot="boot" :audit="o" :active="tab === 'count'" @changed="load_soon" @born="born" />
			<AuditCount v-else-if="counting" v-show="tab === 'count'" ref="counter" :boot="boot" :audit="o" :active="tab === 'count'" @changed="load_soon" />

			<div v-if="tab === 'left'" class="sa-card">
				<div v-if="left && left.length && can_count" class="sa-inline"><small>{{ __("Look for these. What is really not there: tick it and press Not there, it then counts as 0.") }}</small><button class="sa-btn small primary" :disabled="!picked.size" @click="not_there">{{ __("Not there ({0})", [picked.size]) }}</button></div>
				<div class="sa-search small"><Icon name="search" /><input v-model="find" type="search" :placeholder="__('Search')" :aria-label="__('Search')" /></div>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th v-if="can_count" class="tick"><input type="checkbox" :checked="left_shown.length > 0 && left_shown.every((x) => picked.has(x[1]))" :aria-label="__('Select all')" @change="tick_all" /></th><th>{{ __("Item") }}</th><th>{{ __("Location") }}</th><th v-if="o.sees" class="r">{{ __("System Qty") }}</th></tr></thead>
					<tbody v-if="left"><tr v-for="[r, i] in left_shown" :key="i"><td v-if="can_count" class="tick"><input type="checkbox" :checked="picked.has(i)" :aria-label="r.item_code" @change="$event.target.checked ? picked.add(i) : picked.delete(i)" /></td><td>{{ r.item_name }}<small class="block">{{ r.item_code }}<template v-if="r.lot"> · {{ r.lot }}</template></small></td><td class="code"><a v-if="r.location" href="#" @click.prevent="count_at(r.location)">{{ r.location }}</a><template v-else>{{ __("In no bin yet") }}<small v-if="r.found" class="block">{{ __("{0} found so far", [qty(r.found)]) }}</small></template></td><td v-if="o.sees" class="r">{{ r.system === null ? "" : qty(r.system) }} {{ r.system === null ? "" : r.stock_uom }}</td></tr>
						<tr v-if="!left_shown.length"><td class="none" colspan="4">{{ left.length ? __("Nothing matches") : __("Everything is counted") }}</td></tr></tbody>
				</table></div>
			</div>

			<div v-if="tab === 'diff' && d" class="sa-card">
				<div class="sa-tiles mini"><div class="sa-tile"><span>{{ __("Items counted") }}</span><b>{{ d.items }}</b></div><div class="sa-tile" :class="{ warn: d.short }"><span>{{ __("Short") }}</span><b>{{ d.short }}</b></div><div class="sa-tile" :class="{ warn: d.over }"><span>{{ __("Over") }}</span><b>{{ d.over }}</b></div><div v-if="d.value !== null" class="sa-tile"><span>{{ __("Value Difference") }}</span><b>{{ money(d.value) }} <small>{{ o.currency }}</small></b></div></div>
				<p v-if="!counting && d.remaining" class="sa-warn">{{ __("{0} rows were not counted and stay as they are.", [d.remaining]) }}</p>
				<div class="sa-inline bar"><label class="tick"><input v-model="only" type="checkbox" />{{ __("Only differences and notes") }}</label><div class="sa-search small"><Icon name="search" /><input v-model="find" type="search" :placeholder="__('Search')" :aria-label="__('Search')" /></div><span class="sa-grow" />
					<button v-if="counting" class="sa-btn small" :disabled="!picked.size" @click="recount"><Icon name="refresh" />{{ __("Count again ({0})", [picked.size]) }}</button><button class="sa-btn small" @click="save_file"><Icon name="download" />{{ __("Export") }}</button></div>
				<div class="sa-scroll"><table class="sa-plain still">
					<thead><tr><th v-if="counting" class="tick" /><th>{{ __("Item") }}</th><th>{{ __("Location") }}</th><th class="r">{{ __("System") }}</th><th class="r">{{ __("Counted") }}</th><th class="r">{{ __("Difference") }}</th><th v-if="d.value !== null" class="r hide-s">{{ __("Value") }}</th><th class="hide-s">{{ __("Counted By") }}</th><th class="hide-s">{{ __("Note") }}</th></tr></thead>
					<tbody><tr v-for="r in shown" :key="r.key"><td v-if="counting" class="tick"><input v-if="r.by" type="checkbox" :checked="picked.has(r.key)" :aria-label="r.item_code" @change="$event.target.checked ? picked.add(r.key) : picked.delete(r.key)" /></td><td>{{ r.item_name }}<small class="block">{{ r.item_code }}<template v-if="r.lot"> · {{ r.lot }}</template></small></td><td class="code">{{ r.location || __("In no bin") }}</td><td class="r">{{ qty(r.system) }}</td><td class="r">{{ qty(r.qty) }}</td><td class="r"><b :class="r.diff < 0 ? 'minus' : r.diff > 0 ? 'plus' : ''">{{ r.diff > 0 ? "+" : "" }}{{ qty(r.diff) }}</b></td><td v-if="d.value !== null" class="r hide-s">{{ r.diff ? money(r.value) : "" }}</td><td class="hide-s">{{ r.by }}</td><td class="hide-s">{{ r.note }}</td></tr>
						<tr v-if="!shown.length"><td class="none" colspan="9">{{ d.rows.length ? __("No differences") : __("Nothing was counted yet") }}</td></tr></tbody>
				</table></div>
			</div>

			<Modal v-if="ask === 'submit'" solid :title="__('Submit {0}', [o.name])" :width="560" @close="ask = ''">
				<p v-if="!left" class="sa-note">{{ __("Loading...") }}</p>
				<template v-else-if="left.length">
					<p class="sa-warn">{{ __("{0} rows are not counted yet.", [left.length]) }}</p>
					<div class="sa-newfrom"><button :class="{ on: rest === 'leave' }" @click="rest = 'leave'"><div><b>{{ __("Leave them as they are") }}</b><small>{{ __("Their system quantity stays. They are listed on the audit.") }}</small></div></button><button :class="{ on: rest === 'zero' }" @click="rest = 'zero'"><div><b>{{ __("Count them as 0") }}</b><small>{{ __("Only if every place was looked at. After the reconciliation this stock is gone.") }}</small></div></button></div>
				</template>
				<p v-else class="sa-note">{{ __("Everything is counted.") }}</p>
				<p class="sa-note">{{ __("After submitting, nobody can count any more.") }}</p>
				<template #footer><button class="sa-btn" @click="ask = ''">{{ __("Back") }}</button><button class="sa-btn success" :disabled="busy || !left" @click="submit">{{ __("Submit") }}</button></template>
			</Modal>
			<Modal v-if="ask === 'reconcile'" solid :title="__('Reconcile {0}', [o.name])" :width="560" @close="ask = ''">
				<p>{{ __("ERPNext gets a Stock Reconciliation with the differences. What was bought or sold since the count is taken into account.") }}</p>
				<p v-if="o.ledger" class="sa-note">{{ __("When it is submitted, every bin is set to what was counted in it.") }}</p>
				<div class="sa-newfrom"><button :disabled="busy" @click="reconcile(0)"><div><b>{{ __("Make a draft") }}</b><small>{{ __("To check it in ERPNext and submit it there") }}</small></div></button><button :disabled="busy" @click="reconcile(1)"><div><b>{{ __("Make and submit") }}</b><small>{{ __("Stock and accounts change now") }}</small></div></button></div>
			</Modal>
		</template>
	</div>
</template>
<script setup>
import { computed, onBeforeUnmount, reactive, ref, shallowRef, watch } from "vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import AuditCount from "./AuditCount.vue";
import AuditSheet from "./AuditSheet.vue";
import { alert, AUDIT_COLOR, call, confirm, doc_link, finder, money, qty } from "./utils.js";
const props = defineProps({ boot: Object, name: String, table: Boolean });
const emit = defineEmits(["back", "open", "born"]);
// "new": an audit in the form that has no row yet
const at = { profile: props.boot.profile.name, name: props.name === "new" ? "" : props.name };
const ARROWS = [["first", "First"], ["prev", "Previous"], ["next", "Next"], ["last", "Last"]];
const near = shallowRef(null);
const can_count = props.boot.can["Count Stock"];
const lead = props.boot.can["Start and Submit Audits"];
const boss = props.boot.can["Reconcile Audits"];
const o = shallowRef(null);
const left = shallowRef(null);
const d = shallowRef(null);
const tab = ref("");
const ask = ref("");
const rest = ref("leave");
const only = ref(true);
const busy = ref(false);
const picked = reactive(new Set());
const counter = ref(null);
const counting = computed(() => ["Counting", "New"].includes(o.value.status));
const done_bins = computed(() => o.value.bins.filter((b) => b.done).length);
const open_rows = computed(() => o.value.waiting ?? o.value.bins.reduce((t, b) => t + b.items - b.counted, 0) + o.value.no_bin);
const tabs = computed(() => (!o.value.name ? [["count", "Items"]] : o.value.table ? [["count", "Items"], ...(counting.value ? [["left", "Not Counted", open_rows.value]] : []), ...(lead || boss ? [["diff", "Differences"]] : [])] : counting.value ? [...(can_count ? [["count", "Count"]] : []), ["left", "Not Counted", open_rows.value], ...(lead || boss ? [["diff", "Differences"]] : [])] : lead || boss ? [["diff", "Differences"]] : []));

async function load() {
	if (!at.name) {
		o.value = { name: "", status: "New", table: true, sees: true, bins: [], no_bin: 0, docstatus: 0 };
		return (tab.value = "count");
	}
	const r = await call("audit.overview", at);
	o.value = r;
	if (!tabs.value.some((t) => t[0] === tab.value)) tab.value = tabs.value.length ? tabs.value[0][0] : "";
}
load().catch(() => emit("back"));
const load_near = () => call("sheet.near", at).then((r) => (near.value = r));
if (props.table) load_near();
function born(name) {
	at.name = name;
	emit("born", name);
	load();
	load_near();
}
let soon;
function load_soon() {
	clearTimeout(soon);
	soon = setTimeout(load, 1200);
}
// others are counting too
const timer = setInterval(() => o.value && (counting.value || o.value.status === "Reconciliation Draft") && !document.hidden && load(), 20000);
onBeforeUnmount(() => (clearInterval(timer), clearTimeout(soon)));

const load_left = async () => (left.value = await call("audit.remaining", at));
const load_diff = async () => (d.value = await call("audit.review", at));
watch(tab, (t) => {
	picked.clear();
	find.value = "";
	if (t === "left") load_left();
	if (t === "diff") load_diff();
});
const rows = computed(() => d.value.rows.map((r) => ({ ...r, key: [r.item_code, r.lot || "", r.location || ""].join("|") })));
const find = ref("");
const fits = computed(() => finder(find.value));
const shown = computed(() => rows.value.filter((r) => (!only.value || r.diff || r.note) && fits.value(r.item_code, r.item_name, r.lot, r.location || __("In no bin"), r.by, r.note)));
const left_shown = computed(() => (left.value || []).map((r, i) => [r, i]).filter(([r]) => fits.value(r.item_code, r.item_name, r.lot, r.location || __("In no bin yet"))));
const tick_all = (e) => left_shown.value.forEach(([, i]) => (e.target.checked ? picked.add(i) : picked.delete(i)));
function count_at(location) {
	if (!can_count) return;
	tab.value = "count";
	counter.value.open(location);
}

async function run(fn) {
	if (busy.value) return;
	busy.value = true;
	try {
		await fn();
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
const post = (method, args) => call(`audit.${method}`, { ...at, ...args }, { post: true, freeze: true });
const not_there = () =>
	run(async () => {
		if (!(await confirm(__("Count {0} rows as 0?", [picked.size])))) return;
		await post("not_there", { rows: JSON.stringify([...picked].map((i) => left.value[i])) });
		picked.clear();
		await Promise.all([load_left(), load()]);
	});
const recount = () =>
	run(async () => {
		const n = await post("recount", { rows: JSON.stringify(rows.value.filter((r) => picked.has(r.key)).map((r) => ({ item_code: r.item_code, lot: r.lot, location: r.location }))) });
		alert(__("{0} rows are back under Not Counted", [n]));
		picked.clear();
		counter.value && counter.value.reload();
		await Promise.all([load_diff(), load()]);
	});
function ask_submit() {
	if (counter.value && counter.value.waiting()) return alert(__("Some counts are still being saved. Wait a moment."), "orange");
	left.value = null;
	rest.value = "leave";
	ask.value = "submit";
	load_left();
}
const submit = () =>
	run(async () => {
		await post("submit", { rest: rest.value });
		ask.value = "";
		await load();
		tab.value === "diff" && load_diff();
	});
const reconcile = (now) =>
	run(async () => {
		const r = await post("reconcile", { submit: now });
		ask.value = "";
		alert(r.queued ? __("{0} is long, so ERPNext submits it in the background. This page shows when it is done.", [r.reconciliation]) : r.reconciliation ? __("Stock Reconciliation {0} created", [r.reconciliation]) : __("The warehouse was right. The bins are corrected."));
		await load();
	});
const close = () => run(async () => (await confirm(__("Close this audit without correcting the stock?"))) && (await post("close"), await load()));
const drop = (method) =>
	run(async () => {
		if (!(await confirm(method === "delete" ? __("Delete this audit and everything that was counted?") : __("Cancel this audit?")))) return;
		await post(method);
		if (method === "delete") emit("back");
		else await load();
	});
const print = () => window.open(`/printview?${new URLSearchParams({ doctype: "Stock Audit", name: at.name, format: "Stock Audit by Location" })}`, "_blank");
function save_file() {
	const head = ["Item Code", "Item Name", "Batch or Serial No", "Location", "System Qty", "Counted Qty", "Difference", ...(d.value.value !== null ? ["Value"] : []), "Counted By", "Note"];
	frappe.tools.downloadify([head, ...shown.value.map((r) => [r.item_code, r.item_name, r.lot || "", r.location || "", r.system, r.qty, r.diff, ...(d.value.value !== null ? [r.value] : []), r.by || "", r.note || ""])], null, at.name);
}
</script>
