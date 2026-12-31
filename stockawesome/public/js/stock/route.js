// Walking through a floor: around racks and walls, on a grid of about half a metre.
import { bounds } from "./layout.js";

const NEAR = 0.3; // a person needs this much beside a rack

export class Floor {
	constructor(slots, marks) {
		this.slots = slots;
		const walls = marks.filter((m) => m.kind === "Wall");
		this.box = bounds([...slots, ...marks], 2.4);
		this.step = Math.max(0.4, Math.sqrt((this.box.w * this.box.h) / 60000));
		this.cols = Math.ceil(this.box.w / this.step);
		this.rows = Math.ceil(this.box.h / this.step);
		this.shut = new Uint8Array(this.cols * this.rows);
		// a door in a wall is a hole in it
		const doors = marks.filter((m) => m.kind === "Door");
		const open = (x, y) => doors.some((d) => x > d.x - 0.1 && x < d.x + d.w + 0.1 && y > d.y - 0.4 && y < d.y + d.d + 0.4);
		const half = this.step / 2;
		for (const r of walls) this.block(r, half, open);
		for (const r of slots) this.block(r, Math.min(NEAR, half));
		this.spots = new Map();
		this.from = new Map();
		// people start at the first door, else at the front corner
		const door = doors[0];
		this.start = door ? this.free(door.x + door.w / 2, door.y + door.d / 2) : this.free(this.box.x + 1.8, this.box.y + this.box.h - 1.7);
	}
	block(r, more, open) {
		const [x0, y0] = this.cell(r.x - more, r.y - more);
		const [x1, y1] = this.cell(r.x + r.w + more, r.y + r.d + more);
		for (let y = y0; y <= y1; y++)
			for (let x = x0; x <= x1; x++) {
				const px = this.box.x + (x + 0.5) * this.step;
				const py = this.box.y + (y + 0.5) * this.step;
				if (px > r.x - more && px < r.x + r.w + more && py > r.y - more && py < r.y + r.d + more && !(open && open(px, py))) this.shut[y * this.cols + x] = 1;
			}
	}
	cell(x, y) {
		return [Math.min(Math.max(Math.floor((x - this.box.x) / this.step), 0), this.cols - 1), Math.min(Math.max(Math.floor((y - this.box.y) / this.step), 0), this.rows - 1)];
	}
	point(i) {
		return { x: this.box.x + ((i % this.cols) + 0.5) * this.step, y: this.box.y + (Math.floor(i / this.cols) + 0.5) * this.step };
	}
	// the free cell closest to a point
	free(x, y) {
		const [cx, cy] = this.cell(x, y);
		for (let r = 0; r < Math.max(this.cols, this.rows); r++) {
			let best = -1;
			let far = Infinity;
			for (let dy = -r; dy <= r; dy++)
				for (let dx = -r; dx <= r; dx += Math.abs(dy) === r ? 1 : 2 * r || 1) {
					const [a, b] = [cx + dx, cy + dy];
					if (a < 0 || b < 0 || a >= this.cols || b >= this.rows || this.shut[b * this.cols + a]) continue;
					const d = dx * dx + dy * dy;
					if (d < far) [far, best] = [d, b * this.cols + a];
				}
			if (best >= 0) return best;
		}
		return 0;
	}
	// where to stand for a slot: in front of it, or behind or beside when something is in the way
	stand(slot) {
		if (!this.spots.has(slot.name)) {
			const out = 0.5 + this.step / 2;
			const mx = slot.x + slot.w / 2;
			const my = slot.y + slot.d / 2;
			const sides = [[mx, slot.y + slot.d + out], [mx, slot.y - out], [slot.x + slot.w + out, my], [slot.x - out, my]];
			if (slot.d > slot.w) sides.unshift(sides.pop(), sides.pop());
			const reach = this.walk(this.start).dist;
			const ok = sides.map(([x, y]) => this.cell(x, y)).map(([x, y]) => y * this.cols + x).find((i) => !this.shut[i] && reach[i] < Infinity);
			this.spots.set(slot.name, ok ?? this.free(...sides[0]));
		}
		return this.spots.get(slot.name);
	}
	// distances from one cell to all others: Dijkstra with steps of 1 and 1.41, kept
	walk(start) {
		if (this.from.has(start)) return this.from.get(start);
		const n = this.cols * this.rows;
		const dist = new Float32Array(n).fill(Infinity);
		const back = new Int32Array(n).fill(-1);
		dist[start] = 0;
		// the steps are 5 or 7 long, so a ring of buckets is enough instead of a heap
		const ring = Array.from({ length: 8 }, () => []);
		ring[0].push(start);
		let left = 1;
		for (let d = 0; left > 0; d++) {
			const list = ring[d % 8];
			ring[d % 8] = [];
			left -= list.length;
			for (const i of list) {
				if (dist[i] !== d) continue;
				const x = i % this.cols;
				const y = (i - x) / this.cols;
				for (let dy = -1; dy <= 1; dy++)
					for (let dx = -1; dx <= 1; dx++) {
						if (!dx && !dy) continue;
						const [a, b] = [x + dx, y + dy];
						if (a < 0 || b < 0 || a >= this.cols || b >= this.rows) continue;
						const j = b * this.cols + a;
						// not through the corner between two racks
						if (this.shut[j] || (dx && dy && (this.shut[y * this.cols + a] || this.shut[b * this.cols + x]))) continue;
						const e = d + (dx && dy ? 7 : 5);
						if (e < dist[j]) {
							dist[j] = e;
							back[j] = i;
							ring[e % 8].push(j);
							left++;
						}
					}
			}
		}
		const out = { dist, back };
		this.from.set(start, out);
		return out;
	}
	metres(a, b) {
		const d = this.walk(a).dist[b];
		if (d < Infinity) return (d / 5) * this.step;
		// no way there on the plan: as the crow flies
		const [p, q] = [this.point(a), this.point(b)];
		return Math.hypot(p.x - q.x, p.y - q.y);
	}
	cells(a, b) {
		const { back, dist } = this.walk(a);
		if (dist[b] === Infinity) return [a, b];
		const out = [b];
		while (out[out.length - 1] !== a) out.push(back[out[out.length - 1]]);
		return out.reverse();
	}
	line(stops) {
		const all = [this.start, ...stops, this.start];
		return all.slice(1).map((b, i) => this.cells(all[i], b));
	}
	length(stops) {
		const all = [this.start, ...stops, this.start];
		return all.slice(1).reduce((t, b, i) => t + this.metres(all[i], b), 0);
	}
	// the order with the shortest walk from the start and back: nearest next, then improved by turning pieces round
	// and by putting single stops elsewhere
	order(stops) {
		const all = [...new Set(stops)];
		if (all.length < 2) return all;
		const nodes = [this.start, ...all];
		const n = nodes.length;
		const d = nodes.map((a) => nodes.map((b) => this.metres(a, b)));
		const left = new Set(all.map((_x, i) => i + 1));
		let tour = [0];
		while (left.size) {
			const at = tour[tour.length - 1];
			let best = -1;
			for (const i of left) if (best < 0 || d[at][i] < d[at][best]) best = i;
			left.delete(best);
			tour.push(best);
		}
		const next = (i) => tour[(i + 1) % n];
		for (let round = 0, better = true; better && round < 60; round++) {
			better = false;
			for (let i = 0; i < n - 1; i++)
				for (let j = i + 1; j < n; j++) {
					if (d[tour[i]][next(i)] + d[tour[j]][next(j)] - d[tour[i]][tour[j]] - d[next(i)][next(j)] > 1e-6) {
						tour = [...tour.slice(0, i + 1), ...tour.slice(i + 1, j + 1).reverse(), ...tour.slice(j + 1)];
						better = true;
					}
				}
			for (let i = 1; i < n; i++) {
				const x = tour[i];
				const rest = tour.filter((_t, k) => k !== i);
				const gain = d[tour[i - 1]][x] + d[x][next(i)] - d[tour[i - 1]][next(i)];
				for (let k = 0; k < n - 1; k++) {
					const [a, b] = [rest[k], rest[(k + 1) % (n - 1)]];
					if (gain - d[a][x] - d[x][b] + d[a][b] > 1e-6) {
						tour = [...rest.slice(0, k + 1), x, ...rest.slice(k + 1)];
						better = true;
						break;
					}
				}
			}
		}
		return tour.slice(1).map((i) => nodes[i]);
	}
}

// corners only, for a smooth line
export function corners(points) {
	return points.filter((p, i) => {
		const [a, b] = [points[i - 1], points[i + 1]];
		return !a || !b || Math.abs((p.x - a.x) * (b.y - p.y) - (p.y - a.y) * (b.x - p.x)) > 1e-9;
	});
}

// how full a bin is, by the same rule as live.py
export function level(items, limits, capacity, until) {
	const qty = Object.values(items || {}).reduce((t, v) => t + v, 0);
	if (qty <= 1e-6) return { level: "Empty", fill: 0 };
	let fill;
	if (capacity > 0) fill = qty / capacity;
	else {
		const shares = Object.entries(items).filter(([k]) => (limits || {})[k] > 0).map(([k, v]) => Math.min(v / limits[k], 1));
		if (!shares.length) return { level: "Stock", fill: null };
		fill = shares.reduce((t, v) => t + v, 0) / shares.length;
	}
	fill = Math.min(fill, 1);
	const [low, mid, high] = until;
	return { level: fill <= low ? "Low" : fill <= mid ? "Mid" : fill <= high ? "High" : "Full", fill };
}

// Which items should lie closer to the start. Every pick is one walk there and back, so changing two bins saves
// (picks of the one - picks of the other) x (difference of the two distances) x 2.
export function advise(bins, free, metres, most = 25) {
	const one = Object.entries(bins).filter(([, items]) => items.length === 1).map(([name, [i]]) => ({ name, ...i, far: metres(name) }));
	const targets = [...one, ...free.map((name) => ({ name, picks: 0, far: metres(name) }))].sort((a, b) => a.far - b.far);
	const out = [];
	for (const a of one) {
		if (!a.picks) continue;
		for (const b of targets) {
			if (b.far >= a.far - 1) break;
			const saves = (a.picks - b.picks) * (a.far - b.far) * 2;
			if (saves > 0 && a.item_code !== b.item_code) out.push({ from: a, to: b, saves });
		}
	}
	out.sort((a, b) => b.saves - a.saves || a.to.far - b.to.far);
	const used = new Set();
	const list = [];
	for (const s of out) {
		if (used.has(s.from.name) || used.has(s.to.name)) continue;
		used.add(s.from.name).add(s.to.name);
		list.push(s);
		if (list.length === most) break;
	}
	return list;
}
