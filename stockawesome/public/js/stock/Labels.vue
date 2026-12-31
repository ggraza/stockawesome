<template>
	<Modal :title="__('Print Labels')" :width="620" @close="$emit('close')">
		<div class="sa-form2">
			<label><span>{{ __("Label Size") }}</span><select v-model="size" class="sa-input"><option v-for="s in boot.label_sizes" :key="s">{{ s }}</option></select></label>
			<label><span>{{ __("Code on Label") }}</span><select v-model="kind" class="sa-input"><option value="QR Code">{{ __("QR Code") }}</option><option value="Barcode (Code 128)">{{ __("Barcode (Code 128)") }}</option></select></label>
			<label><span>{{ __("Copies of each") }}</span><input v-model.number="copies" type="number" min="1" max="20" class="sa-input" /></label>
			<label v-if="mixed" class="sa-toggle line"><span>{{ __("Only bins") }}</span><input type="checkbox" role="switch" :checked="only_bins" @change="only_bins = $event.target.checked" /></label>
		</div>
		<!-- eslint-disable-next-line vue/no-v-html -- built below from escaped values -->
		<div v-if="sample" class="sa-labelbox"><component :is="'style'">{{ css(size) }}</component><div v-html="sample" /></div>
		<p v-if="list && !list.length" class="sa-warn">{{ __("There is no bin in this selection.") }}</p>
		<template #footer><button class="sa-btn" @click="$emit('close')">{{ __("Cancel") }}</button><button class="sa-btn primary" :disabled="!list || !list.length || !(copies > 0)" @click="print"><Icon name="print" />{{ __("Print {0} labels", [count]) }}</button></template>
	</Modal>
</template>
<script setup>
import { computed, ref, shallowRef, watch } from "vue";
import JsBarcode from "jsbarcode";
import Icon from "./Icon.vue";
import Modal from "./Modal.vue";
import { call } from "./utils.js";
const props = defineProps({ boot: Object, names: Array });
defineEmits(["close"]);
const size = ref(props.boot.profile.label_size);
const kind = ref(props.boot.profile.label_code);
const copies = ref(1);
const only_bins = ref(true);
const data = shallowRef(null);
const load = () => call("locations.labels", { profile: props.boot.profile.name, names: JSON.stringify(props.names), kind: kind.value }, { post: true }).then((r) => (data.value = r));
load().then((r) => r.some((d) => d.level === "Bin") || (only_bins.value = false));
watch(kind, load);
const mixed = computed(() => data.value && data.value.some((d) => d.level !== "Bin") && data.value.some((d) => d.level === "Bin"));
const list = computed(() => data.value && data.value.filter((d) => !only_bins.value || d.level === "Bin"));
const count = computed(() => (list.value ? list.value.length * Math.min(Math.max(copies.value || 0, 0), 20) : 0));
const esc = (v) => frappe.utils.escape_html(String(v || ""));

// label sizes in mm; `sheet`: labels on an A4 page instead of one label per page
const SIZE = {
	"100 x 50 mm": { w: 100, h: 50, big: 34, code: 13, small: 10, qr: 36, bar: 15 },
	"70 x 37 mm (A4, 24 per sheet)": { w: 70, h: 37, big: 24, code: 10, small: 8, qr: 25, bar: 10, sheet: true },
	"50 x 25 mm": { w: 50, h: 25, big: 16, code: 7.5, small: 6, qr: 17, bar: 7 },
};
function css(name) {
	const s = SIZE[name];
	return `.sl{width:${s.w}mm;height:${s.h}mm;padding:${s.h * 0.07}mm ${s.h * 0.09}mm;box-sizing:border-box;overflow:hidden;background:#fff;color:#000;font-family:Arial,Helvetica,sans-serif;display:flex;align-items:center;gap:${s.h * 0.08}mm;line-height:1.15}
.sl.bar{flex-direction:column;justify-content:center;gap:${s.h * 0.03}mm;text-align:center}.sl .t{min-width:0;flex:1}.sl.bar .t{flex:none;width:100%}
.sl .big{font-weight:700;white-space:nowrap}.sl .id{font-weight:700;font-size:${s.code}pt;white-space:nowrap}.sl .path{font-size:${s.small}pt;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sl svg.qr{width:${s.qr}mm;height:${s.qr}mm;flex:none}.sl svg.code{height:${s.bar}mm;width:${s.w * 0.86}mm;flex:none}`;
}
function code128(text) {
	const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
	JsBarcode(svg, text, { format: "CODE128", displayValue: false, margin: 0, width: 2, height: 60 });
	const w = parseFloat(svg.getAttribute("width"));
	const h = parseFloat(svg.getAttribute("height"));
	svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
	svg.setAttribute("preserveAspectRatio", "none");
	svg.setAttribute("class", "code");
	svg.removeAttribute("width");
	svg.removeAttribute("height");
	svg.removeAttribute("style");
	return svg.outerHTML;
}
function label(d) {
	const s = SIZE[size.value];
	const qr = !!d.qr && kind.value === "QR Code";
	const big = d.level === "Bin" ? `${d.slot}-${d.bin}` : d.location_name;
	const path = [d.building_name, d.floor].filter(Boolean).join(" › ");
	// long names get smaller letters, so that nothing is cut off
	const room = ((qr ? s.w - s.qr - s.h * 0.3 : s.w * 0.86) * 2.835) / 0.66;
	const fit = (text, most) => Math.min(most, room / Math.max(String(text).length, 1)).toFixed(1);
	const text = `<div class="t"><div class="path">${esc(path)}</div><div class="big" style="font-size:${fit(big, qr ? s.big : s.big * 0.75)}pt">${esc(big)}</div><div class="id" style="font-size:${fit(d.name, s.code)}pt">${esc(d.name)}</div></div>`;
	if (qr) return `<div class="sl"><svg class="qr" viewBox="0 0 ${d.qr.size} ${d.qr.size}" shape-rendering="crispEdges"><path d="${d.qr.path}"/></svg>${text}</div>`;
	return `<div class="sl bar">${code128(d.name)}${text}</div>`;
}
const sample = computed(() => (list.value && list.value.length ? label(list.value[0]) : ""));
function print() {
	const s = SIZE[size.value];
	const n = Math.min(copies.value, 20);
	const body = list.value.map((d) => label(d).repeat(n)).join("");
	const page = s.sheet
		? "@page{size:A4;margin:0}body{margin:0;display:grid;grid-template-columns:repeat(3,70mm);grid-auto-rows:37.125mm}.sl{break-inside:avoid;height:37mm}"
		: `@page{size:${s.w}mm ${s.h}mm;margin:0}body{margin:0}.sl{break-after:page}.sl:last-child{break-after:auto}`;
	const frame = document.createElement("iframe");
	frame.setAttribute("aria-hidden", "true");
	frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
	frame.srcdoc = `<!doctype html><html><head><meta charset="utf-8"><title>${esc(__("Bin Labels"))}</title><style>${page}${css(size.value)}</style></head><body>${body}</body></html>`;
	frame.onload = () => {
		frame.contentWindow.onafterprint = () => setTimeout(() => frame.remove(), 500);
		frame.contentWindow.focus();
		frame.contentWindow.print();
	};
	document.body.appendChild(frame);
}
</script>
