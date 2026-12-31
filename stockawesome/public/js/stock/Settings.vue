<template>
	<div class="sa-modal-back" @mousedown.self="$emit('close')">
		<div ref="box" class="sa-modal sa-settings" style="max-width: 920px" role="dialog" aria-modal="true" :aria-label="__('My Settings')" tabindex="-1" @keydown.esc.stop="$emit('close')">
			<aside>
				<h4>{{ __("My Settings") }}</h4>
				<button v-for="t in tabs" :key="t.id" :class="{ on: tab === t.id }" @click="tab = t.id"><Icon :name="t.icon" />{{ __(t.label) }}</button>
			</aside>
			<main>
				<header>
					<div><h3>{{ __(current.label) }}</h3><p>{{ __(current.help) }}</p></div>
					<button v-if="look_tab && may_change" class="sa-btn" :disabled="busy" @click="reset">{{ __("Use defaults") }}</button>
					<button v-if="tab === 'profile'" class="sa-btn" @click="full_profile">{{ __("View Full Profile") }}</button>
					<button v-if="(!look_tab || may_change)" class="sa-btn primary" :disabled="busy || !changed" @click="save">{{ __("Save") }}</button>
					<button class="sa-iconbtn" :title="__('Close')" @click="$emit('close')"><Icon name="close" /></button>
				</header>
				<div class="body">
					<div v-if="!me" class="sa-empty">{{ __("Loading...") }}</div>

					<template v-else-if="tab === 'profile'">
						<div class="who">
							<Avatar class="big" :me="{ image: me.user_image, full_name: [me.first_name, me.last_name].filter(Boolean).join(' ') }" />
							<div><b>{{ boot.me.full_name }}</b><small>{{ boot.me.email }}</small></div>
							<button class="sa-btn" @click="upload">{{ __("Change Picture") }}</button>
							<button v-if="me.user_image" class="sa-btn" @click="me.user_image = null">{{ __("Remove") }}</button>
						</div>
						<div class="two">
							<label><span>{{ __("First Name") }} *</span><input v-model="me.first_name" class="sa-input" autocomplete="given-name" /></label>
							<label><span>{{ __("Middle Name") }}</span><input v-model="me.middle_name" class="sa-input" autocomplete="additional-name" /></label>
							<label><span>{{ __("Last Name") }}</span><input v-model="me.last_name" class="sa-input" autocomplete="family-name" /></label>
							<label><span>{{ __("Mobile No") }}</span><input v-model="me.mobile_no" class="sa-input" autocomplete="tel" /></label>
							<label><span>{{ __("Username") }}</span><input :value="me.username" class="sa-input" disabled /></label>
						</div>
					</template>

					<form v-else-if="tab === 'password'" class="one" @submit.prevent="save">
						<label><span>{{ __("Current Password") }}</span><input v-model="pw.old" type="password" class="sa-input" autocomplete="current-password" /></label>
						<label><span>{{ __("New Password") }}</span><input v-model="pw.new" type="password" class="sa-input" autocomplete="new-password" /></label>
						<label><span>{{ __("New Password again") }}</span><input v-model="pw.again" type="password" class="sa-input" autocomplete="new-password" /></label>
						<label class="check"><input v-model="pw.others" type="checkbox" />{{ __("Log out on all other devices") }}</label>
						<button type="submit" hidden />
					</form>

					<div v-else-if="tab === 'language'" class="one">
						<label><span>{{ __("Language") }}</span><select v-model="me.language" class="sa-input"><option v-for="l in me.languages" :key="l.code" :value="l.code">{{ l.label }}</option></select></label>
						<p class="sa-note">{{ __("The page reloads after saving. Words without a translation stay in English.") }}</p>
					</div>

					<template v-else-if="tab === 'theme'">
						<p v-if="!may_change" class="sa-note">{{ __("Your Stock Profile sets the look for everybody.") }}</p>
						<div class="sa-themes">
							<button v-for="t in boot.look_options.theme" :key="t" :class="{ on: look.theme === t }" :aria-pressed="look.theme === t" :disabled="!may_change" @click="look.theme = t">
								<i :style="swatch(t).page"><u :style="swatch(t).nav" /><s><em :style="swatch(t).main" /><em :style="swatch(t).accent" /><em :style="swatch(t).ink" /></s></i>{{ __(t) }}
							</button>
						</div>
					</template>

					<template v-else-if="tab === 'layout'">
						<p v-if="!may_change" class="sa-note">{{ __("Your Stock Profile sets the look for everybody.") }}</p>
						<template v-for="g in LAYOUT" :key="g.id">
							<h5>{{ __(g.label) }}</h5>
							<div class="sa-choices"><button v-for="o in boot.look_options[g.id]" :key="o" :class="{ on: look[g.id] === o }" :aria-pressed="look[g.id] === o" :disabled="!may_change" @click="look[g.id] = o">{{ __(o) }}<small>{{ __(g.help[o] || "") }}</small></button></div>
						</template>
					</template>

					<template v-else>
						<template v-for="g in BUTTONS" :key="g.label">
							<h5>{{ __(g.label) }}</h5>
							<div class="sa-switches"><label v-for="b in g.items" :key="b[0]" class="sa-toggle"><span>{{ __(b[1]) }}</span><input type="checkbox" role="switch" :checked="!off.has(b[0])" @change="flip(b[0])" /></label></div>
						</template>
					</template>

				</div>
			</main>
		</div>
	</div>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import Avatar from "./Avatar.vue";
import Icon from "./Icon.vue";
import { THEMES } from "./themes.js";
import { alert, call } from "./utils.js";

const props = defineProps({ boot: Object, start: String });
const emit = defineEmits(["close", "preview", "look", "me", "leave"]);
const TABS = [
	{ id: "profile", label: "Profile", icon: "user", help: "Your name, picture and mobile number." },
	{ id: "password", label: "Password", icon: "lock", help: "You need your current password." },
	{ id: "language", label: "Language", icon: "globe", help: "For the desk and this screen." },
	{ id: "theme", label: "Theme", icon: "palette", look: true, help: "Click a theme to try it. Save keeps it on all your devices." },
	{ id: "layout", label: "Template and Menus", icon: "layout", look: true, help: "Click to try it. Save keeps it on all your devices." },
	{ id: "buttons", label: "Top Bar and Buttons", icon: "menu", look: true, help: "Hide what you do not use." },
];
const LAYOUT = [
	{ id: "template", label: "Template", help: { Modern: "Rounded, more space", Classic: "The first design", Compact: "Most rows on the screen", Flat: "Straight lines, no shadows" } },
	{ id: "sidebar", label: "Sidebar", help: { Dark: "Dark colour of the theme", Light: "Like the page", Colored: "Main colour of the theme", Floating: "Rounded, with a gap", "Icons Only": "Narrow, opens beside", "Top Menu": "No sidebar" } },
	{ id: "navbar", label: "Navbar", help: { Light: "Like the page", Dark: "Dark colour of the theme", Colored: "Main colour of the theme", Gradient: "From dark to main colour" } },
];
const BUTTONS = [{ label: "Top bar", items: [["dark", "Dark theme"], ["guide", "Guide"], ["fullscreen", "Full screen"], ["desk", "Desk"], ["name", "Your name"]] }];

const tabs = computed(() => TABS.filter((t) => !t.look || props.boot.profile));
const tab = ref(props.start);
const current = computed(() => TABS.find((t) => t.id === tab.value));
const look_tab = computed(() => ["theme", "layout"].includes(tab.value));
const may_change = props.boot.look.may_change;
const busy = ref(false);
const me = ref(null);
const pw = reactive({ old: "", new: "", again: "", others: true });
const pick = (l) => ({ theme: l.theme, template: l.template, sidebar: l.sidebar, navbar: l.navbar });
const look = reactive(pick(props.boot.look));
const off = reactive(new Set(props.boot.look.hidden));
const saved_me = ref("");
const ACCOUNT = ["first_name", "middle_name", "last_name", "mobile_no", "user_image"];
const account = () => JSON.stringify(ACCOUNT.map((f) => (me.value && me.value[f]) || ""));
const language = ref("");

call("account.my_account").then((r) => {
	me.value = r;
	language.value = r.language;
	saved_me.value = account();
});
watch(look, () => emit("preview", { ...look }));

const look_change = computed(() => Object.fromEntries(Object.entries(look).filter(([k, v]) => v !== props.boot.look[k])));
const changed = computed(() => {
	if (!me.value) return false;
	if (tab.value === "profile") return account() !== saved_me.value && !!(me.value.first_name || "").trim();
	if (tab.value === "password") return !!(pw.old && pw.new && pw.again);
	if (tab.value === "language") return me.value.language !== language.value;
	if (tab.value === "buttons") return [...off].sort().join() !== [...props.boot.look.hidden].sort().join();
	return Object.keys(look_change.value).length > 0;
});
const flip = (b) => (off.has(b) ? off.delete(b) : off.add(b));
const swatch = (name) => {
	const t = THEMES[name];
	return { page: { background: t.card || t.bg }, nav: { background: t.nav }, main: { background: t.p }, accent: { background: t.a }, ink: { background: t.ink || "#9aa0b0" } };
};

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
const reload = () => emit("leave", (ok) => ok && window.location.reload());
function save() {
	if (!changed.value) return;
	return run(async () => {
		const post = { post: true };
		if (tab.value === "profile") {
			emit("me", await call("account.save_account", Object.fromEntries(ACCOUNT.map((f) => [f, me.value[f] || ""])), post));
			saved_me.value = account();
			alert(__("Saved"));
		} else if (tab.value === "password") {
			if (pw.new !== pw.again) return alert(__("The two new passwords are not the same."), "orange");
			await call("account.change_password", { old_password: pw.old, new_password: pw.new, logout_others: pw.others ? 1 : 0 }, post);
			pw.old = pw.new = pw.again = "";
			alert(__("Password changed"));
		} else if (tab.value === "language") {
			await call("account.set_language", { language: me.value.language }, post);
			language.value = me.value.language;
			reload();
		} else {
			const change = tab.value === "buttons" ? { hidden: [...off] } : look_change.value;
			emit("look", await call("account.save_look", { profile: props.boot.profile.name, look: change }, post));
			alert(__("Saved"));
		}
	});
}
function reset() {
	run(async () => {
		const l = await call("account.save_look", { profile: props.boot.profile.name, look: {}, reset: 1 }, { post: true });
		Object.assign(look, pick(l));
		emit("look", l);
		alert(__("Back to the defaults of your profile"));
	});
}
function upload() {
	new frappe.ui.FileUploader({
		folder: "Home/Attachments",
		make_attachments_public: true,
		allow_multiple: false,
		restrictions: { allowed_file_types: ["image/*"] },
		on_success: (file) => (me.value.user_image = file.file_url),
	});
}
const full_profile = () => window.open(`/desk/user/${encodeURIComponent(props.boot.me.user)}`, "_blank");

const box = ref(null);
const back_to = document.activeElement;
onMounted(() => box.value.focus());
onBeforeUnmount(() => back_to && back_to.isConnected && back_to.focus());
</script>
