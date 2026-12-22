import html
import os
import re

from amsn2 import paths

_TABLE = [
    ("smile", [":)", ":-)"]),
    ("big_smile", [":D", ":-D", ":d", ":-d", ":>", ":->"]),
    ("wink", [";)", ";-)"]),
    ("shock", [":O", ":-O", ":o", ":-o"]),
    ("tongue", [":P", ":-P", ":p", ":-p"]),
    ("cool_glasses", ["(H)", "(h)"]),
    ("angry", [":@", ":-@"]),
    ("embarrassed", [":$", ":-$"]),
    ("confused", [":S", ":-S", ":s", ":-s"]),
    ("sad", [":(", ":-(", ":<", ":-<"]),
    ("crying", [":'("]),
    ("disapointed", [":|", ":-|"]),
    ("devil", ["(6)"]),
    ("angel", ["(A)", "(a)"]),
    ("heart", ["(L)", "(l)"]),
    ("broken_heart", ["(U)", "(u)"]),
    ("msn", ["(M)", "(m)"]),
    ("cat", ["(@)"]),
    ("dog", ["(&)"]),
    ("moon", ["(S)"]),
    ("star", ["(*)"]),
    ("film", ["(~)"]),
    ("note", ["(8)"]),
    ("email", ["(E)", "(e)"]),
    ("rose", ["(F)", "(f)"]),
    ("dead_rose", ["(W)", "(w)"]),
    ("clock", ["(O)", "(o)"]),
    ("kiss", ["(K)", "(k)"]),
    ("gift", ["(G)", "(g)"]),
    ("cake", ["(^)"]),
    ("camera", ["(P)", "(p)"]),
    ("light", ["(I)", "(i)"]),
    ("coffee", ["(C)", "(c)"]),
    ("phone", ["(T)", "(t)"]),
    ("left_hug", ["({)"]),
    ("right_hug", ["(})"]),
    ("beer", ["(B)", "(b)"]),
    ("drink", ["(D)", "(d)"]),
    ("boy", ["(Z)", "(z)"]),
    ("girl", ["(X)", "(x)"]),
    ("thumb_up", ["(Y)", "(y)"]),
    ("thumb_down", ["(N)", "(n)"]),
    ("bat", [":[", ":-["]),
    ("airplane", ["(ap)"]),
    ("car", ["(au)"]),
    ("ball", ["(so)"]),
    ("sheep", ["(bah)"]),
    ("brb", ["(brb)"]),
    ("cigarette", ["(ci)"]),
    ("computer", ["(co)"]),
    ("island", ["(ip)"]),
    ("storm", ["(li)"]),
    ("money", ["(mo)"]),
    ("mobile", ["(mp)"]),
    ("goat", ["(nah)"]),
    ("pizza", ["(pi)"]),
    ("plate", ["(pl)"]),
    ("rainbow", ["(R)", "(r)"]),
    ("snail", ["(sn)"]),
    ("rain", ["(st)"]),
    ("sun", ["(#)"]),
    ("turtle", ["(tu)"]),
    ("umbrella", ["(um)"]),
    ("xbox", ["(xx)"]),
    ("finger_cross", ["(yn)"]),
    ("teeth", ["8o|"]),
    ("nerd", ["8-|"]),
    ("sarcastic", ["^o)"]),
    ("secret", [":-*"]),
    ("sick", ["+o("]),
    ("think", ["*-)"]),
    ("eye_rolling", ["8-)"]),
    ("tired", ["|-)"]),
    ("quiet", [":-#"]),
    ("dont_know", [":^)"]),
    ("party", ["<:o)"]),
    ("handcuffs", ["(%)"]),
    ("bowl", ["(||)"]),
    ("clapping_hands", ["(h5)"]),
    ("im", ["(im)"]),
]

SMILEYS = {}
ORDERED = []
for name, codes in _TABLE:
    path = paths.smiley(name + ".png")
    if not os.path.exists(path):
        continue
    ORDERED.append((name, codes[0], path))
    for code in codes:
        SMILEYS[code] = path

_URL = re.compile(r"((?:https?://|www\.)[^\s<>\"']+)", re.I)


def _pattern(codes):
    codes = sorted(codes, key=len, reverse=True)
    return re.compile("|".join(re.escape(html.escape(c, quote=False)) for c in codes))


_DEFAULT = _pattern(SMILEYS.keys())


def to_html(text, custom=None, size=19):
    escaped = html.escape(text, quote=False)
    table = dict((html.escape(k, quote=False), v) for k, v in SMILEYS.items())
    pattern = _DEFAULT
    if custom:
        for k, v in custom.items():
            if v:
                table[html.escape(k, quote=False)] = v
        pattern = _pattern(list(SMILEYS.keys()) + list(custom.keys()))
    parts = []
    last = 0
    for m in _URL.finditer(escaped):
        parts.append(("t", escaped[last:m.start()]))
        parts.append(("u", m.group(1)))
        last = m.end()
    parts.append(("t", escaped[last:]))
    out = []
    for kind, chunk in parts:
        if kind == "u":
            href = chunk if chunk.lower().startswith("http") else "http://" + chunk
            out.append('<a href="%s">%s</a>' % (href, chunk))
            continue
        def repl(m):
            src = table.get(m.group(0))
            if not src:
                return m.group(0)
            return '<img src="file://%s" height="%d" title="%s">' % (html.escape(src), size, m.group(0))
        out.append(pattern.sub(repl, chunk))
    return "".join(out).replace("\n", "<br>")
