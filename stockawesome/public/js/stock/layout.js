// Where the slots of a floor are, in metres. x goes right, y goes down (towards the viewer in 3D).
export const SIZE = { Rack: { w: 2.4, d: 1.2 }, "Floor Area": { w: 3, d: 3 } };
export const AISLE = 2.4;
const GAP = 0.15;

// Slots in rows: A01 A02 A03 in one row, B01 B02 in the next. One slot per letter (A, B, C) fills rows of `per_row`.
export function arrange(slots, { aisle = AISLE, per_row = 0, back_to_back = false, top = 0 } = {}) {
	const groups = new Map();
	for (const s of slots) {
		const letters = (String(s.code).match(/^[A-Z]*/) || [""])[0];
		if (!groups.has(letters)) groups.set(letters, []);
		groups.get(letters).push(s);
	}
	let rows = [...groups.values()];
	if (rows.every((r) => r.length === 1)) rows = [slots];
	const max = per_row || (rows.length === 1 ? Math.max(4, Math.ceil(Math.sqrt(slots.length * 1.6))) : 40);
	rows = rows.flatMap((r) => Array.from({ length: Math.ceil(r.length / max) }, (_, i) => r.slice(i * max, (i + 1) * max)));
	const out = {};
	let y = top;
	rows.forEach((row, i) => {
		let x = 0;
		let deep = 0;
		for (const s of row) {
			const size = s.w ? { w: s.w, d: s.d } : SIZE[s.type] || SIZE.Rack;
			out[s.name] = { x: round(x), y: round(y), ...size };
			x += size.w + (s.type === "Floor Area" ? 0.6 : GAP);
			deep = Math.max(deep, size.d);
		}
		y += deep + (back_to_back && i % 2 === 0 ? GAP : aisle);
	});
	return out;
}

// every slot with a place: as drawn on the plan, and what was never placed in rows below that
export function placed(slots) {
	const done = slots.filter((s) => s.w);
	const rest = slots.filter((s) => !s.w);
	const top = done.length ? Math.max(...done.map((s) => s.y + s.d)) + AISLE : 0;
	const auto = arrange(rest, { top });
	const out = slots.map((s) => (s.w ? { ...s, auto: false } : { ...s, ...auto[s.name], auto: true }));
	// the code stands below a slot; above it when another slot is right behind, and inside when both sides are taken
	const sorted = [...out].sort((a, b) => a.y - b.y);
	const taken = (s, y) => sorted.some((o) => o !== s && o.y < y + 0.35 && o.y + o.d > y + 0.05 && o.x < s.x + s.w * 0.8 && o.x + o.w > s.x + s.w * 0.2);
	for (const s of out) s.side = !taken(s, s.y + s.d) ? "below" : !taken(s, s.y - 0.4) ? "above" : "none";
	return out;
}

export const round = (v, step = 0.001) => Math.round(Math.round(v / step) * step * 1000) / 1000;

export function bounds(rects, margin = 1.5) {
	if (!rects.length) return { x: 0, y: 0, w: 12, h: 8 };
	const x = Math.min(...rects.map((r) => r.x)) - margin;
	const y = Math.min(...rects.map((r) => r.y)) - margin;
	return { x, y, w: Math.max(...rects.map((r) => r.x + r.w)) + margin - x, h: Math.max(...rects.map((r) => r.y + r.d)) + margin - y };
}

// The bins of a slot seen from above. A rack shows its levels next to each other, a floor area its fields.
export function cells(slot) {
	const n = slot.bins.length;
	const cols = slot.type === "Floor Area" ? Math.min(n, Math.max(1, Math.round(Math.sqrt((n * slot.w) / slot.d)))) : slot.w >= slot.d ? n : 1;
	const lines = Math.ceil(n / cols);
	const pad = Math.min(slot.w, slot.d) * 0.07;
	const w = (slot.w - pad * 2) / cols;
	const d = (slot.d - pad * 2) / lines;
	const gap = Math.min(w, d) * 0.06;
	return slot.bins.map((name, i) => ({ name, x: slot.x + pad + (i % cols) * w + gap, y: slot.y + pad + Math.floor(i / cols) * d + gap, w: w - gap * 2, d: d - gap * 2 }));
}
