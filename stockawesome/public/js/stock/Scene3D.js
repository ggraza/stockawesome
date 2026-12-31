import * as T from "../vendor/three.js";
import { bounds, cells } from "./layout.js";

const POST = 0.07;
const SHELF = 0.05;
const NONE = new T.Matrix4().makeScale(0, 0, 0);
const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// The same data as the 2D plan. x stays x, y of the plan becomes z, height is y.
export class Scene3D {
	constructor(el, { pick, hover }) {
		this.el = el;
		this.on = { pick, hover };
		this.renderer = new T.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
		this.renderer.shadowMap.enabled = true;
		this.renderer.shadowMap.type = T.PCFShadowMap;
		this.renderer.shadowMap.autoUpdate = false;
		el.appendChild(this.renderer.domElement);
		this.scene = new T.Scene();
		this.camera = new T.PerspectiveCamera(38, 1, 0.1, 5000);
		this.controls = new T.OrbitControls(this.camera, this.renderer.domElement);
		Object.assign(this.controls, { enableDamping: !still(), dampingFactor: 0.12, maxPolarAngle: Math.PI * 0.49, zoomToCursor: true, screenSpacePanning: false });
		this.controls.addEventListener("change", () => this.draw());
		this.sky = new T.HemisphereLight("#ffffff", "#8a8f9c", 1.9);
		this.sun = new T.DirectionalLight("#ffffff", 1.75);
		this.sun.castShadow = true;
		this.sun.shadow.mapSize.set(2048, 2048);
		this.sun.shadow.bias = -0.0006;
		this.sun.shadow.normalBias = 0.03;
		this.scene.add(this.sky, this.sun, this.sun.target);
		this.parts = [];
		this.bins = new Map(); // name: { i, x, y, z, w, d, room, fill, to, from, color, ... }
		this.names = [];
		this.ray = new T.Raycaster();
		this.lit = null;
		this.off = new Set();
		this.chosen = "";
		this.listen();
		this.watcher = new ResizeObserver(() => this.resize());
		this.watcher.observe(el);
		this.resize();
	}

	// ------------------------------------------------------------- mouse and touch
	listen() {
		const c = this.renderer.domElement;
		let down = null;
		c.addEventListener("pointerdown", (e) => (down = { x: e.clientX, y: e.clientY }));
		c.addEventListener("pointerup", (e) => {
			if (down && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 6) this.on.pick(this.at(e));
			down = null;
		});
		let wait = false;
		c.addEventListener("pointermove", (e) => {
			if (e.pointerType === "touch" || e.buttons || wait) return;
			wait = true;
			requestAnimationFrame(() => {
				wait = false;
				if (this.gone) return;
				const name = this.at(e);
				c.style.cursor = name ? "pointer" : "grab";
				this.on.hover(name, e);
			});
		});
		c.addEventListener("pointerleave", () => this.on.hover("", null));
	}
	at(e) {
		if (!this.zone) return "";
		const box = this.renderer.domElement.getBoundingClientRect();
		this.ray.setFromCamera(new T.Vector2(((e.clientX - box.left) / box.width) * 2 - 1, -((e.clientY - box.top) / box.height) * 2 + 1), this.camera);
		const hit = this.ray.intersectObject(this.zone)[0];
		return hit ? this.names[hit.instanceId] : "";
	}

	// ------------------------------------------------------------- building the floor
	set_theme(colors) {
		this.colors = colors;
		this.scene.background = new T.Color(colors.bg);
		this.sky.groundColor.set(colors.dark ? "#59607a" : "#a9adba");
		if (this.floor) this.set_floor(this.floor.slots, this.floor.marks, this.floor.state);
	}
	keep(part) {
		this.parts.push(part);
		this.scene.add(part);
		return part;
	}
	clear() {
		for (const p of this.parts) {
			this.scene.remove(p);
			if (p.geometry) p.geometry.dispose();
			for (const m of [p.material].flat().filter(Boolean)) {
				if (m.map) m.map.dispose();
				m.dispose();
			}
			if (p.dispose) p.dispose();
		}
		this.parts = [];
		this.outline = this.zone = null;
		this.outlines = [];
		this.extra = [];
	}
	boxes(list, color, { shadow = true, receive = true } = {}) {
		if (!list.length) return null;
		const mesh = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshLambertMaterial({ color }), list.length);
		list.forEach((b, i) => mesh.setMatrixAt(i, box(b)));
		mesh.castShadow = shadow;
		mesh.receiveShadow = receive;
		return this.keep(mesh);
	}

	set_floor(slots, marks, state) {
		this.clear();
		this.floor = { slots, marks, state };
		const c = this.colors;
		const posts = [];
		const shelves = [];
		const pads = [];
		const labels = [];
		const old = this.bins;
		this.bins = new Map();
		for (const s of slots) {
			const n = s.bins.length;
			const area = s.type === "Floor Area";
			const step = n > 6 ? 0.75 : 0.95;
			if (area) {
				pads.push({ x: s.x, y: 0.005, z: s.y, w: s.w, h: 0.05, d: s.d });
				for (const cell of cells(s)) this.bins.set(cell.name, { x: cell.x, y: 0.06, z: cell.y, w: cell.w, d: cell.d, room: 1.5 });
			} else {
				const top = 0.12 + n * step;
				for (const [px, pz] of [[0, 0], [s.w - POST, 0], [0, s.d - POST], [s.w - POST, s.d - POST]]) posts.push({ x: s.x + px, y: 0, z: s.y + pz, w: POST, h: top, d: POST });
				s.bins.forEach((name, i) => {
					const y = 0.12 + i * step;
					shelves.push({ x: s.x, y: y - SHELF, z: s.y, w: s.w, h: SHELF, d: s.d });
					const in_x = Math.min(0.14, s.w * 0.1);
					const in_z = Math.min(0.1, s.d * 0.1);
					this.bins.set(name, { x: s.x + in_x, y, z: s.y + in_z, w: s.w - in_x * 2, d: s.d - in_z * 2, room: step - SHELF - 0.1 });
				});
			}
			const size = Math.min(0.62, Math.max(0.3, s.w * 0.26));
			if (s.side !== "none") labels.push({ text: s.code, x: s.x + s.w / 2, z: s.side === "above" ? s.y - size * 0.62 : s.y + s.d + size * 0.62, size, y: 0.02 });
		}
		this.names = [...this.bins.keys()];
		this.names.forEach((name, i) => {
			const b = this.bins.get(name);
			const s = state[name];
			b.i = i;
			b.fill = old.has(name) ? old.get(name).fill : height(s);
			b.to = height(s);
			b.state = s;
		});

		this.boxes(posts, c.rack);
		this.boxes(shelves, c.shelf);
		this.boxes(pads, c.shelf, { shadow: false });
		if (this.names.length) {
			this.load = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshLambertMaterial({ color: "#ffffff" }), this.names.length);
			this.load.instanceMatrix.setUsage(T.DynamicDrawUsage);
			this.load.castShadow = this.load.receiveShadow = true;
			this.load.frustumCulled = false;
			this.keep(this.load);
			this.flag = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshLambertMaterial({ color: "#ffffff" }), this.names.length);
			this.flag.frustumCulled = false;
			this.keep(this.flag);
			// what the mouse hits: the whole room of a bin, also when it is empty
			this.zone = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshBasicMaterial(), this.names.length);
			this.zone.visible = false;
			this.names.forEach((name, i) => {
				const b = this.bins.get(name);
				this.zone.setMatrixAt(i, box({ x: b.x, y: b.y, z: b.z, w: b.w, h: b.room, d: b.d }));
			});
			this.zone.computeBoundingSphere();
			this.keep(this.zone);
		} else this.load = this.flag = null;

		const walls = marks.filter((m) => m.kind === "Wall");
		this.boxes(walls.map((m) => ({ x: m.x, y: 0, z: m.y, w: m.w, h: 1.5, d: m.d })), c.wall);
		for (const m of marks) {
			if (m.kind === "Wall") continue;
			const door = m.kind === "Door";
			const flat = this.keep(new T.Mesh(new T.PlaneGeometry(m.w, m.d), new T.MeshBasicMaterial({ color: door ? c.main : c.mark, transparent: true, opacity: door ? 0.75 : 0.22, depthWrite: false })));
			flat.rotation.x = -Math.PI / 2;
			flat.position.set(m.x + m.w / 2, 0.012, m.y + m.d / 2);
			if (m.text) labels.push({ text: m.text, x: m.x + m.w / 2, z: door ? m.y - 0.4 : m.y + m.d / 2, size: 0.55, y: 0.03 });
		}

		const all = [...slots, ...marks];
		this.box = bounds(all, 3);
		this.high = Math.max(1.6, ...this.names.map((n) => this.bins.get(n).y + this.bins.get(n).room));
		this.ground();
		this.write(labels);
		this.light();
		this.show(this.lit, this.off);
		this.select(this.chosen);
		this.overlay(this.over);
		if (!this.seen) this.fit();
	}
	ground() {
		const { x, y, w, h } = this.box;
		const plane = this.keep(new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshLambertMaterial({ color: this.colors.ground })));
		plane.rotation.x = -Math.PI / 2;
		plane.position.set(x + w / 2, 0, y + h / 2);
		plane.receiveShadow = true;
		const points = [];
		const step = Math.max(w, h) > 160 ? 5 : 1;
		for (let i = Math.ceil(x / step) * step; i <= x + w; i += step) points.push(i, 0.006, y, i, 0.006, y + h);
		for (let i = Math.ceil(y / step) * step; i <= y + h; i += step) points.push(x, 0.006, i, x + w, 0.006, i);
		const g = new T.BufferGeometry();
		g.setAttribute("position", new T.Float32BufferAttribute(points, 3));
		this.keep(new T.LineSegments(g, new T.LineBasicMaterial({ color: this.colors.grid, transparent: true, opacity: 0.55 })));
	}
	light() {
		const { x, y, w, h } = this.box;
		const size = Math.max(w, h) * 0.62 + this.high;
		this.sun.target.position.set(x + w / 2, 0, y + h / 2);
		this.sun.position.set(x + w / 2 - size * 0.5, size * 1.5, y + h / 2 + size * 0.75);
		Object.assign(this.sun.shadow.camera, { left: -size, right: size, top: size, bottom: -size, near: 0.5, far: size * 4 });
		this.sun.shadow.camera.updateProjectionMatrix();
	}
	// all codes in one picture, so a thousand labels are one drawing
	write(labels, color = this.colors.ink) {
		if (!labels.length) return;
		const W = 256;
		const H = 64;
		const per = 8;
		const page = 256;
		for (let start = 0; start < labels.length; start += page) {
			const part = labels.slice(start, start + page);
			const canvas = document.createElement("canvas");
			canvas.width = W * per;
			canvas.height = H * Math.ceil(part.length / per);
			const p = canvas.getContext("2d");
			p.fillStyle = color;
			p.textAlign = "center";
			p.textBaseline = "middle";
			const position = [];
			const uv = [];
			const index = [];
			part.forEach((l, i) => {
				const cx = (i % per) * W;
				const cy = Math.floor(i / per) * H;
				let font = 46;
				p.font = `600 ${font}px ${getComputedStyle(this.el).fontFamily}`;
				const long = p.measureText(l.text).width;
				if (long > W - 8) p.font = `600 ${(font *= (W - 8) / long)}px ${getComputedStyle(this.el).fontFamily}`;
				p.fillText(l.text, cx + W / 2, cy + H / 2 + 2);
				const w = l.size * (W / H) * 0.5;
				const d = l.size * 0.5;
				position.push(l.x - w, l.y, l.z - d, l.x + w, l.y, l.z - d, l.x + w, l.y, l.z + d, l.x - w, l.y, l.z + d);
				const [u0, u1, v0, v1] = [cx / canvas.width, (cx + W) / canvas.width, 1 - cy / canvas.height, 1 - (cy + H) / canvas.height];
				uv.push(u0, v0, u1, v0, u1, v1, u0, v1);
				index.push(i * 4, i * 4 + 2, i * 4 + 1, i * 4, i * 4 + 3, i * 4 + 2);
			});
			const g = new T.BufferGeometry();
			g.setAttribute("position", new T.Float32BufferAttribute(position, 3));
			g.setAttribute("uv", new T.Float32BufferAttribute(uv, 2));
			g.setIndex(index);
			const map = new T.CanvasTexture(canvas);
			map.colorSpace = T.SRGBColorSpace;
			map.anisotropy = 8;
			this.keep(new T.Mesh(g, new T.MeshBasicMaterial({ map, transparent: true, depthWrite: false })));
		}
	}

	// lies on the floor: { cells: [{ x, y, size, share }], lines: [[{ x, y }]], stops: [{ x, y, text, done }] }
	overlay(over) {
		this.over = over;
		if (!this.floor) return;
		(this.extra || []).forEach((p) => this.drop(p));
		const first = this.parts.length;
		const c = this.colors;
		const { cells: heat = [], lines = [], stops = [] } = over || {};
		for (const [from, color] of [[0, c.mark], [0.34, c.High], [0.67, c.alarm]]) {
			const list = heat.filter((h) => h.share >= from && h.share < from + 0.34 + (from > 0.6 ? 1 : 0));
			this.flat(list.map((h) => [[h.x - h.size / 2, h.y - h.size / 2], [h.x + h.size / 2, h.y - h.size / 2], [h.x + h.size / 2, h.y + h.size / 2], [h.x - h.size / 2, h.y + h.size / 2]]), color, 0.02, from ? 0.75 : 0.4);
		}
		const strips = [];
		for (const line of lines)
			line.slice(1).forEach((b, i) => {
				const a = line[i];
				const l = Math.hypot(b.x - a.x, b.y - a.y) || 1;
				const [ux, uy] = [((b.x - a.x) / l) * 0.09, ((b.y - a.y) / l) * 0.09];
				strips.push([[a.x - ux + uy, a.y - uy - ux], [b.x + ux + uy, b.y + uy - ux], [b.x + ux - uy, b.y + uy + ux], [a.x - ux - uy, a.y - uy + ux]]);
			});
		this.flat(strips, c.main, 0.03, 1);
		for (const s of stops) {
			const disc = this.keep(new T.Mesh(new T.CircleGeometry(0.42, 28), new T.MeshBasicMaterial({ color: s.done ? c.Low : c.main })));
			disc.rotation.x = -Math.PI / 2;
			disc.position.set(s.x, 0.04, s.y);
		}
		if (stops.length) this.write(stops.map((s) => ({ text: s.text, x: s.x, z: s.y, y: 0.05, size: 0.62 })), c.on_main || "#ffffff");
		this.extra = this.parts.slice(first);
		this.draw();
	}
	flat(quads, color, y, opacity) {
		if (!quads.length) return;
		const g = new T.BufferGeometry();
		g.setAttribute("position", new T.Float32BufferAttribute(quads.flatMap((q) => q.flatMap(([x, z]) => [x, y, z])), 3));
		g.setIndex(quads.flatMap((_q, i) => [i * 4, i * 4 + 2, i * 4 + 1, i * 4, i * 4 + 3, i * 4 + 2]));
		this.keep(new T.Mesh(g, new T.MeshBasicMaterial({ color, transparent: opacity < 1, opacity, side: T.DoubleSide, depthWrite: false })));
	}

	// ------------------------------------------------------------- stock
	update(state, changed) {
		this.floor.state = state;
		const now = performance.now();
		for (const name of changed || this.names) {
			const b = this.bins.get(name);
			if (!b || !state[name]) continue;
			b.state = state[name];
			b.from = b.fill;
			b.to = height(state[name]);
			b.since = changed && !still() ? now : 0;
			if (!b.since) b.fill = b.to;
		}
		this.paint();
	}
	paint() {
		if (!this.load) return this.draw();
		const c = this.colors;
		const color = new T.Color();
		const dim = new T.Color(c.ground);
		const now = performance.now();
		let moving = false;
		for (const name of this.names) {
			const b = this.bins.get(name);
			const s = b.state;
			let flash = 0;
			if (b.since) {
				const t = (now - b.since) / 1400;
				const k = Math.min(t * 2.5, 1);
				b.fill = b.from + (b.to - b.from) * (1 - (1 - k) ** 3);
				flash = t < 1 ? Math.sin(t * Math.PI * 3) ** 2 * (1 - t) : 0;
				if (t < 1) moving = true;
				else b.since = 0;
			}
			const h = b.fill * b.room;
			this.load.setMatrixAt(b.i, h > 0.004 ? box({ x: b.x, y: b.y, z: b.z, w: b.w, h, d: b.d }) : NONE);
			color.set(c[s.tone || s.level] || c.Stock);
			if (flash) color.lerp(new T.Color(c.dark ? "#ffffff" : c.main), flash * 0.8);
			if (this.faded(name, s)) color.lerp(dim, 0.86);
			this.load.setColorAt(b.i, color);
			// a mark at the front: red blocked, amber quarantine or below Min
			const mark = this.faded(name, s) ? "" : s.status === "Blocked" ? c.alarm : s.status === "Quarantine" || s.below ? c.mark : "";
			const size = Math.min(0.16, b.w * 0.2);
			this.flag.setMatrixAt(b.i, mark ? box(s.status !== "Active" ? { x: b.x, y: b.y + 0.02, z: b.z + b.d + 0.03, w: b.w, h: 0.09, d: 0.05 } : { x: b.x + b.w - size, y: b.y + b.room - size, z: b.z + b.d - size / 2, w: size, h: size, d: size }) : NONE);
			this.flag.setColorAt(b.i, color.set(mark || c.mark));
		}
		this.load.instanceMatrix.needsUpdate = this.load.instanceColor.needsUpdate = true;
		this.flag.instanceMatrix.needsUpdate = this.flag.instanceColor.needsUpdate = true;
		this.renderer.shadowMap.needsUpdate = true;
		this.draw();
		if (moving && !this.gone) requestAnimationFrame(() => !this.gone && this.paint());
	}
	faded(name, s) {
		return (this.lit && !this.lit.has(name)) || this.off.has(s.tone || s.level);
	}
	// lit: only these bins keep their colour; off: levels switched off in the legend
	show(lit, off) {
		this.lit = lit;
		this.off = off;
		this.outlines.forEach((o) => this.drop(o));
		this.outlines = [];
		if (lit && lit.size <= 200) for (const name of lit) this.bins.has(name) && this.outlines.push(this.frame(name, this.colors.main));
		this.paint();
	}
	frame(name, color) {
		const b = this.bins.get(name);
		const g = new T.EdgesGeometry(new T.BoxGeometry(b.w + 0.08, b.room + 0.06, b.d + 0.08));
		const o = this.keep(new T.LineSegments(g, new T.LineBasicMaterial({ color, depthTest: false, transparent: true })));
		o.position.set(b.x + b.w / 2, b.y + b.room / 2, b.z + b.d / 2);
		o.renderOrder = 5;
		// lines are one pixel wide everywhere, so a thick one is several
		for (const k of [1.015, 1.03, 1.045]) {
			const more = new T.LineSegments(g, o.material);
			more.scale.setScalar(k);
			more.renderOrder = 5;
			o.add(more);
		}
		return o;
	}
	drop(part) {
		const i = this.parts.indexOf(part);
		if (i < 0) return;
		this.parts.splice(i, 1);
		this.scene.remove(part);
		part.geometry.dispose();
		if (part.material.map) part.material.map.dispose();
		part.material.dispose();
	}
	select(name) {
		this.chosen = name;
		if (this.outline) this.drop(this.outline);
		this.outline = this.bins.has(name) ? this.frame(name, this.colors.dark ? "#ffffff" : this.colors.ink) : null;
		this.draw();
	}

	// ------------------------------------------------------------- camera
	fit(top) {
		if (!this.box) return;
		this.seen = true;
		const { x, y, w, h } = this.box;
		const mid = new T.Vector3(x + w / 2, top ? 0 : this.high * 0.3, y + h / 2);
		const dir = top ? new T.Vector3(0, 1, 0.001) : new T.Vector3(0.5, 0.78, 0.92);
		dir.normalize();
		this.camera.position.copy(mid).add(dir);
		this.camera.lookAt(mid);
		this.camera.updateMatrixWorld();
		// back until all corners are in the picture
		const inv = this.camera.quaternion.clone().invert();
		const ty = Math.tan((this.camera.fov * Math.PI) / 360);
		const tx = ty * this.camera.aspect;
		const corners = [];
		for (const px of [x + 2, x + w - 2]) for (const pz of [y + 2, y + h - 1.5]) for (const py of [0, this.high]) corners.push(new T.Vector3(px, py, pz));
		// what is near looks bigger, so the middle of the picture is not the middle of the floor: move there step by step
		let far = 4;
		for (let i = 0; i < 12; i++) {
			const seen = corners.map((c) => c.clone().sub(mid).applyQuaternion(inv));
			far = Math.max(4, ...seen.flatMap((v) => [v.z + Math.abs(v.x) / tx, v.z + Math.abs(v.y) / ty]));
			const side = (k, t) => seen.map((v) => v[k] / ((far - v.z) * t));
			const off = (list) => (Math.max(...list) + Math.min(...list)) / 2;
			mid.add(new T.Vector3(off(side("x", tx)) * far * tx * 0.7, off(side("y", ty)) * far * ty * 0.7, 0).applyQuaternion(this.camera.quaternion));
		}
		this.camera.position.copy(mid).addScaledVector(dir, far * 1.04);
		// turn around a point on the floor
		if (dir.y > 0.01) mid.addScaledVector(dir, -mid.y / dir.y);
		this.controls.target.copy(mid);
		this.controls.maxDistance = far * 3;
		this.controls.minDistance = 1.5;
		this.camera.far = far * 8 + 100;
		this.camera.updateProjectionMatrix();
		this.controls.update();
		this.draw();
	}
	look_at(name) {
		const b = this.bins.get(name);
		if (!b) return;
		const to = new T.Vector3(b.x + b.w / 2, b.y, b.z + b.d / 2);
		const way = this.camera.position.clone().sub(this.controls.target);
		if (way.length() > 14) way.setLength(14);
		const from = this.controls.target.clone();
		const cam = this.camera.position.clone();
		const start = performance.now();
		const go = () => {
			if (this.gone) return;
			const k = still() ? 1 : Math.min((performance.now() - start) / 500, 1);
			const e = 1 - (1 - k) ** 3;
			this.controls.target.lerpVectors(from, to, e);
			this.camera.position.lerpVectors(cam, to.clone().add(way), e);
			this.controls.update();
			this.draw();
			if (k < 1) requestAnimationFrame(go);
		};
		go();
	}
	// TV mode: the floor turns slowly
	spin(on) {
		this.controls.autoRotate = on && !still();
		this.controls.autoRotateSpeed = 0.5;
		this.draw();
	}
	zoom(k) {
		const way = this.camera.position.clone().sub(this.controls.target);
		way.setLength(Math.min(Math.max(way.length() * k, this.controls.minDistance), this.controls.maxDistance));
		this.camera.position.copy(this.controls.target).add(way);
		this.controls.update();
		this.draw();
	}

	// ------------------------------------------------------------- drawing, only when something changed
	draw() {
		if (this.asked || this.gone) return;
		this.asked = true;
		requestAnimationFrame(() => {
			this.asked = false;
			if (this.gone) return;
			const now = performance.now();
			this.controls.update(this.controls.autoRotate ? Math.min((now - (this.drawn || now)) / 1000, 0.5) : null);
			this.drawn = now;
			this.renderer.render(this.scene, this.camera);
		});
	}
	resize() {
		const { clientWidth: w, clientHeight: h } = this.el;
		if (!w || !h) return;
		this.renderer.setSize(w, h);
		this.camera.aspect = w / h;
		this.camera.updateProjectionMatrix();
		this.draw();
	}
	dispose() {
		this.gone = true;
		this.watcher.disconnect();
		this.clear();
		this.controls.dispose();
		this.renderer.dispose();
		this.renderer.forceContextLoss();
		this.renderer.domElement.remove();
	}
}

// from a corner and a size to the matrix of a box
const at = new T.Vector3();
const size = new T.Vector3();
const turn = new T.Quaternion();
function box({ x, y, z, w, h, d }) {
	return new T.Matrix4().compose(at.set(x + w / 2, y + h / 2, z + d / 2), turn, size.set(w, h, d));
}
// how much of the room of a bin is filled; something is always visible when there is stock
function height(s) {
	if (!s || s.level === "Empty") return 0;
	return s.fill === null ? 0.5 : 0.1 + s.fill * 0.9;
}
