import argparse, json, os, random, time, urllib.request
from pathlib import Path

THEMES = ["la luna sobre el tablao", "un amor que vuelve con la marea", "la noche en el barrio",
          "el duende que no duerme", "caminos de sal y jazmin", "la guitarra que llora y rie"]
VOICE = "expressive male flamenco voice, deep and raw, jazz-influenced, soulful and complex"
STYLE = "Jazz flamenco fusion, sophisticated duende, 80 BPM, Spanish lyrics, nylon guitar, piano, cajon, upright bass"
PROMPT = ("Eres un productor de jazz flamenco. Genera una cancion completa en espanol sobre: {theme}. "
          "Devuelve SOLO JSON con title, lyrics y description. La letra debe ser completa, 3-4 minutos, "
          "con [Intro], [Verse 1], [Pre-Chorus], [Chorus], [Verse 2], [Chorus], [Bridge], [Final Chorus], [Outro], "
          "versos de 4-6 lineas cada uno, poetica y con duende.")

def http_json(url, payload, headers):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())

def concept(theme):
    prompt = PROMPT.format(theme=theme)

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
        try:
            out = http_json("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent?key=" + gkey,
                {"contents": [{"parts": [{"text": prompt}]}],
                 "generationConfig": {"responseMimeType": "application/json"}}, {})
            return json.loads(out["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            print("Gemini fallo:", e)
    key = os.environ.get("OPENAI_API_KEY", "")
    if key:
        try:
            out = http_json("https://api.openai.com/v1/chat/completions", {
                "model": "gpt-4o-mini", "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}]},
                {"Authorization": "Bearer " + key})
            return json.loads(out["choices"][0]["message"]["content"])
        except Exception as e:
            print("OpenAI fallo:", e)
    raise SystemExit("Sin clave de IA valida para generar letra completa")

def suno(c, out_path):
    key = os.environ.get("APIPASS_API_KEY") or os.environ.get("APIPASS_KEY", "")
    if not key:
        raise SystemExit("Falta APIPASS_API_KEY")
    headers = {"Authorization": "Bearer " + key, "User-Agent": "Mozilla/5.0"}
    payload = {"model": "suno/generate", "input": {
        "model_version": "V5", "customMode": True, "style": STYLE, "title": c["title"],
        "instrumental": False, "prompt": c["lyrics"] + "\n\n[VOICE STYLE: " + VOICE + "]",
        "weirdnessConstraint": 0.3, "styleWeight": 0.7}}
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
    ap.add_argument("--artist", default="lena")
    ap.add_argument("--count", type=int, default=1)
    args = ap.parse_args()
    out = Path("output") / args.artist
    out.mkdir(parents=True, exist_ok=True)
    for i in range(1, args.count + 1):
        c = concept(random.choice(THEMES))
        folder = out / ("song_%d" % i)
        folder.mkdir(exist_ok=True)
        (folder / "lyrics.txt").write_text(c.get("lyrics", ""), encoding="utf-8")
        (folder / "metadata.json").write_text(json.dumps(
            {"Title": c.get("title", ""), "Artist": "Lena", "Album": "Alma Flamenca",
             "Genre": "Jazz flamenco fusion", "Description": c.get("description", "")},
            ensure_ascii=False, indent=2), encoding="utf-8")
        suno(c, folder / "audio.mp3")
        print("Cancion", i, "lista:", c.get("title", ""))

if __name__ == "__main__":
    main()
