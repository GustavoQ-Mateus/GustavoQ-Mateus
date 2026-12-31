"""Desenha o ano de contribuições do GitHub como uma cidade em SVG. Só biblioteca padrão."""
import base64, json, math, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = "GustavoQ-Mateus"
HERE = Path(__file__).parent
MONTHS = "jan fev mar abr mai jun jul ago set out nov dez".split()
LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
THEMES = {
    "dark": dict(ink="#f0f6fc", mut="#9aa4b0", ac="#3ecf8e", glow="#62e6ac", core="#eafff5", sq="#a371f7", deep="#04150f", deepsq="#150a2e", win="#ffe9a8", lv=["#1b222b", "#0e5a3c", "#15875a", "#24b47a", "#62e6ac"]),
    "light": dict(ink="#12171d", mut="#57606a", ac="#0b7a50", glow="#1d9d69", core="#ffffff", sq="#8f63e8", deep="#0a4a35", deepsq="#2f1465", win="#ffffff", lv=["#e6eaee", "#a6e3c6", "#55c795", "#1d9d69", "#0b6b46"]),
}
QUERY = """query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b){
contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount contributionLevel}}}}}}"""


PRS = """query($q:String!,$c:String){search(query:$q,type:ISSUE,first:25,after:$c){issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{
id mergeCommit{parents(first:2){totalCount nodes{messageHeadline}}} commits(first:100){pageInfo{hasNextPage endCursor} nodes{...C}}}}}}"""
MORE = "query($id:ID!,$c:String){node(id:$id){... on PullRequest{commits(first:100,after:$c){pageInfo{hasNextPage endCursor} nodes{...C}}}}}"
COMMIT = " fragment C on PullRequestCommit{commit{oid authoredDate messageHeadline author{user{login}}}}"
LOCAL = timezone(timedelta(hours=-3))


def ask(query, **variables):
    body = {"query": query, "variables": variables}
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps(body).encode(), {
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "contribution-city"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        sys.exit(f"GraphQL: {data['errors']}")
    return data["data"]


def fetch(year):
    data = ask(QUERY, u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
    return data["user"]["contributionsCollection"]["contributionCalendar"]


def fetch_squashed(year):
    """Commits do autor que sumiram dentro de um squash, por dia em que foram feitos."""
    days, seen = {}, set()
    for month in range(1, 13):  # a busca devolve no máximo 1000 resultados, por isso vai mês a mês
        last = (datetime(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)).day
        cursor, q = None, f"is:pr is:merged is:public author:{USER} merged:{year}-{month:02d}-01..{year}-{month:02d}-{last}"
        while True:
            page = ask(PRS + COMMIT, q=q, c=cursor)["search"]
            for pr in page["nodes"]:
                part, commits = pr["commits"], list(pr["commits"]["nodes"])
                while part["pageInfo"]["hasNextPage"]:
                    part = ask(MORE + COMMIT, id=pr["id"], c=part["pageInfo"]["endCursor"])["node"]["commits"]
                    commits += part["nodes"]
                commits = [n["commit"] for n in commits]
                merge = pr["mergeCommit"]
                if not merge or merge["parents"]["totalCount"] != 1 or len(commits) < 2:
                    continue
                if merge["parents"]["nodes"][0]["messageHeadline"] == commits[-2]["messageHeadline"]:
                    continue  # rebase mantém os commits, nada ficou escondido
                for k in commits[:-1]:  # o último fica de fora porque o commit do squash já conta
                    day = datetime.fromisoformat(k["authoredDate"].replace("Z", "+00:00")).astimezone(LOCAL).date().isoformat()
                    if k["oid"] in seen or day[:4] != str(year) or ((k["author"]["user"] or {}).get("login") != USER):
                        continue
                    seen.add(k["oid"])
                    days[day] = days.get(day, 0) + 1
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
    return days


def mix(color, other, f):
    return "#" + "".join(f"{int(int(color[i:i + 2], 16) * (1 - f) + int(other[i:i + 2], 16) * f):02x}" for i in (1, 3, 5))


def block(x, y, h, front, sx, sy, col, deep, win, seed):
    """Um andar do prédio: duas faces, topo e janelas. As janelas são linhas tracejadas, para o SVG ficar leve."""
    g = f'<path d="M{x:.1f} {y:.1f}v{-h:.1f}h{front:.1f}v{h:.1f}z" fill="{mix(col, deep, .22)}"/>'
    g += f'<path d="M{x + front:.1f} {y:.1f}v{-h:.1f}l{sx:.1f} {-sy:.1f}v{h:.1f}z" fill="{mix(col, deep, .58)}"/>'
    g += f'<path d="M{x:.1f} {y - h:.1f}h{front:.1f}l{sx:.1f} {-sy:.1f}h{-front:.1f}z" fill="{mix(col, "#ffffff", .12)}"/>'
    if h > front * .75:
        pane, step = front * .17, front * .36
        for k, at in enumerate((.24, .5, .76)):
            lit = .85 if (seed + k) % 3 == 0 else .38
            top, low = y - h + front * .2, y - front * .16
            g += f'<path d="M{x + front * at:.1f} {top:.1f}V{low:.1f}" stroke="{win}" stroke-width="{pane:.1f}" stroke-dasharray="{pane * 1.15:.1f} {step - pane * .55:.1f}" opacity="{lit}"/>'
    return g


def text(x, y, s, cls, size, fill):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}">{s}</text>'


def skyline(c, weeks, squashed, width, base, peak, label):
    dx = (width - 4) / (max(i + d["weekday"] * .42 for i, w in enumerate(weeks) for d in w) + 1.14)
    side, up, front = dx * .42, dx * .44, dx * .8
    sx, sy = side * .8, up * .8
    scale = peak / math.sqrt(max(30, max(d["contributionCount"] + squashed.get(d["date"], 0) for w in weeks for d in w)))
    out, labels, lights, seen = "", "", "", set()
    strongest = sorted((d["contributionCount"] + squashed.get(d["date"], 0) for w in weeks for d in w), reverse=True)[:12]
    for i, week in enumerate(weeks):
        g = ""
        for d in sorted(week, key=lambda d: -d["weekday"]):
            n = d["contributionCount"]
            h = math.sqrt(n) * scale + 2 if n else 0
            col = c["lv"][LEVEL[d["contributionLevel"]]]
            x, y = 2 + i * dx + d["weekday"] * side, base - d["weekday"] * up
            if h:
                g += block(x, y, h, front, sx, sy, col, c["deep"], c["win"], i + d["weekday"])
            else:
                g += f'<path d="M{x:.1f} {y:.1f}h{front:.1f}l{sx:.1f} {-sy:.1f}h{-front:.1f}z" fill="{col}"/>'
            s = squashed.get(d["date"], 0)
            if s:  # segundo andar, a altura total equivale aos dois somados
                y, h = y - h, max(2, math.sqrt(n + s) * scale + 2 - h)
                g += block(x, y, h, front, sx, sy, c["sq"], c["deepsq"], c["win"], i)
            if n + s and n + s >= strongest[-1]:
                cx, cy, mast = x + (front + sx) / 2, y - h - sy / 2, front * .75
                tip, halo = cy - mast, c["sq"] if s else c["glow"]
                g += f'<path d="M{cx:.1f} {cy:.1f}V{tip:.1f}" stroke="{c["mut"]}" stroke-width="1"/>'
                lights += f'<g class="l" style="animation-delay:{1 + len(lights) % 7 * .37:.2f}s" fill="{halo}"><circle cx="{cx:.1f}" cy="{tip:.1f}" r="{front * .42:.1f}" opacity=".28"/><circle cx="{cx:.1f}" cy="{tip:.1f}" r="{max(1.4, front * .15):.1f}"/></g>'
        month, day = week[0]["date"][5:7], week[0]["date"][8:]
        if month not in seen and (i == 0 or day <= "07"):
            seen.add(month)
            labels += text(f"{2 + i * dx:.0f}", base + label + 5, MONTHS[int(month) - 1], "T", label, c["mut"])
        out += f'<g class="s" style="animation-delay:{i * .018:.2f}s">{g}</g>'
    return out + lights + labels


def main(out):
    now = datetime.now(LOCAL)
    year = now.year - 1 if now.month == 1 else now.year  # em janeiro mostra o ano que fechou
    cal = fetch(year)
    weeks = [w["contributionDays"] for w in cal["weeks"] if w["contributionDays"]]
    squashed = fetch_squashed(year)
    total, hidden, both = (f"{v:,}".replace(",", ".") for v in (cal["totalContributions"], sum(squashed.values()), cal["totalContributions"] + sum(squashed.values())))
    fonts = "".join(f"@font-face{{font-family:{k};src:url(data:font/woff2;base64,{base64.b64encode((HERE / f'{k}.woff2').read_bytes()).decode()})}}.{k}{{font-family:{k},Arial,sans-serif}}" for k in "DT")
    css = fonts + ".s{transform-box:fill-box;transform-origin:50% 100%;animation:r .9s cubic-bezier(.2,.8,.2,1) backwards}@keyframes r{from{transform:scaleY(0)}}.l{animation:b 2.8s ease-in-out infinite backwards}@keyframes b{0%,100%{opacity:.25}50%{opacity:1}}@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
    out.mkdir(parents=True, exist_ok=True)
    for theme, c in THEMES.items():
        def count(y, small, big, gap):
            num = lambda v, fill: f'<tspan class="D" fill="{fill}">{v}</tspan>'
            parts = f'{num(total, c["ac"])} contribuições em {year}  +  {num(hidden, c["sq"])} commits em squash'
            return (f'<text x="2" y="{y}" class="T" font-size="{small}" fill="{c["mut"]}" xml:space="preserve">{parts}</text>'
                    f'<text x="2" y="{y + gap}" fill="{c["ink"]}"><tspan class="D" font-size="{big}">{both}</tspan><tspan class="T" font-size="{big * .8:.1f}" dx="6">contribuições no total</tspan></text>')

        wide = text(2, 19, "Gustavo Queiroz Mateus", "D", 19, c["ink"]) + text(2, 39, "Desenvolvedor full stack. Python, C# e TypeScript, com AWS e agentes de IA", "T", 13.5, c["mut"])
        wide += count(60, 11.5, 17, 22) + skyline(c, weeks, squashed, 842, 180, 104, 12)
        slim = text(2, 23, "Gustavo Queiroz Mateus", "D", 23, c["ink"]) + text(2, 47, "Desenvolvedor full stack", "T", 17, c["ink"]) + text(2, 69, "Python, C# e TypeScript, com AWS e IA", "T", 16.5, c["mut"])
        slim += count(95, 14, 22, 27) + skyline(c, weeks, squashed, 420, 232, 88, 14)
        for name, w, h, body in (("city", 842, 200, wide), ("city-mobile", 420, 254, slim)):
            (out / f"{name}-{theme}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Gustavo Queiroz Mateus, desenvolvedor full stack. {total} contribuições em {year} e {hidden} commits em squash, {both} no total"><style>{css}</style>{body}</svg>', encoding="utf-8", newline="\n")
    print(year, total, hidden, len(weeks), "semanas")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
