// The names are the options of Stock Profile > Look (tests/test_locations.py compares them).
// p main colour, nav dark menu, bg page, a accent; dark themes also set card and ink.
export const THEMES = {
	"Default": { p: "#4a63d8", nav: "#1b2036", bg: "#eef0f6", a: "#f2ac1f" },
	"Ocean Blue": { p: "#0b6fb8", nav: "#0a2f4f", bg: "#eaf2f9", a: "#f0b23a" },
	"Midnight Dark": { p: "#7c98ff", nav: "#0b1020", bg: "#101626", a: "#e5a93a", card: "#1a2236", ink: "#e4e8f3" },
	"Emerald Green": { p: "#0b7d57", nav: "#0b3b2c", bg: "#eaf5ef", a: "#eeb02c" },
	"Royal Purple": { p: "#6b3fc4", nav: "#2c1a54", bg: "#f2eefa", a: "#efb034" },
	"Modern Graphite": { p: "#3d4756", nav: "#23282f", bg: "#eef0f2", a: "#dba63a" },
	"Warm Sunrise": { p: "#c2490f", nav: "#4a2212", bg: "#fdf2ea", a: "#f5b52e" },
	"Teal Elegance": { p: "#0d7c86", nav: "#0d3a40", bg: "#eaf4f5", a: "#efb23c" },
	"Ruby Red": { p: "#b8203f", nav: "#43101c", bg: "#faeef0", a: "#eeb23e" },
	"Indigo Pro": { p: "#4338ca", nav: "#1e1b4b", bg: "#eeeefb", a: "#f0af2c" },
	"Copper Luxury": { p: "#9a5426", nav: "#33211a", bg: "#f7f0ea", a: "#dda04a" },
	"Slate Professional": { p: "#475b73", nav: "#1f2a38", bg: "#edf0f4", a: "#e0ac42" },
	"Terracotta": { p: "#b0492f", nav: "#45221a", bg: "#faefeb", a: "#e9b04a" },
	"Arctic Blue": { p: "#0e7490", nav: "#12405a", bg: "#ecf6fb", a: "#efb743" },
	"Olive Nature": { p: "#5f6b1e", nav: "#2d3314", bg: "#f3f4e8", a: "#dcab34" },
	"Rose Pink": { p: "#c02c6e", nav: "#4a1730", bg: "#fcf0f5", a: "#f0b34a" },
	"Deep Space": { p: "#a294ff", nav: "#06060d", bg: "#0b0b17", a: "#e0a848", card: "#16162a", ink: "#e7e5f6" },
	"High Contrast": { p: "#0000c8", nav: "#000000", bg: "#ffffff", a: "#ffd400", card: "#ffffff", ink: "#000000", line: "#000000", soft: "#1f1f1f" },
	"Low Light": { p: "#cf9a5b", nav: "#14110d", bg: "#1a1612", a: "#c48f36", card: "#25201a", ink: "#d9cebd" },
	"Khaki Desert": { p: "#7a6326", nav: "#3b3320", bg: "#f6f2e6", a: "#dba93c" },
	"Saffron": { p: "#a85a00", nav: "#4a2c05", bg: "#fdf5e6", a: "#f7b11b" },
	"Mint Fresh": { p: "#0f7f68", nav: "#164a40", bg: "#eaf8f3", a: "#efb743" },
	"Charcoal Gold": { p: "#d8ae41", nav: "#121212", bg: "#1b1b1b", a: "#d8ae41", card: "#272727", ink: "#ede7d8" },
};

const light_of = (hex) => {
	const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => (Math.max(light_of(a), light_of(b)) + 0.05) / (Math.min(light_of(a), light_of(b)) + 0.05);
const text_on = (hex) => (contrast(hex, "#ffffff") >= 4.5 ? "#ffffff" : "#15120a");
export const is_dark = (name) => light_of((THEMES[name] || THEMES.Default).bg) < 0.2;

// the main colour, dark enough to carry white text in a coloured menu
function deep(hex) {
	for (let k = 1; k > 0.1; k -= 0.05) {
		const out = "#" + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, "0")).join("");
		if (contrast(out, "#ffffff") >= 6) return out;
	}
	return "#222222";
}

export function mix(a, b, k) {
	return "#" + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - k) + parseInt(b.slice(i, i + 2), 16) * k).toString(16).padStart(2, "0")).join("");
}

// Live View: the same colours on the 2D plan and in 3D. The four levels keep their meaning in every theme and lean
// a little towards its main colour.
export function live_colors(name) {
	const t = THEMES[name] || THEMES.Default;
	const dark = is_dark(name);
	const card = t.card || "#ffffff";
	const ink = t.ink || "#2a2f40";
	const strict = name === "High Contrast";
	const base = strict ? ["#007a3d", "#e0a800", "#e05a00", "#c00020"] : dark ? ["#3ecf9a", "#efc94c", "#f39a4a", "#ee6479"] : ["#2ba67c", "#e8b830", "#e8812f", "#d0425a"];
	const [Low, Mid, High, Full] = base.map((c) => (strict ? c : mix(c, t.p, 0.08)));
	// heatmaps: one colour, from pale to strong
	const [H1, H2, H3] = (dark ? [0.28, 0.52, 0.78] : [0.22, 0.45, 0.72]).map((k) => mix(card, t.p, k));
	const H4 = dark ? mix(t.p, "#ffffff", 0.4) : mix(t.p, ink, 0.45);
	return {
		H0: mix(card, ink, dark ? 0.16 : 0.1), H1, H2, H3, H4,
		dark, Low, Mid, High, Full,
		Stock: strict ? t.p : mix(t.p, card, dark ? 0.1 : 0.25), Empty: mix(card, ink, dark ? 0.16 : 0.1),
		bg: t.bg, card, ink, main: t.p, on_main: text_on(t.p), mark: t.a, alarm: dark ? "#ff5d73" : "#c4233d",
		ground: strict ? "#ffffff" : dark ? mix(t.bg, card, 0.6) : mix(t.bg, "#ffffff", 0.45), grid: mix(t.bg, ink, dark ? 0.16 : 0.14),
		rack: strict ? "#000000" : dark ? mix(t.nav, ink, 0.42) : mix(t.nav, "#ffffff", 0.18), shelf: strict ? "#777777" : dark ? mix(t.nav, ink, 0.24) : mix(t.nav, card, 0.62), wall: mix(t.nav, dark ? ink : card, 0.35),
	};
}

// CSS variables of a theme; the style sheet derives lines, tints and states from them
export function variables(name) {
	const t = THEMES[name] || THEMES.Default;
	const dark = is_dark(name);
	return {
		"--blue": t.p, "--on-p": text_on(t.p), "--nav": t.nav, "--bg": t.bg, "--amber": t.a, "--on-a": text_on(t.a),
		"--card": t.card || "#ffffff", "--ink": t.ink || "#2a2f40",
		...(t.line ? { "--line": t.line, "--line2": t.line } : {}), ...(t.soft ? { "--soft": t.soft } : {}),
		"--deep": deep(t.p),
		...Object.fromEntries(Object.entries(live_colors(name)).filter(([k]) => k !== "dark").map(([k, v]) => [`--lv-${k.toLowerCase()}`, v])),
		...(dark ? { "--bad-ink": "#ff9fac", "--ok-ink": "#86dfb8", "--warn-ink": "#f0c87c" } : {}),
		"color-scheme": dark ? "dark" : "light",
	};
}
