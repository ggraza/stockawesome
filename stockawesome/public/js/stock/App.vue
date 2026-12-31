<template>
	<div class="sa-app" :class="classes" :style="variables(shown.theme)" @click="pop = null">
		<aside v-if="nav !== 'Top Menu'" class="sa-side">
			<div class="sa-brand">
				<Brand v-if="!narrow" :brand="brand"><small v-if="company_name !== brand.name">{{ company_name }}</small></Brand>
				<button v-if="nav !== 'Icons Only'" class="sa-iconbtn" :title="__('Collapse menu')" @click="toggle_menu"><Icon :name="narrow ? 'menu' : 'first'" /></button>
				<Brand v-else :brand="brand" small />
			</div>
			<nav>
				<a href="#" class="top" :class="{ on: page === 'dashboard' }" :title="__('Dashboard')" @click.prevent="go()"><Icon name="home" /><span>{{ __("Dashboard") }}</span></a>
				<template v-for="g in menu" :key="g.label">
					<a href="#" class="top group" :class="{ on: narrow && g.items.some((m) => m.page === page) }" :title="__(g.label)" @click.prevent.stop="group_click($event, g)"><Icon :name="g.icon" /><span>{{ __(g.label) }}</span><Icon class="caret" :class="{ shut: shut[g.label] }" name="down" /></a>
					<template v-if="!shut[g.label]">
						<a v-for="m in g.items" :key="m.label" href="#" class="sub" :class="{ on: m.page && page === m.page }" @click.prevent="open_item(m)">
							<i /><span>{{ __(m.label) }}</span><Icon v-if="!m.page" class="ext" name="link" />
						</a>
					</template>
				</template>
				<a href="#" class="top" :class="{ on: page === 'guide' }" :title="__('Guide')" @click.prevent="go('guide')"><Icon name="help" /><span>{{ __("Guide") }}</span></a>
			</nav>
		</aside>

		<div class="sa-main">
			<div class="sa-top">
				<button v-if="nav !== 'Top Menu'" class="sa-iconbtn sa-burger" :title="__('Menu')" @click="toggle_menu"><Icon name="menu" /></button>
				<div v-else class="sa-topbrand"><Brand :brand="brand" plain /></div>
				<label v-if="boot && boot.profiles.length" class="sa-profile"><span class="hide-s">{{ __("Profile") }}</span>
					<select class="sa-input" :value="boot.profile.name" :disabled="boot.profiles.length < 2" @change="switch_profile">
						<option v-for="p in boot.profiles" :key="p">{{ p }}</option>
					</select>
				</label>
				<span v-if="boot && boot.profile && boot.profiles.length" class="sa-flow">{{ __(boot.profile.level) }}</span>
				<span class="sa-grow" />
				<template v-if="boot">
					<button v-if="boot.profile && boot.look.may_change && !hidden.has('dark')" class="sa-iconbtn" :title="dark ? __('Light theme') : __('Dark theme')" @click="toggle_dark"><Icon :name="dark ? 'sun' : 'moon'" /></button>
					<button v-if="!hidden.has('guide')" class="sa-iconbtn hide-s" :title="__('Guide')" @click="go('guide')"><Icon name="help" /></button>
					<button v-if="!hidden.has('fullscreen')" class="sa-iconbtn hide-s" :title="__('Full screen')" @click="toggle_full"><Icon name="full" /></button>
					<button v-if="!hidden.has('desk')" class="sa-btn ghost hide-s" @click="exit"><Icon name="exit" />{{ __("Desk") }}</button>
					<button class="sa-userbtn" :title="boot.me.full_name" aria-haspopup="menu" @click.stop="open_pop($event, 'user')"><Avatar :me="boot.me" /><b v-if="!hidden.has('name')">{{ boot.me.full_name }}</b><Icon name="down" /></button>
				</template>
			</div>
			<nav v-if="nav === 'Top Menu'" class="sa-topnav">
				<a href="#" :class="{ on: page === 'dashboard' }" @click.prevent="go()"><Icon name="home" />{{ __("Dashboard") }}</a>
				<a v-for="g in menu" :key="g.label" href="#" :class="{ on: g.items.some((m) => m.page === page) }" @click.prevent.stop="open_pop($event, 'group', g)"><Icon :name="g.icon" />{{ __(g.label) }}<Icon class="caret" name="down" /></a>
				<a href="#" :class="{ on: page === 'guide' }" @click.prevent="go('guide')"><Icon name="help" />{{ __("Guide") }}</a>
			</nav>

			<div class="sa-page">
				<div v-if="!boot" class="sa-card sa-empty">{{ __("Loading...") }}</div>
				<Guide v-else-if="page === 'guide'" :profile="boot.profile && boot.profile.name" />
				<div v-else-if="!boot.profiles.length" class="sa-card sa-empty">
					<h2>{{ __("No Stock Profile for you yet") }}</h2>
					<p>{{ boot.can_create_profile ? __("Create one and add yourself under Users, then reload this page.") : __("Ask your administrator to add you to a Stock Profile.") }}</p>
					<button v-if="boot.can_create_profile" class="sa-btn primary" @click="new_profile">{{ __("Create Stock Profile") }}</button>
				</div>
				<Dashboard v-else-if="page === 'dashboard'" :key="boot.profile.name" :boot="boot" @go="go" @auto="auto = true" />
				<ItemLocations v-else-if="page === 'items'" :key="'i' + boot.profile.name" :boot="boot" @go="go" />
				<FindMove v-else-if="page === 'find'" :key="'m' + boot.profile.name" :boot="boot" :code="param" @go="go" />
				<PutAway v-else-if="page === 'put-away' && boot.profile.use_location_ledger && boot.can['Move and Put Away']" :key="'p' + boot.profile.name" :boot="boot" />
				<Alerts v-else-if="page === 'alerts' && works('See Alerts')" :key="'w' + boot.profile.name" :boot="boot" :code="param" @go="go" />
				<Replenish v-else-if="page === 'replenish' && works('Replenish')" :key="'r' + boot.profile.name" :boot="boot" @go="go" />
				<PickRoute v-else-if="page === 'pick' && works('Pick Routes')" :key="'k' + boot.profile.name" :boot="boot" :theme="shown.theme" @go="go" />
				<Analysis v-else-if="page === 'analysis' && works('Analysis')" :key="'n' + boot.profile.name" :boot="boot" :code="param" :theme="shown.theme" @go="go" />
				<CycleCounts v-else-if="page === 'cycle' && works('Start and Submit Audits')" :key="'c' + boot.profile.name" :boot="boot" @go="go" />
				<LiveView v-else-if="(page === 'live' && boot.can['Live View']) || is_tv" :key="(is_tv ? 't' : 'v') + boot.profile.name" :tv="is_tv" :boot="boot" :code="param" :theme="shown.theme" @go="go" />
				<Audits v-else-if="page === 'stock-audit' && audits('audit_form')" :key="'f' + boot.profile.name" form :boot="boot" :code="param" @go="go" />
				<Audits v-else-if="page === 'audits' && audits('audit_bins')" :key="'a' + boot.profile.name" :boot="boot" :code="param" @go="go" />
				<Locations v-else-if="page === 'locations'" :key="'l' + boot.profile.name + list_key" :boot="boot" @auto="auto = true" @go="go" />
				<div v-else class="sa-card sa-empty"><h2>{{ __("Not available") }}</h2><p>{{ __("This page is switched off in your Stock Profile, or needs another access level.") }}</p></div>
			</div>
		</div>

		<div v-if="pop" class="sa-pop" role="menu" :style="pop.style" @click="pop = null">
			<template v-if="pop.kind === 'group'">
				<div class="title">{{ __(pop.group.label) }}</div>
				<a v-for="m in pop.group.items" :key="m.label" href="#" :class="{ on: m.page && page === m.page }" @click.prevent="open_item(m)">{{ __(m.label) }}<Icon v-if="!m.page" class="ext" name="link" /></a>
			</template>
			<template v-else>
				<div class="who"><Avatar :me="boot.me" /><div><b>{{ boot.me.full_name }}</b><small>{{ boot.me.email || boot.me.user }}</small></div></div>
				<button @click="settings = 'profile'"><Icon name="user" />{{ __("My Settings") }}</button>
				<button v-if="boot.profile" @click="settings = 'theme'"><Icon name="palette" />{{ __("Theme") }}</button>
				<button v-if="boot.profile" @click="settings = 'layout'"><Icon name="layout" />{{ __("Template and Menus") }}</button>
				<button @click="go('guide')"><Icon name="help" />{{ __("Guide") }}</button>
				<hr />
				<button @click="exit"><Icon name="exit" />{{ __("Desk") }}</button>
				<button @click="logout"><Icon name="lock" />{{ __("Log out") }}</button>
			</template>
		</div>
		<Settings v-if="settings" :boot="boot" :start="settings" @close="close_settings" @preview="preview = $event" @look="set_look" @me="boot = { ...boot, me: $event }" @leave="$event(true)" />
		<AutoCreate v-if="auto" :boot="boot" @close="auto = false" @done="created" />
	</div>
</template>
<script setup>
import { computed, onBeforeUnmount, reactive, ref, shallowRef } from "vue";
import Icon from "./Icon.vue";
import Dashboard from "./Dashboard.vue";
import Locations from "./Locations.vue";
import AutoCreate from "./AutoCreate.vue";
import ItemLocations from "./ItemLocations.vue";
import FindMove from "./FindMove.vue";
import PutAway from "./PutAway.vue";
import Audits from "./Audits.vue";
import LiveView from "./LiveView.vue";
import Alerts from "./Alerts.vue";
import Analysis from "./Analysis.vue";
import PickRoute from "./PickRoute.vue";
import CycleCounts from "./CycleCounts.vue";
import Replenish from "./Replenish.vue";
import Avatar from "./Avatar.vue";
import Brand from "./Brand.vue";
import Guide from "./Guide.vue";
import Settings from "./Settings.vue";
import { is_dark, variables } from "./themes.js";
import { call, confirm, hidden, open_desk, remember, switches } from "./utils.js";

const AUDIT = ["Count Stock", "Start and Submit Audits", "Reconcile Audits"];
// `on`: the field of the Stock Profile that switches it on; an entry without `page` opens the standard list of the desk in a new tab
const MENU = [
	{ label: "Store", icon: "box", items: [
		{ label: "Live View", page: "live", feature: "Live View" },
		{ label: "Alerts", page: "alerts", feature: "See Alerts", ledger: true },
		{ label: "Find and Move", page: "find", feature: "View Item Locations" },
		{ label: "Put Away", page: "put-away", feature: "Move and Put Away", ledger: true },
		{ label: "Pick Routes", page: "pick", feature: "Pick Routes", ledger: true },
		{ label: "Replenish", page: "replenish", feature: "Replenish", ledger: true },
		{ label: "Item Locations", page: "items", feature: "View Item Locations" },
		{ label: "Stock Audit", page: "stock-audit", feature: AUDIT, on: "audit_form" },
		{ label: "Audits by Bin", page: "audits", feature: AUDIT, on: "audit_bins" },
		{ label: "Cycle Counts", page: "cycle", feature: "Start and Submit Audits", ledger: true },
		{ label: "Analysis", page: "analysis", feature: "Analysis", ledger: true },
		{ label: "Storage Locations", page: "locations", feature: "View Locations" },
	] },
	{ label: "Items", icon: "cart", items: [{ label: "Item", doctype: "Item" }, { label: "Item Group", doctype: "Item Group" }, { label: "Warehouse", doctype: "Warehouse" }] },
	{ label: "Setup", icon: "gear", items: [{ label: "Stock Profile", doctype: "Stock Profile" }, { label: "Storage Location Log", doctype: "Storage Location Log" }, { label: "White Label", doctype: "StockAwesome Settings" }] },
];

const boot = shallowRef(null);
const page = ref("dashboard");
const auto = ref(false);
const list_key = ref(0);
const param = ref("");
const folded = ref(remember("narrow") ?? window.innerWidth < 1100);
const shut = reactive(remember("menu") || {});
const pop = ref(null);
const settings = ref(null);

// ------------------------------------------------------------- look
// the last look of this browser, so the screen does not flash in other colours while loading
const FIRST = { theme: "Default", template: "Modern", sidebar: "Dark", navbar: "Light", ...(remember("look") || {}) };
const preview = ref(null); // tried out in My Settings, not saved yet
const shown = computed(() => ({ ...FIRST, ...(boot.value ? boot.value.look : {}), ...(preview.value || {}) }));
const width = ref(window.innerWidth);
const on_resize = () => (width.value = window.innerWidth);
window.addEventListener("resize", on_resize);
onBeforeUnmount(() => window.removeEventListener("resize", on_resize));
// a phone always gets the menu behind the button
const nav = computed(() => (width.value <= 700 && ["Icons Only", "Top Menu"].includes(shown.value.sidebar) ? "Dark" : shown.value.sidebar));
const narrow = computed(() => nav.value === "Icons Only" || folded.value);
const dark = computed(() => is_dark(shown.value.theme));
const css = (v) => v.toLowerCase().split(" ")[0];
const works = (feature) => !!(boot.value.can && boot.value.can[feature] && boot.value.profile.use_location_ledger);
const audits = (field) => !!(boot.value.profile[field] && AUDIT.some((f) => boot.value.can[f]));
const is_tv = computed(() => page.value === "tv" && !!(boot.value && boot.value.can && boot.value.can["TV Mode"]));
const classes = computed(() => [{ narrow: narrow.value, "tv-on": is_tv.value }, `t-${css(shown.value.template)}`, `s-${css(nav.value)}`, `n-${css(shown.value.navbar)}`]);
const brand = computed(() => (boot.value ? boot.value.brand : remember("brand") || { name: "", prefix: "", logo: "", width: 32 }));
function set_look(look) {
	boot.value = { ...boot.value, look };
	preview.value = null;
	keep_look();
}
function keep_look() {
	const { theme, template, sidebar, navbar } = boot.value.look;
	remember("look", { theme, template, sidebar, navbar });
	remember("brand", boot.value.brand);
	hidden.clear();
	boot.value.look.hidden.forEach((b) => hidden.add(b));
}
async function toggle_dark() {
	const now = shown.value.theme;
	if (!dark.value) remember("light_theme", now);
	const back = [remember("light_theme"), boot.value.look.default.theme, "Default"].find((t) => t && !is_dark(t));
	set_look(await call("account.save_look", { profile: boot.value.profile.name, look: { theme: dark.value ? back : "Midnight Dark" } }, { post: true }));
}
function toggle_full() {
	if (document.fullscreenElement) document.exitFullscreen();
	else document.documentElement.requestFullscreen().catch(() => {});
}
function close_settings() {
	settings.value = null;
	preview.value = null;
}

// ------------------------------------------------------------- menus
const company_name = computed(() => (boot.value && boot.value.profile ? boot.value.profile.company : brand.value.name));
function open_pop(e, kind, group) {
	if (pop.value && pop.value.kind === kind && pop.value.group === group) return (pop.value = null);
	const box = e.currentTarget.getBoundingClientRect();
	const beside = kind === "group" && nav.value === "Icons Only";
	const left = Math.max(6, Math.min(beside ? box.right + 6 : kind === "group" ? box.left : box.right - 220, window.innerWidth - 226));
	pop.value = { kind, group, style: { left: `${left}px`, top: `${beside ? Math.min(box.top, window.innerHeight - 60 - group.items.length * 36) : box.bottom + 6}px` } };
}
function group_click(e, g) {
	if (nav.value === "Icons Only") open_pop(e, "group", g);
	else toggle_group(g.label);
}
const open_item = (m) => (m.page ? go(m.page) : open_desk(m.doctype));
const on_esc = (e) => e.key === "Escape" && (pop.value = null);
window.addEventListener("keydown", on_esc);
onBeforeUnmount(() => window.removeEventListener("keydown", on_esc));
async function logout() {
	if (!(await confirm(__("Are you sure you want to log out?")))) return;
	await frappe.call({ method: "logout" });
	window.location.href = "/login";
}
const allowed = (m) => (m.page ? !!(boot.value && boot.value.can && [m.feature].flat().some((f) => boot.value.can[f]) && (!m.on || boot.value.profile[m.on]) && (!m.ledger || boot.value.profile.use_location_ledger)) : frappe.model.can_read(m.doctype));
const menu = computed(() => MENU.map((g) => ({ ...g, items: g.items.filter(allowed) })).filter((g) => g.items.length));
function toggle_group(label) {
	// folded to icons there is nothing to show under a group, so open the menu first
	if (narrow.value) {
		toggle_menu();
		shut[label] = false;
	} else shut[label] = !shut[label];
	remember("menu", { ...shut });
}

async function load(profile) {
	const b = await call("api.get_boot", { profile: profile || remember("profile") });
	boot.value = b;
	switches.profile = b.profile ? b.profile.name : "";
	switches.camera = !!(b.profile && b.profile.camera_scan);
	keep_look();
	set_title();
}
load();

async function switch_profile(e) {
	const name = e.target.value;
	remember("profile", name);
	await load(name);
}
function toggle_menu() {
	folded.value = !folded.value;
	remember("narrow", folded.value);
}
function new_profile() {
	frappe.new_doc("Stock Profile");
}

// ------------------------------------------------------------- navigation
const go = (to, what) => frappe.set_route(["stock-awesome", to, what].filter(Boolean));
const exit = () => frappe.set_route("");
function created() {
	auto.value = false;
	list_key.value++;
	go("locations");
}
function on_route(parts) {
	page.value = ["live", "tv", "alerts", "replenish", "cycle", "pick", "analysis", "locations", "items", "find", "put-away", "audits", "stock-audit", "guide"].includes(parts[0]) ? parts[0] : "dashboard";
	param.value = parts.slice(1).join("/");
	if (window.innerWidth < 900) folded.value = true;
	set_title();
}
// the browser tab carries the brand too
function set_title() {
	if (!boot.value || !document.body.classList.contains("stock-awesome-open")) return;
	const what = { live: __("Live View"), tv: __("Live View"), alerts: __("Alerts"), replenish: __("Replenish"), cycle: __("Cycle Counts"), pick: __("Pick Routes"), analysis: __("Analysis"), locations: __("Storage Locations"), items: __("Item Locations"), find: param.value || __("Find and Move"), "put-away": __("Put Away"), audits: param.value || __("Audits by Bin"), "stock-audit": param.value || __("Stock Audit"), guide: __("Guide") }[page.value];
	frappe.utils.set_title([what, brand.value.name].filter(Boolean).join(" - "));
}
defineExpose({ on_route });
</script>
