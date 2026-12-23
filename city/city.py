"""Desenha o ano de contribuições do GitHub como uma cidade em SVG. Só biblioteca padrão."""
import base64, json, math, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = "GustavoQ-Mateus"
HERE = Path(__file__).parent
MONTHS = "jan fev mar abr mai jun jul ago set out nov dez".split()
LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
THEMES = {
    "dark": dict(ink="#f0f6fc", mut="#9aa4b0", ac="#3ecf8e", glow="#62e6ac", core="#eafff5", lv=["#1b222b", "#0e5a3c", "#15875a", "#24b47a", "#62e6ac"]),
    "light": dict(ink="#12171d", mut="#57606a", ac="#0b7a50", glow="#1d9d69", core="#ffffff", lv=["#e6eaee", "#a6e3c6", "#55c795", "#1d9d69", "#0b6b46"]),
}
QUERY = """query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b){
contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount contributionLevel}}}}}}"""


def fetch(year):
    body = {"query": QUERY, "variables": {"u": USER, "a": f"{year}-01-01T00:00:00Z", "b": f"{year}-12-31T23:59:59Z"}}
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps(body).encode(), {
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "contribution-city"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        sys.exit(f"GraphQL: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def shade(color, f):
    return "#" + "".join(f"{int(int(color[i:i + 2], 16) * f):02x}" for i in (1, 3, 5))


def text(x, y, s, cls, size, fill):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}">{s}</text>'


def skyline(c, weeks, width, base, peak, label):
    dx = (width - 4) / (max(i + d["weekday"] * .42 for i, w in enumerate(weeks) for d in w) + 1.14)
    side, up, front = dx * .42, dx * .44, dx * .8
    sx, sy = side * .8, up * .8
    scale = peak / math.sqrt(max(30, max(d["contributionCount"] for w in weeks for d in w)))
    out, labels, lights, seen = "", "", "", set()
    strongest = sorted((d["contributionCount"] for w in weeks for d in w), reverse=True)[:12]
    for i, week in enumerate(weeks):
        g = ""
        for d in sorted(week, key=lambda d: -d["weekday"]):
            n = d["contributionCount"]
            h = math.sqrt(n) * scale + 2 if n else 0
            col = c["lv"][LEVEL[d["contributionLevel"]]]
            x, y = 2 + i * dx + d["weekday"] * side, base - d["weekday"] * up
            if h:
                g += f'<path d="M{x:.1f} {y:.1f}v{-h:.1f}h{front:.1f}v{h:.1f}z" fill="{shade(col, .78)}"/>'
                g += f'<path d="M{x + front:.1f} {y:.1f}v{-h:.1f}l{sx:.1f} {-sy:.1f}v{h:.1f}z" fill="{shade(col, .55)}"/>'
            if n and n >= strongest[-1]:
                cx, cy = x + (front + sx) / 2, y - h - sy / 2
                lights += f'<g class="l" style="animation-delay:{1 + len(lights) % 7 * .37:.2f}s" fill="{c["glow"]}"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{front * .95:.1f}" opacity=".16"/><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{front * .5:.1f}" opacity=".35"/><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(1.3, front * .17):.1f}" fill="{c["core"]}"/></g>'
            g += f'<path d="M{x:.1f} {y - h:.1f}h{front:.1f}l{sx:.1f} {-sy:.1f}h{-front:.1f}z" fill="{col}"/>'
        month, day = week[0]["date"][5:7], week[0]["date"][8:]
        if month not in seen and (i == 0 or day <= "07"):
            seen.add(month)
            labels += text(f"{2 + i * dx:.0f}", base + label + 5, MONTHS[int(month) - 1], "T", label, c["mut"])
        out += f'<g class="s" style="animation-delay:{i * .018:.2f}s">{g}</g>'
    return out + lights + labels


def main(out):
    now = datetime.now(timezone(timedelta(hours=-3)))
    year = now.year - 1 if now.month == 1 else now.year  # em janeiro mostra o ano que fechou
    cal = fetch(year)
    weeks = [w["contributionDays"] for w in cal["weeks"] if w["contributionDays"]]
    total = f'{cal["totalContributions"]:,}'.replace(",", ".")
    fonts = "".join(f"@font-face{{font-family:{k};src:url(data:font/woff2;base64,{base64.b64encode((HERE / f'{k}.woff2').read_bytes()).decode()})}}.{k}{{font-family:{k},Arial,sans-serif}}" for k in "DT")
    css = fonts + ".s{transform-box:fill-box;transform-origin:50% 100%;animation:r .9s cubic-bezier(.2,.8,.2,1) backwards}@keyframes r{from{transform:scaleY(0)}}.l{animation:b 2.8s ease-in-out infinite backwards}@keyframes b{0%,100%{opacity:.25}50%{opacity:1}}@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
    out.mkdir(parents=True, exist_ok=True)
    for theme, c in THEMES.items():
        count = lambda y, a, b: f'<text x="2" y="{y}" fill="{c["ink"]}"><tspan class="D" font-size="{a}" fill="{c["ac"]}">{total}</tspan><tspan class="T" font-size="{b}" dx="6">contribuições em {year}</tspan></text>'
        wide = text(2, 19, "Gustavo Queiroz Mateus", "D", 19, c["ink"]) + text(2, 39, "Desenvolvedor full stack. Python, C# e TypeScript, com AWS e agentes de IA", "T", 13.5, c["mut"])
        wide += count(66, 17, 13.5) + skyline(c, weeks, 842, 168, 104, 12)
        slim = text(2, 23, "Gustavo Queiroz Mateus", "D", 23, c["ink"]) + text(2, 47, "Desenvolvedor full stack", "T", 17, c["ink"]) + text(2, 69, "Python, C# e TypeScript, com AWS e IA", "T", 16.5, c["mut"])
        slim += count(102, 22, 16.5) + skyline(c, weeks, 420, 212, 88, 14)
        for name, w, h, body in (("city", 842, 188, wide), ("city-mobile", 420, 234, slim)):
            (out / f"{name}-{theme}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Gustavo Queiroz Mateus, desenvolvedor full stack. {total} contribuições em {year}"><style>{css}</style>{body}</svg>', encoding="utf-8", newline="\n")
    print(year, total, len(weeks), "semanas")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
