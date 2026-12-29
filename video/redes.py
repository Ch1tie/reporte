"""Clips verticales 9:16 para redes sociales (Café Co-Work Oruro).

Cada parte: gancho (frase clave de esa parte) -> la parte desde su inicio -> llamada al canal de YouTube.
Imágenes cada 3-4 s, subtítulos palabra por palabra, marca del café y dirección.

Uso:
    python video/redes.py --video ORIGINAL.mov --musica1 TERRAN.mp3 --musica2 TERRAN2.mp3 --trabajo /tmp/redes --salida-dir .
"""
import argparse
import html
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(D)
sys.path.insert(0, D)
from diapositivas import renderizar  # noqa: E402
from montar_video import (DETALLE, ESPECIALES, FPS, ORIG_T, RECORTES, clip,  # noqa: E402
                          duracion, recortar, sh)
from tiempos import calcular  # noqa: E402
import diapositivas  # noqa: E402
import tactico  # noqa: E402
import importlib  # noqa: E402

MAX_IMG = 4.0  # segundos máximos por imagen

MARCA = "CAFÉ CO-WORK ORURO"
DIRECCION = "Calle Pagador entre Bolívar y Sucre · acera oeste, planta alta · Oruro"
CANAL = "@cafe-co-work-oruro"

PARTES_STARCRAFT = [
    {"n": 1, "titulo": "El juego como simulador de negocios", "desde": None, "hasta": "Ahora, fíjense en esto",
     "gancho": ("¿de verdad un videojuego", "gran empresa?"),
     "texto_gancho": "¿Un videojuego puede enseñarte a dirigir una **empresa**?", "sticker": ("🎮💼", "¿JUEGO = EMPRESA?"), "musica": ("m1", 0)},
    {"n": 2, "titulo": "Expansión, rush y talento", "desde": "Ahora, fíjense en esto", "hasta": "Quinta parada",
     "gancho": ("Es un escenario de todo o nada.", "muchísima recompensa."),
     "texto_gancho": "Todo o nada: el **rush** de las startups", "sticker": ("🎰🔥", "¡TODO O NADA!"), "musica": ("m2", 0)},
    {"n": 3, "titulo": "Velocidad, eficiencia y metajuego", "desde": "Quinta parada", "hasta": None,
     "gancho": ("a lo mejor solo están", "en nivel fácil."),
     "texto_gancho": "¿Tu empresa juega en nivel **fácil**?", "sticker": ("🤖🟢", "NIVEL: FÁCIL"), "musica": ("m1", 95)},
]

PARTES_ROLES = [
    {"n": 1, "titulo": "Los roles en Counter-Strike", "desde": "Y ahí aparecen los roles.", "hasta": "Y fíjate, en Dota dos",
     "gancho": ("Nadie hace todo.", "toda la jugada."),
     "texto_gancho": "En un equipo, nadie gana **solo**", "sticker": ("🎯💣", "¿QUÉ ROL JUEGAS?"), "musica": ("m1", 0)},
    {"n": 2, "titulo": "Los cuatro temperamentos", "desde": "Ahora, ¿por qué tú eliges", "hasta": "Y lo más loco es esto",
     "gancho": ("Lo que eres en la partida", "lo que eres en la vida."),
     "texto_gancho": "Tu rol en el juego revela tu **carácter**", "sticker": ("🔥💧", "¿CUÁL ERES?"), "musica": ("m2", 0)},
    {"n": 3, "titulo": "Pedro y Tomás en el equipo de Jesús", "desde": "Pedro era el sanguíneo", "hasta": "Andrés era el flemático",
     "gancho": ("Y fue el que negó", "tres veces."),
     "texto_gancho": "Negó a Jesús… y siguió en el **equipo**", "sticker": ("🎣✝️", "ENTRY FRAGGER"), "musica": ("m1", 60)},
    {"n": 4, "titulo": "David, Jonatán y Nehemías", "desde": "Pero no son solo los apóstoles.", "hasta": "Y hay más.",
     "gancho": ("Un muchacho con una honda", "Un solo tiro."),
     "texto_gancho": "El **AWPer** de la Biblia", "sticker": ("🪨🎯", "UN SOLO TIRO"), "musica": ("m2", 60)},
    {"n": 5, "titulo": "Toxicidad y tilt", "desde": "Y ahora, hablemos claro.", "hasta": "Entonces, te dejo un reto",
     "gancho": ("No puedes alabar a Dios", "partida del sábado."),
     "texto_gancho": "¿Alabas el domingo e **insultas** el sábado?", "sticker": ("💬😡", "CHAT TÓXICO"), "musica": ("m1", 120)},
]

PROYECTOS = {
    "starcraft": {"narracion": "starcraft_latino_v2.mp3", "cta": "cta_redes.mp3", "alineacion": "alineacion_redes.json",
                  "tomas": "tomas", "titulo": "StarCraft y Empresa", "partes": PARTES_STARCRAFT,
                  "salida": "Cowork_Oruro_StarCraft_Parte{n}.mp4", "final": "¿Quieres el análisis <mark>completo</mark>?"},
    "roles": {"narracion": "roles_biblia_marto.mp3", "cta": "cta_roles.mp3", "alineacion": "alineacion_roles.json",
              "tomas": "tomas_roles", "titulo": "Tu rol en el equipo", "partes": PARTES_ROLES,
              "salida": "Tu_rol_en_el_equipo_Parte{n}.mp4", "final": "¿Quieres ver el video <mark>completo</mark>?"},
}
CFG = {}

VARIANTES = {
    "big": [(0.5, 0.5, 1.0), (0.5, 0.5, 1.25), (0.5, 0.36, 1.6)],
    "duo": [(0.5, 0.5, 1.0), (0.27, 0.55, 1.6), (0.73, 0.55, 1.6)],
}


# ---------------------------------------------------------------- palabras
def palabras():
    w = json.load(open(CFG["alineacion"]))["words"]
    texto, out = "", []
    for x in w:
        if x["text"].strip():
            out.append({"c": len(texto), "t": x["text"].strip(), "s": x["start"], "e": x["end"]})
        texto += x["text"]
    return texto, out


def idx_frase(texto, ws, frase, desde=0):
    i = texto.find(frase, desde)
    if i < 0:
        raise SystemExit(f"No encontré: {frase!r}")
    for k, x in enumerate(ws):
        if x["c"] + len(x["t"]) > i:
            return k, i
    raise SystemExit(frase)


# ---------------------------------------------------------------- pista de imágenes
def pista_imagenes(a, T, total):
    for sub in ("orig", "gen", "img", "clips"):
        os.makedirs(os.path.join(T, sub), exist_ok=True)
    for k, t in (ORIG_T.items() if a.video else []):
        sh(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", a.video, "-frames:v", "1",
            os.path.join(T, "orig", k + ".png")])
    TOMAS = CFG["TOMAS"]
    gen = [(f"g{i:03d}", {**s, "_id": f"g{i:03d}"}) for i, (_, s) in enumerate(TOMAS) if s["t"] not in ("orig", "anim")]
    renderizar(gen, os.path.join(T, "gen"))

    tomas, fusion = calcular(total, CFG["alineacion"], TOMAS), []
    for i, t in enumerate(tomas):
        if fusion and t[1] - t[0] < 1.6:
            j, s0, _, sp, an = fusion[-1]
            fusion[-1] = (j, s0, t[1], sp, an)
        else:
            fusion.append((i,) + tuple(t))

    plan = []
    for i, s, e, spec, _ in fusion:
        if spec["t"] == "anim":
            plan.append((s, e, {**spec, "pie": diapositivas.PIE}, None))
            continue
        if spec["t"] == "orig":
            base = os.path.join(T, "orig", spec["src"] + ".png")
            rec = spec.get("crop")
            reg = ESPECIALES.get((spec["src"], rec), RECORTES.get(rec)) if rec else (0.5, 0.5, 1.0)
            vars_ = [reg, (reg[0], reg[1], reg[2] * 1.15), (reg[0], max(0.3, reg[1] - 0.1), reg[2] * 1.3)]
        else:
            base = os.path.join(T, "gen", f"g{i:03d}.png")
            vars_ = VARIANTES.get(spec["t"], [(0.5, 0.5, 1.0), DETALLE.get(spec["t"], (0.5, 0.5, 1.18)), (0.5, 0.45, 1.3)])
        n = max(1, math.ceil((e - s) / MAX_IMG - 0.05))
        n = min(n, 3)
        for k in range(n):
            plan.append((s + (e - s) * k / n, s + (e - s) * (k + 1) / n, base, vars_[k % len(vars_)]))

    def hacer(k):
        s, e, base, reg = plan[k]
        n, dst = round(e * FPS) - round(s * FPS), os.path.join(T, "clips", f"{k:03d}.mp4")
        if isinstance(base, dict):
            return tactico.render(base, n, dst)
        img = os.path.join(T, "img", f"{k:03d}.png")
        recortar(base, img, *reg)
        clip(img, n, k, dst)

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        list(ex.map(hacer, range(len(plan))))
    lista = os.path.join(T, "clips.txt")
    with open(lista, "w") as f:
        f.writelines(f"file '{os.path.join(T, 'clips', f'{k:03d}.mp4')}'\n" for k in range(len(plan)))
    pista = os.path.join(T, "pista.mp4")
    sh(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", pista])
    dur = [e - s for s, e, _, _ in plan]
    print(f"Pista de imágenes: {len(plan)} imágenes, promedio {sum(dur) / len(dur):.1f} s")
    return pista


# ---------------------------------------------------------------- gráficos 1080x1920
CSS = """*{margin:0;padding:0;box-sizing:border-box}body{width:1080px;height:1920px;font-family:Inter,sans-serif;background:transparent;position:relative;overflow:hidden}
mark{background:linear-gradient(transparent 10%,#ffd23f 10%,#ffd23f 92%,transparent 92%);color:inherit;padding:0 .08em}
.emo{font-family:'Noto Color Emoji'}
.pill{position:absolute;left:50%;transform:translateX(-50%);background:#2b1d16;color:#f6efe6;border:3px solid #f6efe6;border-radius:999px;font-weight:800;letter-spacing:.12em;white-space:nowrap}
"""


def md(t):
    import re
    return re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", html.escape(t))


def pagina(cuerpo):
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{cuerpo}</body></html>'


def graficos(p, T):
    n = p["n"]
    marco = f'''
      <div class="pill" style="top:120px;font-size:30px;padding:14px 34px"><span class="emo">☕</span> {MARCA}</div>
      <div style="position:absolute;top:225px;left:0;right:0;text-align:center;color:#fff;font-size:74px;font-weight:800;letter-spacing:-.02em;text-shadow:0 4px 18px rgba(0,0,0,.6)">{html.escape(CFG["titulo"])}</div>
      <div style="position:absolute;top:330px;left:50%;transform:translateX(-50%);background:#ffd23f;color:#1d1d1f;font-size:30px;font-weight:800;padding:10px 26px;border-radius:14px;white-space:nowrap">PARTE {n} DE {len(CFG["partes"])} · {html.escape(p["titulo"])}</div>
      <div style="position:absolute;top:464px;left:-6px;width:1092px;height:620px;border:6px solid #f6efe6;box-shadow:0 14px 0 #f39cf0"></div>
      <div style="position:absolute;top:1452px;left:60px;right:60px;background:rgba(43,29,22,.88);border:3px solid #f6efe6;border-radius:28px;padding:22px 30px;color:#f6efe6">
        <div style="font-size:30px;font-weight:700;line-height:1.3"><span class="emo">📍</span> {html.escape(DIRECCION)}</div>
        <div style="font-size:30px;font-weight:600;margin-top:12px;color:#ffd23f"><span class="emo">▶️</span> Video completo en YouTube: {CANAL}</div>
      </div>'''
    gancho = f'''
      <div style="position:absolute;top:205px;left:50px;right:50px;height:225px;background:#ffd23f;border:5px solid #1d1d1f;border-radius:30px;box-shadow:12px 12px 0 #f39cf0;display:flex;align-items:center;justify-content:center;padding:0 40px">
        <div style="font-size:{64 if len(p["texto_gancho"]) < 44 else 54}px;font-weight:900;line-height:1.1;text-align:center;color:#1d1d1f;letter-spacing:-.02em">{md(p["texto_gancho"]).replace("<mark>", '<span style="color:#c4127f">').replace("</mark>", "</span>")}</div>
      </div>'''
    sigue = (f'<div style="margin-top:70px;font-size:44px;font-weight:800;color:#1d1d1f;background:#f39cf0;border:4px solid #1d1d1f;border-radius:20px;padding:18px 34px">Sigue con la Parte {n + 1} <span class="emo">👉</span></div>'
             if n < len(CFG["partes"]) else '<div style="margin-top:70px;font-size:44px;font-weight:800;color:#1d1d1f">¡Gracias por ver la serie! <span class="emo">🙌</span></div>')
    final = f'''<div style="position:absolute;inset:0;background:#f6efe6;background-image:linear-gradient(#e7dfd3 1px,transparent 1px),linear-gradient(90deg,#e7dfd3 1px,transparent 1px);background-size:40px 40px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:0 70px;text-align:center">
        <div class="emo" style="font-size:150px">🎬</div>
        <div style="font-size:70px;font-weight:900;line-height:1.1;margin-top:30px;color:#1d1d1f;letter-spacing:-.02em">{CFG["final"]}</div>
        <div style="font-size:42px;font-weight:600;margin-top:34px;color:#333">Mira el video completo en nuestro canal de YouTube</div>
        <div style="margin-top:50px;background:#2b1d16;color:#fff;border-radius:26px;padding:26px 44px;font-size:52px;font-weight:800;box-shadow:12px 12px 0 #f39cf0"><span class="emo">▶️</span> {CANAL}</div>
        <div style="margin-top:70px;font-size:40px;font-weight:800;letter-spacing:.1em;color:#2b1d16"><span class="emo">☕</span> {MARCA}</div>
        <div style="margin-top:16px;font-size:32px;font-weight:600;color:#444;line-height:1.35"><span class="emo">📍</span> {html.escape(DIRECCION)}</div>
        {sigue}
      </div>'''
    emo, etiqueta = p["sticker"]
    sticker = f'''<div style="position:absolute;left:50%;top:774px;transform:translate(-50%,-50%) rotate(-5deg);background:#fff;border:6px solid #1d1d1f;border-radius:36px;box-shadow:16px 16px 0 #f39cf0;padding:26px 54px 30px;text-align:center">
        <div class="emo" style="font-size:180px;line-height:1;white-space:nowrap">{html.escape(emo)}</div>
        <div style="margin-top:14px;font-size:60px;font-weight:900;letter-spacing:.02em;color:#fff;background:#e0245e;border-radius:16px;padding:8px 26px;white-space:nowrap">{html.escape(etiqueta)}</div>
      </div>'''
    trabajos = []
    for nombre, cuerpo in (("marco", marco), ("gancho", gancho), ("final", final), ("sticker", sticker)):
        h = os.path.join(T, f"p{n}_{nombre}.html")
        open(h, "w", encoding="utf-8").write(pagina(cuerpo))
        trabajos.append([h, os.path.join(T, f"p{n}_{nombre}.png")])
    lista = os.path.join(T, f"p{n}_graficos.json")
    json.dump(trabajos, open(lista, "w"))
    sh(["node", os.path.join(D, "capturar_vertical.js"), lista])
    return [t[1] for t in trabajos]


# ---------------------------------------------------------------- subtítulos ASS
def ass_tiempo(t):
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def bloques(ws):
    out, cur = [], []
    for w in ws:
        cur.append(w)
        txt = " ".join(x["t"] for x in cur)
        if len(cur) >= 3 or len(txt) > 16 or w["t"][-1] in ".?!,:…":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def subtitulos(segmentos, ruta):
    """segmentos: lista de (palabras, desplazamiento) — palabras con tiempos originales."""
    cab = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Inter,78,&H00FFFFFF,&H00FFFFFF,&H00161D2B,&H96000000,-1,0,0,0,100,100,0,0,1,7,3,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    for ws, off in segmentos:
        bl = bloques(ws)
        for b, blo in enumerate(bl):
            sig = bl[b + 1][0]["s"] if b + 1 < len(bl) else blo[-1]["e"] + 0.4
            fin_blo = min(sig, blo[-1]["e"] + 0.6)
            for k, w in enumerate(blo):
                ini = w["s"]
                fin = blo[k + 1]["s"] if k + 1 < len(blo) else fin_blo
                partes = []
                for j, x in enumerate(blo):
                    t = x["t"].replace("{", "").replace("}", "")
                    partes.append("{\\c&H003FD2FF&\\fscx108\\fscy108}" + t + "{\\c&H00FFFFFF&\\fscx100\\fscy100}" if j == k else t)
                largo = sum(len(x["t"]) + 1 for x in blo)
                if largo > 19 and len(blo) > 1:
                    # salto de línea en el punto más equilibrado
                    acum, corte, mejor = 0, 1, 1e9
                    for j in range(1, len(blo)):
                        acum += len(blo[j - 1]["t"]) + 1
                        if abs(largo / 2 - acum) < mejor:
                            mejor, corte = abs(largo / 2 - acum), j
                    texto_ev = " ".join(partes[:corte]) + "\\N" + " ".join(partes[corte:])
                else:
                    texto_ev = " ".join(partes)
                ev.append(f"Dialogue: 0,{ass_tiempo(ini + off)},{ass_tiempo(fin + off)},Sub,,0,0,0,,{{\\pos(540,1268)}}{texto_ev}")
    open(ruta, "w", encoding="utf-8").write(cab + "\n".join(ev) + "\n")


# ---------------------------------------------------------------- partes
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--video", default=None)
    p.add_argument("--proyecto", default="starcraft", choices=list(PROYECTOS))
    p.add_argument("--musica1", required=True)
    p.add_argument("--musica2", required=True)
    p.add_argument("--trabajo", required=True)
    p.add_argument("--salida-dir", default=R)
    p.add_argument("--partes", type=int, nargs="*", help="solo estas partes (1 2 3)")
    a = p.parse_args()
    global NARRACION, CTA, PARTES
    c = PROYECTOS[a.proyecto]
    CFG.update(c, alineacion=os.path.join(D, c["alineacion"]), TOMAS=importlib.import_module(c["tomas"]).TOMAS)
    NARRACION, CTA, PARTES = os.path.join(R, "audio", c["narracion"]), os.path.join(R, "audio", c["cta"]), c["partes"]
    if a.proyecto != "starcraft":
        diapositivas.ILUS = os.path.join(D, "ilustraciones_" + c["tomas"])
        diapositivas.PIE = c["titulo"] + " · Café Co-Work Oruro"
    T = a.trabajo
    os.makedirs(T, exist_ok=True)

    total = duracion(NARRACION) + 0.5
    pista = os.path.join(T, "pista.mp4")
    if not os.path.exists(pista):
        pista = pista_imagenes(a, T, total)
    texto, ws = palabras()
    cta = duracion(CTA)
    musicas = {"m1": a.musica1, "m2": a.musica2}
    GAP, PRE_CTA, HOLD = 0.3, 0.35, 1.6

    for P in PARTES:
        n = P["n"]
        if a.partes and n not in a.partes:
            continue
        k0 = idx_frase(texto, ws, P["desde"])[0] if P["desde"] else 0
        k1 = idx_frase(texto, ws, P["hasta"])[0] if P["hasta"] else len(ws)
        b0 = max(0.0, ws[k0]["s"] - 0.12) if k0 else 0.0
        b1 = ws[k1 - 1]["e"] + 0.3
        g0i, gi = idx_frase(texto, ws, P["gancho"][0])
        # último índice de la frase final del gancho
        fin_txt = texto.find(P["gancho"][1], gi) + len(P["gancho"][1])
        g1i = max(k for k, x in enumerate(ws) if x["c"] < fin_txt)
        h0, h1 = ws[g0i]["s"] - 0.06, ws[g1i]["e"] + 0.12
        dh = h1 - h0 + GAP
        dbody = b1 - b0
        t_cta = dh + dbody
        dur = t_cta + PRE_CTA + cta + HOLD

        # Video: gancho + cuerpo + relleno para la tarjeta final
        sv = os.path.join(T, f"p{n}_pista.mp4")
        sh(["ffmpeg", "-v", "error", "-y",
            "-ss", f"{h0:.3f}", "-t", f"{dh:.3f}", "-i", pista,
            "-ss", f"{b0:.3f}", "-t", f"{dbody:.3f}", "-i", pista,
            "-ss", "0", "-t", f"{dur - t_cta:.3f}", "-i", pista,
            "-filter_complex", "[0:v]setpts=PTS-STARTPTS[g];[1:v]setpts=PTS-STARTPTS[b];[2:v]setpts=PTS-STARTPTS[c];[g][b][c]concat=n=3:v=1:a=0[v]",
            "-map", "[v]", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", sv])

        # Audio: gancho + silencio + cuerpo + silencio + CTA, con cadena podcast suave y música
        mus, off = P["musica"]
        fa = (f"[0:a]atrim=start={h0:.3f}:end={h1:.3f},asetpts=PTS-STARTPTS,apad=pad_dur={GAP}[ga];"
              f"[0:a]atrim=start={b0:.3f}:end={b1:.3f},asetpts=PTS-STARTPTS,apad=pad_dur={PRE_CTA}[ba];"
              f"[1:a]asetpts=PTS-STARTPTS,apad=pad_dur={HOLD}[ca];"
              "[ga][ba][ca]concat=n=3:v=0:a=1,aresample=44100,aformat=channel_layouts=stereo,"
              "highpass=f=70,bass=g=1.5:f=120:w=0.8,deesser=i=0.3,"
              "acompressor=threshold=0.1:ratio=2.5:attack=10:release=200:makeup=1.5,"
              f"loudnorm=I=-14:TP=-1.5:LRA=7,atrim=0:{dur:.3f},asplit=2[voz][sc];"
              f"[2:a]atrim=start={off}:duration={dur:.3f},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,"
              f"loudnorm=I=-22:TP=-3,volume=0.6,afade=t=in:d=1,afade=t=out:st={dur - 2.5:.3f}:d=2.5[mus];"
              "[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=500[duck];"
              f"[voz][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        sa = os.path.join(T, f"p{n}_audio.m4a")
        sh(["ffmpeg", "-v", "error", "-y", "-i", NARRACION, "-i", CTA, "-stream_loop", "-1", "-i", musicas[mus],
            "-filter_complex", fa, "-map", "[a]", "-c:a", "aac", "-b:a", "192k", sa])

        # Subtítulos y gráficos
        ruta_ass = os.path.join(T, f"p{n}.ass")
        subtitulos([(ws[g0i:g1i + 1], -h0), (ws[k0:k1], dh - b0)], ruta_ass)
        marco, gancho, final, sticker = graficos(P, T)

        salida = os.path.join(a.salida_dir, CFG["salida"].format(n=n))
        # Gancho visual: blanco y negro + destello blanco + acercamiento con sacudida,
        # el cuadro del gancho cae desde arriba y un sticker a color entra rebotando.
        fv = (f"[0:v]hue=s=0:enable='lt(t,{dh:.3f})',split=3[x][y][z];"
              "[x]scale=-2:480,crop=270:480,gblur=sigma=14,scale=1080:1920,eq=brightness=-0.32:saturation=0.7[bg];"
              "[y]scale=1080:608:flags=lanczos[fg];"
              "[z]scale=1242:700:flags=lanczos,crop=1080:608:"
              "x='(iw-ow)/2+14*sin(t*50)*lt(t,0.8)':y='(ih-oh)/2+10*cos(t*43)*lt(t,0.8)'[fz];"
              f"[bg][fg]overlay=0:470[v0];[v0][fz]overlay=0:470:enable='lt(t,{dh:.3f})'[v1];"
              "[v1][1:v]overlay=0:0[v2];"
              f"[v2][2:v]overlay=x=0:y='min(0,-470+470*t/0.3)':enable='lt(t,{dh:.3f})'[v3];"
              f"[v3][5:v]overlay=x=0:y='if(lt(t,0.45),1900,max(-25*sin((t-0.67)*14)*lt(t,1.0),260*(1-(t-0.45)/0.22)))':enable='between(t,0.45,{dh:.3f})'[v3b];"
              f"[v3b][3:v]overlay=0:0:enable='gte(t,{t_cta:.3f})'[v4];"
              f"[v4]subtitles='{ruta_ass}',fade=t=in:st=0:d=0.35:color=white,format=yuv420p[v]")
        sh(["ffmpeg", "-v", "error", "-y", "-i", sv, "-i", marco, "-i", gancho, "-i", final, "-i", sa, "-i", sticker,
            "-filter_complex", fv, "-map", "[v]", "-map", "4:a", "-c:v", "libx264", "-preset", "medium",
            "-crf", "21", "-r", str(FPS), "-c:a", "copy", "-shortest", "-movflags", "+faststart", salida])
        print(f"Parte {n}: {salida} ({duracion(salida):.1f} s; gancho {dh:.1f} s)")


if __name__ == "__main__":
    main()
