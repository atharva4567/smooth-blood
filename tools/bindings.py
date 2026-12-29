"""Writes blood/win/gen.blood: the part of Windows this program uses.

It reads the tables of the Rust crate `windows` (slots, signatures, numbers) and the Blood
sources, and binds only what the sources name:

    smooth.win.Name          a structure, a constant or an interface
    smooth.win.some_function a function, `SomeFunction` in Windows
    x.some_method(           a method of any interface that is bound

Run it again after using something new:  python tools/bindings.py <folder of the crate>
"""
import glob
import hashlib
import inspect
import os
import pickle
import re
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CRATE = sys.argv[1]
KEYWORDS = set('region type match in as fn if else for while loop let mut move pub priv struct enum trait impl service layer needs fails fail provide try catch view defer return break continue test const true false is use where from extern linear bundle scope fork all race namespace requires ensures assert'.split())
PRIMS = {'i8': 1, 'u8': 1, 'bool': 1, 'i16': 2, 'u16': 2, 'i32': 4, 'u32': 4, 'f32': 4, 'i64': 8, 'u64': 8, 'f64': 8}
LIBS = {'combase': 'runtimeobject', 'd3d11': 'd3d11', 'api-ms-win-core-winrt-string-l1-1-0': 'runtimeobject', 'api-ms-win-core-winrt-l1-1-0': 'runtimeobject', 'coremessaging': 'CoreMessaging', 'api-ms-win-appmodel-runtime-l1-1-1': 'OneCoreUAP_apiset'}


def snake(n):
    n = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', n)
    return re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', n).lower()


def split(s):
    """Splits at commas outside of all brackets."""
    out, depth, cur = [], 0, ''
    prev = ''
    for c in s:
        if c in '([{<':
            depth += 1
        elif c in ')]}' or (c == '>' and prev != '-' and prev != '='):
            depth -= 1
        if c == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += c
        prev = c
    if cur.strip():
        out.append(cur.strip())
    return out


def closing(s, i):
    """The place of the bracket that closes the one at `i`."""
    a, b, d = s[i], {'(': ')', '{': '}', '[': ']'}[s[i]], 0
    while True:
        if s[i] == a:
            d += 1
        elif s[i] == b:
            d -= 1
            if d == 0:
                return i
        i += 1


INDEX = os.path.join(tempfile.gettempdir(), 'smooth-bindings.pickle')


def index():
    """Reads the crate. Slow, so what it says is kept in the folder for temporary files."""
    iface, structs, unions, news, consts, funcs, classes, wraps, sigs = {}, {}, {}, {}, {}, {}, {}, {}, {}
    files = sorted(glob.glob(CRATE + '/src/Windows/**/mod.rs', recursive=True), key=lambda p: ('Win32' in p, p))
    files = [f for f in files if 'GdiPlus' not in f]
    for f in files:
        t = open(f, encoding='utf-8').read()
        t = re.sub(r'#\[cfg\(not\([^\n]*\n\s*(pub )?[A-Za-z0-9_]+: usize,\n', '', t)
        for m in re.finditer(r'define_interface!\((\w+), \w+, 0x([0-9a-f_]+)\);', t):
            iface.setdefault(m[1], {'iid': m[2].replace('_', ''), 'file': f})
        for m in re.finditer(r'pub struct (\w+)_Vtbl(?:<[^{]*)? \{\n(.*?)\n\}', t, re.S):
            i = iface.get(m[1])
            if not i or 'slots' in i or i['file'] != f:
                continue
            i['base'] = re.search(r'base__: ([\w:]+)_Vtbl', m[2])[1].split('::')[-1] if 'base__' in m[2] else None
            i['slots'] = []
            for s in re.finditer(r'^\s*(?:pub )?(\w+): (unsafe extern "system" fn\(.*|usize),$', m[2], re.M):
                if s[2] == 'usize':
                    i['slots'].append((s[1], None, None))
                    continue
                a = s[2].index('(')
                b = closing(s[2], a)
                i['slots'].append((s[1], split(s[2][a + 1:b])[1:], s[2][b + 1:].replace('->', '').strip()))
        for m in re.finditer(r'link!\("([^"]+)" "\w+" fn (\w+)\(', t):
            b = closing(t, m.end() - 1)
            rest = t[b + 1:t.index(';', b)]
            rest = rest[:rest.rindex(')')]
            funcs.setdefault(m[2], (m[1], split(t[m.end():b]), rest.replace('->', '').strip()))
        for m in re.finditer(r'^pub union (\w+) \{\n(.*?)\n\}', t, re.S | re.M):
            unions.setdefault(m[1], re.findall(r'^\s*pub (\w+|r#\w+): (.*),$', m[2], re.M))
        for m in re.finditer(r'^pub struct (\w+) \{\n(.*?)\n\}', t, re.S | re.M):
            if not m[1].endswith('_Vtbl'):
                structs.setdefault(m[1], re.findall(r'^\s*pub (\w+|r#\w+): (.*),$', m[2], re.M))
        for m in re.finditer(r'^pub struct (\w+)\((?:pub )?([^)]*(?:\([^)]*\))?[^)]*)\);', t, re.M):
            if 'windows_core::IUnknown' not in m[2] and 'IInspectable' not in m[2]:
                news.setdefault(m[1], m[2])
        for m in re.finditer(r'^pub type (\w+) = Option<unsafe extern', t, re.M):
            news.setdefault(m[1], '*mut core::ffi::c_void')
        for m in re.finditer(r'^pub const (\w+): ([^=]+) = (.*);$', t, re.M):
            consts.setdefault(m[1], (m[2], m[3]))
        for m in re.finditer(r'^impl (\w+) \{\n(.*?)^\}', t, re.S | re.M):
            for c in re.finditer(r'^\s*pub const (\w+): Self = Self\((.*)\);', m[2], re.M):
                consts.setdefault(m[1] + '_' + c[1], (m[1], m[1] + '(' + c[2] + ')'))
        for m in re.finditer(r'impl windows_core::RuntimeType for (\w+) \{\s*const SIGNATURE: [^=]*= windows_core::imp::ConstBuffer::for_class::<Self, (\w+)>', t):
            classes.setdefault(m[1], m[2])
        for m in re.finditer(r'RuntimeName for (\w+) \{\s*const NAME: &\'static str = "([^"]+)"', t):
            sigs.setdefault(m[1], ('class', m[2]))
        for m in re.finditer(r'RuntimeType for (\w+) \{\s*const SIGNATURE: [^=]*= [^(]*from_slice\(b"([^"]+)"', t):
            sigs[m[1]] = ('plain', m[2])
        # What the crate's own functions pass to each slot, and what they give back.
        for whole in re.finditer(r'^impl (\w+) \{\n(.*?)^\}', t, re.S | re.M):
            for m in re.finditer(r'pub (?:unsafe )?fn \w+(?:<[^\n]*?>)?\(([^\n]*?)\)(?: -> ([^\n]*?))?\s*(?:where\n.*?)?\{\n(.*?)\n    \}', whole[2], re.S):
                texts = {'core::mem::transmute_copy(%s)' % x for x in re.findall(r'(\w+): &windows_core::HSTRING', m[1])}
                for c in re.finditer(r'\(windows_core::Interface::vtable\((\w+)\)\.(\w+)\)\(', m[3]):
                    b = closing(m[3], c.end() - 1)
                    args = ['HSTRING' if a in texts else a for a in split(m[3][c.end():b])[1:]]
                    cast = re.search(r'let this = &windows_core::Interface::cast::<(\w+)>|Self::(\w+)\(\|this\|', m[3])
                    wraps.setdefault(((cast[1] or cast[2]) if cast else classes.get(whole[1], whole[1]), c[2], len(args)), (args, m[2] or ''))
        for m in re.finditer(r'^pub (?:unsafe )?fn (\w+)(?:<[^\n]*?>)?\([^\n]*?\)(?: -> ([^\n]*?))?\s*(?:where\n.*?)?\{\n(.*?)\n\}', t, re.S | re.M):
            body = m[3]
            for c in re.finditer(r'(?<![\w"] )\b' + m[1] + r'\(', body):
                if body[max(0, c.start() - 3):c.start()] == 'fn ':
                    continue
                b = closing(body, c.end() - 1)
                wraps.setdefault(('fn', m[1]), (split(body[c.end():b]), m[2] or ''))
                break
    return iface, structs, unions, news, consts, funcs, classes, wraps, sigs


try:
    with open(INDEX, 'rb') as f:
        known, data = pickle.load(f)
except Exception:
    known = None
if known != CRATE + hashlib.sha256(inspect.getsource(index).encode()).hexdigest():
    data = index()
    with open(INDEX, 'wb') as f:
        pickle.dump((CRATE + hashlib.sha256(inspect.getsource(index).encode()).hexdigest(), data), f)
iface, structs, unions, news, consts, funcs, classes, wraps, sigs = data
# The SQLite that comes with Windows; the crate leaves it out.
funcs.update({'sqlite3_' + n: ('winsqlite3.dll', a, 'i32') for n, a in {
    'open_v2': ['path : *const u8', 'db : *mut usize', 'flags : i32', 'vfs : usize'],
    'close': ['db : usize'],
    'prepare_v2': ['db : usize', 'sql : *const u8', 'len : i32', 'st : *mut usize', 'tail : usize'],
    'bind_int64': ['st : usize', 'i : i32', 'v : i64'],
    'step': ['st : usize'],
    'column_count': ['st : usize'],
    'column_blob': ['st : usize', 'i : i32'],
    'column_bytes': ['st : usize', 'i : i32'],
    'finalize': ['st : usize'],
}.items()})
funcs['sqlite3_column_blob'] = funcs['sqlite3_column_blob'][:2] + ('usize',)

structs.update({
    'Vector2': [('x', 'f32'), ('y', 'f32')],
    'Vector3': [('x', 'f32'), ('y', 'f32'), ('z', 'f32')],
    'Vector4': [('x', 'f32'), ('y', 'f32'), ('z', 'f32'), ('w', 'f32')],
    'Matrix3x2': [('m11', 'f32'), ('m12', 'f32'), ('m21', 'f32'), ('m22', 'f32'), ('m31', 'f32'), ('m32', 'f32')],
    'Matrix4x4': [('m%d%d' % (r, c), 'f32') for r in range(1, 5) for c in range(1, 5)],
})
used_structs = []


def ty(t):
    """The Blood type of a Rust one."""
    t = re.sub(r'\s*::\s*', '::', t.strip())
    t = re.sub(r'core::mem::ManuallyDrop<(.*)>', r'\1', t)
    if t.startswith(('*', 'Option<', 'windows_core::Ref', '&')) or 'extern "system"' in t or 'fn(' in t:
        return 'u64'
    m = re.match(r'\[(.*); (\w+)(?: as usize)?\]$', t)
    if m:
        n = m[2] if m[2].isdigit() else str(number(consts[m[2]][1]))
        return f'[{ty(m[1])}; {n}]'
    n = t.split('::')[-1].split('<')[0]
    simple = {'usize': 'u64', 'isize': 'i64', 'BOOL': 'i32', 'HRESULT': 'i32', 'NTSTATUS': 'i32', 'BOOLEAN': 'u8', 'GUID': 'Guid', 'PCWSTR': 'u64', 'PWSTR': 'u64', 'PCSTR': 'u64', 'PSTR': 'u64', 'BSTR': 'u64', 'HSTRING': 'u64', 'c_void': 'u64', 'IUnknown': 'u64', 'IInspectable': 'u64', 'bool': 'bool'}
    if n in simple:
        return simple[n]
    if n in PRIMS:
        return n
    if n in iface or n in classes:
        return 'u64'
    if n in structs or n in unions:
        if n not in used_structs:
            used_structs.append(n)
            for _, x in structs.get(n) or unions[n]:
                ty(x)
        return n
    if n in news:
        return ty(news[n])
    raise SystemExit(f'unknown type {t}')


def measure(b):
    """Size and alignment of a Blood type."""
    if b in PRIMS:
        return PRIMS[b], PRIMS[b]
    if b == 'Guid':
        return 16, 4
    m = re.match(r'\[(.*); (\d+)\]$', b)
    if m:
        s, a = measure(m[1])
        return s * int(m[2]), a
    parts = [measure(ty(x)) for _, x in structs.get(b) or unions[b]]
    al = max([a for _, a in parts] or [1])
    if b in unions:
        size = max(s for s, _ in parts)
    else:
        size = 0
        for s, a in parts:
            size = (size + a - 1) // a * a + s
    return (size + al - 1) // al * al, al


def number(e):
    e = e.strip()
    m = re.match(r'^[\w:]+\((.*)\)$', e)
    if m and 'from_u128' not in e:
        return number(m[1])
    e = re.sub(r' as [\w:*]+( ?c_void)?', '', e).replace('_', '')
    e = re.sub(r'(?<=[0-9a-f])(u8|i8|u16|i16|u32|i32|u64|i64|usize|isize|f32|f64)\b', '', e)
    return e


def guid(h):
    h = h.rjust(32, '0')
    d, e = (int.from_bytes(bytes.fromhex(x), 'little') for x in (h[16:24], h[24:]))
    return f'Guid {{ a: 0x{h[:8]}, b: 0x{h[8:12]}, c: 0x{h[12:16]}, d: 0x{d:08x}, e: 0x{e:08x} }}'


def zero(b):
    if b == 'bool':
        return 'false'
    if b in ('f32', 'f64'):
        return '0.0'
    if b in PRIMS:
        return '0'
    m = re.match(r'\[(.*); (\d+)\]$', b)
    if m:
        return '[' + ', '.join([zero(m[1])] * int(m[2])) + ']' if int(m[2]) <= 4 else f'[{zero(m[1])}; {m[2]}]'
    return f'{b} {{}}'


GENERIC = {
    'IVector': '913337e9-11a1-4345-a3a2-4e7f956e222d', 'IVectorView': 'bbe1fa4c-b0e3-4583-baef-1f1b2e483e56',
    'IIterable': 'faa585ea-6214-4217-afda-7f46de5869b3', 'IReference': '61c17706-2d65-11e0-9ae8-d48564015472',
    'EventHandler': '9de1c535-6ae1-11e0-84e1-18a905bcc53f', 'TypedEventHandler': '9de1c534-6ae1-11e0-84e1-18a905bcc53f',
    'IAsyncOperation': '9fc2b0bb-e446-44e2-aa61-9cab8f636af2', 'IIterator': '6a79e863-4300-459a-9966-cbb660963ee1',
}


def signature(n):
    basic = {'UInt8': 'u1', 'Single': 'f4', 'Double': 'f8', 'Int32': 'i4', 'UInt32': 'u4', 'Int64': 'i8', 'UInt64': 'u8', 'Boolean': 'b1', 'String': 'string', 'Object': 'cinterface(IInspectable)'}
    if n in basic:
        return basic[n]
    if n in classes:
        i = iface[classes[n]]['iid'].rjust(32, '0')
        return 'rc(%s;{%s-%s-%s-%s-%s})' % (sigs[n][1], i[:8], i[8:12], i[12:16], i[16:20], i[20:])
    if n in sigs and sigs[n][0] == 'plain':
        return sigs[n][1]
    i = iface[n]['iid'].rjust(32, '0')
    return '{%s-%s-%s-%s-%s}' % (i[:8], i[8:12], i[12:16], i[16:20], i[20:])


def generic(n):
    """The number of an interface such as `IVector_StorageFile`."""
    parts = n.split('_')
    text = 'pinterface({%s};%s)' % (GENERIC[parts[0]], ';'.join(signature(x) for x in parts[1:]))
    d = bytearray(hashlib.sha1(bytes.fromhex('11f47ad57b7342c0abae878b1e16adee') + text.encode()).digest()[:16])
    d[6] = d[6] & 0x0f | 0x50
    d[8] = d[8] & 0x3f | 0x80
    return d.hex()


class Shape:
    """How one call looks from Blood."""

    def __init__(self, types, ret, wrap, names=None, raw=False):
        args, back = wrap or ([], '')
        if raw:
            # Every pointer is an address.
            types = [t if not re.match(r'^(\w+ : )?(\*|[\w:]*PC?W?STR$)', t) else 'u64' for t in types]
            args = []
        self.params, self.ret, self.out = [], ret, None
        self.text = self.object = False
        back = re.sub(r'windows_core::Result<(.*)>$', r'\1', back)
        for i, t in enumerate(types):
            t = re.sub(r'^\w+ : ', '', t)
            how = args[i] if len(args) == len(types) else ''
            name = names[i] if names else 'p%d' % i
            last = i == len(types) - 1
            m = re.match(r'\*(mut|const) (.*)$', t)
            inner = m[2] if m else ''
            if how == 'HSTRING':
                self.params.append((name, '%s: u64', 'text'))
            elif t.endswith('::PCWSTR') and 'as_ptr()' in how:
                self.params.append((name, '@ptr %s: [u16]', 'plain'))
            elif t.endswith('::PWSTR') and 'as_ptr()' in how and 'map_or(' not in how:
                self.params.append((name, '@ptr mut %s: [u16]', 'mut'))
            elif t.endswith('::PCWSTR'):
                self.params.append((name, '@ptr %s: Option<[u16]>', 'wide'))
            elif not m:
                b = ty(t)
                self.params.append((name, 'move %s: ' + b if b in structs or b in unions or b == 'Guid' else '%s: ' + b, 'move' if b in structs or b in unions or b == 'Guid' else 'plain'))
            elif 'unwrap_or(' in how or 'map_or(' in how or inner.endswith('c_void') and not inner.startswith('*') or re.fullmatch(r'[\w:.]*(null|zeroed)(_mut)?\(\)', how):
                self.params.append((name, '%s: u64', 'plain'))
            elif 'as_ptr()' in how or 'as_mut_ptr()' in how:
                e = ty(inner)
                self.params.append((name, ('@ptr mut %s: [' if m[1] == 'mut' else '@ptr %s: [') + e + ']', 'mut' if m[1] == 'mut' else 'plain'))
            elif m[1] == 'const' and (inner.startswith('*') or ty(inner) in PRIMS):
                self.params.append((name, '%s: u64', 'plain'))
            elif m[1] == 'const':
                self.params.append((name, '%s: ' + ty(inner), 'plain'))
            else:
                b = ty(inner)
                self.params.append((name, 'mut %s: ' + b, 'mut'))
                if last and ('result__' in how) and self.ret.endswith('HRESULT'):
                    n = back.split('::')[-1].split('<')[0]
                    n = classes.get(n, n)
                    known = n in iface and b == 'u64' and '<' not in back
                    self.out = (b, n if known else None)
                    self.text = n == 'HSTRING'
                    self.object = b == 'u64' and not known and not self.text and ('<' in back or n in sigs)
        self.hr = ret.endswith('HRESULT') and not raw
        self.bool = ret.endswith('BOOL') and not raw
        self.low = '' if ret in ('', '()') else ty(ret)

    def service(self, first=''):
        ps = [first] if first else []
        ps += [d % n for n, d, _ in self.params]
        return f'({", ".join(ps)})' + (f' -> {self.low}' if self.low else '')

    def wrapper(self, head, first, call, needs):
        own = self.params[:-1] if self.out else self.params
        ps = ([first] if first else []) + [f'{n}: str' if k == 'text' else re.sub(r'^@ptr ', '', d % n) for n, d, k in own]
        back = 'bool' if self.bool else self.low
        if self.hr:
            back = ('str' if self.text else self.out[1] or self.out[0]) if self.out else ''
        args = [f'hs({n})' if k == 'text' else f'{"mut " if k == "mut" else "move " if k == "move" else ""}{n}' for n, _, k in own]
        sig = f'pub fn {head}({", ".join(ps)})' + (f' -> {back}' if back else '') + f' needs {{ {needs} }}' + (' fails { Hr }' if self.hr else '')
        if self.out:
            args.append('mut out')
            v = f'{self.out[1]} {{ p: own(out) }}' if self.out[1] else 'own(out)' if self.object else 'take_hstring(out)' if self.text else 'out'
            return f'{sig} {{\n    let out: {self.out[0]} = {zero(self.out[0])}\n    ok({call(args)})?\n    {v}\n}}'
        body = f'ok({call(args)})?' if self.hr else f'{call(args)} != 0' if self.bool else call(args)
        return f'{sig} {{ {body} }}'


src = ''
for p in glob.glob(ROOT + '/blood/**/*.blood', recursive=True):
    if not p.endswith('gen.blood') and '.blood' + os.sep not in p:
        src += open(p, encoding='utf-8').read() + '\n'
names = set(re.findall(r'smooth\.win\.(?:Win\.)?(\w+)', src)) - {'Win', 'Com', 'Base', 'Pool', 'Os', 'Mem'}
inside = open(ROOT + '/blood/win/base.blood', encoding='utf-8').read()
methods = set(re.findall(r'\.(\w+)\(', src))
own = set(re.findall(r'^(?:@\S+ )*pub (?:fn|struct|const|layer|bundle|service|extern service) (\w+)', inside, re.M))
low = {}
for n in funcs:
    low.setdefault(snake(n), n)

out = ['/// Written by tools/bindings.py. Do not change it by hand.', 'namespace smooth.win', '']
symbols, libs, coms, body, done = [], set(), {}, [], set()
queue = sorted(names - own)
seen = set()
missing = []
win = []


def find_wrap(i, slot, n):
    return wraps.get((i, slot, n))


def chain(i):
    """The interface and what it is built on, the first one first."""
    b = iface[i].get('base')
    return (chain(b) if b in iface else []) + [i]


while queue:
    n = queue.pop(0)
    if n in seen:
        continue
    seen.add(n)
    if n in iface:
        i = iface[n]
        body.append(f'@derive(Copy, Eq) pub struct {n} {{ pub p: u64 }}')
        body.append(f'pub const IID_{n}: Guid = {guid(i["iid"])}')
        body.append(f'/// The same object as `{n}`.\npub fn {n}.of(p: u64) -> {n} needs {{ Os }} fails {{ Hr }} {{ {n} {{ p: query(p, IID_{n})? }} }}')
        body.append(f'/// Holds on to it after the pool is emptied, until `drop`.\npub fn {n}.keep(this: {n}) -> {n} needs {{ Os }} {{ let _ = add_ref(this.p); this }}')
        body.append(f'pub fn {n}.drop(this: {n}) needs {{ Os }} {{ release(this.p) }}')
        body.append(f'pub fn {n}.statics(class: str) -> {n} needs {{ Os }} fails {{ Hr }} {{ {n} {{ p: factory(class, IID_{n})? }} }}')
        line = chain(n)
        root = iface[line[0]].get('base')
        at = {'IInspectable': 6, 'IUnknown': 3}.get(root, 3)
        found = {}
        for link in line:
            for name, types, ret in iface[link]['slots']:
                s = snake(name)
                for s in (s, s + '_raw'):
                    if s in methods and types is not None and s not in ('of', 'keep', 'drop', 'statics', 'clone', 'copy'):
                        # A later interface has the better one of the same name.
                        found[s] = (at, link, name, types, ret)
                at += 1
        for s, (at, link, name, types, ret) in found.items():
            sh = Shape(types, ret, find_wrap(link, name, len(types)), raw=s.endswith('_raw'))
            op = coms.setdefault(sh.service('fp: u64, this: u64'), f'c{len(coms)}')
            safe = s + '_' if s in KEYWORDS else s
            body.append(sh.wrapper(f'{n}.{safe}', f'this: {n}', lambda a, op=op, at=at: f'Com.{op}({", ".join([f"slot(this.p, {at})", "this.p"] + a)})', 'Os'))
            if sh.out and sh.out[1] and sh.out[1] not in seen:
                queue.append(sh.out[1])
    elif n in low or n.endswith('_raw') and n[:-4] in low:
        f = low.get(n) or low[n[:-4]]
        dll, params, ret = funcs[f]
        lib = dll.lower().replace('.dll', '').replace('.drv', '')
        libs.add(LIBS.get(lib) or ('shcore' if 'shcore' in lib else 'WindowsApp' if lib.startswith('api-ms') else lib))
        symbols.append(f)
        pn = [snake(p.split(' : ')[0]).strip('_') for p in params]
        pn = [x + '_' if x in KEYWORDS else x for x in pn]
        sh = Shape(params, ret, wraps.get(('fn', f)), pn, raw=n not in low)
        win.append(f'    fn {n}{sh.service()} = "{f}";')
        body.append(sh.wrapper(n, '', lambda a, n=n: f'Win.{n}({", ".join(a)})', 'Os'))
    elif n in structs or n in unions:
        ty(n)
    elif n.startswith('SIZEOF_') and n[7:] in structs:
        ty(n[7:])
        body.append(f'pub const {n}: u32 = {measure(n[7:])[0]}')
    elif n in consts:
        t, e = consts[n]
        if 'GUID' in t or 'from_u128' in e:
            m = re.search(r'from_u128\(0x([0-9a-f_]+)\)', e)
            fm = re.search(r'fmtid: .*?from_u128\(0x([0-9a-f_]+)\), pid: (\d+)', e)
            if fm:
                t = ty(t)
                body.append(f'pub const {n}: {t} = {t} {{ fmtid: {guid(fm[1].replace("_", ""))}, pid: {fm[2]} }}')
            else:
                body.append(f'pub const {n}: Guid = {guid(m[1].replace("_", ""))}')
        elif 'w!(' in e:
            body.append(f'pub const {n}: str = {re.search(r"w!((.*))$", e)[1][1:-1]}')
        else:
            v = number(e)
            b = ty(t)
            if v in consts:
                v = number(consts[v][1])
            if b == 'u64' and v.startswith('-'):
                v = hex(int(v, 0) & 0xffffffffffffffff)
            if b == 'u32' and v.startswith('-'):
                v = hex(int(v, 0) & 0xffffffff)
            body.append(f'pub const {n}: {b} = {v}')
    elif n.startswith('IID_') and n.split('_')[1] in GENERIC:
        body.append(f'pub const {n}: Guid = {guid(generic(n[4:]))}')
    elif n.startswith('IID_') and n[4:] in iface:
        queue.append(n[4:])
    else:
        missing.append(n)

for n in used_structs:
    if n in unions:
        s, a = measure(n)
        w = {1: 'u8', 2: 'u16', 4: 'u32', 8: 'u64'}[a]
        out.append(f'/// One of several things; its bytes.\n@repr(C) @derive(Copy) pub struct {n} {{ pub raw: [{w}; {s // a}] = {zero(f"[{w}; {s // a}]")} }}')
        continue
    fs = []
    for f, t in structs[n]:
        f = snake(f.replace('r#', ''))
        b = ty(t)
        fs.append(f'pub {f + "_" if f in KEYWORDS else f}: {b} = {zero(b)}')
    out.append(f'@repr(C) @derive(Copy) pub struct {n} {{ {", ".join(fs)} }}')
out += ['', 'pub extern service Win {'] + sorted(win) + ['}', '', 'pub extern service Com {']
out += [f'    @indirect fn {op}{sig};' for sig, op in coms.items()] + ['}', ''] + body + ['']
open(ROOT + '/blood/win/gen.blood', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
hand = re.findall(r'= "(\w+)";', inside)
# The OneCore library has a bit of everything, so it comes last and only fills gaps.
libs |= {'runtimeobject', 'kernel32', 'ole32', 'user32'}
man = f'''Package {{
    name: "smooth.win"
    version: "0.4.3"
    ffi: Ffi {{
        symbols: [{", ".join(f'"{s}"' for s in sorted(set(symbols + hand + ['smooth_*'])))}, "@indirect"]
        windows: Link {{ libs: [{", ".join(f'"{x}"' for x in sorted(libs, key=lambda x: (x.startswith('OneCore'), x)))}] }}
    }}
}}
'''
open(ROOT + '/blood/win/package.blood', 'w', encoding='utf-8', newline='\n').write(man)
print(f'{len(win)} functions, {len([n for n in seen if n in iface])} interfaces, {len(coms)} call shapes, {len(used_structs)} structures')
if missing:
    print('not found:', ' '.join(missing))
