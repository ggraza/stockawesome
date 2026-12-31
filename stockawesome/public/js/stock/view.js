import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";

// Moving and zooming an SVG in metres: mouse wheel, drag, two fingers. `drag(e, point)` may take over a press by
// returning { move(point, e), up(e) }.
export function use_view(svg, { box, drag, click }) {
	const size = reactive({ w: 800, h: 500 });
	const v = reactive({ x: 0, y: 0, k: 40 }); // k: pixels per metre
	const view_box = computed(() => `${v.x} ${v.y} ${size.w / v.k} ${size.h / v.k}`);
	const panning = ref(false);
	let touched = false;
	const least = () => Math.min(fit_k(), 40) * 0.5;
	const fit_k = () => Math.min(size.w / box().w, size.h / box().h);
	function fit() {
		const b = box();
		v.k = Math.min(fit_k(), 90);
		v.x = b.x + b.w / 2 - size.w / v.k / 2;
		v.y = b.y + b.h / 2 - size.h / v.k / 2;
		touched = false;
	}
	const point = (e) => {
		const r = svg.value.getBoundingClientRect();
		return { x: v.x + (e.clientX - r.left) / v.k, y: v.y + (e.clientY - r.top) / v.k };
	};
	function zoom(f, at) {
		const c = at || { x: v.x + size.w / v.k / 2, y: v.y + size.h / v.k / 2 };
		const k = Math.min(Math.max(v.k * f, least()), 400);
		v.x = c.x - ((c.x - v.x) * v.k) / k;
		v.y = c.y - ((c.y - v.y) * v.k) / k;
		v.k = k;
		touched = true;
	}
	function center(x, y, k) {
		if (k) v.k = Math.max(v.k, k);
		v.x = x - size.w / v.k / 2;
		v.y = y - size.h / v.k / 2;
		touched = true;
	}
	const wheel = (e) => {
		e.preventDefault();
		zoom(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0016)), point(e));
	};

	const fingers = new Map();
	let one = null; // { x, y, start, taken, moved }
	function down(e) {
		if (e.button > 1) return;
		fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
		if (fingers.size === 2) {
			// a second finger ends what the first one began
			if (one && one.taken && one.taken.cancel) one.taken.cancel();
			one = null;
			return;
		}
		if (fingers.size > 2) return;
		const p = point(e);
		one = { x: e.clientX, y: e.clientY, vx: v.x, vy: v.y, target: e.target, moved: false, taken: e.button === 0 && drag ? drag(e, p) : null };
	}
	function move(e) {
		if (!fingers.has(e.pointerId)) return;
		const before = [...fingers.values()].map((f) => ({ ...f }));
		fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
		if (fingers.size === 2) {
			const [a, b] = [...fingers.values()];
			const far = (p, q) => Math.hypot(p.x - q.x, p.y - q.y) || 1;
			const r = svg.value.getBoundingClientRect();
			const mid = { clientX: (a.x + b.x) / 2, clientY: (a.y + b.y) / 2 };
			const was = { x: (before[0].x + before[1].x) / 2, y: (before[0].y + before[1].y) / 2 };
			v.x -= (mid.clientX - was.x) / v.k;
			v.y -= (mid.clientY - was.y) / v.k;
			zoom(far(a, b) / far(before[0], before[1]), { x: v.x + (mid.clientX - r.left) / v.k, y: v.y + (mid.clientY - r.top) / v.k });
			return;
		}
		if (!one) return;
		if (!one.moved && Math.hypot(e.clientX - one.x, e.clientY - one.y) < 5) return;
		if (!one.moved) svg.value.setPointerCapture(e.pointerId);
		one.moved = true;
		if (one.taken) return one.taken.move(point(e), e);
		panning.value = true;
		v.x = one.vx - (e.clientX - one.x) / v.k;
		v.y = one.vy - (e.clientY - one.y) / v.k;
		touched = true;
	}
	function up(e) {
		if (!fingers.delete(e.pointerId)) return;
		const was = one;
		if (fingers.size) return;
		one = null;
		panning.value = false;
		if (!was) return;
		if (was.taken) was.taken.up(e, was.moved);
		if (!was.moved && e.type === "pointerup" && click) click(e, was.target);
	}
	let watcher;
	onMounted(() => {
		const el = svg.value;
		el.addEventListener("wheel", wheel, { passive: false });
		watcher = new ResizeObserver(() => {
			if (!el.clientWidth) return;
			size.w = el.clientWidth;
			size.h = el.clientHeight;
			if (!touched) fit();
		});
		watcher.observe(el);
	});
	onBeforeUnmount(() => watcher && watcher.disconnect());
	return { v, size, view_box, panning, fit, zoom, center, point, on: { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up } };
}
