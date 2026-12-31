// Saves counts one after another. They wait on this device while there is no connection, and none is sent twice.
import { computed, onBeforeUnmount, ref } from "vue";
import { remember } from "./utils.js";

// name(): the audit; save(entries): the call to the server; saved(answer); together(a, b): may b travel with a?
export function use_queue({ name, save, saved, together = () => true }) {
	const store = () => `counts:${name()}`;
	const queue = ref((name() && remember(store())) || []);
	const offline = ref(false);
	let sending = false;
	let retry;
	let pause = 4000;
	let gone = false;
	const no_connection = (e) => !e || !e.status || e.status >= 502;

	function add(entry) {
		queue.value = [...queue.value, { ...entry, client_id: frappe.utils.get_random(16) }];
		remember(store(), queue.value);
		flush();
	}
	async function flush() {
		if (sending || !queue.value.length || gone) return;
		sending = true;
		clearTimeout(retry);
		const batch = queue.value.slice(0, 50).filter((e, i, all) => together(all[0], e));
		try {
			const r = await save(batch);
			drop(batch.length);
			offline.value = false;
			pause = 4000;
			saved(r);
		} catch (e) {
			if (no_connection(e)) {
				// keep everything and try again
				offline.value = true;
				retry = setTimeout(flush, pause);
				pause = Math.min(pause * 2, 30000);
			} else if (batch.length > 1) {
				// find the one that is refused by sending them one at a time
				for (const one of batch) {
					try {
						saved(await save([one]));
					} catch (err) {
						if (no_connection(err)) break;
					}
					drop(1);
				}
			} else drop(1); // refused, and Frappe has said why
		} finally {
			sending = false;
			if (!offline.value && queue.value.length) flush();
		}
	}
	function drop(n) {
		queue.value = queue.value.slice(n);
		remember(store(), queue.value);
	}
	flush();
	window.addEventListener("online", flush);
	onBeforeUnmount(() => {
		gone = true;
		clearTimeout(retry);
		window.removeEventListener("online", flush);
	});
	return { queue, offline, add, waiting: computed(() => queue.value.length > 0) };
}
