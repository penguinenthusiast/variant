"""Parse CIViC molecular-profile names into logic trees (Plan 02, "Parsing molecular profiles").

Grammar, over whitespace-separated tokens:

    expr := term (("AND" | "OR") term)*     -- one operator per level; mixing needs parentheses
    term := "NOT" term | "(" expr ")" | name
    name := one or more tokens that are not AND, OR, NOT, "(" or ")"

Parentheses only group when they stand alone as tokens, which is how CIViC writes them
("AND ( BRAF V600E OR BRAF V600K )"). Parentheses attached to a word belong to the variant's name
("ALK Alternative Transcript (ATI)").
"""

from variant.snapshot.records import Leaf, Op, ProfileTree

OPERATORS = {"AND", "OR"}
SPECIAL = OPERATORS | {"NOT", "(", ")"}


class ProfileParseError(ValueError):
    pass


def parse_profile(name: str) -> ProfileTree:
    tokens = name.split()
    if not tokens:
        raise ProfileParseError("empty profile name")
    tree, pos = _expr(tokens, 0, name)
    if pos != len(tokens):
        raise ProfileParseError(f"unexpected {tokens[pos]!r} in {name!r}")
    return tree


def _expr(tokens: list[str], pos: int, name: str) -> tuple[ProfileTree, int]:
    first, pos = _term(tokens, pos, name)
    args, op = [first], None
    while pos < len(tokens) and tokens[pos] in OPERATORS:
        if op is not None and tokens[pos] != op:
            raise ProfileParseError(f"mixed AND/OR without parentheses in {name!r}")
        op = tokens[pos]
        term, pos = _term(tokens, pos + 1, name)
        args.append(term)
    if op is None:
        return first, pos
    return Op(kind=op.lower(), args=args), pos


def _term(tokens: list[str], pos: int, name: str) -> tuple[ProfileTree, int]:
    if pos >= len(tokens):
        raise ProfileParseError(f"profile ends where a variant was expected in {name!r}")
    token = tokens[pos]
    if token == "NOT":
        inner, pos = _term(tokens, pos + 1, name)
        return Op(kind="not", args=[inner]), pos
    if token == "(":
        inner, pos = _expr(tokens, pos + 1, name)
        if pos >= len(tokens) or tokens[pos] != ")":
            raise ProfileParseError(f"unclosed '(' in {name!r}")
        return inner, pos + 1
    if token in SPECIAL:
        raise ProfileParseError(f"unexpected {token!r} in {name!r}")
    end = pos
    while end < len(tokens) and tokens[end] not in SPECIAL:
        end += 1
    return Leaf(name=" ".join(tokens[pos:end])), end


def leaves(tree: ProfileTree) -> list[Leaf]:
    if isinstance(tree, Leaf):
        return [tree]
    return [leaf for arg in tree.args for leaf in leaves(arg)]


def positive_leaves(tree: ProfileTree, negated: bool = False) -> list[Leaf]:
    """Leaves that are not under an odd number of NOTs."""
    if isinstance(tree, Leaf):
        return [] if negated else [tree]
    flip = negated != (tree.kind == "not")
    return [leaf for arg in tree.args for leaf in positive_leaves(arg, flip)]


def map_leaves(tree: ProfileTree, ids: dict[str, int]) -> ProfileTree:
    """Return a copy of the tree with each leaf's variant_id set from ids (leaf name → ID)."""
    if isinstance(tree, Leaf):
        return tree.model_copy(update={"variant_id": ids[tree.name]})
    return tree.model_copy(update={"args": [map_leaves(arg, ids) for arg in tree.args]})
