"""Numbers the tree of storage locations (lft, rgt) in one go.

NestedSet moves every number again for each single insert or delete. Inside one long transaction that
gets slower with every row, so a run of many locations sets `skip_tree` and calls renumber() at the end.
"""

import frappe

SL = "Storage Location"
CHUNK = 500


def renumber():
	rows = frappe.db.sql(
		f"select name, parent_storage_location as parent, lft, rgt, sequence from `tab{SL}` for update", as_dict=True
	)
	children = {}
	for d in rows:
		children.setdefault(d.parent or "", []).append(d)
	for group in children.values():
		# the present order; what is new (no number yet) goes last
		group.sort(key=lambda d: (not d.lft, d.lft or 0, d.sequence or 0, d.name))

	number, changed = 0, []
	stack = [(d, False) for d in reversed(children.get("", []))]
	new = {}
	while stack:
		d, done = stack.pop()
		number += 1
		if done:
			if (d.lft, d.rgt) != (new[d.name], number):
				changed.append((d.name, new[d.name], number))
			continue
		new[d.name] = number
		stack.append((d, True))
		stack += [(c, False) for c in reversed(children.get(d.name, []))]

	table = frappe.qb.DocType(SL)
	for i in range(0, len(changed), CHUNK):
		# two objects: a copy of a Case shares its list
		lft, rgt = frappe.qb.terms.Case(), frappe.qb.terms.Case()
		part = changed[i : i + CHUNK]
		for name, left, right in part:
			lft = lft.when(table.name == name, left)
			rgt = rgt.when(table.name == name, right)
		(
			frappe.qb.update(table)
			.set(table.lft, lft.else_(table.lft))
			.set(table.rgt, rgt.else_(table.rgt))
			.where(table.name.isin([d[0] for d in part]))
		).run()
