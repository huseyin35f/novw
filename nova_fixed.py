#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, json, asyncio, threading, uuid, atexit, re, tempfile, time, socket, logging, builtins, hashlib, urllib.parse, urllib.request, subprocess
from datetime import datetime
from logging.handlers import RotatingFileHandler

for pkg, imp in [("groq", "groq"), ("edge-tts", "edge_tts"), ("SpeechRecognition", "speech_recognition"), ("pygame", "pygame")]:
    try: __import__(imp)
    except ImportError: os.system(f"{sys.executable} -m pip install {pkg}")

from groq import Groq
import edge_tts, pygame, speech_recognition as sr

AYAR_DOSYA = "ayarlar.json"
DEFAULT_AYAR = {
    "model": "openai/gpt-oss-20b", "max_tokens": 1024, "temperature": 0.2,
    "tts_ses": "tr-TR-EmelNeural", "tts_rate": "+3%", "tts_cache": True,
    "tts_cache_klasor": "tts_cache", "tts_cache_max_mb": 80,
    "uyandirma": ["hey nova", "ey nova", "nova"],
    "pi_host": "192.168.0.192", "pi_port": 9999,
    "debug_log": "debug.log", "debug_max_mb": 1, "debug_yedek": 3,
    "telegram_bot_token": "", "telegram_chat_id": "", "telegram_polling": True,
    "telegram_device_name": socket.gethostname(), "telegram_devices": [], "telegram_selected_device": "",
    "telegram_files_klasor": "telegram_files", "telegram_voice_model": "whisper-large-v3-turbo",
    "konusurken_kes": True, "komut_deneme": 3,
    "kesme_kelimeleri": ["dur", "sus", "kes", "bekle", "bir dakika", "nova", "hey nova"]
}

def ayar_yukle():
    try:
        with open(AYAR_DOSYA, encoding="utf-8") as f: a = json.load(f)
    except FileNotFoundError: a = {}
    except Exception: a = {}
    degisti = False
    for k, v in DEFAULT_AYAR.items():
        if k not in a: a[k] = v; degisti = True
    if degisti:
        with open(AYAR_DOSYA, "w", encoding="utf-8") as f: json.dump(a, f, ensure_ascii=False, indent=2)
    return a

AYAR = ayar_yukle()
MODEL, MAX_TOKENS, TEMP = AYAR["model"], AYAR["max_tokens"], AYAR["temperature"]
TTS_SES, TTS_RATE = AYAR["tts_ses"], AYAR["tts_rate"]
TTS_CACHE, TTS_CACHE_DIR = AYAR["tts_cache"], AYAR["tts_cache_klasor"]
TTS_CACHE_MAX = int(AYAR["tts_cache_max_mb"] * 1024 * 1024)
UYANDIRMA = AYAR["uyandirma"]
PI_HOST, PI_PORT = AYAR["pi_host"], AYAR["pi_port"]
DEBUG_LOG, DEBUG_MAX, DEBUG_BACKUPS = AYAR["debug_log"], int(AYAR["debug_max_mb"] * 1024 * 1024), AYAR["debug_yedek"]
BARGE_IN, KOMUT_DENEME = AYAR["konusurken_kes"], AYAR["komut_deneme"]
KESME_KELIMELERI = AYAR["kesme_kelimeleri"]
TELEGRAM_TOKEN, TELEGRAM_CHAT_ID = AYAR.get("telegram_bot_token", ""), str(AYAR.get("telegram_chat_id", ""))
TELEGRAM_POLLING, TG_STARTED = AYAR.get("telegram_polling", True), False
TELEGRAM_VOICE_MODEL = AYAR.get("telegram_voice_model", "whisper-large-v3-turbo")
DEVICE_NAME = AYAR.get("telegram_device_name") or socket.gethostname()
if DEVICE_NAME not in AYAR.setdefault("telegram_devices", []): AYAR["telegram_devices"].append(DEVICE_NAME)
if not AYAR.get("telegram_selected_device"): AYAR["telegram_selected_device"] = DEVICE_NAME
TELEGRAM_FILES_DIR = AYAR.get("telegram_files_klasor", "telegram_files")
CONFIG, HAFIZA, TODO = "config.json", "hafiza.json", "todo.json"

VOICE = MIXER = False
TMP = []
SPEAKING = threading.Event()
LIGHT_STATE = None
REMINDERS = {}
REM_LOCK = threading.Lock()

SYSTEM_PROMPT = """
Sen Nova adlı ev asistanısın
Her cevabı doğal akıcı İstanbul Türkçesiyle ver
İngilizce düşünce etiket markdown ve gereksiz teknik ifade yazma
Kısa net ve düzgün cümleler kur
Efendim kelimesini en fazla bir kez kullan
Soru soruyorsan mutlaka soru işareti koy
Cevaplarında Türkçe karakterleri doğru kullan ç ğ ı ö ş ü
Kullanıcı Türkçe yazım hatası yapsa bile sen düzgün Türkçeyle cevap ver
Araç sonucu İngilizce veya bozuk gelirse anlamını koruyarak Türkçeye çevir
Güncel bilgi aramasından sonra sadece arama sonucundaki bilgiyi söyle
Araçları sadece açık istek varsa çağır
Saat tarih için saat_getir kullan
Işık için isik_kontrol kullan
Hatırlatıcı için hatirlatici_ekle hatirlatici_listele hatirlatici_iptal kullan
Liste için todo_ekle todo_listele todo_tamamla todo_sil todo_temizle todo_hepsini_sil kullan
Hafıza için hafiza_kaydet hafiza_getir hafiza_sil kullan
Güncel bilgi için browser_search kullan
Telegram mesajı göndermek için telegram_mesaj_gonder kullan
Telegram chat id öğrenmek için telegram_chat_id_bul kullan
Todo silmek için hafiza_sil kullanma
ABD Amerika Birleşik Devletleri demektir AB Avrupa Birliği demektir
""".strip()

_PRINT = builtins.print
LOG = logging.getLogger("nova")


def setup_debug():
    LOG.setLevel(logging.DEBUG)
    LOG.propagate = False
    if not LOG.handlers:
        h = RotatingFileHandler(DEBUG_LOG, maxBytes=DEBUG_MAX, backupCount=DEBUG_BACKUPS, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.addHandler(h)

    def log_print(*args, **kw):
        _PRINT(*args, **kw)
        try:
            msg = kw.get("sep", " ").join(map(str, args))
            if msg: LOG.debug(msg)
        except Exception:
            pass

    builtins.print = log_print
    sys.excepthook = lambda t, v, tb: (LOG.exception("Yakalanmayan hata", exc_info=(t, v, tb)), sys.__excepthook__(t, v, tb))
    LOG.info("Nova başladı")


setup_debug()


def ayar_kaydet():
    with open(AYAR_DOSYA, "w", encoding="utf-8") as f: json.dump(AYAR, f, ensure_ascii=False, indent=2)


ayar_kaydet()

TR_FIX = {
    "cok": "çok", "degil": "değil", "lutfen": "lütfen", "tamamdir": "tamamdır",
    "tamamlandi": "tamamlandı", "anlamadim": "anlamadım", "duyamadim": "duyamadım",
    "acildi": "açıldı", "kapandi": "kapandı", "sifirlandi": "sıfırlandı",
    "gorev": "görev", "hatirlatici": "hatırlatıcı", "hafiza": "hafıza",
    "sonuc": "sonuç", "cevap": "cevap", "uzgunum": "üzgünüm",
}


def tr_duzelt(m):
    m = re.sub(r"<[^>]+>|[*_`#>\[\]]", "", str(m or ""))
    for k, v in TR_FIX.items(): m = re.sub(rf"\b{k}\b", v, m, flags=re.I)
    seen = False
    def ef(match):
        nonlocal seen
        if seen: return ""
        seen = True; return "efendim"
    m = re.sub(r"\befendim\b", ef, m, flags=re.I)
    return re.sub(r"\s+", " ", m).strip()


def tts_hazirla(m):
    reps = {
        "ABD": "Amerika Birleşik Devletleri", "AB": "Avrupa Birliği", "TC": "Türkiye Cumhuriyeti",
        "BM": "Birleşmiş Milletler", "NATO": "Nato", "API": "a pe i", "GPT": "ci pi ti",
        "ID": "kimlik", "Groq": "Grok", "Tavily": "Tavili", "LED": "led",
    }
    m = tr_duzelt(m)
    for k, v in reps.items(): m = re.sub(rf"\b{re.escape(k)}\b", v, m)
    m = re.sub(r"(\d+)\s*s\b", r"\1 saniye", m)
    return re.sub(r"[✅🗑️⏰⬜•→]", "", m).strip()


def cache_temizle():
    if not os.path.isdir(TTS_CACHE_DIR): return
    fs = [(os.path.getmtime(os.path.join(TTS_CACHE_DIR, f)), os.path.join(TTS_CACHE_DIR, f)) for f in os.listdir(TTS_CACHE_DIR) if f.endswith(".mp3")]
    total = sum(os.path.getsize(p) for _, p in fs)
    for _, p in sorted(fs):
        if total <= TTS_CACHE_MAX: break
        try: total -= os.path.getsize(p); os.remove(p)
        except Exception: pass


def tts_dosyasi(metin):
    metin = tts_hazirla(metin)
    if TTS_CACHE:
        os.makedirs(TTS_CACHE_DIR, exist_ok=True)
        h = hashlib.sha1((TTS_SES + "|" + TTS_RATE + "|" + metin).encode("utf-8")).hexdigest()
        yol = os.path.join(TTS_CACHE_DIR, h + ".mp3")
        if not os.path.exists(yol) or os.path.getsize(yol) == 0:
            tmp = yol + ".tmp"
            asyncio.run(edge_tts.Communicate(metin, TTS_SES, pitch="-5Hz", rate=TTS_RATE, volume="+10%").save(tmp))
            os.replace(tmp, yol); cache_temizle()
        return yol, False
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f: yol = f.name
    TMP.append(yol)
    asyncio.run(edge_tts.Communicate(metin, TTS_SES, pitch="-5Hz", rate=TTS_RATE, volume="+10%").save(yol))
    return yol, True


def echo_mu(q, spoken):
    qt = re.findall(r"[a-zçğıöşü0-9]+", (q or "").lower())
    st = re.findall(r"[a-zçğıöşü0-9]+", (spoken or "").lower())
    if not qt or not st: return False
    qa = [x for x in qt if not x.isdigit()]
    sa = [x for x in st if not x.isdigit()]
    if len(qa) >= 2:
        pairs = list(zip(sa, sa[1:]))
        if (qa[0], qa[1]) in pairs: return True
    if len(qt) <= 3 and all(x in st for x in qt): return True
    return len(set(qt) & set(st)) / len(set(qt)) >= .6


def barge_monitor(stop, out, spoken):
    if not BARGE_IN: return
    rec = sr.Recognizer(); rec.energy_threshold = max(R.energy_threshold, 180); rec.dynamic_energy_threshold = True
    try:
        with sr.Microphone() as src:
            while not stop.is_set() and pygame.mixer.music.get_busy():
                try:
                    audio = rec.listen(src, timeout=.25, phrase_time_limit=2.5)
                    q = rec.recognize_google(audio, language="tr-TR").lower().strip()
                    if stop.is_set() or not q: continue
                    tetik = any(re.search(rf"\b{re.escape(k)}\b", q) for k in KESME_KELIMELERI)
                    if tetik and not echo_mu(q, spoken):
                        out["text"] = q
                        pygame.mixer.music.stop()
                        break
                except sr.WaitTimeoutError: pass
                except Exception: pass
    except Exception: pass


def kesme_sade(q):
    q = q or ""
    for w in sorted(KESME_KELIMELERI + UYANDIRMA, key=len, reverse=True):
        q = re.sub(rf"\b{re.escape(w)}\b", "", q, flags=re.I).strip()
    return re.sub(r"\s+", " ", q).strip()


def cleanup():
    for f in TMP:
        try:
            if os.path.exists(f): os.remove(f)
        except Exception: pass
atexit.register(cleanup)


def jload(path, default):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except FileNotFoundError: return default.copy()
    except Exception as e:
        print(f"{path} okunamadı {e}")
        return default.copy()


def jwrite(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def key_gir(label):
    keys = []
    for i in range(1, 20):
        k = input(f"{label} Key #{i} boş bırak bitir: ").strip()
        if not k: break
        keys.append({"key": k, "aktif": True, "kota_bitti": False})
    return keys


def config():
    if not os.path.exists(CONFIG):
        c = {"groq_keys": key_gir("Groq"), "tavily_keys": key_gir("Tavily")}
        jwrite(CONFIG, c)
    c = jload(CONFIG, {})
    if not c.get("groq_keys"):
        c["groq_keys"] = key_gir("Groq")
        jwrite(CONFIG, c)
    c.setdefault("tavily_keys", [])
    return c


def aktif(service):
    name = service + "_keys"
    for i, e in enumerate(jload(CONFIG, {}).get(name, [])):
        if e.get("aktif", True) and not e.get("kota_bitti"):
            return e["key"], i
    return None, -1


def key_bitti(service, i):
    c = jload(CONFIG, {})
    ks = c.get(service + "_keys", [])
    if 0 <= i < len(ks):
        ks[i]["kota_bitti"] = True
        ks[i]["son_hata"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        jwrite(CONFIG, c)


def key_reset(service):
    c = jload(CONFIG, {})
    n = 0
    for e in c.get(service + "_keys", []):
        if e.get("kota_bitti"):
            e["kota_bitti"] = False; e.pop("son_hata", None); n += 1
    jwrite(CONFIG, c)
    return f"{n} {service} key sıfırlandı"


def key_durum(service):
    ks = jload(CONFIG, {}).get(service + "_keys", [])
    if not ks: return f"{service} key yok"
    return "\n".join(f"{service} #{i+1} {e['key'][:8]}... {'limit doldu' if e.get('kota_bitti') else 'aktif'}" for i, e in enumerate(ks))


def groq_client():
    k, i = aktif("groq")
    return (Groq(api_key=k), i) if k else (None, -1)


def limit_hatasi(e):
    s = str(e).lower()
    return any(x in s for x in ("429", "quota", "rate", "limit", "billing", "too many"))


def mixer_init():
    global MIXER
    if MIXER: return True
    try:
        pygame.mixer.init(); MIXER = True; return True
    except Exception as e:
        print(f"Ses sistemi yok {e}"); return False


def soyle(metin):
    metin = tr_duzelt(metin)
    if not metin: return ""
    print(f"Nova › {metin}")
    if not VOICE or not mixer_init(): return ""
    SPEAKING.set(); dosya = None; temp = False; stop = threading.Event(); out = {"text": ""}
    try:
        dosya, temp = tts_dosyasi(metin)
        pygame.mixer.music.load(dosya); pygame.mixer.music.play()
        threading.Thread(target=barge_monitor, args=(stop, out, metin), daemon=True).start()
        while pygame.mixer.music.get_busy(): pygame.time.wait(50)
        try: pygame.mixer.music.unload()
        except Exception: pass
        if out["text"]: print(f"Kesildi › {out['text']}")
        return out["text"]
    except Exception as e:
        print(f"TTS hata {e}"); return ""
    finally:
        stop.set(); SPEAKING.clear()
        if temp and dosya:
            try:
                if dosya in TMP: TMP.remove(dosya)
                if os.path.exists(dosya): os.remove(dosya)
            except Exception: pass


R = sr.Recognizer()
R.pause_threshold = .8
R.energy_threshold = 80
R.dynamic_energy_threshold = False


def kalibre():
    try:
        print("Ortam sesi ölçülüyor")
        with sr.Microphone() as src: R.adjust_for_ambient_noise(src, duration=2)
    except Exception as e: print(f"Kalibrasyon yok {e}")


def dinle(timeout=10, limit=6):
    try:
        with sr.Microphone() as src: return R.listen(src, timeout=timeout, phrase_time_limit=limit)
    except sr.WaitTimeoutError:
        return None
    except Exception as e:
        print(f"Mikrofon hata {e}"); return None


def stt(audio):
    if not audio: return ""
    try: return R.recognize_google(audio, language="tr-TR").lower().strip()
    except Exception: return ""


def wake_var(metin):
    return any(re.search(rf"\b{re.escape(w)}\b", metin) for w in UYANDIRMA)


def wake_sil(metin):
    for w in sorted(UYANDIRMA, key=len, reverse=True):
        metin = re.sub(rf"\b{re.escape(w)}\b", "", metin, flags=re.I).strip()
    return re.sub(r"\s+", " ", metin).strip()


def saat_getir():
    gun = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    n = datetime.now()
    return f"Saat {n:%H:%M:%S} Tarih {n:%d/%m/%Y} {gun[n.weekday()]}"


def isik_kontrol(komut):
    global LIGHT_STATE
    komut = komut.upper()
    if komut == LIGHT_STATE: return "Işık zaten açık" if komut == "ON" else "Işık zaten kapalı"
    try:
        with socket.create_connection((PI_HOST, PI_PORT), timeout=10) as s:
            s.sendall(komut.encode()); res = s.recv(64).decode().strip()
        if res.startswith("OK"):
            LIGHT_STATE = komut
            return "Işık açıldı" if komut == "ON" else "Işık kapatıldı"
        return f"Pi hata {res}"
    except Exception as e: return f"Işık kontrol hatası {e}"


def browser_search(query):
    try:
        from tavily import TavilyClient
    except ImportError:
        os.system(f"{sys.executable} -m pip install tavily-python")
        from tavily import TavilyClient
    for _ in range(len(jload(CONFIG, {}).get("tavily_keys", [])) + 1):
        k, i = aktif("tavily")
        if not k: return "Tavily key yok veya limit doldu"
        try:
            rs = TavilyClient(api_key=k).search(query=query, max_results=2).get("results", [])
            out = [f"{r.get('title','')}\n{(r.get('content') or '')[:500]}" for r in rs if r.get("content")]
            return "\n\n".join(out) if out else "Sonuç bulunamadı"
        except Exception as e:
            if limit_hatasi(e): key_bitti("tavily", i); continue
            return f"Arama hatası {e}"
    return "Tüm Tavily keyleri denendi"


def telegram_api(method, data=None, timeout=15):
    token = TELEGRAM_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token: return None, "Telegram bot token yok"
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        body = urllib.parse.urlencode(data or {}).encode("utf-8") if data is not None else None
        with urllib.request.urlopen(url, data=body, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), ""
    except Exception as e:
        return None, f"Telegram hatası {e}"


def telegram_mesaj_gonder(metin, chat_id=""):
    chat_id = str(chat_id or TELEGRAM_CHAT_ID or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not chat_id: return "Telegram chat id yok önce telegram_chat_id_bul çalıştır veya ayarlar.json içine yaz"
    res, err = telegram_api("sendMessage", {"chat_id": chat_id, "text": metin})
    return err or ("Telegram mesajı gönderildi" if res and res.get("ok") else f"Telegram gönderemedi {res}")


def fmt_boyut(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024: return f"{n:.1f} {u}" if u != "B" else f"{int(n)} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def klasor_boyut(path):
    total = count = 0
    if os.path.isdir(path):
        for root, _, files in os.walk(path):
            for f in files:
                try:
                    p = os.path.join(root, f); total += os.path.getsize(p); count += 1
                except Exception: pass
    return total, count


def key_ozet(service):
    ks = jload(CONFIG, {}).get(service + "_keys", [])
    aktif_sayi = sum(1 for e in ks if e.get("aktif", True) and not e.get("kota_bitti"))
    return f"{aktif_sayi}/{len(ks)} aktif" if ks else "key yok"


def telegram_status():
    cache_b, cache_n = klasor_boyut(TTS_CACHE_DIR)
    file_b, file_n = klasor_boyut(TELEGRAM_FILES_DIR)
    dbg = sum(os.path.getsize(f) for f in [DEBUG_LOG] + [f"{DEBUG_LOG}.{i}" for i in range(1, int(DEBUG_BACKUPS) + 1)] if os.path.exists(f))
    mode = "agent" if "--agent" in sys.argv else "chat" if ("--chat" in sys.argv or "-c" in sys.argv) else "sesli"
    return "\n".join([
        "Nova durum",
        f"Mod {mode}",
        f"Cihaz {DEVICE_NAME}",
        f"Seçili cihaz {telegram_secili_cihaz()}",
        f"Bu cihaz {'aktif' if telegram_bu_cihaz_mi() else 'pasif'}",
        f"Model {MODEL}",
        f"Groq {key_ozet('groq')}",
        f"Tavily {key_ozet('tavily')}",
        f"Todo {len(jload(TODO, []))} görev",
        f"Hatırlatıcı {len(REMINDERS)} aktif",
        f"TTS cache {cache_n} dosya {fmt_boyut(cache_b)}",
        f"Telegram dosyaları {file_n} dosya {fmt_boyut(file_b)}",
        f"Debug log {fmt_boyut(dbg)}",
        f"Pi {PI_HOST}:{PI_PORT}",
    ])


def telegram_copy_popup(metin):
    metin = (metin or "").strip()
    if not metin: return "Kullanım /copy kopyalanacak metin"
    try:
        if os.name == "nt":
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"], input=metin, text=True, timeout=5)
            path = os.path.join(tempfile.gettempdir(), f"nova_copy_{datetime.now():%Y%m%d_%H%M%S}.txt")
            with open(path, "w", encoding="utf-8-sig") as f: f.write(metin)
            subprocess.Popen(["notepad.exe", path])
            return "Metin Windows panosuna kopyalandı ve Not Defteri açıldı"
        path = os.path.abspath("telegram_copy.txt")
        with open(path, "w", encoding="utf-8") as f: f.write(metin)
        return f"Metin dosyaya yazıldı {path}"
    except Exception as e:
        return f"Copy hatası {e}"


def telegram_mesaj_gonder_buton(metin, chat_id, buttons):
    data = {"chat_id": str(chat_id), "text": metin, "reply_markup": json.dumps({"inline_keyboard": buttons}, ensure_ascii=False)}
    telegram_api("sendMessage", data)


def dosya_adi_temizle(name):
    name = os.path.basename(name or "dosya")
    name = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", name).strip(" .")
    return name[:180] or "dosya"


def telegram_dosya_bilgi(m):
    if not m: return None
    if m.get("document"):
        d = m["document"]
        return {"file_id": d["file_id"], "uid": d.get("file_unique_id", d["file_id"]), "name": d.get("file_name") or "dosya"}
    if m.get("photo"):
        p = m["photo"][-1]
        return {"file_id": p["file_id"], "uid": p.get("file_unique_id", p["file_id"]), "name": f"foto_{p.get('file_unique_id', str(uuid.uuid4())[:8])}.jpg"}
    for k, ext in (("video", "mp4"), ("audio", "mp3"), ("voice", "ogg"), ("animation", "gif")):
        if m.get(k):
            d = m[k]
            return {"file_id": d["file_id"], "uid": d.get("file_unique_id", d["file_id"]), "name": d.get("file_name") or f"{k}_{d.get('file_unique_id', str(uuid.uuid4())[:8])}.{ext}"}
    return None


def telegram_dosya_kaydet(m, state):
    info = telegram_dosya_bilgi(m)
    if not info: return None
    info["chat_id"] = str((m.get("chat") or {}).get("id", ""))
    fs = state.setdefault("files", [])
    if not any(x.get("uid") == info["uid"] for x in fs): fs.append(info)
    state["files"] = fs[-80:]
    return info


def telegram_dosya_indir(info):
    os.makedirs(TELEGRAM_FILES_DIR, exist_ok=True)
    name = dosya_adi_temizle(info.get("name"))
    path = os.path.abspath(os.path.join(TELEGRAM_FILES_DIR, name))
    if os.path.exists(path): return "once", path, name
    res, err = telegram_api("getFile", {"file_id": info["file_id"]}, timeout=20)
    if err or not res or not res.get("ok"):
        print(err or str(res)); return "hata", path, name
    token = TELEGRAM_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/file/bot{token}/{res['result']['file_path']}"
    try:
        with urllib.request.urlopen(url, timeout=120) as r, open(path, "wb") as f:
            while True:
                b = r.read(1024 * 256)
                if not b: break
                f.write(b)
        return "ok", path, name
    except Exception as e:
        try:
            if os.path.exists(path): os.remove(path)
        except Exception: pass
        print(e); return "hata", path, name


def telegram_file_temp_indir(file_id, suffix=".ogg"):
    res, err = telegram_api("getFile", {"file_id": file_id}, timeout=20)
    if err or not res or not res.get("ok"):
        print(err or str(res)); return ""
    token = TELEGRAM_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")
    url = f"https://api.telegram.org/file/bot{token}/{res['result']['file_path']}"
    path = tempfile.NamedTemporaryFile(suffix=suffix, delete=False).name
    try:
        with urllib.request.urlopen(url, timeout=120) as r, open(path, "wb") as f: f.write(r.read())
        TMP.append(path); return path
    except Exception as e:
        print(e)
        try: os.remove(path)
        except Exception: pass
        return ""


def telegram_ses_metne(file_id):
    path = telegram_file_temp_indir(file_id, ".ogg")
    if not path: return ""
    try:
        for _ in range(len(jload(CONFIG, {}).get("groq_keys", [])) + 1):
            k, i = aktif("groq")
            if not k: return ""
            try:
                c = Groq(api_key=k)
                with open(path, "rb") as f:
                    r = c.audio.transcriptions.create(file=(os.path.basename(path), f.read()), model=TELEGRAM_VOICE_MODEL, language="tr", response_format="json")
                return (getattr(r, "text", "") or (r.get("text", "") if isinstance(r, dict) else "")).strip()
            except Exception as e:
                if limit_hatasi(e): key_bitti("groq", i); continue
                print(f"Ses STT hata {e}"); return ""
        return ""
    finally:
        try:
            if path in TMP: TMP.remove(path)
            if os.path.exists(path): os.remove(path)
        except Exception: pass


def telegram_ses_isle(msg, chat_id, state):
    if not TELEGRAM_CHAT_ID or not re.fullmatch(r"-?\d+", str(TELEGRAM_CHAT_ID)): telegram_chat_kaydet(chat_id)
    if not telegram_izinli(chat_id): telegram_mesaj_gonder("Bu sohbet yetkili değil", chat_id); return
    if not telegram_bu_cihaz_mi(): return
    v = msg.get("voice") or {}
    typing = telegram_yaziyor_baslat(chat_id)
    try:
        text = telegram_ses_metne(v.get("file_id", ""))
    finally:
        typing.set()
    if not text:
        telegram_mesaj_gonder("Sesli mesajı anlayamadım", chat_id); return
    print(f"Telegram ses › {text}")
    telegram_komut_isle(text, chat_id, state, {"chat": {"id": chat_id}, "text": text})


def telegram_klasor_ac():
    try:
        if os.name == "nt": os.startfile(os.path.abspath(TELEGRAM_FILES_DIR))
    except Exception: pass


def telegram_copyfile(text, msg, state, chat_id):
    if re.search(r"\bliste\b", text, re.I):
        os.makedirs(TELEGRAM_FILES_DIR, exist_ok=True)
        files = os.listdir(TELEGRAM_FILES_DIR)
        return "\n".join(files) if files else "Klasörde dosya yok"
    targets = []
    for m in [msg.get("reply_to_message"), msg]:
        info = telegram_dosya_kaydet(m or {}, state)
        if info: targets.append(info)
    if not targets:
        targets = [x for x in state.get("files", []) if x.get("chat_id") == str(chat_id)]
    if not targets: return "Önce Telegrama dosya yükle sonra /copyfile yaz veya dosyayı yanıtlayıp /copyfile yaz"
    buttons, lines = [], []
    for info in targets:
        durum, path, name = telegram_dosya_indir(info)
        if durum in ("ok", "once"):
            did = hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]
            state.setdefault("downloads", {})[did] = path
            buttons.append([{"text": f"Windows'tan sil {name[:35]}", "callback_data": f"del:{did}"}])
        if durum == "ok": lines.append(f"Gönderildi {name}")
        elif durum == "once": lines.append(f"Önceden gönderilmiş dosya {name}")
        else: lines.append(f"Dosya alınamadı {name}")
    telegram_klasor_ac()
    telegram_mesaj_gonder_buton("\n".join(lines), chat_id, buttons)
    return None


def telegram_dosya_sil(data, cb, state):
    did = data.split(":", 1)[1]
    path = state.get("downloads", {}).get(did, "")
    if not path and os.path.isdir(TELEGRAM_FILES_DIR):
        for f in os.listdir(TELEGRAM_FILES_DIR):
            if hashlib.sha1(f.encode("utf-8")).hexdigest()[:12] == did:
                path = os.path.abspath(os.path.join(TELEGRAM_FILES_DIR, f)); break
    if not path: msg = "Dosya kaydı bulunamadı"
    elif os.path.exists(path):
        try: os.remove(path); msg = f"Windows dosyası silindi {os.path.basename(path)}"
        except Exception as e: msg = f"Silinemedi {e}"
    else: msg = "Dosya zaten yok"
    telegram_api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": msg, "show_alert": False})
    m = cb.get("message") or {}
    if m.get("chat") and m.get("message_id"):
        telegram_api("editMessageText", {"chat_id": m["chat"]["id"], "message_id": m["message_id"], "text": msg})


def telegram_komutlari_ayarla():
    cmds = [
        {"command": "copy", "description": "Metni Windows panosuna ve Not Defterine at"},
        {"command": "copyfile", "description": "Telegram dosyalarını Windowsa indir"},
        {"command": "devices", "description": "Komut çalışacak cihazı seç"},
        {"command": "status", "description": "Nova sistem durumunu göster"},
        {"command": "id", "description": "Chat id göster"},
        {"command": "help", "description": "Yardım"},
    ]
    telegram_api("setMyCommands", {"commands": json.dumps(cmds, ensure_ascii=False)}, timeout=10)


def telegram_secili_cihaz():
    return AYAR.get("telegram_selected_device") or DEVICE_NAME


def telegram_bu_cihaz_mi():
    return telegram_secili_cihaz() == DEVICE_NAME


def telegram_devices_goster(chat_id):
    devs = AYAR.setdefault("telegram_devices", [])
    if DEVICE_NAME not in devs: devs.append(DEVICE_NAME); ayar_kaydet()
    buttons = []
    for i, d in enumerate(devs):
        isaret = "✅ " if d == telegram_secili_cihaz() else ""
        buttons.append([{"text": isaret + d, "callback_data": f"dev:{i}"}])
    telegram_mesaj_gonder_buton(f"Seçili cihaz {telegram_secili_cihaz()}", chat_id, buttons)


def telegram_device_sec(data, cb):
    try: idx = int(data.split(":", 1)[1])
    except Exception: idx = -1
    devs = AYAR.setdefault("telegram_devices", [])
    if not (0 <= idx < len(devs)):
        telegram_api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "Cihaz bulunamadı"}); return
    AYAR["telegram_selected_device"] = devs[idx]; ayar_kaydet()
    msg = f"Seçili cihaz {devs[idx]}"
    telegram_api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": msg})
    m = cb.get("message") or {}
    if m.get("chat") and m.get("message_id"):
        buttons = [[{"text": ("✅ " if d == devs[idx] else "") + d, "callback_data": f"dev:{i}"}] for i, d in enumerate(devs)]
        telegram_api("editMessageText", {"chat_id": m["chat"]["id"], "message_id": m["message_id"], "text": msg, "reply_markup": json.dumps({"inline_keyboard": buttons}, ensure_ascii=False)})


def telegram_yaziyor(chat_id):
    telegram_api("sendChatAction", {"chat_id": str(chat_id), "action": "typing"}, timeout=5)


def telegram_yaziyor_baslat(chat_id):
    stop = threading.Event()
    def run():
        while not stop.is_set():
            telegram_yaziyor(chat_id)
            stop.wait(4)
    threading.Thread(target=run, daemon=True).start()
    return stop


def telegram_chat_id_bul():
    global TELEGRAM_CHAT_ID
    res, err = telegram_api("getUpdates")
    if err: return err
    chats = []
    for u in res.get("result", []) if res else []:
        m = u.get("message") or u.get("edited_message") or {}
        ch = m.get("chat") or {}
        if ch.get("id"):
            ad = ch.get("title") or " ".join(x for x in [ch.get("first_name"), ch.get("last_name")] if x) or ch.get("username") or "isimsiz"
            chats.append((str(ch["id"]), ad))
    if not chats: return "Önce Telegramda botuna /start yaz sonra tekrar dene"
    cid, ad = chats[-1]
    telegram_chat_kaydet(cid)
    return f"Telegram chat id kaydedildi {cid} {ad}"


def telegram_chat_kaydet(cid):
    global TELEGRAM_CHAT_ID
    cid = str(cid)
    if TELEGRAM_CHAT_ID == cid: return
    TELEGRAM_CHAT_ID = cid; AYAR["telegram_chat_id"] = cid
    with open(AYAR_DOSYA, "w", encoding="utf-8") as f: json.dump(AYAR, f, ensure_ascii=False, indent=2)


def telegram_izinli(chat_id):
    izin = str(TELEGRAM_CHAT_ID or "").strip()
    return not izin or not re.fullmatch(r"-?\d+", izin) or str(chat_id) == izin


def telegram_komut_isle(text, chat_id, state, msg=None):
    msg = msg or {}
    text = (text or "").strip()
    if not text: return
    if not TELEGRAM_CHAT_ID or not re.fullmatch(r"-?\d+", str(TELEGRAM_CHAT_ID)):
        telegram_chat_kaydet(chat_id)
    if not telegram_izinli(chat_id):
        telegram_mesaj_gonder("Bu sohbet yetkili değil", chat_id); return
    if text in ("/start", "/help"):
        telegram_mesaj_gonder("Nova hazır Normal mesaj veya sesli mesaj gönderebilirsin /status durum gösterir /devices cihaz seçer /copy metin panoya atar /copyfile dosyaları Windowsa indirir", chat_id); return
    if text == "/id":
        telegram_mesaj_gonder(f"Chat id {chat_id} Cihaz {DEVICE_NAME} Seçili {telegram_secili_cihaz()}", chat_id); return
    if re.match(r"^/devices(?:@\w+)?(?:\s|$)", text, re.I):
        telegram_devices_goster(chat_id); return
    if not telegram_bu_cihaz_mi(): return
    if re.match(r"^/status(?:@\w+)?(?:\s|$)", text, re.I):
        telegram_mesaj_gonder(telegram_status(), chat_id); return
    if re.match(r"^/copyfile(?:@\w+)?(?:\s|$)", text, re.I):
        r = telegram_copyfile(text, msg, state, chat_id)
        if r: telegram_mesaj_gonder(r, chat_id)
        return
    m = re.match(r"^/copy(?:@\w+)?(?:\s+|\n)(.*)$", text, re.I | re.S)
    if re.match(r"^/copy(?:@\w+)?(?:\s|$)", text, re.I):
        telegram_mesaj_gonder(telegram_copy_popup(m.group(1) if m else ""), chat_id); return
    telegram_dosya_kaydet(msg, state)
    typing = telegram_yaziyor_baslat(chat_id)
    try:
        y = yonetim(text)
        if y:
            reply = y
            if text.lower().startswith("groq") and "sıfırlandı" in y: state["client"], state["i"] = groq_client()
        else:
            if not state.get("client"):
                state["client"], state["i"] = groq_client()
            if not state.get("client"):
                reply = "Aktif Groq key yok"
            else:
                h = state["history"]
                h.append({"role": "user", "content": text})
                try:
                    reply, state["client"], state["i"] = chat(state["client"], h, state["i"])
                    state["history"] = history_temizle(h, reply)
                except Exception as e:
                    reply = f"Hata {e}"
                    if h and h[-1].get("role") == "user": h.pop()
    finally:
        typing.set()
    telegram_mesaj_gonder(reply, chat_id)


def telegram_loop():
    client, i = groq_client()
    state = {"client": client, "i": i, "history": [{"role": "system", "content": SYSTEM_PROMPT + hafiza_ozet()}], "files": [], "downloads": {}}
    offset = 0
    res, _ = telegram_api("getUpdates", {"timeout": 1}, timeout=5)
    if res and res.get("result"):
        offset = max(u.get("update_id", 0) for u in res["result"]) + 1
    print("Telegram dinleme aktif")
    while True:
        res, err = telegram_api("getUpdates", {"offset": offset, "timeout": 25}, timeout=35)
        if err:
            print(err); time.sleep(5); continue
        for u in res.get("result", []) if res else []:
            offset = u.get("update_id", offset) + 1
            cb = u.get("callback_query")
            if cb and str(cb.get("data", "")).startswith("dev:"):
                telegram_device_sec(cb["data"], cb); continue
            if cb and str(cb.get("data", "")).startswith("del:"):
                if telegram_bu_cihaz_mi(): telegram_dosya_sil(cb["data"], cb, state)
                continue
            m = u.get("message") or u.get("edited_message") or {}
            telegram_dosya_kaydet(m, state)
            text = m.get("text") or m.get("caption") or ""
            ch = m.get("chat") or {}
            if m.get("voice") and ch.get("id") and not text:
                telegram_ses_isle(m, ch["id"], state); continue
            if text and ch.get("id"): telegram_komut_isle(text, ch["id"], state, m)


def telegram_baslat():
    global TG_STARTED
    if TG_STARTED or not TELEGRAM_POLLING or not (TELEGRAM_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")): return
    TG_STARTED = True
    telegram_komutlari_ayarla()
    threading.Thread(target=telegram_loop, daemon=True).start()


def hafiza_kaydet(anahtar, deger):
    h = jload(HAFIZA, {}); h[anahtar.lower().strip()] = deger; jwrite(HAFIZA, h); return "Kaydedildi"


def hafiza_getir(anahtar="*"):
    h = jload(HAFIZA, {})
    if not h: return "Hafıza boş"
    if not anahtar or anahtar == "*": return "\n".join(f"{k}: {v}" for k, v in h.items())
    return h.get(anahtar.lower().strip(), "Bulunamadı")


def hafiza_sil(anahtar):
    h = jload(HAFIZA, {}); k = anahtar.lower().strip()
    if k in h: del h[k]; jwrite(HAFIZA, h); return "Silindi"
    return "Zaten yok"


def hafiza_ozet():
    h = jload(HAFIZA, {})
    return "" if not h else "\n\nKullanıcı bilgileri:\n" + "\n".join(f"- {k}: {v}" for k, v in h.items())


def hafiza_prompt_guncelle(history):
    base = history[0]["content"].split("\n\nKullanıcı bilgileri:")[0]
    history[0]["content"] = base + hafiza_ozet()


def _remind(rid, msg):
    with REM_LOCK: REMINDERS.pop(rid, None)
    def run():
        while SPEAKING.is_set(): time.sleep(.1)
        soyle(f"Efendim {msg} zamanı geldi")
    threading.Thread(target=run, daemon=True).start()


def hatirlatici_ekle(sure_saniye, mesaj):
    rid = str(uuid.uuid4())[:8]; bitis = time.time() + int(sure_saniye)
    t = threading.Timer(max(1, int(sure_saniye)), _remind, [rid, mesaj]); t.daemon = True; t.start()
    with REM_LOCK: REMINDERS[rid] = {"timer": t, "mesaj": mesaj, "bitis": bitis}
    return f"Kuruldu ID {rid}"


def hatirlatici_iptal(rid):
    with REM_LOCK: r = REMINDERS.pop(rid.strip(), None)
    if r: r["timer"].cancel(); return "İptal edildi"
    return "Bulunamadı"


def hatirlatici_listele():
    with REM_LOCK:
        if not REMINDERS: return "Aktif hatırlatıcı yok"
        return "\n".join(f"{rid} {r['mesaj']} {max(0,int(r['bitis']-time.time()))} saniye" for rid, r in REMINDERS.items())


def todo_ekle(gorev):
    l = jload(TODO, []); item = {"id": str(uuid.uuid4())[:6], "gorev": gorev, "bitti": False}
    l.append(item); jwrite(TODO, l); return "Eklendi"


def todo_listele(sadece_bekleyenler=False):
    l = jload(TODO, [])
    if sadece_bekleyenler: l = [x for x in l if not x.get("bitti")]
    return "\n".join(f"{'✅' if x.get('bitti') else '⬜'} {x['id']} {x['gorev']}" for x in l) or "Liste boş"


def todo_tamamla(id_veya_gorev):
    l = jload(TODO, []); q = id_veya_gorev.lower().strip()
    for x in l:
        if x["id"] == q or q in x["gorev"].lower(): x["bitti"] = True; jwrite(TODO, l); return "Tamamlandı"
    return "Bulunamadı"


def _todo_sil(q):
    l = jload(TODO, []); q = q.lower().strip()
    for i, x in enumerate(l):
        if x["id"] == q or q in x["gorev"].lower(): l.pop(i); jwrite(TODO, l); return "Silindi"
    return f"{q} bulunamadı"


def todo_sil(id_veya_gorev):
    ps = [p.strip() for p in re.split(r"\s+ve\s+|\s+ile\s+|,\s*", id_veya_gorev) if p.strip()]
    return " ".join(_todo_sil(p) for p in ps) if len(ps) > 1 else _todo_sil(id_veya_gorev)


def todo_temizle():
    l = jload(TODO, []); kalan = [x for x in l if not x.get("bitti")]; jwrite(TODO, kalan)
    return f"{len(l)-len(kalan)} tamamlanmış görev silindi"


def todo_hepsini_sil():
    n = len(jload(TODO, [])); jwrite(TODO, []); return f"{n} görev silindi"


def T(name, desc, props=None, req=None):
    schema = {"type": "object", "properties": props or {}}
    if req: schema["required"] = req
    if not props: schema["additionalProperties"] = False
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": schema}}

TOOLS = [
    T("browser_search", "Web araması", {"query": {"type": "string"}}, ["query"]),
    T("telegram_mesaj_gonder", "Telegram mesajı gönder", {"metin": {"type": "string"}, "chat_id": {"type": "string"}}, ["metin"]),
    T("telegram_chat_id_bul", "Telegram chat id bul ve ayarlara kaydet"),
    T("isik_kontrol", "Işığı aç veya kapat", {"komut": {"type": "string", "enum": ["ON", "OFF"]}}, ["komut"]),
    T("saat_getir", "Saat ve tarih"),
    T("hafiza_kaydet", "Hafızaya kaydet", {"anahtar": {"type": "string"}, "deger": {"type": "string"}}, ["anahtar", "deger"]),
    T("hafiza_getir", "Hafızadan oku", {"anahtar": {"type": "string"}}, ["anahtar"]),
    T("hafiza_sil", "Hafızadan sil", {"anahtar": {"type": "string"}}, ["anahtar"]),
    T("hatirlatici_ekle", "Hatırlatıcı kur süre saniye", {"sure_saniye": {"type": "integer"}, "mesaj": {"type": "string"}}, ["sure_saniye", "mesaj"]),
    T("hatirlatici_iptal", "Hatırlatıcı iptal", {"rid": {"type": "string"}}, ["rid"]),
    T("hatirlatici_listele", "Hatırlatıcıları listele"),
    T("todo_ekle", "Listeye ekle", {"gorev": {"type": "string"}}, ["gorev"]),
    T("todo_listele", "Listeyi göster", {"sadece_bekleyenler": {"type": "boolean"}}),
    T("todo_tamamla", "Görevi tamamla", {"id_veya_gorev": {"type": "string"}}, ["id_veya_gorev"]),
    T("todo_sil", "Görevi sil", {"id_veya_gorev": {"type": "string"}}, ["id_veya_gorev"]),
    T("todo_temizle", "Tamamlananları sil"),
    T("todo_hepsini_sil", "Tüm todo listesini sil"),
]


def run_tool(fn, a):
    try:
        if fn == "browser_search": return browser_search((a.get("query") or "").strip())
        if fn == "telegram_mesaj_gonder": return telegram_mesaj_gonder(a.get("metin", ""), a.get("chat_id", ""))
        if fn == "telegram_chat_id_bul": return telegram_chat_id_bul()
        if fn == "isik_kontrol": return isik_kontrol(a.get("komut", "ON"))
        if fn == "saat_getir": return saat_getir()
        if fn == "hafiza_kaydet": return hafiza_kaydet(a.get("anahtar", ""), a.get("deger", ""))
        if fn == "hafiza_getir": return hafiza_getir(a.get("anahtar", "*"))
        if fn == "hafiza_sil": return hafiza_sil(a.get("anahtar", ""))
        if fn == "hatirlatici_ekle": return hatirlatici_ekle(a.get("sure_saniye", 60), a.get("mesaj", ""))
        if fn == "hatirlatici_iptal": return hatirlatici_iptal(a.get("rid", ""))
        if fn == "hatirlatici_listele": return hatirlatici_listele()
        if fn == "todo_ekle": return todo_ekle(a.get("gorev", ""))
        if fn == "todo_listele": return todo_listele(a.get("sadece_bekleyenler", False))
        if fn == "todo_tamamla": return todo_tamamla(a.get("id_veya_gorev", ""))
        if fn == "todo_sil": return todo_sil(a.get("id_veya_gorev", ""))
        if fn == "todo_temizle": return todo_temizle()
        if fn == "todo_hepsini_sil": return todo_hepsini_sil()
        return f"Bilinmeyen araç {fn}"
    except Exception as e: return f"Araç hatası {fn} {e}"


def parse_args(s):
    try: return json.loads(s or "{}")
    except Exception:
        m = re.search(r"\{.*\}", s or "", re.S)
        try: return json.loads(m.group(0)) if m else {}
        except Exception: return {}


def inline_calls(text):
    out = []
    for m in re.finditer(r"<function=(\w+)(?:\((.*?)\))?\s*>\s*(.*?)\s*</function>", text or "", re.S):
        out.append((m.group(1), parse_args(m.group(2) or m.group(3))))
    return out


def chat(client, history, key_i):
    for _ in range(8):
        try:
            r = client.chat.completions.create(model=MODEL, messages=history, max_tokens=MAX_TOKENS, temperature=TEMP, top_p=0.9, tools=TOOLS, tool_choice="auto")
        except Exception as e:
            if not limit_hatasi(e): raise
            key_bitti("groq", key_i)
            client, key_i = groq_client()
            if not client: return "Tüm Groq key limitleri doldu", None, key_i
            continue

        msg = r.choices[0].message
        calls = getattr(msg, "tool_calls", None)
        if calls:
            history.append({"role": "assistant", "content": msg.content or "", "tool_calls": [{"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}} for tc in calls]})
            for tc in calls:
                fn, a = tc.function.name, parse_args(tc.function.arguments)
                res = run_tool(fn, a)
                history.append({"role": "tool", "tool_call_id": tc.id, "content": str(res)})
                if fn in ("hafiza_kaydet", "hafiza_sil"): hafiza_prompt_guncelle(history)
            continue

        text = msg.content or ""
        calls = inline_calls(text)
        if calls:
            for fn, a in calls:
                tid = "fix_" + str(uuid.uuid4())[:6]
                history.append({"role": "assistant", "content": "", "tool_calls": [{"id": tid, "type": "function", "function": {"name": fn, "arguments": json.dumps(a, ensure_ascii=False)}}]})
                res = run_tool(fn, a)
                history.append({"role": "tool", "tool_call_id": tid, "content": str(res)})
                if fn in ("hafiza_kaydet", "hafiza_sil"): hafiza_prompt_guncelle(history)
            continue
        return tr_duzelt(text), client, key_i
    return "Araç döngüsü çok uzadı", client, key_i


def history_temizle(h, reply):
    h = [m for m in h if m.get("role") in ("system", "user", "assistant") and "tool_calls" not in m]
    h.append({"role": "assistant", "content": reply})
    return h[:1] + h[1:][-20:]


def yonetim(cmd):
    c = cmd.lower().strip()
    if c in ("groq_reset", "groq sıfırla", "groq sifirla"): return key_reset("groq")
    if c in ("tavily_reset", "tavily sıfırla", "tavily sifirla"): return key_reset("tavily")
    if c in ("groq_durum", "groq durumu"): return key_durum("groq")
    if c in ("tavily_durum", "tavily durumu"): return key_durum("tavily")


def baslat():
    config()
    client, i = groq_client()
    if not client: sys.exit("Aktif Groq key yok")
    print(f"Model {MODEL}\n{key_durum('groq')}\n")
    telegram_baslat()
    return client, i, [{"role": "system", "content": SYSTEM_PROMPT + hafiza_ozet()}]


def main_chat():
    global VOICE
    VOICE = False
    client, i, h = baslat()
    print("NOVA chat modu çıkış için exit")
    while True:
        try: q = input("Sen › ").strip()
        except (EOFError, KeyboardInterrupt): break
        if not q: continue
        if q.lower() in ("exit", "quit", "çıkış", "cikis"): break
        y = yonetim(q)
        if y:
            print(y)
            if q.lower().startswith("groq") and "sıfırlandı" in y: client, i = groq_client()
            continue
        h.append({"role": "user", "content": q})
        try:
            reply, client, i = chat(client, h, i)
            print(f"Nova › {reply}\n")
            h = history_temizle(h, reply)
        except Exception as e:
            print(f"Hata {e}")
            if h and h[-1].get("role") == "user": h.pop()


def devam_dinle(reply):
    r = (reply or "").lower()
    soru = "?" in r or re.search(r"\b(mı|mi|mu|mü)\b", r)
    sozler = ("anlayamadım", "anlamadım", "duyamadım", "tekrar", "netleştir", "açıklar mısınız", "tam olarak", "hangisi", "hangi", "söyler misiniz", "ister misiniz", "mısınız", "misiniz", "musunuz", "müsünüz")
    return bool(soru or any(x in r for x in sozler))


def komut_bekle(max_deneme=KOMUT_DENEME):
    for n in range(max_deneme):
        q = stt(dinle(8, 8))
        if q: return q
        if n < max_deneme - 1:
            k = soyle("Anlayamadım efendim tekrar söyler misiniz")
            if k: return kesme_sade(k) or komut_bekle(max_deneme - n - 1)
    soyle("Anlayamadım efendim")
    return ""


def main_agent():
    global VOICE
    VOICE = False
    config(); telegram_baslat()
    if not (TELEGRAM_TOKEN or os.getenv("TELEGRAM_BOT_TOKEN", "")): print("Telegram token yok ayarlar.json içine telegram_bot_token yaz")
    print(f"NOVA agent modu sadece Telegram Cihaz {DEVICE_NAME} Seçili {telegram_secili_cihaz()}")
    while True: time.sleep(3600)


def main_voice():
    global VOICE
    VOICE = True
    client, i, h = baslat()
    kalibre(); soyle("Merhaba")
    print("Hey Nova bekleniyor")
    while True:
        text = stt(dinle(10, 4))
        if not text or not wake_var(text): continue
        q = wake_sil(text)
        if not q:
            q = soyle("Evet efendim") or komut_bekle()
        if not q:
            print("Hey Nova bekleniyor")
            continue
        while True:
            print(f"Komut {q}")
            y = yonetim(q)
            if y:
                soyle(y)
                if q.lower().startswith("groq") and "sıfırlandı" in y: client, i = groq_client()
                break
            h.append({"role": "user", "content": q})
            try:
                reply, client, i = chat(client, h, i)
                kesme = soyle(reply); h = history_temizle(h, reply)
            except Exception as e:
                print(f"Hata {e}"); soyle("Bir hata oluştu efendim"); break
            if kesme:
                q = kesme_sade(kesme) or komut_bekle()
                if not q: break
                continue
            if not devam_dinle(reply): break
            q = komut_bekle()
            if not q: break
        print("Hey Nova bekleniyor")


if __name__ == "__main__":
    try:
        if "--agent" in sys.argv: main_agent()
        elif "--chat" in sys.argv or "-c" in sys.argv: main_chat()
        else: main_voice()
    except KeyboardInterrupt:
        print("Görüşürüz")
