import json
import os
import urllib.request

COLS = 53
ROWS = 7

DARK_AMBER = ["#161b22", "#3b2a10", "#785218", "#c48a28", "#f2cc60"]
LIGHT_AMBER = ["#ebedf0", "#f7e3a1", "#e5b84b", "#c48a28", "#8f5d14"]

FALLBACK_POINTS = [
    (1, 11, 1), (3, 10, 1), (5, 10, 1), (4, 23, 2),
    (5, 36, 2), (3, 39, 1), (5, 41, 1), (0, 42, 3),
    (1, 43, 3), (2, 43, 1), (3, 42, 1), (4, 42, 1),
    (5, 42, 2), (4, 43, 2), (5, 44, 1), (1, 45, 1),
    (2, 46, 1), (4, 47, 2), (5, 47, 2), (3, 49, 2),
    (4, 49, 3), (5, 49, 4), (1, 50, 1), (3, 51, 3),
    (4, 51, 2), (5, 51, 3), (0, 52, 1),
]


def fetch_contributions(username: str, token: str):
    if not token:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                contributionCount
                weekday
              }
            }
          }
        }
      }
    }
    """
    body = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    weeks = weeks[-COLS:]
    counts = [[0] * COLS for _ in range(ROWS)]
    max_c = 1
    for ci, week in enumerate(weeks):
        offset = COLS - len(weeks) + ci
        for day in week["contributionDays"]:
            r = int(day["weekday"])
            c = int(day["contributionCount"])
            counts[r][offset] = c
            if c > max_c:
                max_c = c

    grid = [[0] * COLS for _ in range(ROWS)]
    for r in range(ROWS):
        for c in range(COLS):
            v = counts[r][c]
            if v == 0:
                grid[r][c] = 0
            elif v <= max(1, max_c * 0.25):
                grid[r][c] = 1
            elif v <= max(2, max_c * 0.5):
                grid[r][c] = 2
            elif v <= max(3, max_c * 0.75):
                grid[r][c] = 3
            else:
                grid[r][c] = 4
    return grid


def build_fallback_grid():
    grid = [[0] * COLS for _ in range(ROWS)]
    for r, c, lvl in FALLBACK_POINTS:
        grid[r][c] = lvl
    return grid


def count_neighbors(grid, r, c):
    total = 0
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            if grid[(r + dr) % ROWS][(c + dc) % COLS] > 0:
                total += 1
    return total


def simulate_honest_wave(real_grid):
    frames = []
    for _ in range(8):
        frames.append([row[:] for row in real_grid])

    cur = [[float(v) for v in row] for row in real_grid]
    trail = [[float(v) for v in row] for row in real_grid]

    for step in range(32):
        nxt = [[0.0] * COLS for _ in range(ROWS)]
        expand = step < 17
        for r in range(ROWS):
            for c in range(COLS):
                n = count_neighbors(cur, r, c)
                alive = cur[r][c] > 0
                if expand:
                    if not alive and n == 2:
                        nxt[r][c] = 4.0
                    elif alive and 3 <= n <= 5:
                        nxt[r][c] = max(2.0, cur[r][c] - 1.0)
                else:
                    if alive and n in (2, 3):
                        nxt[r][c] = max(2.0, cur[r][c] - 0.4)
                    elif not alive and n == 3:
                        nxt[r][c] = 4.0
        cur = nxt
        for r in range(ROWS):
            for c in range(COLS):
                trail[r][c] = cur[r][c] if cur[r][c] > 0 else max(0.0, trail[r][c] - 1.2)
        frames.append([[min(4, max(0, round(v))) for v in row] for row in trail])

    last = frames[-1]
    for k in range(1, 7):
        t = k / 6.0
        blended = [
            [min(4, max(0, round(last[r][c] * (1.0 - t) + real_grid[r][c] * t))) for c in range(COLS)]
            for r in range(ROWS)
        ]
        frames.append(blended)

    return frames


def render_life_svg(frames, palette, duration_sec=9.6):
    cell = 13
    gap = 3
    pad_x = 4
    pad_y = 4
    width = pad_x * 2 + COLS * cell + (COLS - 1) * gap
    height = pad_y * 2 + ROWS * cell + (ROWS - 1) * gap
    n_frames = len(frames)

    seq_to_anim = {}
    cell_anim = {}
    css_rules = []

    for r in range(ROWS):
        for c in range(COLS):
            seq = tuple(frames[f][r][c] for f in range(n_frames))
            if len(set(seq)) == 1:
                continue
            if seq not in seq_to_anim:
                anim_name = f"k{len(seq_to_anim)}"
                seq_to_anim[seq] = anim_name
                stops = []
                for idx, lvl in enumerate(seq):
                    prev_same = idx > 0 and seq[idx - 1] == lvl
                    next_same = idx < n_frames - 1 and seq[idx + 1] == lvl
                    if idx == 0 or idx == n_frames - 1 or not (prev_same and next_same):
                        pct = (idx / (n_frames - 1)) * 100.0
                        stops.append(f"{pct:.2f}%{{fill:{palette[lvl]}}}")
                css_rules.append(f"@keyframes {anim_name}{{{''.join(stops)}}}")
                css_rules.append(f".{anim_name}{{animation:{anim_name} {duration_sec:.1f}s linear infinite}}")
            cell_anim[(r, c)] = seq_to_anim[seq]

    rects = []
    for r in range(ROWS):
        y = pad_y + r * (cell + gap)
        for c in range(COLS):
            x = pad_x + c * (cell + gap)
            base_color = palette[frames[0][r][c]]
            cls = cell_anim.get((r, c))
            if cls:
                rects.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{base_color}" class="{cls}"/>')
            else:
                rects.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{base_color}"/>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" fill="none">\n'
        f'<style>{"".join(css_rules)}</style>\n'
        + "".join(rects)
        + "\n</svg>\n"
    )


def render_street_svg(dark=True):
    pw, ph = 210, 54
    if dark:
        horizon = "#11161f"
        b_cols = ("#161b22", "#1c222b", "#192029")
        roof_edge = "#242c37"
        win_on = ("#e3b341", "#f2cc60")
        win_off = "#0d1117"
        cloud_col = "#161d27"
        star_col = "#c9d1d9"
        moon_col = "#e6edf3"
        moon_cut = "#0d1117"
        pole_col = "#30363d"
        bulb_col = "#f2cc60"
        cone_col = "#f2cc60"
        tree_trunk = "#21262d"
        tree_leaf1 = "#182420"
        tree_leaf2 = "#20332b"
        sidewalk_top = "#21262d"
        sidewalk = "#161b22"
        road_dash = "#262d36"
        w1_head, w1_body, w1_leg = "#c9d1d9", "#f2cc60", "#8b949e"
        w2_head, w2_body, w2_leg = "#8b949e", "#58a6ff", "#6e7681"
    else:
        horizon = "#f6f8fa"
        b_cols = ("#dce3ea", "#cfd8e3", "#d5dde6")
        roof_edge = "#b9c4d0"
        win_on = ("#d49b27", "#e3b341")
        win_off = "#eef2f6"
        cloud_col = "#e2e8f0"
        star_col = "#8c959f"
        moon_col = "#d49b27"
        moon_cut = "#ffffff"
        pole_col = "#8c959f"
        bulb_col = "#e3b341"
        cone_col = "#e3b341"
        tree_trunk = "#8c959f"
        tree_leaf1 = "#9ab8a8"
        tree_leaf2 = "#7fa390"
        sidewalk_top = "#c8d1da"
        sidewalk = "#e6ebf1"
        road_dash = "#c8d1da"
        w1_head, w1_body, w1_leg = "#24292f", "#c48a28", "#57606a"
        w2_head, w2_body, w2_leg = "#24292f", "#0969da", "#57606a"

    buildings = [
        (4, 22, 28, b_cols[0], "flat"),
        (28, 18, 36, b_cols[1], "antenna"),
        (50, 26, 24, b_cols[0], "gable"),
        (80, 20, 33, b_cols[2], "flat"),
        (103, 28, 29, b_cols[0], "chimney"),
        (135, 22, 38, b_cols[1], "flat"),
        (161, 24, 25, b_cols[0], "gable"),
        (188, 18, 31, b_cols[2], "flat"),
    ]
    stars = [
        (12, 5), (25, 9), (43, 4), (61, 8), (76, 5), (94, 3),
        (116, 7), (129, 4), (152, 6), (172, 4), (196, 8), (183, 11), (48, 13), (88, 11),
    ]
    lamps = [24, 77, 132, 185]
    trees = [46, 100, 158]

    parts = []
    parts.append(f'<rect x="0" y="{ph - 20}" width="{pw}" height="12" fill="{horizon}" opacity="0.55"/>')

    if dark:
        for i, (sx, sy) in enumerate(stars):
            delay = (i * 0.43) % 3.6
            parts.append(f'<rect x="{sx}" y="{sy}" width="1" height="1" fill="{star_col}" class="st" style="animation-delay:{delay:.2f}s"/>')
        parts.append(f'<rect x="195" y="5" width="3" height="3" fill="{moon_col}"/>')
        parts.append(f'<rect x="196" y="5" width="2" height="2" fill="{moon_cut}"/>')

    for cy, cw, cls in [(8, 18, "c1"), (6, 22, "c2"), (10, 15, "c3")]:
        parts.append(
            f'<g class="{cls}" fill="{cloud_col}">'
            f'<rect x="2" y="{cy}" width="{cw - 4}" height="2"/>'
            f'<rect x="0" y="{cy + 1}" width="{cw}" height="2"/>'
            f'</g>'
        )

    win_idx = 0
    for bi, (bx, bw, bh, bc, roof) in enumerate(buildings):
        top_y = ph - 8 - bh
        parts.append(f'<rect x="{bx}" y="{top_y}" width="{bw}" height="{bh}" fill="{bc}"/>')
        parts.append(f'<rect x="{bx}" y="{top_y}" width="{bw}" height="1" fill="{roof_edge}"/>')
        if roof == "antenna":
            parts.append(f'<rect x="{bx + 8}" y="{top_y - 6}" width="1" height="6" fill="{pole_col}"/>')
            parts.append(f'<rect x="{bx + 8}" y="{top_y - 7}" width="1" height="1" fill="#f85149" class="beacon"/>')
        elif roof == "chimney":
            parts.append(f'<rect x="{bx + 5}" y="{top_y - 3}" width="3" height="3" fill="{roof_edge}"/>')
        elif roof == "gable":
            parts.append(f'<rect x="{bx + 2}" y="{top_y - 2}" width="{bw - 4}" height="2" fill="{bc}"/>')
            parts.append(f'<rect x="{bx + 5}" y="{top_y - 4}" width="{bw - 10}" height="2" fill="{bc}"/>')

        for wy in range(top_y + 4, ph - 13, 5):
            for wx in range(bx + 3, bx + bw - 4, 4):
                seed = (bi * 31 + wx * 7 + wy * 13) % 19
                if seed < 7:
                    lit = seed < 5
                    col = win_on[seed % 2]
                    if win_idx % 5 == 0:
                        dly = (win_idx * 1.1) % 7.0
                        parts.append(f'<rect x="{wx}" y="{wy}" width="2" height="3" fill="{win_off}"/>')
                        parts.append(f'<rect x="{wx}" y="{wy}" width="2" height="3" fill="{col}" class="wtog" style="animation-delay:{dly:.1f}s"/>')
                    else:
                        parts.append(f'<rect x="{wx}" y="{wy}" width="2" height="3" fill="{col if lit else win_off}"/>')
                    win_idx += 1

    for tx in trees:
        parts.append(f'<rect x="{tx}" y="{ph - 13}" width="1" height="5" fill="{tree_trunk}"/>')
        parts.append(f'<rect x="{tx - 2}" y="{ph - 18}" width="5" height="5" fill="{tree_leaf1}"/>')
        parts.append(f'<rect x="{tx - 1}" y="{ph - 20}" width="3" height="2" fill="{tree_leaf1}"/>')
        parts.append(f'<rect x="{tx - 1}" y="{ph - 18}" width="2" height="2" fill="{tree_leaf2}"/>')

    for lx in lamps:
        parts.append(f'<rect x="{lx - 4}" y="{ph - 17}" width="9" height="9" fill="{cone_col}" opacity="0.07"/>')
        parts.append(f'<rect x="{lx - 2}" y="{ph - 17}" width="5" height="3" fill="{cone_col}" opacity="0.14"/>')
        parts.append(f'<rect x="{lx}" y="{ph - 18}" width="1" height="10" fill="{pole_col}"/>')
        parts.append(f'<rect x="{lx}" y="{ph - 18}" width="2" height="1" fill="{pole_col}"/>')
        parts.append(f'<rect x="{lx + 1}" y="{ph - 17}" width="1" height="1" fill="{bulb_col}"/>')

    parts.append(f'<rect x="0" y="{ph - 8}" width="{pw}" height="1" fill="{sidewalk_top}"/>')
    parts.append(f'<rect x="0" y="{ph - 7}" width="{pw}" height="7" fill="{sidewalk}"/>')
    for rx in range(4, pw, 12):
        parts.append(f'<rect x="{rx}" y="{ph - 3}" width="5" height="1" fill="{road_dash}"/>')

    wy = ph - 14
    parts.append(
        f'<g class="walk1">'
        f'<rect x="0" y="{wy}" width="2" height="2" fill="{w1_head}"/>'
        f'<rect x="0" y="{wy + 2}" width="2" height="3" fill="{w1_body}"/>'
        f'<g class="legA"><rect x="0" y="{wy + 5}" width="1" height="2" fill="{w1_leg}"/><rect x="1" y="{wy + 5}" width="1" height="1" fill="{w1_leg}"/></g>'
        f'<g class="legB"><rect x="0" y="{wy + 5}" width="1" height="1" fill="{w1_leg}"/><rect x="1" y="{wy + 5}" width="1" height="2" fill="{w1_leg}"/></g>'
        f'</g>'
    )
    parts.append(
        f'<g class="walk2">'
        f'<rect x="0" y="{wy}" width="2" height="2" fill="{w2_head}"/>'
        f'<rect x="0" y="{wy + 2}" width="2" height="3" fill="{w2_body}"/>'
        f'<g class="legA"><rect x="0" y="{wy + 5}" width="1" height="2" fill="{w2_leg}"/><rect x="1" y="{wy + 5}" width="1" height="1" fill="{w2_leg}"/></g>'
        f'<g class="legB"><rect x="0" y="{wy + 5}" width="1" height="1" fill="{w2_leg}"/><rect x="1" y="{wy + 5}" width="1" height="2" fill="{w2_leg}"/></g>'
        f'</g>'
    )

    css = (
        ".st{animation:tw 3.8s ease-in-out infinite}"
        ".beacon{animation:bk 1.8s steps(2,start) infinite}"
        ".wtog{animation:wt 9s ease-in-out infinite}"
        ".c1{animation:cd1 38s linear infinite}"
        ".c2{animation:cd2 52s linear infinite}"
        ".c3{animation:cd3 44s linear infinite}"
        ".walk1{animation:w1 24s linear infinite}"
        ".walk2{animation:w2 31s linear infinite}"
        ".legA{animation:la 0.52s steps(1) infinite}"
        ".legB{animation:lb 0.52s steps(1) infinite}"
        "@keyframes tw{0%,100%{opacity:.22}50%{opacity:.85}}"
        "@keyframes bk{0%,49%{opacity:1}50%,100%{opacity:0}}"
        "@keyframes wt{0%,42%{opacity:1}48%,88%{opacity:0}94%,100%{opacity:1}}"
        "@keyframes cd1{from{transform:translateX(-22px)}to{transform:translateX(218px)}}"
        "@keyframes cd2{from{transform:translateX(80px)}50%{transform:translateX(218px)}50.01%{transform:translateX(-26px)}to{transform:translateX(80px)}}"
        "@keyframes cd3{from{transform:translateX(155px)}25%{transform:translateX(218px)}25.01%{transform:translateX(-20px)}to{transform:translateX(155px)}}"
        "@keyframes w1{from{transform:translateX(-8px)}to{transform:translateX(216px)}}"
        "@keyframes w2{from{transform:translateX(216px)}to{transform:translateX(-8px)}}"
        "@keyframes la{0%,49%{opacity:1}50%,100%{opacity:0}}"
        "@keyframes lb{0%,49%{opacity:0}50%,100%{opacity:1}}"
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="216" '
        f'viewBox="0 0 {pw} {ph}" shape-rendering="crispEdges" fill="none">\n'
        f'<style>{css}</style>\n'
        + "".join(parts)
        + "\n</svg>\n"
    )


def main():
    out_dir = os.environ.get("OUT_DIR", "assets")
    os.makedirs(out_dir, exist_ok=True)

    username = os.environ.get("USERNAME", "Larom4ik")
    token = os.environ.get("GITHUB_TOKEN", "")

    grid = None
    if token:
        try:
            grid = fetch_contributions(username, token)
        except Exception as exc:
            print(f"GraphQL fetch failed, using fallback: {exc}")
    if grid is None:
        grid = build_fallback_grid()

    frames = simulate_honest_wave(grid)

    with open(os.path.join(out_dir, "life-dark.svg"), "w", encoding="utf-8") as f:
        f.write(render_life_svg(frames, DARK_AMBER))
    with open(os.path.join(out_dir, "life-light.svg"), "w", encoding="utf-8") as f:
        f.write(render_life_svg(frames, LIGHT_AMBER))
    with open(os.path.join(out_dir, "street-dark.svg"), "w", encoding="utf-8") as f:
        f.write(render_street_svg(dark=True))
    with open(os.path.join(out_dir, "street-light.svg"), "w", encoding="utf-8") as f:
        f.write(render_street_svg(dark=False))

    print("Generated 4 SVGs in", out_dir)


if __name__ == "__main__":
    main()
