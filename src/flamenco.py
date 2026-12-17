import argparse, json, os, random, time, urllib.request
from pathlib import Path

# Grupo joven sevillano de versiones flamencas: boleros y clasicos llevados a rumba/flamenco pop.
# Letras originales inspiradas en el repertorio clasico, sin copiar letras protegidas.
COVERS = [
    ("Corazon Partio, balada de Alejandro Sanz llevada a rumba flamenca intima", "balada pop espanola"),
    ("La Incondicional, balada de Luis Miguel llevada a bolero flamenco", "balada latina"),
    ("Amiga Mia, balada de Alejandro Sanz llevada a tangos suaves", "balada pop espanola"),
    ("Hasta Que Me Olvides, bolero de Luis Miguel llevado a flamenco acustico", "bolero"),
    ("Y Si Fuera Ella, balada de Alejandro Sanz llevada a solea por bulerias suave", "balada pop espanola"),
]
VOICE = "young Andalusian group Azotea, male singers harmonizing, flamenquito party energy with pop-funk smoothness, natural accent"
STYLE = "flamenquito pop fusion, Spanish guitars and palmas like La Cuarta Cuerda, festive rumba like Grupo Salitre, pop funk and R&B touches like Baraka, cajon, upbeat, singalong chorus, group harmonies"
PROMPT = ("Eres el productor de un cantante sevillano intimo que hace versiones flamencas acusticas. "
          "Crea una version en espanol de un {kind}: {theme}. Letra completa en el espiritu de la cancion original, "
          "3 minutos, con [Intro palmas], [Verse 1], [Pre-Chorus], [Chorus pegadizo], [Verse 2], [Chorus], [Puente con palmas], [Final Chorus], [Outro]. "
          "Voz presente casi todo el tiempo, nada de largos instrumentales. Devuelve SOLO JSON con title, lyrics y description.")

def http_json(url, payload, headers):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())

def concept(theme, kind):
    prompt = PROMPT.format(theme=theme, kind=kind)

    akey = os.environ.get("ANTHROPIC_API_KEY", "")
    if akey:
        try:
            out = http_json("https://api.anthropic.com/v1/messages",
                {"model": "claude-sonnet-4-6", "max_tokens": 4000,
                 "messages": [{"role": "user", "content": prompt}]},
                {"x-api-key": akey, "anthropic-version": "2023-06-01"})
            text = out["content"][0]["text"].strip().strip("`")
            if text.startswith("json"):
                text = text[4:]
            return json.loads(text)
        except Exception as e:
            print("Anthropic fallo:", e)
    gkey = os.environ.get("GEMINI_API_KEY", "")
    if gkey:
        out = http_json("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent?key=" + gkey,
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"responseMimeType": "application/json"}}, {})
        return json.loads(out["candidates"][0]["content"]["parts"][0]["text"])
    key = os.environ.get("OPENAI_API_KEY", "")
    if key:
        out = http_json("https://api.openai.com/v1/chat/completions", {
            "model": "gpt-4o-mini", "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}]},
            {"Authorization": "Bearer " + key})
        return json.loads(out["choices"][0]["message"]["content"])
    raise SystemExit("Sin clave de IA valida")

def suno(c, out_path):
    key = os.environ.get("APIPASS_API_KEY") or os.environ.get("APIPASS_KEY", "")
    if not key:
        raise SystemExit("Falta APIPASS_API_KEY")
    headers = {"Authorization": "Bearer " + key, "User-Agent": "Mozilla/5.0"}
    payload = {"model": "suno/generate", "input": {
        "model_version": "V5", "customMode": True, "style": STYLE, "title": c["title"],
        "instrumental": False, "prompt": c["lyrics"] + "\n\n[VOICE STYLE: " + VOICE + "]",
        "weirdnessConstraint": 0.25, "styleWeight": 0.75}}
    resp = http_json("https://api.apipass.dev/api/v1/jobs/createTask", payload, headers)
    task_id = resp.get("data", {}).get("taskId", "")
    print("Task ID:", task_id)
    for _ in range(120):
        time.sleep(5)
        req = urllib.request.Request(
            "https://api.apipass.dev/api/v1/jobs/recordInfo?taskId=" + task_id, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode())
        state = data.get("data", {}).get("state", "")
        print("Estado:", state)
        if state == "success":
            rj = data.get("data", {}).get("resultJson", {})
            url = ""
            for k in ("resultUrls", "data"):
                v = rj.get(k, [])
                if v:
                    url = v[0] if isinstance(v[0], str) else v[0].get("audio_url", "")
                    break
            url = url or rj.get("audio_url", "")
            if not url:
                raise SystemExit("Sin URL de audio")
            with urllib.request.urlopen(url, timeout=120) as r:
                out_path.write_bytes(r.read())
            return
        if state == "fail":
            raise SystemExit("Suno fail")
    raise SystemExit("Timeout Suno")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=5)
    args = ap.parse_args()
    out = Path("output") / "flamenco_sevilla"
    out.mkdir(parents=True, exist_ok=True)
    picks = random.sample(COVERS, min(args.count, len(COVERS)))
    while len(picks) < args.count:
        picks.append(random.choice(COVERS))
    for i, (theme, kind) in enumerate(picks, 1):
        c = concept(theme, kind)
        if isinstance(c.get("lyrics"), dict): c["lyrics"] = "\n".join(str(v) for v in c["lyrics"].values())
        folder = out / ("song_%d" % i)
        folder.mkdir(exist_ok=True)
        (folder / "lyrics.txt").write_text(c.get("lyrics", ""), encoding="utf-8")
        (folder / "metadata.json").write_text(json.dumps(
            {"Title": c.get("title", ""), "Artist": "Los de la Azotea", "Album": "Versiones de barrio",
             "Genre": "Flamenco pop sevillano", "Description": c.get("description", "")},
            ensure_ascii=False, indent=2), encoding="utf-8")
        suno(c, folder / "audio.mp3")
        print("Cancion", i, "lista:", c.get("title", ""))

if __name__ == "__main__":
    main()
