<template>
	<div class="sa-editor">
		<div class="sa-edittools">
			<button class="sa-btn small" @click="ask = true"><Icon name="layout" />{{ __("Arrange") }}</button>
			<button v-for="k in KINDS" :key="k[0]" class="sa-btn small" @click="add(k)"><Icon name="plus" />{{ __(k[0]) }}</button>
			<span class="sep" />
			<button class="sa-iconbtn" :disabled="!past.length" :title="__('Undo')" @click="undo"><Icon name="undo" /></button>
			<button class="sa-iconbtn flip" :disabled="!future.length" :title="__('Redo')" @click="redo"><Icon name="undo" /></button>
			<label class="snap">{{ __("Grid") }}<select v-model.number="step" class="sa-input"><option :value="0.05">5 cm</option><option :value="0.1">10 cm</option><option :value="0.25">25 cm</option><option :value="0.5">50 cm</option><option :value="1">1 m</option></select></label>
			<span class="sa-grow" />
			<span v-if="clashes.size" class="sa-chip orange">{{ __("{0} slots overlap", [clashes.size]) }}</span>
			<button class="sa-btn small" @click="leave">{{ __("Cancel") }}</button>
			<button class="sa-btn small success" :disabled="busy || (!past.length && !fresh)" @click="save"><Icon name="save" />{{ __("Save plan") }}</button>
		</div>
		<div class="sa-stage">
			<svg ref="svg" class="sa-plan edit" :class="{ panning }" :viewBox="view_box" tabindex="0" role="application" :aria-label="__('Floor plan editor')" v-on="on" @keydown="key" @dblclick="whole_row">
				<defs><pattern id="sa-grid" width="1" height="1" patternUnits="userSpaceOnUse"><path d="M1 0H0V1" class="line" /></pattern></defs>
				<rect x="-10000" y="-10000" width="20000" height="20000" fill="url(#sa-grid)" />
				<PlanMarks :marks="marks" :picked="picked" />
				<g v-for="s in drawn" :key="s.id" class="slot" :class="{ picked: picked.has(s.id), clash: clashes.has(s.id) }" :data-id="s.id">
					<rect class="body" :x="s.x" :y="s.y" :width="s.w" :height="s.d" rx=".06" />
					<PlanText :x="s.x + s.w / 2" :y="s.y + s.d / 2" :size="Math.min(0.55, s.w * 0.28, s.d * 0.6)">{{ s.code }}</PlanText>
				</g>
				<rect v-if="single" class="handle" data-size="1" :x="single.x + single.w - 7 / v.k" :y="single.y + single.d - 7 / v.k" :width="14 / v.k" :height="14 / v.k" :rx="3 / v.k" />
				<rect v-if="band" class="band" :x="band.x" :y="band.y" :width="band.w" :height="band.d" />
			</svg>
			<div class="sa-zoom"><button class="sa-iconbtn" :title="__('Zoom in')" @click="zoom(1.3)"><Icon name="plus" /></button><button class="sa-iconbtn" :title="__('Zoom out')" @click="zoom(1 / 1.3)"><Icon name="minus" /></button><button class="sa-iconbtn" :title="__('Show all')" @click="fit"><Icon name="full" /></button></div>
			<div v-if="picked.size" class="sa-props">
				<b>{{ single ? single.code || __(single.kind) : __("{0} selected", [picked.size]) }}</b>
				<div class="four"><template v-if="single"><label>X<input class="sa-input" type="number" :step="step" :value="single.x" @change="put('x', $event)" /></label><label>Y<input class="sa-input" type="number" :step="step" :value="single.y" @change="put('y', $event)" /></label></template>
					<label>{{ __("Width") }}<input class="sa-input" type="number" min="0.1" :step="step" :value="same('w')" @change="put('w', $event)" /></label><label>{{ __("Depth") }}<input class="sa-input" type="number" min="0.1" :step="step" :value="same('d')" @change="put('d', $event)" /></label></div>
				<label v-if="single && !single.code && single.kind !== 'Wall'">{{ __("Text") }}<input class="sa-input" maxlength="60" :value="single.text" @change="put('text', $event)" /></label>
				<div class="row"><button class="sa-btn small" @click="turn">{{ __("Turn 90°") }}</button><button v-if="picked.size > 1" class="sa-btn small" @click="align('y')">{{ __("Same row") }}</button><button v-if="picked.size > 1" class="sa-btn small" @click="align('x')">{{ __("Same column") }}</button><button v-if="only_marks" class="sa-btn small" @click="copy">{{ __("Copy") }}</button><button v-if="only_marks" class="sa-btn small danger" @click="remove"><Icon name="trash" /></button></div>
			</div>
			<p v-else class="sa-hint">{{ __("Drag a slot to move it. Shift: select several, or draw a box around them. Double click: the whole row. Arrow keys move by one grid step.") }}</p>
		</div>
		<Modal v-if="ask" solid :title="__('Arrange all slots in rows')" :width="480" @close="ask = false">
			<p class="sa-note">{{ __("Slots with the same letters come into one row: A01, A02, A03. Walls, doors and areas stay where they are.") }}</p>
			<div class="sa-form2"><label><span>{{ __("Aisle between rows (m)") }}</span><input v-model.number="o.aisle" type="number" min="0" max="50" step="0.1" class="sa-input" /></label><label><span>{{ __("Slots per row") }}</span><input v-model.number="o.per_row" type="number" min="0" max="500" class="sa-input" /><small>{{ __("0 = automatic") }}</small></label>
				<label class="tick wide"><input v-model="o.back_to_back" type="checkbox" />{{ __("Two rows back to back, then an aisle") }}</label></div>
			<template #footer><button class="sa-btn" @click="ask = false">{{ __("Cancel") }}</button><button class="sa-btn success" @click="arrange_all">{{ __("Arrange") }}</button></template>
		</Modal>
	</div>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import PlanMarks from "./PlanMarks.vue";
import PlanText from "./PlanText.vue";
import { AISLE, arrange, bounds, round } from "./layout.js";
import { alert, call, confirm, remember } from "./utils.js";
import { use_view } from "./view.js";
const props = defineProps({ profile: String, floor: Object, start: Array });
const emit = defineEmits(["close", "saved"]);
const KINDS = [["Wall", 6, 0.2], ["Door", 2, 0.3], ["Area", 4, 3]];

const svg = ref(null);
const busy = ref(false);
const ask = ref(false);
const o = reactive({ aisle: AISLE, per_row: 0, back_to_back: false });
const step = ref(remember("plan_step") || 0.25);
let ids = 0;
// slots and marks alike: { id, name, code, kind, x, y, w, d, text }; every change makes a new list
const all = shallowRef([
	...props.start.map((s) => ({ id: s.name, name: s.name, code: s.code, type: s.type, x: s.x, y: s.y, w: s.w, d: s.d })),
	...props.floor.marks.map((m) => ({ ...m, id: `m${ids++}` })),
]);
// a plan that was never saved can be saved as it is proposed
const fresh = props.start.some((s) => s.auto);
const slots = computed(() => all.value.filter((i) => i.name));
// what is being moved lies on top
const drawn = computed(() => [...slots.value].sort((a, b) => picked.has(a.id) - picked.has(b.id)));
const marks = computed(() => all.value.filter((i) => !i.name));
const picked = reactive(new Set());
const chosen = computed(() => all.value.filter((i) => picked.has(i.id)));
const single = computed(() => (chosen.value.length === 1 ? chosen.value[0] : null));
const only_marks = computed(() => chosen.value.length && chosen.value.every((i) => !i.name));
const same = (f) => (chosen.value.every((i) => i[f] === chosen.value[0][f]) ? chosen.value[0][f] : "");

const past = shallowRef([]);
const future = shallowRef([]);
function change(next) {
	past.value = [...past.value.slice(-99), all.value];
	future.value = [];
	all.value = next;
}
const step_back = (from, to) => {
	if (!from.value.length) return;
	to.value = [...to.value, all.value];
	all.value = from.value[from.value.length - 1];
	from.value = from.value.slice(0, -1);
	[...picked].forEach((id) => all.value.some((i) => i.id === id) || picked.delete(id));
};
const undo = () => step_back(past, future);
const redo = () => step_back(future, past);
const edit = (fn) => change(all.value.map((i) => (picked.has(i.id) ? { ...i, ...fn(i) } : i)));
const clashes = computed(() => {
	const out = new Set();
	const by_x = [...slots.value].sort((a, b) => a.x - b.x);
	by_x.forEach((a, i) => {
		for (let j = i + 1; j < by_x.length && by_x[j].x < a.x + a.w - 0.01; j++) {
			const b = by_x[j];
			if (b.y < a.y + a.d - 0.01 && a.y < b.y + b.d - 0.01) out.add(a.id).add(b.id);
		}
	});
	return out;
});

// ------------------------------------------------------------- mouse and touch
const band = ref(null);
const of = (target) => {
	const el = target.closest("[data-id],[data-mark]");
	return el ? el.dataset.id || el.dataset.mark : "";
};
const { v, view_box, panning, fit, zoom, center, on } = use_view(svg, {
	box: () => bounds(all.value, 2),
	drag(e, from) {
		svg.value.focus({ preventScroll: true });
		const before = all.value;
		const done = (moved) => {
			if (!moved || all.value === before) return;
			past.value = [...past.value.slice(-99), before];
			future.value = [];
		};
		const cancel = () => (all.value = before);
		if (e.target.dataset.size) {
			const s = single.value;
			return { cancel, move: (p) => (all.value = before.map((i) => (i === s ? { ...i, w: Math.max(step.value, round(s.w + p.x - from.x, step.value)), d: Math.max(step.value, round(s.d + p.y - from.y, step.value)) } : i))), up: (_e, moved) => done(moved) };
		}
		const id = of(e.target);
		if (id) {
			const more = e.shiftKey || e.ctrlKey || e.metaKey;
			const had = picked.has(id);
			if (!had && !more) picked.clear();
			picked.add(id);
			const main = before.find((i) => i.id === id);
			return {
				cancel,
				move(p) {
					// the one under the mouse sits on the grid, the others keep their distance to it
					const dx = round(main.x + p.x - from.x, step.value) - main.x;
					const dy = round(main.y + p.y - from.y, step.value) - main.y;
					all.value = before.map((i) => (picked.has(i.id) ? { ...i, x: round(i.x + dx), y: round(i.y + dy) } : i));
				},
				up(_e, moved) {
					if (moved) return done(true);
					if (more && had) picked.delete(id);
					else if (!more) {
						picked.clear();
						picked.add(id);
					}
				},
			};
		}
		if (e.shiftKey)
			return {
				cancel: () => (band.value = null),
				move: (p) => (band.value = { x: Math.min(p.x, from.x), y: Math.min(p.y, from.y), w: Math.abs(p.x - from.x), d: Math.abs(p.y - from.y) }),
				up() {
					const b = band.value;
					band.value = null;
					if (b) all.value.forEach((i) => i.x < b.x + b.w && b.x < i.x + i.w && i.y < b.y + b.d && b.y < i.y + i.d && picked.add(i.id));
				},
			};
		return null;
	},
	click(e, target) {
		const id = of(target);
		if (!id && !target.dataset.size && !e.shiftKey) picked.clear();
	},
});
// double click: the whole row
const letters = (c) => (String(c).match(/^[A-Z]*/) || [""])[0];
function whole_row(e) {
	const s = slots.value.find((i) => i.id === of(e.target));
	if (s) slots.value.forEach((i) => letters(i.code) === letters(s.code) && picked.add(i.id));
}
const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
function key(e) {
	const ctrl = e.ctrlKey || e.metaKey;
	if (ctrl && e.key.toLowerCase() === "z") (e.shiftKey ? redo : undo)();
	else if (ctrl && e.key.toLowerCase() === "y") redo();
	else if (ctrl && e.key.toLowerCase() === "a") all.value.forEach((i) => picked.add(i.id));
	else if (ARROWS[e.key] && picked.size) edit((i) => ({ x: round(i.x + ARROWS[e.key][0] * step.value), y: round(i.y + ARROWS[e.key][1] * step.value) }));
	else if (["Delete", "Backspace"].includes(e.key) && only_marks.value) remove();
	else if (e.key === "Escape" && picked.size) picked.clear();
	else return;
	e.preventDefault();
	e.stopPropagation();
}

// ------------------------------------------------------------- the box beside
function put(field, e) {
	const value = field === "text" ? e.target.value : Number(e.target.value);
	if (field !== "text" && (!Number.isFinite(value) || e.target.value === "" || (["w", "d"].includes(field) && value < 0.1))) return (e.target.value = same(field));
	edit(() => ({ [field]: value }));
}
const turn = () => edit((i) => ({ x: round(i.x + (i.w - i.d) / 2, 0.05), y: round(i.y + (i.d - i.w) / 2, 0.05), w: i.d, d: i.w }));
const align = (f) => {
	const to = Math.min(...chosen.value.map((i) => i[f]));
	edit(() => ({ [f]: to }));
};
function take(list) {
	change([...all.value, ...list]);
	picked.clear();
	list.forEach((i) => picked.add(i.id));
}
function add([kind, w, d]) {
	const b = bounds(all.value, 0);
	const item = { id: `m${ids++}`, kind, w, d, text: kind === "Wall" ? "" : __(kind), x: round(b.x, step.value), y: round(b.y - d - 1, step.value) };
	take([item]);
	center(item.x + w / 2, item.y + d / 2);
}
const copy = () => take(chosen.value.map((i) => ({ ...i, id: `m${ids++}`, x: round(i.x + 1), y: round(i.y + 1) })));
const remove = () => {
	change(all.value.filter((i) => !picked.has(i.id)));
	picked.clear();
};
function arrange_all() {
	const at = arrange(slots.value.map((s) => ({ ...s, name: s.id })), { aisle: Math.max(0, o.aisle || 0), per_row: Math.max(0, o.per_row || 0), back_to_back: o.back_to_back });
	change(all.value.map((i) => (at[i.id] ? { ...i, ...at[i.id] } : i)));
	ask.value = false;
	nextTick(fit);
}

async function save() {
	busy.value = true;
	remember("plan_step", step.value);
	try {
		await call("live.save_plan", { profile: props.profile, floor: props.floor.name, version: props.floor.version, slots: JSON.stringify(slots.value.map(({ name, x, y, w, d }) => ({ name, x, y, w, d }))), marks: JSON.stringify(marks.value.map(({ kind, x, y, w, d, text }) => ({ kind, x, y, w, d, text }))) }, { post: true });
		alert(__("Floor plan saved"));
		past.value = [];
		emit("saved");
	} catch (e) {
		// Frappe has shown the message
	} finally {
		busy.value = false;
	}
}
async function leave() {
	if (past.value.length && !(await confirm(__("Leave without saving the changes of this plan?")))) return;
	emit("close");
}
const warn = (e) => past.value.length && e.preventDefault();
window.addEventListener("beforeunload", warn);
onBeforeUnmount(() => window.removeEventListener("beforeunload", warn));
</script>
