<template>
	<div ref="root" class="sa-cam" :class="{ over: in_modal }" @keydown.esc.stop.prevent="$emit('close')">
		<div class="bar"><b>{{ __("Scan with the camera") }}</b><span class="sa-grow" />
			<button v-if="torch !== null" type="button" class="sa-iconbtn" :class="{ on: torch }" :title="__('Light')" @click="light"><Icon name="sun" /></button>
			<button v-if="cameras.length > 1" type="button" class="sa-iconbtn" :title="__('Other camera')" @click="other"><Icon name="swap" /></button>
			<button type="button" class="sa-iconbtn" :title="__('Close')" @click="$emit('close')"><Icon name="close" /></button></div>
		<p v-if="problem" class="sa-warn">{{ problem }}</p>
		<div v-show="!problem" :id="id" class="view" />
		<p v-if="!problem" class="hint" aria-live="polite"><template v-if="last"><Icon name="check" /> {{ last }}</template><template v-else>{{ ready ? __("Hold the barcode inside the frame") : __("Starting the camera...") }}</template></p>
	</div>
</template>
<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import Icon from "./Icon.vue";
import { remember } from "./utils.js";
// keep: stays open, for one item after the other
const props = defineProps({ keep: Boolean });
const emit = defineEmits(["code", "close"]);
const id = `sa-cam-${frappe.utils.get_random(6)}`;
const root = ref(null);
const in_modal = ref(false);
const problem = ref("");
const ready = ref(false);
const last = ref("");
const torch = ref(null); // null: this camera has no light
const cameras = ref([]);
let cam;
let gone = false;
let seen = { code: "", at: 0 };

onMounted(async () => {
	in_modal.value = !!root.value.closest(".sa-modal");
	if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return (problem.value = __("The browser allows the camera only on a secure address. Open this site with https://"));
	try {
		// the scanner that Frappe has on board
		await frappe.require("/assets/frappe/node_modules/html5-qrcode/html5-qrcode.min.js");
		if (gone) return;
		const F = window.Html5QrcodeSupportedFormats;
		cam = new window.Html5Qrcode(id, {
			formatsToSupport: [F.QR_CODE, F.DATA_MATRIX, F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E, F.CODE_128, F.CODE_39, F.CODE_93, F.ITF, F.CODABAR],
			experimentalFeatures: { useBarCodeDetectorIfSupported: true }, verbose: false,
		});
	} catch (e) {
		return (problem.value = __("The scanner could not be loaded. Check the connection."));
	}
	const kept = remember("camera");
	if (!(await start(kept || { facingMode: "environment" })) && kept) await start({ facingMode: "environment" });
});
async function start(which) {
	problem.value = "";
	ready.value = false;
	try {
		await cam.start(which, { fps: 12, aspectRatio: 16 / 9, qrbox: (w, h) => ({ width: Math.max(60, Math.floor(w * 0.88)), height: Math.max(60, Math.floor(h * 0.6)) }) }, found, () => {});
	} catch (e) {
		const text = String((e && (e.name || e.message)) || e);
		problem.value = /NotAllowed|Permission/i.test(text) ? __("The camera is blocked for this site. Allow it in the settings of the browser, then try again.") : /NotFound|no camera/i.test(text) ? __("No camera was found on this device.") : __("The camera could not be started. Another app may be using it.");
		return false;
	}
	if (gone) {
		stop();
		return true;
	}
	ready.value = true;
	try {
		const t = cam.getRunningTrackCameraCapabilities().torchFeature();
		torch.value = t.isSupported() ? false : null;
	} catch (e) {
		torch.value = null;
	}
	window.Html5Qrcode.getCameras().then((all) => (cameras.value = all)).catch(() => {});
	return true;
}
function found(code) {
	code = String(code).trim();
	const now = Date.now();
	// the camera sees the same label many times a second; it counts again after it was out of sight for a moment
	const same = code === seen.code && now - seen.at < 1500;
	seen = { code, at: now };
	if (same || !code) return;
	// a popup is asking something: this scan is not for it
	if (!in_modal.value && document.querySelector(".sa-modal")) return (seen.at = now);
	last.value = code;
	beep();
	emit("code", code);
}
let sound;
function beep() {
	navigator.vibrate && navigator.vibrate(60);
	try {
		sound = sound || new (window.AudioContext || window.webkitAudioContext)();
		const o = sound.createOscillator(), g = sound.createGain();
		o.frequency.value = 1200;
		g.gain.value = 0.08;
		o.connect(g).connect(sound.destination);
		o.start();
		o.stop(sound.currentTime + 0.09);
	} catch (e) {
		// no sound on this device
	}
}
async function light() {
	torch.value = !torch.value;
	await cam.getRunningTrackCameraCapabilities().torchFeature().apply(torch.value);
}
async function other() {
	const now = cam.getRunningTrackSettings().deviceId;
	const next = cameras.value[(cameras.value.findIndex((c) => c.id === now) + 1) % cameras.value.length];
	await stop();
	if (await start(next.id)) remember("camera", next.id);
}
async function stop() {
	try {
		await cam.stop();
	} catch (e) {
		// was not running
	}
}
onBeforeUnmount(() => {
	gone = true;
	if (cam) stop();
	sound && sound.close();
});
</script>
