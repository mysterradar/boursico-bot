import os
import re
import json
import time
import base64
import random
import threading
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

GITHUB_REPO = "mysterradar/boursico-bot"
FICHIERS_PERSISTANTS = {"portefeuille.json", "alertes.json", "watchlist.json"}

FLUX_RSS_CATALYSEURS = [
    "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
    "https://www.prnewswire.com/rss/news-releases-list.rss",
    "https://finance.yahoo.com/news/rssindex"
]

MOTS_CLES_CATALYSEURS = (
    "phase 1", "phase 2", "phase 3", "fda", "approval", "clinical", "trial",
    "merger", "acquisition", "acquire", "definitive agreement", "buyout",
    "contract", "partnership", "breakthrough", "clearance", "patent"
)

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"BoursicoBot OK")
    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()
    def log_message(self, format, *args):
        pass

def demarrer_serveur_keepalive():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

WATCHLIST_BASE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD", "NFLX", "CRM",
    "AVGO", "ORCL", "ADBE", "QCOM", "INTC", "UBER", "SHOP", "PLTR", "SNOW", "COIN",
    "VCYT", "LLY", "UNH", "JPM", "V", "MA", "DIS", "NKE", "KO", "BA",
    "MC.PA", "AIR.PA", "OR.PA", "SAN.PA", "TTE.PA", "BNP.PA", "SU.PA", "AI.PA", "SAF.PA", "RMS.PA",
    "STMPA.PA", "DG.PA", "CAP.PA", "DSY.PA", "KER.PA", "ORA.PA", "ACA.PA", "GLE.PA", "EN.PA", "VIE.PA",
    "BN.PA", "SGO.PA", "CS.PA", "RI.PA", "ML.PA", "LR.PA", "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE",
    "ALVU.PA", "AF.PA", "SOI.PA", "OVH.PA", "VLA.PA", "ATE.PA", "RUI.PA", "NK.PA", "FNAC.PA",
    "FR.PA", "GTT.PA", "NEX.PA", "SPIE.PA", "BVI.PA", "TEP.PA", "WLN.PA", "ELIS.PA", "RXL.PA", "ATO.PA"
]

SMALL_MID_CAPS_FR = [
    "ALVU.PA", "AF.PA", "SOI.PA", "OVH.PA", "VLA.PA", "ATE.PA", "RUI.PA", "NK.PA",
    "FNAC.PA", "FR.PA", "GTT.PA", "NEX.PA", "SPIE.PA", "BVI.PA", "TEP.PA", "WLN.PA",
    "ELIS.PA", "RXL.PA", "ATO.PA", "ABVX.PA", "DBV.PA", "NANO.PA", "ALCLS.PA", "ALMDG.PA",
    "ALBDM.PA", "ALMII.PA", "ALPRI.PA", "ALTRN.PA", "ALSTW.PA", "SESG.PA", "ERF.PA", "SCR.PA"
]

def charger_cles():
    tg = os.environ.get("TELEGRAM_TOKEN")
    gm = os.environ.get("GEMINI_API_KEY")
    if tg and gm:
        return tg.strip(), gm.strip()
    with open("cles.txt", "r") as f:
        lignes = [l.strip() for l in f if l.strip()]
    return lignes[0], lignes[1]

TELEGRAM_TOKEN, GEMINI_API_KEY = charger_cles()
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
DEFAULT_CHAT_ID = os.environ.get("CHAT_ID", "").strip()

def obtenir_chat_id():
    if DEFAULT_CHAT_ID:
        return DEFAULT_CHAT_ID
    if os.path.exists("chat_id.txt"):
        with open("chat_id.txt", "r") as f:
            cid = f.read().strip()
            if cid:
                return cid
    return ""

def _push_fichier_github(nom_fichier, contenu_str):
    if not GITHUB_TOKEN:
        return
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{nom_fichier}"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }
    try:
        sha = None
        r_get = requests.get(url, headers=headers, timeout=10)
        if r_get.status_code == 200:
            sha = r_get.json().get("sha")
        payload = {
            "message": f"Auto-save {nom_fichier}",
            "content": base64.b64encode(contenu_str.encode("utf-8")).decode("utf-8"),
            "branch": "main"
        }
        if sha:
            payload["sha"] = sha
        r_put = requests.put(url, headers=headers, json=payload, timeout=15)
        if r_put.status_code in (200, 201):
            print(f"☁️ Sauvegarde GitHub OK : {nom_fichier}")
        else:
            print(f"[Erreur GitHub PUT {nom_fichier}] {r_put.status_code} {r_put.text[:120]}")
    except Exception as e:
        print(f"[Erreur sync GitHub {nom_fichier}] {e}")

def restaurer_depuis_github():
    if not GITHUB_TOKEN:
        return
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }
    for nom_fichier in FICHIERS_PERSISTANTS:
        try:
            url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{nom_fichier}"
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                b64 = r.json().get("content", "")
                contenu = base64.b64decode(b64).decode("utf-8")
                with open(nom_fichier, "w", encoding="utf-8") as f:
                    f.write(contenu)
                print(f"📥 Restauré depuis GitHub : {nom_fichier}")
        except Exception as e:
            print(f"[Erreur restauration GitHub {nom_fichier}] {e}")

def charger_json(nom_fichier, defaut):
    if os.path.exists(nom_fichier):
        try:
            with open(nom_fichier, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return defaut

def sauvegarder_json(nom_fichier, data):
    contenu_str = json.dumps(data, indent=2, ensure_ascii=False)
    with open(nom_fichier, "w", encoding="utf-8") as f:
        f.write(contenu_str)
    if nom_fichier in FICHIERS_PERSISTANTS and GITHUB_TOKEN:
        threading.Thread(target=_push_fichier_github, args=(nom_fichier, contenu_str), daemon=True).start()

_CACHE_MODELES = {"liste": None, "expire": 0}

def lister_modeles_disponibles():
    if _CACHE_MODELES["liste"] and time.time() < _CACHE_MODELES["expire"]:
        return _CACHE_MODELES["liste"]
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": GEMINI_API_KEY},
            timeout=10
        )
        data = r.json()
        dispos = []
        for m in data.get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                nom = m["name"].replace("models/", "")
                if any(v in nom for v in ["gemini-3.5", "gemini-3", "gemini-4"]) and ("flash" in nom or "pro" in nom):
                    dispos.append(nom)
        priorite = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro", "gemini-3.0-flash"]
        ordonnes = [p for p in priorite if p in dispos] + [d for d in dispos if d not in priorite]
        resultat = ordonnes if ordonnes else ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
        _CACHE_MODELES["liste"] = resultat
        _CACHE_MODELES["expire"] = time.time() + 3600
        return resultat
    except Exception:
        return ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

def demander_ia(prompt):
    modeles = lister_modeles_disponibles()
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY}
    data = {"contents": [{"parts": [{"text": prompt}]}]}
    dernier_res = None
    for modele in modeles[:5]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"
        for essai in range(3):
            try:
                r = requests.post(url, headers=headers, json=data, timeout=35)
                res = r.json()
                dernier_res = res
                if "candidates" in res and res["candidates"]:
                    return res["candidates"][0]["content"]["parts"][0]["text"]
                if r.status_code in (429, 500, 503):
                    time.sleep(3 * (essai + 1))
                    continue
                break
            except Exception as e:
                dernier_res = str(e)
                time.sleep(3)
    return f"⚠️ Serveurs IA temporairement saturés : {dernier_res}"

def calculer_ema(valeurs, periode):
    k = 2 / (periode + 1)
    ema = [sum(valeurs[:periode]) / periode]
    for prix in valeurs[periode:]:
        ema.append(prix * k + ema[-1] * (1 - k))
    return ema

_YF_SESSION = requests.Session()
_YF_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json"
})

def analyser_donnees_marche(ticker):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=6mo&interval=1d&includePrePost=true"
    for tentative in range(2):
        try:
            r = _YF_SESSION.get(url, timeout=15)
            if r.status_code == 429:
                time.sleep(5)
                continue
            if not r.ok:
                return None
            data = r.json()
            results = data.get("chart", {}).get("result")
            if not results:
                return None
            result = results[0]
            meta = result.get("meta", {})
            nom_complet = meta.get("longName") or meta.get("shortName") or ticker
            devise = meta.get("currency", "USD")
            raw_exch = meta.get("exchangeName", "")
            map_exch = {"NYQ": "NYSE", "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "GER": "XETRA", "PAR": "Euronext Paris"}
            place = "Euronext Paris" if ticker.endswith(".PA") else map_exch.get(raw_exch, raw_exch or "NASDAQ/NYSE")

            quote = result.get("indicators", {}).get("quote", [{}])[0]
            closes = [c for c in quote.get("close", []) if c is not None]
            lows = [l for l in quote.get("low", []) if l is not None]
            highs = [h for h in quote.get("high", []) if h is not None]
            volumes = [v for v in quote.get("volume", []) if v is not None]

            if len(closes) < 35:
                return None

            est_premarket = False
            pre_price = meta.get("preMarketPrice")
            pre_pct = meta.get("preMarketChangePercent")
            reg_price = meta.get("regularMarketPrice")
            market_state = meta.get("marketState", "")

            if pre_price and market_state in ("PRE", "PREPRE"):
                cours = float(pre_price)
                est_premarket = True
                place = f"{place} • Pre-Market"
            elif reg_price:
                cours = float(reg_price)
            else:
                cours = closes[-1]

            series_closes = closes[:-1] + [cours] if est_premarket else closes
            cloture_veille = reg_price if est_premarket and reg_price else (meta.get("chartPreviousClose") or (series_closes[-2] if len(series_closes) >= 2 else cours))

            if est_premarket and pre_pct is not None:
                var_pct = round(float(pre_pct), 2)
            elif cloture_veille:
                var_pct = round(((cours - cloture_veille) / cloture_veille) * 100, 2)
            else:
                var_pct = 0.0

            vol_actuel = (meta.get("preMarketVolume") or 0) if est_premarket else (volumes[-1] if volumes else 0)
            vol_hist = volumes[-21:-1] if len(volumes) >= 21 else volumes[:-1]
            vol_moy20 = (sum(vol_hist) / len(vol_hist)) if vol_hist else 0
            vol_ratio = round(vol_actuel / vol_moy20, 1) if vol_moy20 > 0 else 1.0

            last_20 = series_closes[-20:]
            sma20 = sum(last_20) / 20
            variance = sum((x - sma20) ** 2 for x in last_20) / 20
            std = variance ** 0.5
            boll_sup = sma20 + 2 * std
            boll_inf = sma20 - 2 * std

            ema12 = calculer_ema(series_closes, 12)
            ema26 = calculer_ema(series_closes, 26)
            diff = len(ema12) - len(ema26)
            macd_line = [ema12[i + diff] - ema26[i] for i in range(len(ema26))]
            signal_line = calculer_ema(macd_line, 9)

            macd = macd_line[-1]
            signal = signal_line[-1]
            hist = macd - signal
            hist_prev = macd_line[-2] - signal_line[-2]

            support = min(lows[-63:])
            resistance = max(highs[-63:])

            return {
                "ticker": ticker, "nom": nom_complet, "devise": devise, "marche": place,
                "premarket": est_premarket, "cours": round(cours, 2), "var_pct": var_pct,
                "vol_ratio": vol_ratio, "sma20": round(sma20, 2),
                "boll_sup": round(boll_sup, 2), "boll_inf": round(boll_inf, 2),
                "macd": round(macd, 3), "signal": round(signal, 3),
                "hist": round(hist, 3), "hist_prev": round(hist_prev, 3),
                "support": round(support, 2), "resistance": round(resistance, 2),
            }
        except Exception as e:
            if tentative == 1:
                print(f"[Erreur calcul {ticker}] {e}")
            time.sleep(2)
    return None

def formater_fiche_opportunite(d, titre="📈 OPPORTUNITÉ D'ACHAT DÉTECTÉE", note_news=""):
    sym = "€" if d["devise"] == "EUR" else "$"
    cours = d["cours"]
    achat_bas = round(max(cours * 0.975, min(cours * 0.99, d["boll_inf"] * 1.005)), 2)
    achat_haut = round(cours * 1.005, 2)
    if achat_bas >= achat_haut:
        achat_bas = round(achat_haut * 0.985, 2)
    objectif_brut = max(d["resistance"], cours * 1.06)
    objectif = round(min(objectif_brut, cours * 1.25), 2)
    sl_haut = round(max(cours * 0.945, min(d["support"] * 0.99, achat_bas * 0.965)), 2)
    sl_bas = round(max(cours * 0.93, sl_haut * 0.985), 2)
    if sl_bas >= sl_haut:
        sl_bas = round(sl_haut * 0.985, 2)
    rr = round(max(objectif - cours, 0.01) / max(cours - sl_haut, 0.01), 1)
    infos_vol = f" ({d['var_pct']:+}% | Vol {d['vol_ratio']}x)" if d.get("vol_ratio", 1) >= 2.0 else f" ({d.get('var_pct', 0):+}%)"
    bloc_news = f"\n📰 Catalyseur : {note_news}" if note_news else ""

    return (
        f"{titre}\n"
        f"🏢 Action : {d['nom']} ({d['ticker']})\n"
        f"🏛️ Marché : {d['marche']}\n"
        f"💵 Cours actuel : {cours} {sym}{infos_vol}\n"
        f"🟢 Fourchette d'achat : {achat_bas} {sym} – {achat_haut} {sym}\n"
        f"🎯 Objectif de cours : {objectif} {sym}\n"
        f"🛑 Stop-Loss : {sl_bas} {sym} – {sl_haut} {sym}\n"
        f"⚖️ Ratio Gain/Risque : {rr}x{bloc_news}"
    )

def obtenir_watchlist_complete():
    perso = charger_json("watchlist.json", [])
    return list(dict.fromkeys(WATCHLIST_BASE + perso))

def decouvrir_actions_marche():
    screeners = [
        "day_gainers", "eu_day_gainers", "aggressive_small_caps",
        "small_cap_gainers", "day_losers", "most_actives",
        "growth_technology_stocks", "undervalued_growth_stocks",
        "eu_day_losers", "eu_most_actives"
    ]
    trouves = []
    for scr in screeners:
        try:
            url = f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?scrIds={scr}&count=30"
            r = _YF_SESSION.get(url, timeout=10)
            if r.ok:
                quotes = r.json().get("finance", {}).get("result", [{}])[0].get("quotes", [])
                for q in quotes:
                    sym = q.get("symbol", "")
                    prix = q.get("regularMarketPrice", 0)
                    if sym and "-" not in sym and prix >= 1.5 and ("." not in sym or sym.endswith((".PA", ".DE", ".AS"))):
                        trouves.append(sym)
        except Exception:
            pass
        time.sleep(0.25)
    return list(dict.fromkeys(trouves))

def scanner_catalyseurs_rss(chat_id, force=False):
    date_str = datetime.now().strftime("%Y-%m-%d")
    scans = charger_json("scans_envoyes.json", {})
    deja_envoyes = set(scans.get(date_str, []))
    pattern_ticker = re.compile(r"\((?:NASDAQ|NYSE|AMEX|NYSE American)\s*:\s*([A-Z]{2,5})\)", re.IGNORECASE)
    candidats = {}

    for flux_url in FLUX_RSS_CATALYSEURS:
        try:
            r = _YF_SESSION.get(flux_url, timeout=10)
            if not r.ok:
                continue
            root = ET.fromstring(r.content)
            for item in root.findall(".//item")[:40]:
                titre = (item.findtext("title") or "").strip()
                desc = (item.findtext("description") or "").strip()
                texte_complet = f"{titre} {desc}"
                if not any(mc in texte_complet.lower() for mc in MOTS_CLES_CATALYSEURS):
                    continue
                for match in pattern_ticker.findall(texte_complet):
                    tk = match.upper()
                    if tk not in candidats:
                        candidats[tk] = titre[:160]
        except Exception as e:
            print(f"[Erreur RSS] {e}")

    trouvees = 0
    for tk, titre_news in list(candidats.items())[:25]:
        if not force and tk in deja_envoyes:
            continue
        time.sleep(0.3)
        d = analyser_donnees_marche(tk)
        if not d:
            continue
        if d.get("var_pct", 0) >= 8.0:
            fiche = formater_fiche_opportunite(
                d,
                titre=f"📰 CATALYSEUR PRE-MARKET (+{d['var_pct']}%)",
                note_news=titre_news
            )
            envoyer_message_telegram(chat_id, fiche)
            deja_envoyes.add(tk)
            scans[date_str] = list(deja_envoyes)
            sauvegarder_json("scans_envoyes.json", scans)
            trouvees += 1
            if trouvees >= 3:
                break
    return trouvees

def evaluer_signal_achat(d):
    if not d:
        return None
    cours = d["cours"]
    var_pct = d.get("var_pct", 0)
    maintenant = datetime.now()
    fenetre_premarket = (12 <= maintenant.hour < 15) or (maintenant.hour == 15 and maintenant.minute <= 35)

    # 1. Décollage Pre-Market US entre 12h00 et 15h35 (>= +8%, sans plafond haut)
    if d.get("premarket") and fenetre_premarket and var_pct >= 8.0:
        return f"🌅 DÉCOLLAGE PRE-MARKET US (+{var_pct}%)"

    potentiel = d["resistance"] >= cours * 1.04

    # 2. Décollage Momentum + Volume anormal en séance (+8% à +25% avec volume >= 3x la moyenne 20j)
    decollage_momentum = (8.0 <= var_pct <= 25.0) and (d.get("vol_ratio", 0) >= 3.0) and (cours > d["sma20"])
    if decollage_momentum and potentiel:
        return f"🚀 DÉCOLLAGE MOMENTUM (+{var_pct}% | Vol {d['vol_ratio']}x)"

    # 3. Rebond technique sur support / Bollinger basse ou croisement MACD haussier
    zone_basse = (cours <= d["support"] * 1.05) or (cours <= d["boll_inf"] * 1.03)
    macd_reprend = d["hist"] > d["hist_prev"]
    tendance_hausse = (cours > d["sma20"]) and (d["hist"] > 0) and (d["hist_prev"] <= 0)
    if ((zone_basse and macd_reprend) or tendance_hausse) and potentiel:
        return "📈 OPPORTUNITÉ D'ACHAT DÉTECTÉE"

    return None

_TG_SESSION = requests.Session()

def envoyer_message_telegram(chat_id, texte):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for chunk in [texte[i:i+4000] for i in range(0, len(texte), 4000)]:
        try:
            _TG_SESSION.post(url, json={"chat_id": chat_id, "text": chunk}, timeout=15)
        except Exception as e:
            print(f"[Erreur envoi Telegram] {e}")

def scanner_opportunites(chat_id, force=False):
    date_str = datetime.now().strftime("%Y-%m-%d")
    scans = charger_json("scans_envoyes.json", {})
    deja_envoyes = set(scans.get(date_str, []))
    decouvertes = decouvrir_actions_marche()
    actions = list(dict.fromkeys(decouvertes + obtenir_watchlist_complete()))
    if not force and datetime.now().hour < 12:
        actions = [a for a in actions if "." in a]
    random.shuffle(actions)
    trouvees = 0
    for ticker in actions[:110]:
        if not force and ticker in deja_envoyes:
            continue
        time.sleep(0.3)
        d = analyser_donnees_marche(ticker)
        titre_signal = evaluer_signal_achat(d)
        if titre_signal:
            envoyer_message_telegram(chat_id, formater_fiche_opportunite(d, titre=titre_signal))
            deja_envoyes.add(ticker)
            scans[date_str] = list(deja_envoyes)
            sauvegarder_json("scans_envoyes.json", scans)
            trouvees += 1
            if trouvees >= 3:
                break
    return trouvees

def generer_top_smallcaps_fr():
    perso_fr = [t for t in charger_json("watchlist.json", []) if t.endswith(".PA")]
    candidats = list(dict.fromkeys(SMALL_MID_CAPS_FR + perso_fr))
    classement = []
    for ticker in candidats:
        time.sleep(0.35)
        d = analyser_donnees_marche(ticker)
        if not d or d["cours"] <= 0:
            continue
        potentiel_pct = ((d["resistance"] - d["cours"]) / d["cours"]) * 100
        if potentiel_pct < 3.0:
            continue
        score = potentiel_pct
        if d["cours"] <= d["boll_inf"] * 1.04:
            score += 6.0
        if d["cours"] <= d["support"] * 1.06:
            score += 5.0
        if d["hist"] > d["hist_prev"]:
            score += 4.0
        if d["cours"] > d["sma20"] and d["hist"] > 0:
            score += 3.0
        if d.get("vol_ratio", 0) >= 2.5 and d.get("var_pct", 0) >= 4.0:
            score += 5.0
        classement.append((score, potentiel_pct, d))
    classement.sort(key=lambda x: x[0], reverse=True)
    top3 = classement[:3]
    if not top3:
        return "🇫🇷 TOP SMALL & MID CAPS FR (17h00) : Aucune configuration technique nette détectée aujourd'hui."
    lignes = ["🇫🇷 TOP 3 OPPORTUNITÉS SMALL & MID CAPS FR (17h00)"]
    for idx, (score, pot, d) in enumerate(top3, 1):
        lignes.append(formater_fiche_opportunite(d, titre=f"#{idx} • Potentiel : +{round(pot, 1)}%"))
    return "\n\n".join(lignes)

def generer_point_marche(zone):
    if zone == "europe":
        cac = analyser_donnees_marche("^FCHI")
        dax = analyser_donnees_marche("^GDAXI")
        contexte = f"CAC 40: {cac} | DAX: {dax}"
        titre = "🇪🇺 POINT MARCHÉ EUROPE"
    else:
        sp = analyser_donnees_marche("^GSPC")
        ndq = analyser_donnees_marche("^IXIC")
        contexte = f"S&P 500: {sp} | Nasdaq: {ndq}"
        titre = "🇺🇸 POINT MARCHÉ WALL STREET"
    prompt = (
        f"Rédige {titre} en 6 lignes maximum, ultra-direct et chiffré (pas de blabla). "
        f"Pour chaque indice : cours actuel, tendance vs SMA20, support, résistance, et 1 action clé à surveiller aujourd'hui. "
        f"Données : {contexte}"
    )
    return demander_ia(prompt)

def rechercher_ticker(requete):
    url = "https://query1.finance.yahoo.com/v1/finance/search"
    params = {"q": requete, "quotesCount": 6, "newsCount": 0}
    try:
        r = _YF_SESSION.get(url, params=params, timeout=10)
        if not r.ok:
            return "❌ Erreur lors de la recherche Yahoo Finance."
        quotes = r.json().get("quotes", [])
        actions = [q for q in quotes if q.get("quoteType") in ("EQUITY", "ETF")]
        if not actions:
            return f"🔍 Aucun résultat trouvé pour « {requete} »."
        map_exch = {"NYQ": "NYSE", "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "GER": "XETRA", "PAR": "Euronext Paris"}
        lignes = [f"🔍 RÉSULTATS POUR « {requete.upper()} » :"]
        for q in actions[:5]:
            sym = q.get("symbol", "")
            nom = q.get("shortname") or q.get("longname") or sym
            exch = q.get("exchange", "")
            place = "Euronext Paris" if sym.endswith(".PA") else map_exch.get(exch, exch)
            lignes.append(f"• {sym} — {nom} ({place})")
        lignes.append("\n💡 Utilise /analyse TICKER ou /ajouter TICKER.")
        return "\n".join(lignes)
    except Exception as e:
        return f"❌ Impossible d'effectuer la recherche : {e}"

def generer_bilan_hebdo():
    ptf = charger_json("portefeuille.json", {})
    if not ptf:
        return "📊 BILAN PORTEFEUILLE : Aucune position suivie actuellement (/achat TICKER PRIX)."
    lignes = ["📊 BILAN DU PORTEFEUILLE SUIVI"]
    perfs = []
    for tk, pos in ptf.items():
        d = analyser_donnees_marche(tk)
        pru = pos["pru"]
        if d:
            cours = d["cours"]
            sym = "€" if d["devise"] == "EUR" else "$"
            perf_pct = round(((cours - pru) / pru) * 100, 2)
            diff_val = round(cours - pru, 2)
            perfs.append((perf_pct, tk))
            icone = "🟢" if perf_pct >= 0 else "🔴"
            securise = " 🛡️" if pos.get("sl", 0) >= pru else ""
            lignes.append(f"{icone} {tk} : {perf_pct:+}% ({diff_val:+} {sym}) | PRU {pru} → {cours} {sym} | SL {pos.get('sl')}{securise}")
        else:
            lignes.append(f"⚪ {tk} : PRU {pru} (cours indisponible)")
    if perfs:
        perfs.sort(reverse=True)
        moyenne = round(sum(p[0] for p in perfs) / len(perfs), 2)
        lignes.append(f"\n📈 Performance moyenne : {moyenne:+}%")
        lignes.append(f"🏆 Top ligne : {perfs[0][1]} ({perfs[0][0]:+}%)")
        if len(perfs) > 1:
            lignes.append(f"📉 Lanterne rouge : {perfs[-1][1]} ({perfs[-1][0]:+}%)")
    return "\n".join(lignes)

def verifier_alertes_et_ventes(chat_id):
    alertes = charger_json("alertes.json", [])
    restantes = []
    modif_alertes = False
    for al in alertes:
        d = analyser_donnees_marche(al["ticker"])
        if not d:
            restantes.append(al)
            continue
        cible = al["prix"]
        sens = al.get("sens", "haut")
        declenche = (sens == "haut" and d["cours"] >= cible) or (sens == "bas" and d["cours"] <= cible)
        if declenche:
            envoyer_message_telegram(chat_id, f"🔔 ALERTE PRIX : {al['ticker']} a atteint {d['cours']} (cible : {cible}) !")
            modif_alertes = True
        else:
            restantes.append(al)
    if modif_alertes:
        sauvegarder_json("alertes.json", restantes)

    ptf = charger_json("portefeuille.json", {})
    modif_ptf = False
    for ticker, pos in list(ptf.items()):
        d = analyser_donnees_marche(ticker)
        if not d:
            continue
        cours = d["cours"]
        pru = pos["pru"]
        tp = pos.get("tp")
        sl = pos.get("sl")
        perf = round(((cours - pru) / pru) * 100, 2)
        max_cours = pos.get("max_cours", max(pru, cours))
        trail_pct = pos.get("trail_pct")
        if trail_pct is None:
            trail_pct = round((pru - sl) / pru, 4) if (sl and sl < pru) else 0.05
            pos["trail_pct"] = trail_pct
            modif_ptf = True

        if cours > max_cours:
            max_cours = cours
            pos["max_cours"] = max_cours
            modif_ptf = True
            if sl and perf >= 1.5:
                nouveau_sl = round(max_cours * (1 - trail_pct), 2)
                if nouveau_sl > sl:
                    ancien_sl = sl
                    sl = nouveau_sl
                    pos["sl"] = sl
                    modif_ptf = True
                    if ancien_sl < pru <= sl and not pos.get("breakeven_notifie"):
                        envoyer_message_telegram(chat_id, f"🛡️ TRAILING STOP (SÉCURISÉ) : {ticker} monte à {cours} (+{perf}%).\nTon Stop-Loss remonte à {sl} (au-dessus de ton PRU {pru}) : plus de perte possible !")
                        pos["breakeven_notifie"] = True
                    elif sl >= ancien_sl * 1.01:
                        envoyer_message_telegram(chat_id, f"📈 TRAILING STOP REMONTÉ : {ticker} atteint un plus haut à {cours} (+{perf}%).\nNouveau Stop-Loss : {sl} (ancien : {ancien_sl}).")

        if tp and cours >= tp:
            envoyer_message_telegram(chat_id, f"💰 OBJECTIF ATTEINT (TP) : {ticker} à {cours} (PRU {pru}, +{perf}%). Pense à encaisser !")
            del ptf[ticker]
            modif_ptf = True
        elif sl and cours <= sl:
            tag = "TRAILING STOP" if sl >= pru else "STOP-LOSS"
            envoyer_message_telegram(chat_id, f"🛑 {tag} TOUCHÉ : {ticker} à {cours} (PRU {pru}, {perf:+}%). Clôture recommandée.")
            del ptf[ticker]
            modif_ptf = True
        elif perf >= 3.0 and cours >= d["boll_sup"] and d["hist"] < d["hist_prev"] and not pos.get("alerte_tech"):
            envoyer_message_telegram(chat_id, f"⚠️ SIGNAL RETOURNEMENT EN GAIN : {ticker} à {cours} (+{perf}%) touche la Bollinger haute avec ralentissement MACD.")
            pos["alerte_tech"] = True
            modif_ptf = True
    if modif_ptf:
        sauvegarder_json("portefeuille.json", ptf)

def traiter_message(chat_id, texte):
    t = texte.strip()
    parts = t.split()
    cmd = parts[0].lower()

    if cmd == "/start":
        msg = (
            f"🤖 AlphaTrader IA actif (24h/24 + News Pre-Market + Backup GitHub) !\n"
            f"🆔 Ton Chat ID : `{chat_id}`\n\n"
            "Commandes :\n"
            "• /analyse TICKER : Fiche complète chiffrée\n"
            "• /recherche NOM : Trouver le ticker d'une action\n"
            "• /scan : Détection immédiate (News RSS + Pre-Market + Rebonds)\n"
            "• /smallcaps : Top 3 Small & Mid Caps FR\n"
            "• /matin | /us : Point marché Europe / US\n"
            "• /achat TICKER PRIX [TP] [SL] : Ajouter au portefeuille\n"
            "• /vente TICKER : Clôturer une ligne\n"
            "• /portefeuille | /bilan : Positions et bilan complet\n"
            "• /alerte TICKER PRIX : Créer une alerte de cours\n"
            "• /alertes | /suppr TICKER : Gérer mes alertes\n"
            "• /ajouter TICKER | /retirer TICKER | /liste : Watchlist"
        )
        envoyer_message_telegram(chat_id, msg)
    elif cmd == "/analyse" and len(parts) >= 2:
        d = analyser_donnees_marche(parts[1].upper())
        envoyer_message_telegram(chat_id, formater_fiche_opportunite(d, titre="📊 ANALYSE TECHNIQUE") if d else f"❌ Données indisponibles pour {parts[1].upper()}.")
    elif cmd == "/recherche" and len(parts) >= 2:
        envoyer_message_telegram(chat_id, rechercher_ticker(" ".join(parts[1:])))
    elif cmd == "/scan":
        envoyer_message_telegram(chat_id, "🔍 Scan du marché et des communiqués en cours...")
        n_rss = scanner_catalyseurs_rss(chat_id, force=True)
        n_tech = scanner_opportunites(chat_id, force=True)
        if n_rss + n_tech == 0:
            envoyer_message_telegram(chat_id, "Aucune nouvelle opportunité franche détectée à cet instant.")
    elif cmd == "/smallcaps":
        envoyer_message_telegram(chat_id, "🔍 Analyse des Small & Mid Caps françaises en cours...")
        envoyer_message_telegram(chat_id, generer_top_smallcaps_fr())
    elif cmd == "/matin":
        envoyer_message_telegram(chat_id, generer_point_marche("europe"))
    elif cmd == "/us":
        envoyer_message_telegram(chat_id, generer_point_marche("us"))
    elif cmd == "/bilan":
        envoyer_message_telegram(chat_id, generer_bilan_hebdo())
    elif cmd == "/achat" and len(parts) >= 3:
        ticker = parts[1].upper()
        pru = float(parts[2].replace(",", "."))
        tp = float(parts[3].replace(",", ".")) if len(parts) >= 4 else round(pru * 1.08, 2)
        sl = float(parts[4].replace(",", ".")) if len(parts) >= 5 else round(pru * 0.95, 2)
        trail_pct = round((pru - sl) / pru, 4) if sl < pru else 0.05
        ptf = charger_json("portefeuille.json", {})
        ptf[ticker] = {"pru": pru, "tp": tp, "sl": sl, "max_cours": pru, "trail_pct": trail_pct}
        sauvegarder_json("portefeuille.json", ptf)
        envoyer_message_telegram(chat_id, f"✅ Position enregistrée : {ticker} à {pru}\n🎯 TP : {tp} | 🛑 Trailing SL : {sl} (-{round(trail_pct*100, 1)}% suiveur)")
    elif cmd == "/vente" and len(parts) >= 2:
        ticker = parts[1].upper()
        ptf = charger_json("portefeuille.json", {})
        if ticker in ptf:
            del ptf[ticker]
            sauvegarder_json("portefeuille.json", ptf)
            envoyer_message_telegram(chat_id, f"✅ Position {ticker} retirée du suivi.")
        else:
            envoyer_message_telegram(chat_id, f"ℹ️ {ticker} n'est pas dans ton portefeuille.")
    elif cmd == "/portefeuille":
        ptf = charger_json("portefeuille.json", {})
        if not ptf:
            envoyer_message_telegram(chat_id, "💼 Ton portefeuille suivi est vide (/achat TICKER PRIX).")
        else:
            lignes = ["💼 PORTEFEUILLE SUIVI (Trailing Stop actif) :"]
            for tk, p in ptf.items():
                d = analyser_donnees_marche(tk)
                actuel = f" → Actuel : {d['cours']} ({round(((d['cours'] - p['pru']) / p['pru']) * 100, 2):+}%)" if d else ""
                securise = " 🛡️" if p.get("sl", 0) >= p["pru"] else ""
                lignes.append(f"• {tk} : PRU {p['pru']} | TP {p['tp']} | SL {p['sl']}{securise}{actuel}")
            envoyer_message_telegram(chat_id, "\n".join(lignes))
    elif cmd == "/alerte" and len(parts) >= 3:
        ticker = parts[1].upper()
        cible = float(parts[2].replace(",", "."))
        d = analyser_donnees_marche(ticker)
        sens = "haut" if (not d or cible >= d["cours"]) else "bas"
        alertes = charger_json("alertes.json", [])
        alertes.append({"ticker": ticker, "prix": cible, "sens": sens})
        sauvegarder_json("alertes.json", alertes)
        envoyer_message_telegram(chat_id, f"🔔 Alerte enregistrée sur {ticker} à {cible}.")
    elif cmd == "/alertes":
        alertes = charger_json("alertes.json", [])
        envoyer_message_telegram(chat_id, "Aucune alerte active." if not alertes else "🔔 ALERTES ACTIVES :\n" + "\n".join([f"• {a['ticker']} : {a['prix']}" for a in alertes]))
    elif cmd == "/suppr" and len(parts) >= 2:
        ticker = parts[1].upper()
        sauvegarder_json("alertes.json", [a for a in charger_json("alertes.json", []) if a["ticker"] != ticker])
        envoyer_message_telegram(chat_id, f"🗑️ Alertes supprimées pour {ticker}.")
    elif cmd == "/ajouter" and len(parts) >= 2:
        ticker = parts[1].upper()
        wl = charger_json("watchlist.json", [])
        if ticker not in wl:
            wl.append(ticker)
            sauvegarder_json("watchlist.json", wl)
        envoyer_message_telegram(chat_id, f"➕ {ticker} ajouté à ta watchlist.")
    elif cmd == "/retirer" and len(parts) >= 2:
        ticker = parts[1].upper()
        sauvegarder_json("watchlist.json", [x for x in charger_json("watchlist.json", []) if x != ticker])
        envoyer_message_telegram(chat_id, f"➖ {ticker} retiré de ta watchlist.")
    elif cmd == "/liste":
        wl = obtenir_watchlist_complete()
        envoyer_message_telegram(chat_id, f"📋 Watchlist ({len(wl)} valeurs) :\n" + ", ".join(wl))
    else:
        envoyer_message_telegram(chat_id, "❓ Commande non reconnue. Tape /start pour voir les commandes boursières.")

def main():
    threading.Thread(target=demarrer_serveur_keepalive, daemon=True).start()
    restaurer_depuis_github()
    if DEFAULT_CHAT_ID:
        print(f"🆔 Chat ID chargé depuis les variables d'environnement : {DEFAULT_CHAT_ID}")
    while True:
        try:
            me = _TG_SESSION.get(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getMe", timeout=15).json()
            print(f"✅ Connecté avec succès au Bot Telegram : @{me.get('result', {}).get('username', 'Bot')}")
            break
        except Exception as e:
            print(f"[Tentative connexion Telegram] {e}")
            time.sleep(5)

    print("🚀 BoursicoBot est en ligne 24h/24 !")
    last_id = 0
    dernier_scan = 0
    dernier_rss = 0
    dernier_check_alertes = 0
    dernier_matin = ""
    dernier_us = ""
    dernier_smallcaps = ""
    dernier_bilan = ""

    while True:
        try:
            r = _TG_SESSION.get(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates",
                params={"offset": last_id + 1, "timeout": 15},
                timeout=25
            ).json()
            for upd in r.get("result", []):
                last_id = upd["update_id"]
                msg = upd.get("message", {})
                chat_id = msg.get("chat", {}).get("id")
                texte = msg.get("text", "")
                if chat_id and texte:
                    with open("chat_id.txt", "w") as f:
                        f.write(str(chat_id))
                    traiter_message(chat_id, texte)

            chat_id = obtenir_chat_id()
            if chat_id:
                maintenant = datetime.now()
                date_str = maintenant.strftime("%Y-%m-%d")
                heure_str = maintenant.strftime("%H:%M")
                ts = time.time()

                if maintenant.weekday() < 5:
                    if "08:40" <= heure_str <= "11:00" and dernier_matin != date_str:
                        envoyer_message_telegram(chat_id, generer_point_marche("europe"))
                        dernier_matin = date_str
                    if "15:10" <= heure_str <= "16:30" and dernier_us != date_str:
                        envoyer_message_telegram(chat_id, generer_point_marche("us"))
                        dernier_us = date_str
                    if "17:00" <= heure_str <= "17:45" and dernier_smallcaps != date_str:
                        envoyer_message_telegram(chat_id, generer_top_smallcaps_fr())
                        dernier_smallcaps = date_str
                    if maintenant.weekday() == 4 and "17:35" <= heure_str <= "18:15" and dernier_bilan != date_str:
                        envoyer_message_telegram(chat_id, generer_bilan_hebdo())
                        dernier_bilan = date_str
                    # Scan RSS catalyseurs toutes les 5 min entre 11h30 et 16h00
                    if ((maintenant.hour == 11 and maintenant.minute >= 30) or (12 <= maintenant.hour <= 16)) and ts - dernier_rss >= 300:
                        scanner_catalyseurs_rss(chat_id)
                        dernier_rss = ts
                    if 8 <= maintenant.hour <= 22 and ts - dernier_scan >= 1200:
                        scanner_opportunites(chat_id)
                        dernier_scan = ts

                if ts - dernier_check_alertes >= 300:
                    verifier_alertes_et_ventes(chat_id)
                    dernier_check_alertes = ts
        except Exception as e:
            if "Read timed out" not in str(e):
                print(f"[Erreur boucle] {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
