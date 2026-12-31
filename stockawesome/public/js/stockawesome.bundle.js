import { createApp, h } from "vue";
import App from "./stock/App.vue";
import AutoCreate from "./stock/AutoCreate.vue";
import { variables } from "./stock/themes.js";
import { call } from "./stock/utils.js";

const ACTIVE = "stock-awesome-open";

frappe.StockAwesome = class StockAwesome {
	constructor(wrapper) {
		const root = document.createElement("div");
		root.className = "sa-root";
		wrapper.appendChild(root);
		this.app = createApp(App);
		this.app.config.globalProperties.__ = window.__;
		this.vm = this.app.mount(root);
		// Frappe has no reliable "page left" event, so every route change decides
		frappe.router.on("change", () => this.show());
	}
	show() {
		const route = frappe.get_route();
		const here = route[0] === "stock-awesome";
		document.body.classList.toggle(ACTIVE, here);
		if (here) this.vm.on_route(route.slice(1));
	}

	// the popup of the screen, on the Stock Profile form
	static async auto_create(profile) {
		const boot = await call("api.setup_boot", { profile });
		if (!boot.can["Auto Create Locations"]) return frappe.msgprint(__("Auto Create Locations is switched off for you in this profile."));
		const root = document.createElement("div");
		document.body.appendChild(root);
		const close = () => {
			app.unmount();
			root.remove();
		};
		const look = boot.look;
		const app = createApp({
			render: () =>
				h("div", { class: `sa-app sa-overlay t-${look.template.toLowerCase()}`, style: variables(look.theme) }, [h(AutoCreate, { boot, onClose: close, onDone: close })]),
		});
		app.config.globalProperties.__ = window.__;
		app.mount(root);
	}
};
