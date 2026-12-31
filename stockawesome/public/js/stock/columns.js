// Columns a user can move, resize and hide. The layout is kept in this browser.
import { computed, reactive, ref } from "vue";
import { remember } from "./utils.js";

// defs: [{f, label, w, off}]; may_show: which columns this user may see at all
export function use_columns({ table, defs, box, may_show = () => true }) {
	const by_name = Object.fromEntries(defs.map((c) => [c.f, c]));
	const kept = remember(`columns:${table}`) || {};
	const names = defs.map((c) => c.f);
	const start = () => ({ order: [...names], hidden: Object.fromEntries(defs.map((c) => [c.f, !!c.off])), widths: {} });
	const s = reactive(start());
	if (kept.order) {
		// a column that is new since then goes to its usual place at the end
		s.order = [...kept.order.filter((f) => by_name[f]), ...names.filter((f) => !kept.order.includes(f))];
		Object.assign(s.hidden, kept.hidden);
		Object.assign(s.widths, kept.widths);
	}
	const store = () => remember(`columns:${table}`, { order: s.order, hidden: s.hidden, widths: s.widths });
	const available = computed(() => s.order.map((f) => by_name[f]).filter(may_show));
	const columns = computed(() => available.value.filter((c) => c.always || !s.hidden[c.f]));
	const width = (c) => s.widths[c.f] || c.w;
	const total = computed(() => columns.value.reduce((t, c) => t + width(c), 0));

	function show(c, on) {
		s.hidden[c.f] = !on;
		store();
	}
	function put(field, target, after) {
		const list = s.order.filter((f) => f !== field);
		list.splice(list.indexOf(target) + (after ? 1 : 0), 0, field);
		s.order = list;
		store();
	}
	const step = (i, by) => put(available.value[i].f, available.value[i + by].f, by > 0);
	function reset() {
		Object.assign(s, start());
		store();
	}

	const moving = ref(null);
	const over = ref(null);
	const side = ref("before");
	const head_class = (c) => ({ movable: true, lifted: moving.value === c.f, [side.value]: moving.value && over.value === c.f });
	function drag(e, c) {
		moving.value = c.f;
		e.dataTransfer.effectAllowed = "move";
		e.dataTransfer.setData("text/plain", "");
	}
	const drag_end = () => (moving.value = over.value = null);
	function drag_over(e, c) {
		if (!moving.value) return;
		e.preventDefault();
		const cell = e.currentTarget.getBoundingClientRect();
		side.value = e.clientX > cell.left + cell.width / 2 ? "after" : "before";
		over.value = c.f;
		const b = box.value.getBoundingClientRect();
		if (e.clientX > b.right - 90) box.value.scrollLeft += 14;
		else if (e.clientX < b.left + 90) box.value.scrollLeft -= 14;
	}
	function drop(c) {
		if (moving.value && moving.value !== c.f) put(moving.value, c.f, side.value === "after");
		drag_end();
	}
	function resize(e, c) {
		const from = e.clientX, was = width(c);
		const move = (ev) => (s.widths[c.f] = Math.min(800, Math.max(44, was + ev.clientX - from)));
		const up = () => {
			window.removeEventListener("mousemove", move);
			window.removeEventListener("mouseup", up);
			store();
		};
		window.addEventListener("mousemove", move);
		window.addEventListener("mouseup", up);
	}
	return reactive({ available, columns, hidden: computed(() => s.hidden), total, width, show, step, reset, head_class, drag, drag_end, drag_over, drop, resize });
}
