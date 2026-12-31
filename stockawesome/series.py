"""Location codes. A building has a series such as {building}-{floor}-{slot}-{bin}; the code of a
floor or slot is the first part of it, so every code starts with the code of its parent."""

import re

import frappe
from frappe import _

LEVELS = ("Building", "Floor", "Slot", "Bin")
DEFAULT = "{building}-{floor}-{slot}-{bin}"
TOKENS = tuple("{%s}" % level.lower() for level in LEVELS)
MAX_SLOTS, MAX_BINS, MAX_LOCATIONS = 500, 30, 2000


def validate_pattern(pattern):
	pattern = (pattern or "").strip().upper()
	for token in TOKENS:
		pattern = pattern.replace(token.upper(), token)
	parts = re.split(r"(\{[^{}]*\})", pattern)
	if tuple(parts[1::2]) != TOKENS:
		frappe.throw(_("The series needs {0}, once each and in this order.").format(" ".join(TOKENS)))
	literals = parts[0::2]
	if any(re.search(r"[^A-Z0-9._ -]", text) for text in literals) or len("".join(literals)) > 40:
		frappe.throw(_("Between the words, the series may only have letters, numbers, space and . _ -"))
	# codes have letters and numbers only, so a separator keeps A1 + 1 and A + 11 apart
	if any(not re.search(r"[._ -]", text) for text in literals[1:-1]):
		frappe.throw(_("Put a separator such as - or . between the words of the series."))
	if pattern != pattern.strip(" ."):
		frappe.throw(_("The series cannot start or end with a dot or space."))
	return pattern


def clean_code(code, what=None):
	code = str(code or "").strip().upper()
	if not re.fullmatch(r"[A-Z0-9]{1,20}", code):
		frappe.throw(
			_("{0}: use only letters and numbers, up to 20.").format(
				(_(what) + " " if what else "") + '"' + frappe.utils.escape_html(code) + '"'
			)
		)
	return code


def location_id(pattern, codes):
	"""codes: short codes from the building down, one to four of them"""
	out = pattern
	if len(codes) < len(TOKENS):
		token = TOKENS[len(codes) - 1]
		out = pattern[: pattern.index(token) + len(token)]
	for token, code in zip(TOKENS, codes, strict=False):
		out = out.replace(token, code)
	return out


def expand_slots(text, positions=0, digits=2):
	"""A-H, X, Y, Z / A01-A12 / 1-20. With positions, letters get numbers: A01, A02, ..."""
	out = []
	for part in re.split(r"[,;\n]+", (text or "").upper()):
		part = part.strip()
		if not part:
			continue
		ends = [e.strip() for e in part.split("-")]
		if len(ends) == 1:
			out.append(clean_code(part, "Slot"))
			continue
		first, last = (re.fullmatch(r"([A-Z]*)(\d*)", e) for e in ends) if len(ends) == 2 else (None, None)
		if first and last and all(ends):
			(a, m), (b, n) = first.groups(), last.groups()
			if not m and not n and len(a) == len(b) == 1 and a <= b:
				out += [chr(c) for c in range(ord(a), ord(b) + 1)]
				continue
			if m and n and a == b and int(m) <= int(n) and int(n) - int(m) < MAX_SLOTS:
				out += [a + str(i).zfill(len(m)) for i in range(int(m), int(n) + 1)]
				continue
		frappe.throw(_("Slots: {0} is not a range. Use for example A-H, X, Y, Z or A01-A12.").format(frappe.utils.escape_html(part)))
	if positions:
		out = [
			numbered
			for code in out
			for numbered in (
				[code] if code[-1].isdigit() else [code + str(i).zfill(digits) for i in range(1, positions + 1)]
			)
		]
	if len(out) > MAX_SLOTS:
		frappe.throw(_("At most {0} slots at a time.").format(MAX_SLOTS))
	double = sorted({c for c in out if out.count(c) > 1})
	if double:
		frappe.throw(_("These slots are listed twice: {0}").format(", ".join(double)))
	return out
