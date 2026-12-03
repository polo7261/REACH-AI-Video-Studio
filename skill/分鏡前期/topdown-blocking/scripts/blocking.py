"""topdown-blocking 0.2.1：俯視圖調度計畫的驗證、出圖與影片提示詞產生。

座標：底圖歸一化 x/y，左上原點，x 向右、y 向下。
角度：0 向右、90 向下（順時針），單位度。
"""
import argparse, base64, html, io, json, math, pathlib, sys

P = pathlib.Path
ROOT = P(__file__).resolve().parents[1]

# 色相差距最大化；避免青／橘（易與綠／紅混淆）。索引＝人物編號-1。
COLORS = ['#16A34A', '#2563EB', '#DC2626', '#EAB308', '#9333EA', '#DB2777']
COLOR_NAMES = ['綠', '藍', '紅', '黃', '紫', '洋紅']
GRID_COLS, GRID_ROWS = 'ABCDEFGH', 8
FONT_CANDIDATES = [
    '/System/Library/Fonts/PingFang.ttc',
    '/System/Library/Fonts/STHeiti Medium.ttc',
    '/Library/Fonts/Arial Unicode.ttf',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
]


class PlanError(ValueError):
    """計畫不合法。用例外而非 assert，python -O 下仍會驗證。"""


def _check(cond, msg):
    if not cond:
        raise PlanError(msg)


# ------------------------------------------------------------------ 驗證
def validate(p):
    import jsonschema
    schema = json.loads((ROOT / 'schemas/plan.schema.json').read_text(encoding='utf-8'))
    try:
        jsonschema.validate(p, schema)
    except jsonschema.ValidationError as e:
        raise PlanError(f'schema: {e.message}') from None
    people = p['characters']
    _check(len({a['id'] for a in people}) == len(people), 'duplicate character ID')
    _check(len({a['number'] for a in people}) == len(people), 'duplicate number')
    for a in people:
        _check(a['color'].upper() == COLORS[a['number'] - 1],
               f"{a['id']} 色碼須為 {COLORS[a['number'] - 1]}（{COLOR_NAMES[a['number'] - 1]}，依編號固定）")
    for r in p['obstacles']:
        _check(r[0] < r[2] and r[1] < r[3], 'invalid obstacle')
    names = [m['name'] for m in p.get('landmarks', [])]
    _check(len(set(names)) == len(names), 'duplicate landmark name')
    for a in people + p['cameras']:
        k = a['keys']
        _check(k[0]['t'] == 0 and k[-1]['t'] == p['duration'], f"{a['id']} incomplete timeline")
        for u, v in zip(k, k[1:]):
            _check(v['t'] > u['t'], f"{a['id']} non-increasing timeline")
            for r in p['obstacles']:
                _check(not intersects(u, v, r), f"{a['id']} intersects obstacle")
    return True


def intersects(a, b, r):
    lo, hi = 0., 1.
    for x, d, m, M in [(a['x'], b['x'] - a['x'], r[0], r[2]), (a['y'], b['y'] - a['y'], r[1], r[3])]:
        if d == 0:
            if not m <= x <= M:
                return False
        else:
            u, v = sorted(((m - x) / d, (M - x) / d))
            lo, hi = max(lo, u), min(hi, v)
            if lo > hi:
                return False
    return True


# ------------------------------------------------------------------ 幾何與文字描述
def cell(x, y):
    """歸一化座標 → 格子名（A–H × 1–8）。"""
    c = min(int(x * len(GRID_COLS)), len(GRID_COLS) - 1)
    r = min(int(y * GRID_ROWS), GRID_ROWS - 1)
    return f'{GRID_COLS[c]}{r + 1}'


def at(keys, t):
    """線性插值取得 t 秒時的 x、y、angle（角度走最短弧）。"""
    if t <= keys[0]['t']:
        return dict(keys[0])
    for u, v in zip(keys, keys[1:]):
        if u['t'] <= t <= v['t']:
            f = (t - u['t']) / (v['t'] - u['t'])
            da = (v['angle'] - u['angle'] + 180) % 360 - 180
            return {'t': t, 'x': u['x'] + (v['x'] - u['x']) * f, 'y': u['y'] + (v['y'] - u['y']) * f,
                    'angle': (u['angle'] + da * f) % 360, 'action': v.get('action') if t == v['t'] else None}
    return dict(keys[-1])


def cam_frame(cam):
    a = math.radians(cam['angle'])
    fwd = (math.cos(a), math.sin(a))
    right = (-math.sin(a), math.cos(a))  # y 向下座標系，前向順時針 90 度＝畫面右
    return fwd, right


def to_cam(pt, cam):
    """回 (lateral, depth)：lateral>0 在畫面右、depth>0 在鏡頭前。"""
    fwd, right = cam_frame(cam)
    dx, dy = pt['x'] - cam['x'], pt['y'] - cam['y']
    return dx * right[0] + dy * right[1], dx * fwd[0] + dy * fwd[1]


def screen_pos(pt, cam):
    lat, dep = to_cam(pt, cam)
    if dep <= 0.02:
        return '鏡頭後方（出畫）'
    half = math.tan(math.radians(cam.get('fov_deg', 60) / 2)) * dep
    side = lat / half if half else 0
    horiz = '畫面左側' if side < -0.33 else '畫面右側' if side > 0.33 else '畫面中央'
    if abs(side) > 1:
        horiz = '畫面左緣外' if side < 0 else '畫面右緣外'
    depth = '近景處' if dep < 0.25 else '中景處' if dep < 0.5 else '遠處'
    return f'{horiz}{depth}'


def facing_words(pt, cam):
    fwd, right = cam_frame(cam)
    a = math.radians(pt['angle'])
    c = (math.cos(a), math.sin(a))
    dep = c[0] * fwd[0] + c[1] * fwd[1]
    lat = c[0] * right[0] + c[1] * right[1]
    if dep < -0.7:
        return '面向鏡頭'
    if dep > 0.7:
        return '背對鏡頭'
    return '側身朝畫面右方' if lat > 0 else '側身朝畫面左方'


def near_landmark(pt, landmarks, radius=0.08):
    best = None
    for m in landmarks:
        d = math.hypot(pt['x'] - m['x'], pt['y'] - m['y'])
        if d <= radius and (best is None or d < best[0]):
            best = (d, m['name'])
    return best[1] if best else None


def move_words(u, v, cam, landmarks):
    if math.hypot(v['x'] - u['x'], v['y'] - u['y']) < 1e-6:
        da = (v['angle'] - u['angle'] + 180) % 360 - 180
        if abs(da) > 20:
            return f"停在原地轉身，轉為{facing_words(v, cam)}"
        return '停在原地'
    lu, du = to_cam(u, cam)
    lv, dv = to_cam(v, cam)
    side = ('右' if lv > lu else '左') if abs(lv - lu) > 0.03 else ''
    depth = ('遠' if dv > du else '近') if abs(dv - du) > 0.03 else ''
    s = {('右', '遠'): '往畫面右側深處走去', ('左', '遠'): '往畫面左側深處走去',
         ('右', '近'): '往畫面右前方走近鏡頭', ('左', '近'): '往畫面左前方走近鏡頭',
         ('右', ''): '往畫面右方走', ('左', ''): '往畫面左方走',
         ('', '遠'): '往畫面深處走去', ('', '近'): '朝鏡頭走近', ('', ''): '小幅移動'}[(side, depth)]
    goal = near_landmark(v, landmarks)
    return f'{s}，抵達{goal}' if goal else s


def camera_words(cam_obj, u, v):
    parts = []
    lat, dep = to_cam(v, u)  # 以起點機位為參考
    if abs(lat) > 0.03:
        parts.append('向右橫移' if lat > 0 else '向左橫移')
    if abs(dep) > 0.03:
        parts.append('推進' if dep > 0 else '拉遠')
    da = (v['angle'] - u['angle'] + 180) % 360 - 180
    if abs(da) > 5:
        parts.append(f"向{'右' if da > 0 else '左'}搖鏡約 {abs(round(da))} 度")
    return '、'.join(parts) or '固定機位'


def lens_words(cam):
    f = cam['focal_mm']
    kind = '廣角' if f < 28 else '標準' if f < 50 else '中長焦' if f < 85 else '長焦'
    return f"鏡頭高度約 {cam['height_m']:g} 公尺，{f:g}mm {kind}"


def describe(p):
    """產出影片模型讀得懂的時間敘事（以主攝影機視角描述，不含座標數字與色碼）。"""
    cam = p['cameras'][0]
    lms = p.get('landmarks', [])
    times = sorted({k['t'] for a in p['characters'] + p['cameras'] for k in a['keys']})
    c0 = at(cam['keys'], 0)
    lines = [f"開場（0 秒）：{lens_words(cam)}。"]
    for a in p['characters']:
        s = at(a['keys'], 0)
        lm = near_landmark(s, lms)
        where = screen_pos(s, c0) + (f'（{lm}旁）' if lm else '')
        lines.append(f"- {a['name']}在{where}，{facing_words(s, c0)}。")
    for t0, t1 in zip(times, times[1:]):
        cu, cv = at(cam['keys'], t0), at(cam['keys'], t1)
        seg = [f"{t0:g}–{t1:g} 秒："]
        for a in p['characters']:
            u, v = at(a['keys'], t0), at(a['keys'], t1)
            act = next((k.get('action') for k in a['keys'] if k['t'] == t1 and k.get('action')), None)
            seg.append(f"{a['name']}{move_words(u, v, cu, lms)}" + (f"，於 {t1:g} 秒時{act}" if act else '') + '；')
        seg.append(f"攝影機{camera_words(cam, cu, cv)}。")
        lines.append(''.join(seg))
    end_c = at(cam['keys'], p['duration'])
    for a in p['characters']:
        e = at(a['keys'], p['duration'])
        lines.append(f"結尾：{a['name']}在{screen_pos(e, end_c)}，{facing_words(e, end_c)}。")
    return lines


def waypoint_table(p):
    rows = ['| 對象 | 路點 | 秒數 | 格子 | 動作 |', '|---|---|---:|---|---|']
    for a in p['characters'] + p['cameras']:
        for i, k in enumerate(a['keys'], 1):
            rows.append(f"| {a.get('name', a['id'])} | {i} | {k['t']:g} | {cell(k['x'], k['y'])} | {k.get('action', '')} |")
    return '\n'.join(rows)


def build_prompts(p):
    who = '；'.join(f"{a['name']}（{COLOR_NAMES[a['number'] - 1]}色標記）" for a in p['characters'])
    story = '\n'.join(describe(p))
    common = (f"場景：{p['scene']}。\n時長：{p['duration']:g} 秒，單一連續鏡頭。\n"
              f"運鏡風格：{p['camera_style']}。\n劇情動作：{p['action']}。\n\n走位與運鏡（依時間）：\n{story}\n")
    neg = '\n成片中不得出現任何線條、箭頭、數字、格線、圖例、文字或標註符號。'
    a = ("【A 模式：多參考圖】\n參考圖：\n"
         "- 圖 1：乾淨場景圖（場景外觀、光線、物件位置以此為準）\n"
         "- 圖 2 起：人物定妝圖（依人物順序）\n"
         f"- 調度圖（可選，模型能理解顏色時才附）：{who}；僅供走位參考\n\n" + common + neg)
    b = ("【B 模式：首幀圖】\n首幀：依攝影機 0 秒位置拍攝的乾淨正常視角畫面（無任何標註），"
         "人物位置與開場描述一致。俯視圖與調度圖不送入影片模型。\n\n" + common + neg)
    return a, b


# ------------------------------------------------------------------ 出圖（同一份繪圖指令，輸出 PNG 與 SVG）
def crop(src, dst):
    from PIL import Image
    im = Image.open(src)
    w, h = im.size
    im.crop((round(w * 2 / 3), round(h * 2 / 3), w, h)).save(dst)


def _ops(p, w, h, mode):
    """回傳繪圖指令清單；座標為像素。"""
    s = min(w, h) / 60
    ops = []
    xy = lambda k: (k['x'] * w, k['y'] * h)

    # 座標格（淡灰）
    for i in range(1, len(GRID_COLS)):
        ops.append(('line', [(w * i / len(GRID_COLS), 0), (w * i / len(GRID_COLS), h)], '#9CA3AF', max(1, s / 8), 0.45))
    for j in range(1, GRID_ROWS):
        ops.append(('line', [(0, h * j / GRID_ROWS), (w, h * j / GRID_ROWS)], '#9CA3AF', max(1, s / 8), 0.45))
    for i, c in enumerate(GRID_COLS):
        ops.append(('text', (w * (i + .5) / len(GRID_COLS), s * 1.2), c, '#374151', s * 0.9, 'middle'))
    for j in range(GRID_ROWS):
        ops.append(('text', (s * 0.7, h * (j + .55) / GRID_ROWS), str(j + 1), '#374151', s * 0.9, 'middle'))

    def arrow(x, y, ang, color, length, width):
        a = math.radians(ang)
        X, Y = x + length * math.cos(a), y + length * math.sin(a)
        hl = width * 3
        return [('line', [(x, y), (X, Y)], color, width, 1),
                ('poly', [(X + hl * math.cos(a), Y + hl * math.sin(a)),
                          (X + hl * math.cos(a + 2.4), Y + hl * math.sin(a + 2.4)),
                          (X + hl * math.cos(a - 2.4), Y + hl * math.sin(a - 2.4))], color, 'white')]

    lw = max(2, min(w, h) * 0.01)  # 線寬 ≥ 畫面 1%
    if mode == 'camera':
        for cam in p['cameras']:
            pts = [xy(q) for q in cam['keys']]
            ops.append(('dash', pts, 'black', max(2, lw / 2)))
            for q in cam['keys']:
                x, y = xy(q)
                r, f, L = math.radians(q['angle']), math.radians(cam['fov_deg'] / 2), s * 12
                ops.append(('poly', [(x, y), (x + L * math.cos(r - f), y + L * math.sin(r - f)),
                                     (x + L * math.cos(r + f), y + L * math.sin(r + f))], '#6B7280', None, 0.25))
                L2 = s * 2.2  # 機位三角形：細長尖端朝拍攝方向
                tri = [(x + L2 * math.cos(r), y + L2 * math.sin(r)),
                       (x + L2 * .5 * math.cos(r + 2.7), y + L2 * .5 * math.sin(r + 2.7)),
                       (x + L2 * .5 * math.cos(r - 2.7), y + L2 * .5 * math.sin(r - 2.7))]
                ops.append(('poly', tri, 'black', 'white', 1))
            x, y = pts[0]
            ops.append(('text', (x + s * 1.8, y + s * 1.8), cam['id'], 'black', s, 'start'))
    for a in p['characters']:
        k, c = a['keys'], a['color']
        if mode != 'positions':
            pts = [xy(q) for q in k]
            ops.append(('line', pts, 'white', lw + 6, 1))
            ops.append(('line', pts, c, lw, 1))
            # 路點編號：同一位置連續的路點合併標示（如 2-3＝停頓或原地轉身）
            groups = []
            for i, q in enumerate(k, 1):
                if groups and (groups[-1][1]['x'], groups[-1][1]['y']) == (q['x'], q['y']):
                    groups[-1][2].append(i)
                else:
                    groups.append([i, q, [i]])
            for _, q, idx in groups:
                X, Y = xy(q)
                if len(idx) > 1:
                    ops.append(('rect', (X - s * .7, Y - s * .7, X + s * .7, Y + s * .7), c, 'white'))
                if idx == [1]:
                    continue  # 起點由人物圓圈標示
                label = f'{idx[0]}-{idx[-1]}' if len(idx) > 1 else str(idx[0])
                r = s * (1.1 if len(idx) > 1 else .85)
                ops.append(('circle', (X + s * 1.8, Y - s * 1.8), r, 'white', c))
                ops.append(('text', (X + s * 1.8, Y - s * 1.8), label, c, s * (.7 if len(idx) > 1 else .9), 'middle'))
            # 終點箭頭（沿最後一段移動方向）
            mv = [(u, v) for u, v in zip(k, k[1:]) if (u['x'], u['y']) != (v['x'], v['y'])]
            if mv:
                u, v = mv[-1]
                (U, V), (X, Y) = xy(u), xy(v)
                ang = math.atan2(Y - V, X - U)
                hl = lw * 2.2
                ops.append(('poly', [(X + hl * math.cos(ang), Y + hl * math.sin(ang)),
                                     (X + hl * math.cos(ang + 2.5), Y + hl * math.sin(ang + 2.5)),
                                     (X + hl * math.cos(ang - 2.5), Y + hl * math.sin(ang - 2.5))], c, 'white'))
        x, y = xy(k[0])
        ops.extend(arrow(x, y, k[0]['angle'], c, s * 2.2, max(2, lw / 2)))
        ops.append(('circle', (x, y), s * 1.1, c, 'white'))
        ops.append(('text', (x, y), str(a['number']), 'white', s * 1.1, 'middle'))
    return ops, s


def _font(size):
    from PIL import ImageFont
    for f in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(f, int(size))
        except OSError:
            continue
    return ImageFont.load_default()


def _hex_rgba(c, alpha=1.0):
    c = c.lstrip('#') if c.startswith('#') else None
    if c is None:
        return None
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (int(255 * alpha),)


_NAMED = {'white': '#FFFFFF', 'black': '#000000'}


def _rgba(c, alpha=1.0):
    if c is None:
        return None
    return _hex_rgba(_NAMED.get(c, c), alpha)


def _draw_png(base, ops, legend, s):
    from PIL import Image, ImageDraw
    w, h = base.size
    band = int(s * 3)
    canvas = Image.new('RGBA', (w, h + band), (255, 255, 255, 255))
    canvas.paste(base.convert('RGBA'), (0, 0))
    over = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for op in ops:
        kind = op[0]
        if kind == 'line':
            _, pts, color, width, alpha = op
            d.line(pts, fill=_rgba(color, alpha), width=int(width), joint='curve')
        elif kind == 'dash':
            _, pts, color, width = op
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                n = max(1, int(math.hypot(x2 - x1, y2 - y1) // (s * 1.5)))
                for i in range(0, n, 2):
                    a, b = i / n, min(1, (i + 1) / n)
                    d.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)],
                           fill=_rgba(color), width=int(width))
        elif kind == 'poly':
            _, pts, fill, outline, *alpha = op
            d.polygon(pts, fill=_rgba(fill, alpha[0] if alpha else 1), outline=_rgba(outline))
        elif kind == 'circle':
            _, (x, y), r, fill, outline = op
            d.ellipse((x - r, y - r, x + r, y + r), fill=_rgba(fill), outline=_rgba(outline), width=max(2, int(r / 5)))
        elif kind == 'rect':
            _, box, fill, outline = op
            d.rectangle(box, fill=_rgba(fill), outline=_rgba(outline), width=2)
        elif kind == 'text':
            _, (x, y), txt, color, size, anchor = op
            d.text((x, y), txt, fill=_rgba(color), font=_font(size), anchor='mm' if anchor == 'middle' else 'lm')
    canvas = Image.alpha_composite(canvas, over)
    d = ImageDraw.Draw(canvas)
    x = s
    for name, color in legend:
        d.rectangle((x, h + s, x + s, h + s * 2), fill=_rgba(color))
        d.text((x + s * 1.4, h + s * 1.5), name, fill=(17, 24, 39, 255), font=_font(s * 1.1), anchor='lm')
        x += s * 2 + _font(s * 1.1).getlength(name) + s * 1.5
    return canvas.convert('RGB')


def _draw_svg(data_b64, w, h, ops, legend, s):
    e = html.escape
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + s * 3}">'
           f'<rect width="{w}" height="{h + s * 3}" fill="white"/>'
           f'<image width="{w}" height="{h}" href="data:image/png;base64,{data_b64}"/>']
    for op in ops:
        kind = op[0]
        if kind in ('line', 'dash'):
            pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in op[1])
            dash = f' stroke-dasharray="{s * 1.5:.1f} {s * 1.5:.1f}"' if kind == 'dash' else ''
            alpha = op[4] if kind == 'line' else 1
            out.append(f'<polyline points="{pts}" stroke="{op[2]}" stroke-width="{op[3]:.1f}" opacity="{alpha}" '
                       f'fill="none" stroke-linejoin="round" stroke-linecap="round"{dash}/>')
        elif kind == 'poly':
            _, pts, fill, outline, *alpha = op
            pts = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
            out.append(f'<polygon points="{pts}" fill="{fill or "none"}" opacity="{alpha[0] if alpha else 1}" '
                       f'stroke="{outline or "none"}"/>')
        elif kind == 'circle':
            _, (x, y), r, fill, outline = op
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{outline}" stroke-width="{max(2, r / 5):.1f}"/>')
        elif kind == 'rect':
            _, (x1, y1, x2, y2), fill, outline = op
            out.append(f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{x2 - x1:.1f}" height="{y2 - y1:.1f}" fill="{fill}" stroke="{outline}"/>')
        elif kind == 'text':
            _, (x, y), txt, color, size, anchor = op
            out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" fill="{color}" text-anchor="{anchor}" '
                       f'dominant-baseline="central" font-family="PingFang TC, Noto Sans CJK TC, sans-serif">{e(txt)}</text>')
    x = s
    for name, color in legend:
        out.append(f'<rect x="{x:.1f}" y="{h + s:.1f}" width="{s:.1f}" height="{s:.1f}" fill="{color}"/>'
                   f'<text x="{x + s * 1.4:.1f}" y="{h + s * 1.5:.1f}" font-size="{s * 1.1:.1f}" dominant-baseline="central" '
                   f'font-family="PingFang TC, Noto Sans CJK TC, sans-serif">{e(name)}</text>')
        x += s * 2 + len(name) * s * 1.1 + s * 1.5
    out.append('</svg>')
    return ''.join(out)


def render(p, src, out):
    from PIL import Image
    validate(p)
    out = P(out)
    out.mkdir(parents=True, exist_ok=True)
    base = Image.open(src).convert('RGB')
    w, h = base.size
    buf = io.BytesIO()
    base.save(buf, format='PNG')
    data = base64.b64encode(buf.getvalue()).decode()
    base.save(out / 'clean.png')  # 乾淨底圖：不含任何標註，供 A 模式或首幀生成使用
    legend = [(a['name'], a['color']) for a in p['characters']]
    for mode in ('positions', 'trajectory', 'camera'):
        ops, s = _ops(p, w, h, mode)
        _draw_png(base, ops, legend, s).save(out / f'{mode}.png')
        (out / f'{mode}.svg').write_text(_draw_svg(data, w, h, ops, legend, s), encoding='utf-8')
    prompt_a, prompt_b = build_prompts(p)
    (out / 'video-prompt-A.txt').write_text(prompt_a, encoding='utf-8')
    (out / 'video-prompt-B.txt').write_text(prompt_b, encoding='utf-8')
    (out / 'waypoints.md').write_text(waypoint_table(p) + '\n', encoding='utf-8')
    (out / 'plan.json').write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding='utf-8')


# ------------------------------------------------------------------ CLI
def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name, args in [('validate', ['plan']), ('crop', ['src', 'dst']),
                       ('render', ['plan', 'src', 'out']), ('describe', ['plan'])]:
        q = sub.add_parser(name)
        for a in args:
            q.add_argument(a)
    a = parser.parse_args()
    try:
        if a.cmd == 'crop':
            crop(a.src, a.dst)
        else:
            p = json.loads(P(a.plan).read_text(encoding='utf-8'))
            validate(p)
            if a.cmd == 'render':
                render(p, a.src, a.out)
            elif a.cmd == 'describe':
                print('\n'.join(describe(p)))
                return 0
        print('OK')
    except Exception as e:
        print(f'FAIL: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
