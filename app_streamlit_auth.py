
# app_streamlit.py
# -*- coding: utf-8 -*-
# Executive Summary – Streamlit (tuiles) + Recette + Stock auto + Historique + DLC + Sauvegarde JSON
# Lancer : streamlit run app_streamlit.py

import streamlit as st

# ---------- Auth simple (INSERTED BY ASSISTANT) ----------
import os as _os
try:
    _default_pwd = st.secrets.get("password", None)
except Exception:
    _default_pwd = None
if not _default_pwd:
    # fallback local password (change it if needed)
    _default_pwd = _os.environ.get("APP_PASSWORD") or "mader_local_dev"

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:
    st.markdown("## 🔐 Connexion requise")
    pwd = st.text_input("Mot de passe", type="password", key="__pwd_input")
    col_ok, col_help = st.columns([1,3])
    with col_ok:
        if st.button("Se connecter", key="__btn_connect"):
            if pwd == _default_pwd:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Mot de passe incorrect.")
    with col_help:
        st.markdown("Pour modifier le mot de passe sans toucher le code, définis `password = \"ton_mot_de_passe\"` dans `.streamlit/secrets.toml` ou une variable d'environnement `APP_PASSWORD`.")
    st.stop()
# ---------- end auth ----------

import pandas as pd
import json, re
from typing import List, Dict, Any, Tuple
from datetime import date, timedelta, datetime
from pathlib import Path

# -------- Paramètres fiscaux / business --------
TVA_VENTES = 0.10
TVA_MATIERES = 0.055
PFU_TAUX = 0.30
HOLDING_QPFC = 0.05
IS_TAUX = 0.25
FALAFEL_ING_NAME = "Falafels (3 pcs)"

# ---------- Recette falafel par défaut ----------
DEFAULT_FALAFEL_RECIPE = {
    "yield_pieces": 74,
    "g_per_piece": 27,
    "components": [
        {"name":"Pois chiches secs","qty":1000,"unit":"g","price_per_kg":5.00,"price_per_unit":None,"note":""},
        {"name":"Ail","qty":200,"unit":"g","price_per_kg":9.50,"price_per_unit":None,"note":"≈16 gousses"},
        {"name":"Oignons blancs","qty":400,"unit":"g","price_per_kg":2.00,"price_per_unit":None,"note":"≈4 pièces"},
        {"name":"Persil","qty":1,"unit":"unit","price_per_kg":None,"price_per_unit":0.25,"note":"≈70 g / botte"},
        {"name":"Coriandre","qty":1,"unit":"unit","price_per_kg":None,"price_per_unit":0.25,"note":"≈70 g / botte"},
        {"name":"Épices (sel, cumin)","qty":1,"unit":"unit","price_per_kg":None,"price_per_unit":0.10,"note":"forfait"},
    ]
}

AUTOSAVE_PATH = Path("falafel_exec_autosave.json")

def _to_float_or_none(s):
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    s = re.sub(r"\s+","",s).replace(",",".")
    try:
        return float(s)
    except ValueError:
        return None

def _fmt_dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")

def _parse_dmy(s: str) -> date:
    return datetime.strptime(s, "%d/%m/%Y").date()

def color_span(text: str, tone: str) -> str:
    colors = {"green":"#15803d", "orange":"#d97706", "red":"#b91c1c"}
    return f"<span style='color:{colors.get(tone, '#111827')};'>{text}</span>"

# ---------- State Init ----------
def init_state():
    if "params" not in st.session_state:
        st.session_state.params = {
            "ca_du_jour": 600.0,
            "ca_cumule_j_1": 6200.0,
            "jour_index": 18,
            "nb_jours_mois": 30,
            "prix_vente": 4.0,
            "loyer": 1283.0,
            "salaires": 3318.0,
            "comptable": 300.0,
            "electricite": 200.0,
            "autres": 120.0,
            "mult_min": 2.5,
            "mult_max": 3.5,
        }
    if "ingredients" not in st.session_state:
        st.session_state.ingredients = pd.DataFrame([
            { "name":FALAFEL_ING_NAME,"qty_per_sandwich":1,"unit":"unit","price_per_kg":None,"price_per_unit":None,"note":"Calcul via recette" },
            { "name":"Pain pita","qty_per_sandwich":1,"unit":"unit","price_per_kg":None,"price_per_unit":0.12,"note":"" },
            { "name":"Houmous","qty_per_sandwich":30,"unit":"g","price_per_kg":4.05,"price_per_unit":None,"note":"" },
            { "name":"Salade iceberg","qty_per_sandwich":30,"unit":"g","price_per_kg":2.9,"price_per_unit":None,"note":"" },
            { "name":"Chou","qty_per_sandwich":34,"unit":"g","price_per_kg":1.8,"price_per_unit":None,"note":"" },
            { "name":"Carottes","qty_per_sandwich":34,"unit":"g","price_per_kg":1.8,"price_per_unit":None,"note":"" },
            { "name":"Tomates","qty_per_sandwich":15,"unit":"g","price_per_kg":1.3,"price_per_unit":None,"note":"" },
            { "name":"Oignons","qty_per_sandwich":14,"unit":"g","price_per_kg":0.9,"price_per_unit":None,"note":"" },
            { "name":"Sauce","qty_per_sandwich":41,"unit":"g","price_per_kg":3.0,"price_per_unit":None,"note":"" },
            { "name":"Emballage (kraft+serviette)","qty_per_sandwich":1,"unit":"unit","price_per_kg":None,"price_per_unit":0.06,"note":"" },
            { "name":"Olives noires","qty_per_sandwich":15,"unit":"g","price_per_kg":1.3,"price_per_unit":None,"note":"" },
            { "name":"Olives vertes","qty_per_sandwich":15,"unit":"g","price_per_kg":1.3,"price_per_unit":None,"note":"" },
        ])
    if "recipe" not in st.session_state:
        st.session_state.recipe = {
            "yield_pieces": DEFAULT_FALAFEL_RECIPE["yield_pieces"],
            "g_per_piece": DEFAULT_FALAFEL_RECIPE["g_per_piece"],
            "components": [dict(c) for c in DEFAULT_FALAFEL_RECIPE["components"]],
        }
    if "stock" not in st.session_state:
        st.session_state.stock = pd.DataFrame(columns=[
            "name","unit","stock_qty","min_days","price_per_kg","price_per_unit",
            "shelf_life","restock_date","conso_jour","couv_jours","status"
        ])
    if "history" not in st.session_state:
        st.session_state.history: List[Dict[str, Any]] = []
    if "stock_batches" not in st.session_state:
        st.session_state.stock_batches: Dict[str, Dict[str, Any]] = {}
    if "first_run_done" not in st.session_state:
        st.session_state.first_run_done = False

init_state()

# ---------- Sauvegarde JSON ----------
def save_json(path: Path = AUTOSAVE_PATH):
    data = {
        "params": st.session_state.params,
        "ingredients": st.session_state.ingredients.to_dict("records"),
        "recipe": st.session_state.recipe,
        "stock": st.session_state.stock.to_dict("records"),
        "history": st.session_state.history,
        "stock_batches": st.session_state.get("stock_batches", {}),
        "first_run_done": st.session_state.first_run_done,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

def load_json(path: Path = AUTOSAVE_PATH):
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    st.session_state.params = data.get("params", st.session_state.params)
    ing = data.get("ingredients", [])
    if ing:
        st.session_state.ingredients = pd.DataFrame(ing)
    st.session_state.recipe = data.get("recipe", st.session_state.recipe)
    stk = data.get("stock", [])
    if stk:
        st.session_state.stock = pd.DataFrame(stk)
    st.session_state.history = data.get("history", st.session_state.history)
    st.session_state.stock_batches = data.get("stock_batches", st.session_state.stock_batches)
    st.session_state.first_run_done = data.get("first_run_done", False)
    return True

# ---------- Métier ----------
def falafel_batch_cost_eur() -> float:
    total = 0.0
    for c in st.session_state.recipe["components"]:
        if c["unit"] == "g":
            total += (float(c["qty"])/1000.0) * float(c.get("price_per_kg") or 0)
        elif c["unit"] == "unit":
            total += float(c["qty"]) * float(c.get("price_per_unit") or 0)
    return total

def mpx_breakdown() -> List[Tuple[str,float]]:
    rows=[]
    pcs=st.session_state.recipe['yield_pieces'] or 0
    per_pc=falafel_batch_cost_eur()/pcs if pcs else 0
    rows.append((FALAFEL_ING_NAME, round(3*per_pc,4)))
    for _, ing in st.session_state.ingredients.iterrows():
        if ing["name"] == FALAFEL_ING_NAME:
            continue
        if ing["unit"] == "g":
            cost = (float(ing["qty_per_sandwich"])/1000.0) * float(ing["price_per_kg"] or 0.0)
        else:
            cost = float(ing["qty_per_sandwich"]) * float(ing["price_per_unit"] or 0.0)
        rows.append((ing["name"], round(cost,4)))
    rows.sort(key=lambda x: -x[1])
    return rows

def per_sandwich_consumption() -> Dict[str, Tuple[str,float]]:
    cons = {}
    for _, ing in st.session_state.ingredients.iterrows():
        if ing["name"] == FALAFEL_ING_NAME:
            continue
        unit = ing["unit"]
        qty = float(ing["qty_per_sandwich"] or 0.0)
        if qty <= 0:
            continue
        prev = cons.get(ing["name"], (unit, 0.0))[1]
        cons[ing["name"]] = (unit, prev + qty)
    pieces = float(st.session_state.recipe.get("yield_pieces") or 0)
    factor = (3.0 / pieces) if pieces > 0 else 0.0
    for c in st.session_state.recipe["components"]:
        unit = c["unit"]
        qty = float(c["qty"]) * factor
        prev = cons.get(c["name"], (unit, 0.0))[1]
        cons[c["name"]] = (unit, prev + qty)
    return cons

def grade(kind: str, value: float) -> str:
    if kind == "coeff":
        return "green" if value > 4.0 else ("orange" if value >= 3.0 else "red")
    if kind == "marge_brute":
        return "green" if value > 0.75 else ("orange" if value >= 0.65 else "red")
    if kind == "ratio_salaire":
        return "green" if value < 0.25 else ("orange" if value <= 0.35 else "red")
    if kind == "ratio_mpx":
        return "green" if value < 0.25 else ("orange" if value <= 0.35 else "red")
    if kind == "ratio_ebitda":
        return "green" if value > 0.20 else ("orange" if value >= 0.10 else "red")
    if kind == "be_pct":
        return "green" if value < 0.50 else ("orange" if value <= 0.75 else "red")
    return "orange"

def _today_sales_count() -> float:
    pv = float(st.session_state.params["prix_vente"] or 0)
    ca = float(st.session_state.params["ca_du_jour"] or 0)
    return (ca / pv) if pv > 0 else 0.0

def deduct_today_sales() -> Dict[str,float]:
    ventes_jour = _today_sales_count()
    per = per_sandwich_consumption()
    conso_map = {}
    stock = st.session_state.stock
    if stock.empty:
        return conso_map
    new_rows = []
    for _, row in stock.iterrows():
        name, unit = row["name"], row["unit"]
        stock_qty = float(row["stock_qty"] or 0.0)
        min_days = int(row["min_days"] or 3)
        pricekg = row["price_per_kg"]
        priceu = row["price_per_unit"]
        shelf = int(row["shelf_life"] or 0)
        restock_date = row["restock_date"]
        unit_ps, qty_ps = per.get(name, (unit, 0.0))
        conso = ventes_jour * qty_ps if unit_ps == unit else 0.0
        if conso > 0 and name in st.session_state.stock_batches:
            st.session_state.stock_batches[name]["consumed_since_restock"] = True
        new_qty = max(0.0, stock_qty - conso)
        couverture = (new_qty / conso) if conso>0 else float("inf")
        status = "" if conso == 0 else ("⚠️ À commander" if new_qty < conso * min_days else "OK")
        cov_disp = f"{couverture:.1f}" if couverture != float("inf") else "∞"
        conso_map[name] = conso
        new_rows.append({
            "name":name,"unit":unit,"stock_qty":round(new_qty,2),"min_days":min_days,
            "price_per_kg":pricekg,"price_per_unit":priceu,"shelf_life":shelf,"restock_date":restock_date,
            "conso_jour":f"{conso:.2f}","couv_jours":cov_disp,"status":status
        })
    st.session_state.stock = pd.DataFrame(new_rows)
    return conso_map

def stock_check_expired():
    today = date.today()
    if st.session_state.stock.empty:
        return
    new_rows=[]
    for _, row in st.session_state.stock.iterrows():
        name=row["name"]
        qty=float(row["stock_qty"] or 0.0)
        shelf=int(row["shelf_life"] or 0)
        restock_str=str(row["restock_date"] or "").strip()
        conso_jour = _to_float_or_none(row["conso_jour"]) or 0.0
        status=str(row["status"] or "")
        if shelf <= 0 or not restock_str:
            new_rows.append(row.to_dict())
            continue
        try:
            restock_date = _parse_dmy(restock_str)
        except Exception:
            new_rows.append(row.to_dict())
            continue
        age=(today-restock_date).days
        if age < shelf:
            new_rows.append(row.to_dict())
            continue
        batch = st.session_state.stock_batches.get(name)
        if not batch:
            status = "⚠️ À commander pour DLC"
            new_rows.append({**row.to_dict(), "status":status})
            continue
        if not batch.get("consumed_since_restock", False):
            thrown = min(qty, float(batch.get("restock_qty", 0.0) or 0.0))
            new_qty = max(0.0, qty - thrown)
            status = "⚠️ À commander pour DLC"
            new_rows.append({
                **row.to_dict(),
                "stock_qty":round(new_qty,2),
                "restock_date": _fmt_dmy(today),
                "status": status
            })
            st.session_state.stock_batches[name] = {"restock_date": today, "restock_qty": 0.0, "consumed_since_restock": True}
        else:
            if not status.startswith("⚠️"):
                status = "⚠️ À commander"
            new_rows.append({**row.to_dict(), "status":status})
    st.session_state.stock = pd.DataFrame(new_rows)

def prefill_j1_from_cumulated(show_info=True):
    today = date.today()
    p = st.session_state.params
    ca_cum = float(p["ca_cumule_j_1"] or 0.0)
    idx = int(p["jour_index"] or 1)
    prix_vente = float(p["prix_vente"] or 0.0)
    if idx <= 1 or ca_cum <= 0:
        if show_info:
            st.info("Rien à faire : Jour index ≤ 1 ou CA cumulé J-1 ≤ 0.")
        return
    n_days = idx - 1
    ca_per_day = ca_cum / n_days
    mpx_total = sum(v for _,v in mpx_breakdown())
    new_hist = []
    for k in range(1, n_days+1):
        d = today - timedelta(days=k)
        ventes = (ca_per_day / prix_vente) if prix_vente > 0 else 0.0
        mpx_jour = ventes * mpx_total
        new_hist.append({
            "date": _fmt_dmy(d),
            "ca_jour": round(ca_per_day,2),
            "ventes": round(ventes,2),
            "mpx_jour": round(mpx_jour,2),
            "note": "pré-remplissage",
            "stock_low": "",
            "conso_json": "{}"
        })
    existing = {h["date"]: h for h in st.session_state.history}
    for rec in new_hist:
        existing[rec["date"]] = rec
    st.session_state.history = sorted(existing.values(), key=lambda r: datetime.strptime(r["date"], "%d/%m/%Y"))

# ---------- UI ----------
st.set_page_config(page_title="Executive Summary – Falafels", layout="wide")
st.title("Dashboard Mader (Streamlit)")

# Barre d'actions globales
cA, cB, cC, cD = st.columns(4)
with cA:
    if st.button("💾 Sauvegarder (JSON)"):
        path = save_json()
        st.success(f"Sauvegardé → {path.resolve()}")
with cB:
    if st.button("📂 Charger (JSON)"):
        ok = load_json()
        if ok:
            st.success("Données chargées depuis JSON.")
            st.experimental_rerun()
        else:
            st.warning("Aucun fichier JSON trouvé à charger.")
with cC:
    if st.button("🧪 Pré-remplir J-1"):
        prefill_j1_from_cumulated()
with cD:
    st.write(f"Fichier: `{AUTOSAVE_PATH}`")

tabs = st.tabs(["Paramètres", "Ingrédients", "Recette", "Stock", "Résultats", "Historique"])

with tabs[0]:
    p = st.session_state.params
    col1, col2, col3 = st.columns(3)
    with col1:
        p["ca_du_jour"] = st.number_input("CA du jour (€)", value=float(p["ca_du_jour"]), step=50.0)
        p["jour_index"] = st.number_input("Jour index", value=int(p["jour_index"]), step=1)
        p["prix_vente"] = st.number_input("Prix vente TTC (€)", value=float(p["prix_vente"]), step=0.1, format="%.2f")
        p["loyer"] = st.number_input("Loyer (€)", value=float(p["loyer"]), step=50.0)
        p["mult_min"] = st.number_input("Multiple EBITDA min (x)", value=float(p["mult_min"]), step=0.1)
    with col2:
        p["ca_cumule_j_1"] = st.number_input("CA cumulé J-1 (€)", value=float(p["ca_cumule_j_1"]), step=100.0)
        p["nb_jours_mois"] = st.number_input("Nb jours/mois", value=int(p["nb_jours_mois"]), step=1)
        p["salaires"] = st.number_input("Salaires (€)", value=float(p["salaires"]), step=50.0)
        p["comptable"] = st.number_input("Comptable (€)", value=float(p["comptable"]), step=10.0)
        p["mult_max"] = st.number_input("Multiple EBITDA max (x)", value=float(p["mult_max"]), step=0.1)
    with col3:
        p["electricite"] = st.number_input("Électricité (€)", value=float(p["electricite"]), step=10.0)
        p["autres"] = st.number_input("Autres (€)", value=float(p["autres"]), step=10.0)
        st.caption("Pré-remplissage J-1 : génère les journées passées depuis le CA cumulé J-1.")

    st.divider()
    if st.button("▶️ Exécuter (tous calculs)"):
        if not st.session_state.first_run_done:
            prefill_j1_from_cumulated(show_info=False)
            st.session_state.first_run_done = True
        conso_map = deduct_today_sales()
        stock_check_expired()

        prix_vente = float(p["prix_vente"] or 0.0)
        ca_du_jour = float(p["ca_du_jour"] or 0.0)
        ca_cumule_j_1 = float(p["ca_cumule_j_1"] or 0.0)
        jour_index = int(p["jour_index"] or 1)
        nb_jours_mois = int(p["nb_jours_mois"] or 30)
        loyer = float(p["loyer"] or 0.0)
        salaires = float(p["salaires"] or 0.0)
        comptable = float(p["comptable"] or 0.0)
        electricite = float(p["electricite"] or 0.0)
        autres = float(p["autres"] or 0.0)
        mult_min = float(p["mult_min"] or 0.0)
        mult_max = float(p["mult_max"] or 0.0)

        ca_cumule = ca_du_jour + ca_cumule_j_1
        moyenne_jour = ca_cumule / max(jour_index,1)
        ca_mensuel = moyenne_jour * nb_jours_mois
        ventes_jour = (ca_du_jour / prix_vente) if prix_vente else 0.0
        ventes_mois = (ca_mensuel / prix_vente) if prix_vente else 0.0

        mpx_break = mpx_breakdown()
        mpx_total = sum(v for _,v in mpx_break)

        charges_fixes = loyer + salaires + comptable + electricite + autres
        cout_mp_mensuel = ventes_mois * mpx_total
        ebitda = ca_mensuel - cout_mp_mensuel - charges_fixes

        ratio_mpx = (mpx_total / prix_vente) if prix_vente else 0
        ratio_salaire = (salaires / ca_mensuel) if ca_mensuel else 0
        ratio_ebitda = (ebitda / ca_mensuel) if ca_mensuel else 0
        marge_var = 1.0 - ratio_mpx
        be_ca_mensuel = charges_fixes / marge_var if marge_var > 0 else 0
        be_pct = be_ca_mensuel / ca_mensuel if ca_mensuel else 0

        def _is_monthly(pv):
            if pv <= 0:
                return 0.0
            plaf=42500.0/12.0
            return round(min(pv,plaf)*0.15 + max(0,pv-plaf)*0.25,2)
        is_mens = _is_monthly(ebitda)
        res_ap_is = ebitda - is_mens
        urssaf = round(max(0,res_ap_is)*0.45,2)
        net_salaire = res_ap_is - urssaf

        multiplicateur = (prix_vente/mpx_total) if mpx_total else 0
        marge_brute = 1 - ratio_mpx

        tva_encaissee = ca_mensuel * (TVA_VENTES/(1+TVA_VENTES))
        tva_mpx = cout_mp_mensuel * (TVA_MATIERES/(1+TVA_MATIERES))
        tva_diff = tva_encaissee - tva_mpx

        reappro_mensuel_ttc = cout_mp_mensuel
        reappro_jour_ttc = reappro_mensuel_ttc / nb_jours_mois if nb_jours_mois else 0

        crudite_names={"Salade iceberg","Chou","Carottes","Tomates","Oignons"}
        crudites = sum(v for n,v in mpx_break if n in crudite_names)

        net_div_eurl = max(0.0, res_ap_is)*(1-PFU_TAUX)
        frottement_holding = HOLDING_QPFC*IS_TAUX
        net_div_mf = max(0.0, res_ap_is)*(1-frottement_holding)

        ebitda_annuel = max(0.0, ebitda) * 12.0
        valo_min_k = (ebitda_annuel * mult_min) / 1000.0
        valo_max_k = (ebitda_annuel * mult_max) / 1000.0

        # Historique du jour
        today = date.today()
        st.session_state.history = [r for r in st.session_state.history if r.get("date") != _fmt_dmy(today)]
        st.session_state.history.append({
            "date": _fmt_dmy(today),
            "ca_jour": round(ca_du_jour,2),
            "ventes": round(ventes_jour,2),
            "mpx_jour": round(ventes_jour * mpx_total,2),
            "note": "",
            "stock_low": ", ".join([r["name"] for _, r in st.session_state.stock.iterrows() if str(r.get("status","")).startswith("⚠️")]),
            "conso_json": json.dumps({})  # simplifié
        })
        st.session_state.history.sort(key=lambda r: _parse_dmy(r["date"]))

        # Sauvegarde auto après exécution
        save_json()

        # ---- Rendu résultats ----
        st.subheader("Résultats")
        batch=falafel_batch_cost_eur()
        pcs=st.session_state.recipe['yield_pieces'] or 0
        per_pc=(batch/pcs) if pcs else 0
        st.markdown("**1. Recipe**")
        st.markdown(f"Coût fournée ≈ **{batch:.2f} €** ({pcs:.0f} pcs)  \n≈ {per_pc:.2f} €/pièce · 3 pcs ≈ **{3*per_pc:.2f} €**")
        details = ", ".join([f"{n} {v:.3f} €" for n,v in mpx_break])
        st.markdown("**2. MPx (matières)**")
        st.markdown(f"MPx / sandwich = **{mpx_total:.2f} € TTC**  \nCrudités ≈ {crudites:.2f} €  \n_Détail : {details}_")

        coeff_tone = grade("coeff", multiplicateur)
        marge_tone = grade("marge_brute", marge_brute)
        st.markdown("**3. Multiplicateur & marge**")
        st.markdown(
            f"{color_span(f'Coeff = {multiplicateur:.1f}', coeff_tone)}  \n"
            f"{color_span(f'Marge brute = {marge_brute*100:.0f} %', marge_tone)}  \n"
            "_Réf: excellent si Coeff > 4.0 et Marge brute > 75 %_",
            unsafe_allow_html=True
        )

        be_tone = grade("be_pct", be_pct)
        st.markdown("**4. Point mort (BE)**")
        st.markdown(
            f"{color_span(f'Seuil ≈ {be_pct*100:.0f} % du CA', be_tone)}  \n"
            f"≈ **{be_ca_mensuel:.0f} €** / mois",
            unsafe_allow_html=True
        )

        st.markdown("**5. Pappers**")
        st.markdown(
            f"Date J-1: {_fmt_dmy(date.today()-timedelta(days=1))} · J: {_fmt_dmy(date.today())}  \n"
            f"CA moyen observé = **{moyenne_jour:.0f} € / jour**  \n"
            f"EBITDA mensuel ≈ **{ebitda:.0f} €** · Résultat après IS ≈ **{res_ap_is:.0f} €**"
        )
        st.markdown("**6. Valo (indicative)**")
        st.markdown(
            f"~**{valo_min_k:.0f}–{valo_max_k:.0f} k€**  \n"
            "Base: EV = EBITDA annuel × multiple."
        )
        ratio_sal_tone = grade("ratio_salaire", ratio_salaire)
        ratio_mpx_tone = grade("ratio_mpx", ratio_mpx)
        ratio_ebitda_tone = grade("ratio_ebitda", ratio_ebitda)
        st.markdown("**7. Ratios**")
        st.markdown(
            f"{color_span(f'Masse salariale = {ratio_salaire*100:.1f} %', ratio_sal_tone)}  \n"
            f"{color_span(f'MPx = {ratio_mpx*100:.1f} %', ratio_mpx_tone)}  \n"
            f"{color_span(f'EBITDA/CA = {ratio_ebitda*100:.1f} %', ratio_ebitda_tone)}",
            unsafe_allow_html=True
        )
        st.markdown("**8. Net en salaire (approx)**")
        st.markdown(f"≈ **{net_salaire:.0f} € / mois**  \nIS ≈ {is_mens:.0f} € ; URSSAF ≈ {urssaf:.0f} €")
        st.markdown("**9. Net dividende EURL (estimation)**")
        st.markdown(f"≈ **{net_div_eurl:.0f} € / mois**  \nHypothèse PFU {int(PFU_TAUX*100)} %")
        st.markdown("**10. Net dividende mère-fille (estimation)**")
        st.markdown(f"≈ **{net_div_mf:.0f} € / mois**  \nFrottement ≈ {HOLDING_QPFC*IS_TAUX*100:.2f} %")
        st.markdown("**11. TVA**")
        st.markdown(f"Encaissée ≈ {tva_encaissee:.0f} € / mois  \nDécaissée MPx ≈ {tva_mpx:.0f} € / mois  \nDiff ≈ **{tva_diff:.0f} € / mois**")
        st.markdown("**12. Réappro**")
        st.markdown(f"MPx ≈ **{reappro_mensuel_ttc:.0f} € TTC / mois**  \n≈ **{reappro_jour_ttc:.0f} € TTC / jour**")

        low_to_order = []
        for _, r in st.session_state.stock.iterrows():
            status = str(r.get("status",""))
            if status.startswith("⚠️"):
                tag = " (DLC)" if "DLC" in status else ""
                low_to_order.append(f"{r['name']} (stock {r['stock_qty']} {r['unit']}){tag}")
        if low_to_order:
            st.warning("**13. À commander (seuil & DLC)**  \n- " + "\n- ".join(low_to_order))
        else:
            st.success("**13. À commander**  \nRAS ✅ (couverture ≥ seuil)")

with tabs[1]:
    st.subheader("Ingrédients")
    st.dataframe(st.session_state.ingredients, use_container_width=True)
    with st.expander("Importer/Exporter"):
        up = st.file_uploader("Importer CSV (colonnes: name, qty_per_sandwich, unit, price_per_kg, price_per_unit, note)", type=["csv"])
        if up is not None:
            df = pd.read_csv(up)
            st.session_state.ingredients = df
            st.success("Ingrédients importés.")
        st.download_button("Exporter CSV", st.session_state.ingredients.to_csv(index=False), file_name="ingredients.csv", mime="text/csv")

with tabs[2]:
    st.subheader("Recette falafel")
    rp = st.session_state.recipe
    c1, c2 = st.columns(2)
    with c1:
        rp["yield_pieces"] = int(st.number_input("Pièces par fournée", value=int(rp["yield_pieces"]), step=1))
    with c2:
        rp["g_per_piece"] = float(st.number_input("g / pièce (info)", value=float(rp["g_per_piece"]), step=1.0))
    st.markdown("**Composants**")
    df = pd.DataFrame(rp["components"])
    st.dataframe(df, use_container_width=True)
    per = (falafel_batch_cost_eur()/max(1,rp['yield_pieces']))
    st.info(f"Coût fournée ≈ **{falafel_batch_cost_eur():.2f} €**  |  3 pcs ≈ **{3*per:.2f} €**")
    with st.expander("Importer/Exporter composants (JSON)"):
        txt = st.text_area("JSON (liste d'objets)", json.dumps(rp["components"], ensure_ascii=False, indent=2), height=200)
        if st.button("Charger JSON recette"):
            try:
                rp["components"] = json.loads(txt)
                st.success("Recette chargée.")
            except Exception as e:
                st.error(str(e))
        st.download_button("Exporter JSON recette", json.dumps(rp["components"], ensure_ascii=False, indent=2), file_name="recette.json", mime="application/json")

with tabs[3]:
    st.subheader("Stock (avec DLC et statuts)")
    st.caption("Colonnes: name, unit, stock_qty, min_days, price_per_kg, price_per_unit, shelf_life, restock_date (JJ/MM/AAAA), conso_jour, couv_jours, status")
    st.dataframe(st.session_state.stock, use_container_width=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("Init depuis Ingrédients + Recette"):
            catalog = {}
            for _, ing in st.session_state.ingredients.iterrows():
                if ing["name"] == FALAFEL_ING_NAME:
                    continue
                catalog[ing["name"]] = ing["unit"]
            for c in st.session_state.recipe["components"]:
                catalog.setdefault(c["name"], c["unit"])
            existing = set(st.session_state.stock["name"]) if not st.session_state.stock.empty else set()
            rows = st.session_state.stock.to_dict("records") if not st.session_state.stock.empty else []
            today_str = _fmt_dmy(date.today())
            for name, unit in catalog.items():
                if name in existing:
                    continue
                rows.append({"name":name,"unit":unit,"stock_qty":0,"min_days":3,"price_per_kg":0,"price_per_unit":0,"shelf_life":3,"restock_date":today_str,"conso_jour":"0","couv_jours":"∞","status":""})
            st.session_state.stock = pd.DataFrame(rows)
            st.success("Stock initialisé.")
    with c2:
        if st.button("Recalculer conso du jour"):
            deduct_today_sales()
            st.success("Conso recalculée.")
    with c3:
        if st.button("Contrôler DLC maintenant"):
            stock_check_expired()
            st.success("Contrôle DLC effectué.")
    with c4:
        st.download_button("Exporter CSV", st.session_state.stock.to_csv(index=False), file_name="stock.csv", mime="text/csv")
    with st.expander("Importer CSV"):
        up2 = st.file_uploader("Importer CSV stock", type=["csv"], key="stocku")
        if up2 is not None:
            st.session_state.stock = pd.read_csv(up2)
            st.success("Stock importé.")

with tabs[4]:
    st.subheader("Résultats")
    st.info("Lance les calculs depuis l’onglet **Paramètres** pour mettre à jour.")

with tabs[5]:
    st.subheader("Historique (journalier)")
    if st.session_state.history:
        st.dataframe(pd.DataFrame(st.session_state.history), use_container_width=True)
    else:
        st.caption("Aucune donnée pour le moment.")
    with st.expander("Importer/Exporter Historique"):
        st.download_button("Exporter CSV", pd.DataFrame(st.session_state.history).to_csv(index=False), file_name="historique.csv", mime="text/csv")
        up3 = st.file_uploader("Importer CSV historique", type=["csv"], key="histu")
        if up3 is not None:
            try:
                dfh = pd.read_csv(up3)
                st.session_state.history = dfh.fillna("").to_dict("records")
                st.success("Historique importé.")
            except Exception as e:
                st.error(str(e))

st.caption("💡 Déploiement gratuit : pousse ce fichier sur GitHub et utilise Streamlit Community Cloud.")
