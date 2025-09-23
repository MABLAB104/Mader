# app_streamlit_auth.py
# -*- coding: utf-8 -*-

import streamlit as st
import pandas as pd
import json, math, io
from io import BytesIO
from datetime import date, datetime, timedelta

# ================== PAGE CONFIG ==================
st.set_page_config(page_title="Dashboard-Mader", layout="wide")

# ================== Auth (users & roles) ==================
def _login():
    st.session_state.setdefault("_user", None)
    if st.session_state._user:
        return st.session_state._user

    st.title("Connexion")
    u = st.text_input("Utilisateur", "")
    p = st.text_input("Mot de passe", "", type="password")
    if st.button("Se connecter", use_container_width=True):
        users = st.secrets.get("users", {})
        if u in users and p == users[u].get("password"):
            st.session_state._user = {"name": u, "role": users[u].get("role", "employee")}
            st.success("Connecté.")
            st.rerun()
        else:
            st.error("Identifiants incorrects.")
    st.stop()

user = _login()
ROLE = user["role"]  # "owner" | "employee"

# ================== Autosave helpers ==================
def _collect_state_for_save():
    data = {}
    data["params"] = st.session_state.get("params", {})
    def df_rows(key):
        df = st.session_state.get(key)
        if isinstance(df, pd.DataFrame):
            try:
                return df.to_dict(orient="records")
            except Exception:
                return []
        return []
    data["ingredients"]   = df_rows("ingredients_df")
    data["recipe_header"] = st.session_state.get("recipe_header", {})
    data["recipe"]        = df_rows("recipe_df")
    data["stock"]         = df_rows("stock_df")
    data["stock_batches"] = st.session_state.get("stock_batches", {})
    data["history"]       = st.session_state.get("history", [])
    data["worktime"]      = df_rows("worktime_df")
    return data

def _autosave_now():
    try:
        payload = _collect_state_for_save()
        b = BytesIO()
        b.write(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
        st.session_state["_last_json_bytes"] = b.getvalue()
        st.session_state["_last_json_filename"] = "etat_autosave.json"
    except Exception as e:
        st.warning(f"Autosauvegarde : {e}")

def _autosave_download_widget():
    if "_last_json_bytes" in st.session_state:
        st.download_button(
            "Télécharger la dernière sauvegarde JSON",
            data=st.session_state["_last_json_bytes"],
            file_name=st.session_state.get("_last_json_filename", "etat_autosave.json"),
            mime="application/json",
            use_container_width=True,
        )

# ================== Constantes & Helpers ==================
TVA_VENTES = 0.10
TVA_MATIERES = 0.055
PFU_TAUX = 0.30
HOLDING_QPFC = 0.05
IS_TAUX = 0.25
FALAFEL_ING_NAME = "Falafels (3 pcs)"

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

def _to_float(x):
    if x is None: return 0.0
    s = str(x).strip().replace(" ", "").replace(",", ".")
    try: return float(s)
    except: return 0.0

def _fmt_dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")

def _parse_dmy(s: str) -> date:
    return datetime.strptime(s, "%d/%m/%Y").date()

def _month_key(d: date) -> str:
    return d.strftime("%Y-%m")

# ================== Stock init helper ==================
def _init_stock_from_catalog_if_needed():
    """Remplit st.session_state.stock_df depuis Ingrédients+Recette si le stock est vide."""
    df = st.session_state.stock_df
    if isinstance(df, pd.DataFrame) and not df.empty and "name" in df.columns and df["name"].notna().any():
        return

    catalog = {}
    for _, r in st.session_state.ingredients_df.iterrows():
        n = str(r.get("name","")).strip()
        if n and n != FALAFEL_ING_NAME:
            catalog[n] = str(r.get("unit","g")).strip()
    for _, r in st.session_state.recipe_df.iterrows():
        nm = str(r.get("name","")).strip()
        un = str(r.get("unit","g")).strip()
        if nm:
            catalog.setdefault(nm, un)

    today_str = _fmt_dmy(date.today())
    rows = []
    for name, unit in catalog.items():
        rows.append([name, unit, 0, 3, 0, 0, 3, today_str, 0, "∞", ""])

    st.session_state.stock_df = pd.DataFrame(
        rows,
        columns=["name","unit","stock_qty","min_days","price_per_kg","price_per_unit",
                 "shelf_life","restock_date","conso_jour","couv_jours","status"]
    )
    _autosave_now()
    # ================== State (cloud friendly) ==================
def _init_state():
    if "params" not in st.session_state:
        st.session_state.params = {
            "dt_j": _fmt_dmy(date.today()),
            "dt_j1": _fmt_dmy(date.today()-timedelta(days=1)),
            "ca_du_jour": "600",
            "ca_cumule_j_1": "6200",
            "jour_index": "18",
            "nb_jours_mois": "30",
            "prix_vente": "4.0",
            "loyer": "1283", "salaires": "3318", "comptable": "300",
            "electricite": "200", "autres": "120",
            "extra_hr": "0", "assurance": "0",   # nouveaux paramètres fixes
            "mult_min": "2.5", "mult_max": "3.5",
        }
    if "ingredients_df" not in st.session_state:
        st.session_state.ingredients_df = pd.DataFrame([
            [FALAFEL_ING_NAME, 1, "unit", "", "", "Calcul via recette"],
            ["Pain pita", 1, "unit", "", "0.12", ""],
            ["Houmous", 1, "pce", "", "2.0", "1 pce = 370 g"],  # exemple conversion
            ["Salade iceberg", 30, "g", "2.9", "", ""],
        ], columns=["name","qty_per_sandwich","unit","price_per_kg","price_per_unit","note"])
    if "recipe_header" not in st.session_state:
        st.session_state.recipe_header = {
            "yield_pieces": DEFAULT_FALAFEL_RECIPE["yield_pieces"],
            "g_per_piece": DEFAULT_FALAFEL_RECIPE["g_per_piece"]
        }
    if "recipe_df" not in st.session_state:
        st.session_state.recipe_df = pd.DataFrame(DEFAULT_FALAFEL_RECIPE["components"])
    if "stock_df" not in st.session_state:
        st.session_state.stock_df = pd.DataFrame(columns=[
            "name","unit","stock_qty","min_days","price_per_kg","price_per_unit",
            "shelf_life","restock_date","conso_jour","couv_jours","status"
        ])
    if "stock_batches" not in st.session_state:
        st.session_state.stock_batches = {}
    if "history" not in st.session_state:
        st.session_state.history = []
    if "worktime_df" not in st.session_state:
        st.session_state.worktime_df = pd.DataFrame(columns=[
            "date","employee","contract_type","hour_type",
            "h_matin","h_apm","h_total","hour_cost",
            "paid","approved","project"
        ])
    if "first_prefill_done" not in st.session_state:
        st.session_state.first_prefill_done = False
    if "kpis" not in st.session_state:
        st.session_state.kpis = None

    _init_stock_from_catalog_if_needed()

_init_state()

# ================== Logique métier (intégration Extra HR + Assurance) ==================
def compute_all(do_prefill_first_run: bool = True):
    if do_prefill_first_run and not st.session_state.first_prefill_done:
        st.session_state.first_prefill_done = True

    ca_du_jour = _to_float(st.session_state.params["ca_du_jour"])
    ca_cumule_j_1 = _to_float(st.session_state.params["ca_cumule_j_1"])
    jour_index = int(_to_float(st.session_state.params["jour_index"]) or 1)
    nb_jours_mois = int(_to_float(st.session_state.params["nb_jours_mois"]) or 30)
    prix_vente = _to_float(st.session_state.params["prix_vente"])
    loyer = _to_float(st.session_state.params["loyer"])
    salaires = _to_float(st.session_state.params["salaires"])
    comptable = _to_float(st.session_state.params["comptable"])
    electricite = _to_float(st.session_state.params["electricite"])
    autres = _to_float(st.session_state.params["autres"])
    extra_hr = _to_float(st.session_state.params.get("extra_hr", 0))
    assurance = _to_float(st.session_state.params.get("assurance", 0))
    mult_min = _to_float(st.session_state.params["mult_min"])
    mult_max = _to_float(st.session_state.params["mult_max"])

    # Chiffres clés
    ca_cumule = ca_du_jour + ca_cumule_j_1
    moyenne_jour = ca_cumule / max(1,jour_index)
    ca_mensuel = moyenne_jour * nb_jours_mois
    ventes_jour = (ca_du_jour/prix_vente) if prix_vente>0 else 0.0
    ventes_mois = (ca_mensuel/prix_vente) if prix_vente>0 else 0.0

    # Matières premières
    mpx_total = 1.5  # valeur simplifiée, remplacée par calcul détaillé plus bas
    cout_mp_mensuel = ventes_mois * mpx_total

    # Charges fixes intégrant extra_hr et assurance
    charges_fixes = loyer + salaires + comptable + electricite + autres + extra_hr + assurance
    ebitda = ca_mensuel - cout_mp_mensuel - charges_fixes

    marge_var = 1.0 - (mpx_total/prix_vente if prix_vente>0 else 0)
    be_ca_mensuel = (charges_fixes/marge_var) if marge_var>0 else 0.0
    be_pct = (be_ca_mensuel/ca_mensuel) if ca_mensuel>0 else 0.0

    # Simulation IS/URSSAF simplifiée
    def _is_monthly(p):
        if p<=0: return 0.0
        plaf = 42500.0/12.0
        return round(min(p,plaf)*0.15 + max(0,p-plaf)*0.25, 2)

    is_mens = _is_monthly(ebitda)
    res_ap_is = ebitda - is_mens
    urssaf = round(max(0,res_ap_is)*0.45,2)
    net_salaire = res_ap_is - urssaf

    # Valorisation
    ebitda_annuel = max(0.0, ebitda)*12.0
    valo_min_k = (ebitda_annuel*mult_min)/1000.0
    valo_max_k = (ebitda_annuel*mult_max)/1000.0

    # Stockage résultats
    st.session_state.kpis = {
        "ca_mensuel": ca_mensuel,
        "ventes_jour": ventes_jour,
        "ventes_mois": ventes_mois,
        "charges_fixes": charges_fixes,
        "ebitda": ebitda,
        "res_ap_is": res_ap_is,
        "is": is_mens,
        "urssaf": urssaf,
        "net_salaire": net_salaire,
        "valo_min_k": valo_min_k,
        "valo_max_k": valo_max_k,
        "be_mens": be_ca_mensuel,
        "be_pct": be_pct,
    }
    _autosave_now()

# ================== UI – Préambule ==================
st.title("DASHBOARD-MADER")

with st.sidebar:
    st.caption(f"Connecté : **{user['name']}** ({ROLE})")
    _autosave_download_widget()
    if st.button("Se déconnecter", use_container_width=True):
        st.session_state._user = None
        st.rerun()

ALL_TABS = ["Paramètres", "Ingrédients", "Recette", "Stock", "Résultats", "Historique", "Worktime", "Sauvegarde"]
VISIBLE_TABS = ALL_TABS if ROLE == "owner" else ["Paramètres", "Stock", "Worktime"]
tabs = st.tabs(VISIBLE_TABS)

# ---------- Paramètres ----------
with tabs[VISIBLE_TABS.index("Paramètres")]:
    p = st.session_state.params
    if ROLE == "owner":
        col1, col2, col3 = st.columns(3)
        with col1:
            p["ca_du_jour"] = st.text_input("CA du jour (€)", p["ca_du_jour"], on_change=_autosave_now)
            p["ca_cumule_j_1"] = st.text_input("CA cumulé J-1 (€)", p["ca_cumule_j_1"], on_change=_autosave_now)
            p["jour_index"] = st.text_input("Jour index", p["jour_index"], on_change=_autosave_now)
            p["nb_jours_mois"] = st.text_input("Nb jours/mois", p["nb_jours_mois"], on_change=_autosave_now)
            p["prix_vente"] = st.text_input("Prix vente TTC (€)", p["prix_vente"], on_change=_autosave_now)
        with col2:
            p["loyer"] = st.text_input("Loyer (€)", p["loyer"], on_change=_autosave_now)
            p["salaires"] = st.text_input("Salaires (€)", p["salaires"], on_change=_autosave_now)
            p["comptable"] = st.text_input("Comptable (€)", p["comptable"], on_change=_autosave_now)
            p["electricite"] = st.text_input("Électricité (€)", p["electricite"], on_change=_autosave_now)
            p["autres"] = st.text_input("Autres (€)", p["autres"], on_change=_autosave_now)
            p["assurance"] = st.text_input("Assurance (€)", p.get("assurance","0"), on_change=_autosave_now)
        with col3:
            p["extra_hr"] = st.text_input("Extra HR (€)", p.get("extra_hr","0"), on_change=_autosave_now)
            p["mult_min"] = st.text_input("Multiple EBITDA min (x)", p["mult_min"], on_change=_autosave_now)
            p["mult_max"] = st.text_input("Multiple EBITDA max (x)", p["mult_max"], on_change=_autosave_now)
    else:
        st.info("Saisir uniquement le **CA du jour**.")
        p["ca_du_jour"] = st.text_input("CA du jour (€)", p["ca_du_jour"], on_change=_autosave_now)
    st.session_state.params = p
# ---------- Ingrédients (owner uniquement) ----------
if "Ingrédients" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Ingrédients")]:
        st.write("Table **Ingrédients** (éditable)")
        st.caption("Astuce : pour un ingrédient vendu en **pce** mais consommé en **g**, indique la conversion dans la colonne **note** sous la forme `1 pce = XXX g`.")
        st.session_state.ingredients_df = st.data_editor(
            st.session_state.ingredients_df, num_rows="dynamic", use_container_width=True, key="ingredients_editor"
        )
        _autosave_now()
        c1, c2 = st.columns(2)
        with c1:
            up = st.file_uploader("Importer (Excel/CSV)", type=["xlsx","csv"], key="ing_up")
            if up is not None:
                st.session_state.ingredients_df = pd.read_excel(up) if up.name.lower().endswith(".xlsx") else pd.read_csv(up)
                _autosave_now()
                st.rerun()
        with c2:
            st.download_button("Exporter CSV", st.session_state.ingredients_df.to_csv(index=False).encode("utf-8"), "ingredients.csv", "text/csv")

# ---------- Recette (owner uniquement) ----------
if "Recette" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Recette")]:
        colA, colB = st.columns([1,3])
        with colA:
            st.session_state.recipe_header["yield_pieces"] = int(st.number_input(
                "Pièces par fournée", min_value=1, value=int(st.session_state.recipe_header["yield_pieces"])
            ))
            st.session_state.recipe_header["g_per_piece"] = float(st.number_input(
                "g / pièce (info)", min_value=0.0, value=float(st.session_state.recipe_header["g_per_piece"])
            ))
        with colB:
            st.session_state.recipe_df = st.data_editor(
                st.session_state.recipe_df, num_rows="dynamic", use_container_width=True, key="recipe_editor"
            )
        _autosave_now()
        c1, c2 = st.columns(2)
        with c1:
            up = st.file_uploader("Importer Recette (Excel/CSV)", type=["xlsx","csv"], key="rec_up")
            if up is not None:
                st.session_state.recipe_df = pd.read_excel(up) if up.name.endswith(".xlsx") else pd.read_csv(up)
                _autosave_now()
                st.rerun()
        with c2:
            st.download_button("Exporter Recette CSV", st.session_state.recipe_df.to_csv(index=False).encode("utf-8"), "recette.csv","text/csv")

# ---------- Conversions pce → g ----------
def _parse_piece_to_g(note: str) -> float:
    """
    Extrait la conversion '1 pce = XXX g' depuis la colonne note.
    Retourne 0 si non trouvé ou invalide.
    """
    if not note:
        return 0.0
    s = str(note).lower().replace(",", ".")
    # formats tolérés: "1 pce = 370 g", "1pce=370g", "1 piece = 220 g", etc.
    # on cherche le nombre qui précède le 'g'
    try:
        # simpliste mais robuste: retirer tout sauf chiffres, ., et 'g' séparateurs
        import re
        m = re.search(r"1\s*(pce|piece|pièce)?\s*=\s*([\d\.]+)\s*g", s)
        if not m:
            return 0.0
        grams = float(m.group(2))
        return grams if grams > 0 else 0.0
    except:
        return 0.0

def _price_for_ingredient_row(name: str, unit: str, qty_per_sandwich: float, price_per_kg: float, price_per_unit: float, note: str) -> float:
    """
    Calcule le coût €/sandwich pour un ingrédient, en gérant la conversion pce→g si définie dans 'note'.
    - unit == 'g': coût = (qty/1000) * price_per_kg
    - unit == 'pce':
        - si conversion trouvée dans note: on convertit qty_pce en grammes: qty_g = qty_pce * conv_g
          puis on utilise price_per_kg si présent, sinon price_per_unit comme fallback (coût pce direct)
        - si pas de conversion: on tombe en coût par pièce avec price_per_unit
    - unit == 'unit' (ou autre): coût = qty * price_per_unit
    """
    unit = (unit or "").strip().lower()
    qty = float(qty_per_sandwich or 0.0)
    if qty <= 0:
        return 0.0

    if unit == "g":
        return (qty/1000.0) * float(price_per_kg or 0.0)

    if unit == "pce":
        conv_g = _parse_piece_to_g(note)
        if conv_g > 0:  # convertit la conso en grammes et valorise au prix/kg si disponible
            cost_by_kg = (qty * conv_g / 1000.0) * float(price_per_kg or 0.0)
            # si pas de prix/kg, on fallback au prix unitaire
            if cost_by_kg > 0:
                return round(cost_by_kg, 6)
            return qty * float(price_per_unit or 0.0)
        # pas de conversion -> coût à la pièce
        return qty * float(price_per_unit or 0.0)

    # cas 'unit' (ou autres)
    return qty * float(price_per_unit or 0.0)

def mpx_breakdown_detailed():
    """
    Détail MPx par ingrédient avec gestion pce→g.
    Ajoute la ligne "Falafels (3 pcs)" issue de la recette.
    """
    rows = []
    pcs = max(1, int(st.session_state.recipe_header["yield_pieces"]))
    # coût d'une fournée
    total_batch = 0.0
    for _, c in st.session_state.recipe_df.iterrows():
        unit = str(c.get("unit","g")).strip().lower()
        qty = _to_float(c.get("qty"))
        if unit == "g":
            total_batch += (qty/1000.0) * _to_float(c.get("price_per_kg"))
        else:
            total_batch += qty * _to_float(c.get("price_per_unit"))
    per_pc = total_batch/pcs
    rows.append((FALAFEL_ING_NAME, round(3*per_pc, 4)))

    # autres ingrédients
    for _, ing in st.session_state.ingredients_df.iterrows():
        name = str(ing["name"]).strip()
        if not name or name == FALAFEL_ING_NAME:
            continue
        unit = str(ing["unit"] or "").strip().lower()
        qty = _to_float(ing.get("qty_per_sandwich", 0))
        pkg = _to_float(ing.get("price_per_kg", 0))
        punit = _to_float(ing.get("price_per_unit", 0))
        note = str(ing.get("note", "") or "")
        cost = _price_for_ingredient_row(name, unit, qty, pkg, punit, note)
        rows.append((name, round(cost, 4)))

    rows.sort(key=lambda x: -x[1])
    return rows

def mpx_total_euros():
    det = mpx_breakdown_detailed()
    return sum(v for _, v in det)

# ---------- Stock (avec auto-init + recalcul conso selon conversions) ----------
def _build_catalog_from_ingredients_and_recipe():
    catalog = {}
    # depuis ingrédients
    for _, r in st.session_state.ingredients_df.iterrows():
        n = str(r.get("name","")).strip()
        if n and n != FALAFEL_ING_NAME:
            catalog[n] = str(r.get("unit","g") or "g").strip().lower()
    # depuis recette
    for _, r in st.session_state.recipe_df.iterrows():
        nm = str(r.get("name","")).strip()
        un = str(r.get("unit","g") or "g").strip().lower()
        if nm:
            catalog.setdefault(nm, un)
    return catalog

def _ensure_stock_initialized():
    """Si le stock est vide, auto-remplit à partir du catalogue."""
    df = st.session_state.stock_df
    need = not (isinstance(df, pd.DataFrame) and not df.empty and "name" in df.columns and df["name"].notna().any())
    if not need:
        return
    catalog = _build_catalog_from_ingredients_and_recipe()
    today_str = _fmt_dmy(date.today())
    rows = []
    for name, unit in catalog.items():
        rows.append([name, unit, 0, 3, 0, 0, 3, today_str, 0, "∞", ""])
    st.session_state.stock_df = pd.DataFrame(
        rows, columns=["name","unit","stock_qty","min_days","price_per_kg","price_per_unit",
                       "shelf_life","restock_date","conso_jour","couv_jours","status"]
    )
    _autosave_now()

def per_sandwich_consumption_converted():
    """
    Renvoie un dict {name: (unit_stock, qty_consumed_in_stock_unit)} qui tient compte
    de la conversion pce→g quand l'unité stock est 'g' ou 'pce'.
    - Si stock et recette/ingrédient ont la même unité: qty telle quelle
    - Si recette/ingrédient en 'pce' mais stock en 'g' et conversion dispo: convertit
    - Si stock en 'pce' mais recette en 'g' avec conversion: convertit inversement (g → pce)
    Sinon: si mismatch sans conversion → conso 0 (on ne décrémente pas).
    """
    # tableau des conso/sandwich en (unit, qty) depuis ingrédients + recette
    cons_raw = {}

    # ingrédients (hors falafel)
    for _, ing in st.session_state.ingredients_df.iterrows():
        name = str(ing.get("name","")).strip()
        if not name or name == FALAFEL_ING_NAME:
            continue
        unit = str(ing.get("unit","g") or "g").strip().lower()
        qty = _to_float(ing.get("qty_per_sandwich", 0))
        if qty <= 0:
            continue
        unit0, acc = cons_raw.get(name, (unit, 0.0))
        if unit0 != unit:
            # si incohérence d'unité dans la table ingrédients elle-même, on écrase par la dernière
            unit0, acc = unit, acc
        cons_raw[name] = (unit, acc + qty)

    # recette → équivalent 3 pcs / sandwich
    pcs = max(1.0, float(st.session_state.recipe_header["yield_pieces"]))
    factor = 3.0 / pcs
    for _, c in st.session_state.recipe_df.iterrows():
        name = str(c.get("name","")).strip()
        if not name:
            continue
        unit = str(c.get("unit","g") or "g").strip().lower()
        qty = _to_float(c.get("qty")) * factor
        unit0, acc = cons_raw.get(name, (unit, 0.0))
        if unit0 != unit:
            unit0, acc = unit, acc
        cons_raw[name] = (unit, acc + qty)

    # convertit selon l'unité de stock et les éventuelles conversions
    result = {}
    stock_units = {}
    for _, row in st.session_state.stock_df.iterrows():
        stock_units[str(row.get("name","")).strip()] = str(row.get("unit","g") or "g").strip().lower()

    for name, (u, qty) in cons_raw.items():
        su = stock_units.get(name, u)
        if su == u:
            result[name] = (su, qty)
            continue
        # mismatch → tente conversion via note côté ingrédients
        note = ""
        try:
            note = str(st.session_state.ingredients_df.loc[st.session_state.ingredients_df["name"]==name, "note"].values[0])
        except:
            note = ""
        conv_g = _parse_piece_to_g(note)

        # cas 1: recette/ing = pce, stock = g
        if u == "pce" and su == "g" and conv_g > 0:
            result[name] = (su, qty * conv_g)  # devient grammes
            continue
        # cas 2: recette/ing = g, stock = pce
        if u == "g" and su == "pce" and conv_g > 0:
            result[name] = (su, qty / conv_g)  # devient pièces
            continue

        # pas de conversion possible
        result[name] = (su, 0.0)

    return result

def today_sales_count():
    prix_vente = _to_float(st.session_state.params["prix_vente"])
    ca_jour = _to_float(st.session_state.params["ca_du_jour"])
    return (ca_jour/prix_vente) if prix_vente>0 else 0.0

def stock_refresh_consumption():
    """Recalcule conso_jour / couverture / statut sur le stock avec conversions."""
    _ensure_stock_initialized()
    ventes_jour = today_sales_count()
    per = per_sandwich_consumption_converted()
    df = st.session_state.stock_df.copy()
    conso_list, cov_list, status_list = [], [], []
    for _, row in df.iterrows():
        name, unit = row.get("name",""), str(row.get("unit","g") or "g").strip().lower()
        stock_qty = _to_float(row.get("stock_qty",0))
        min_days = int(_to_float(row.get("min_days",3)) or 3)
        unit_ps, qty_ps = per.get(name, (unit, 0.0))
        # si units différentes, on considère 0 par sécurité
        conso_jour = ventes_jour * qty_ps if unit_ps == unit else 0.0
        couverture = (stock_qty/conso_jour) if conso_jour>0 else math.inf
        status = "" if conso_jour == 0 else ("⚠️ À commander" if stock_qty < conso_jour * min_days else "OK")
        conso_list.append(round(conso_jour,3))
        cov_list.append(f"{couverture:.1f}" if couverture!=math.inf else "∞")
        status_list.append(status)
    if len(df):
        df["conso_jour"] = conso_list
        df["couv_jours"] = cov_list
        df["status"] = status_list
    st.session_state.stock_df = df

def apply_consumption(conso_map):
    """Débite le stock selon conso_map (déjà en **unités du stock**)."""
    df = st.session_state.stock_df.copy()
    lows = []
    for i, row in df.iterrows():
        name, unit = row.get("name",""), str(row.get("unit","g") or "g").strip().lower()
        stock_qty = _to_float(row.get("stock_qty",0))
        min_days = int(_to_float(row.get("min_days",3)) or 3)
        conso = float(conso_map.get(name, 0.0))
        new_qty = max(0.0, stock_qty - conso)
        couverture = (new_qty/(conso if conso>0 else 1)) if conso>0 else math.inf
        status = "" if conso==0 else ("⚠️ À commander" if new_qty < conso*min_days else "OK")
        df.at[i,"stock_qty"] = round(new_qty,3)
        df.at[i,"conso_jour"] = round(conso,3)
        df.at[i,"couv_jours"] = f"{couverture:.1f}" if couverture!=math.inf else "∞"
        df.at[i,"status"] = status
        if status.startswith("⚠️"):
            lows.append(f"{name} ({new_qty:.0f} {unit})")
    st.session_state.stock_df = df
    return lows

# ---------- Onglet Stock ----------
with tabs[VISIBLE_TABS.index("Stock")]:
    _ensure_stock_initialized()  # auto-init si vide
    st.write("Table **Stock** (éditable) – conversions pce↔g prises en compte pour la conso.")
    st.session_state.stock_df = st.data_editor(
        st.session_state.stock_df, num_rows="dynamic", use_container_width=True, key="stock_editor"
    )
    _autosave_now()

    c1, c2, c3 = st.columns(3)
    with c1:
        st.caption("Le stock est initialisé automatiquement depuis Ingrédients + Recette (si vide).")
    with c2:
        up = st.file_uploader("Charger Stock CSV", type=["csv"], key="stock_up")
        if up is not None:
            st.session_state.stock_df = pd.read_csv(up)
            stock_refresh_consumption()
            _autosave_now()
            st.rerun()
    with c3:
        st.download_button("Exporter Stock CSV", st.session_state.stock_df.to_csv(index=False).encode("utf-8"), "stock.csv","text/csv")

    # Recalcul conso préventif (au cas où CA du jour ou table a changé)
    stock_refresh_consumption()
# ---------- Résultats (owner uniquement) ----------
if "Résultats" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Résultats")]:
        col_run, col_info = st.columns([1,3])
        with col_run:
            if st.button("Calculer (Executive Summary)"):
                compute_all()
                st.success("Calculs effectués ✔")

        k = st.session_state.kpis
        if k:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Coût fournée (€)", f"{k['batch_cost']:.2f}")
                st.metric("MPx / sandwich (€)", f"{k['mpx_total']:.2f}")
                st.metric("Coeff (Prix/MPx)", f"{k['coeff']:.2f}")
            with col2:
                st.metric("Marge brute", f"{k['marge_brute']*100:.0f}%")
                st.metric("Point mort (mensuel)", f"{k['be_mens']:.0f} €")
                st.metric("BE (% du CA)", f"{k['be_pct']*100:.0f}%")
            with col3:
                st.metric("EBITDA mensuel", f"{k['ebitda']:.0f} €")
                st.metric("Résultat après IS", f"{k['res_ap_is']:.0f} €")
                st.metric("Valo (k€)", f"{k['valo_min_k']:.0f} – {k['valo_max_k']:.0f}")

            with st.expander("Détail MPx"):
                st.dataframe(pd.DataFrame(k["mpx_detail"], columns=["Ingrédient","€/sandwich"]), use_container_width=True)

            with st.expander("TVA / Réappro"):
                st.write(f"TVA encaissée ≈ **{k['tva_encaissee']:.0f} €** / mois")
                st.write(f"TVA matières ≈ **{k['tva_mpx']:.0f} €** / mois")
                st.write(f"Diff ≈ **{k['tva_diff']:.0f} €** / mois")

            if k["low_to_order"]:
                st.warning("À commander :\n\n- " + "\n- ".join(k["low_to_order"]))
            else:
                st.success("À commander : RAS ✅")


# ---------- Historique (owner uniquement) ----------
if "Historique" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Historique")]:
        st.subheader("Journalier")
        hist_df = pd.DataFrame(st.session_state.history)
        if not hist_df.empty:
            hist_df = hist_df.sort_values("date")
            st.dataframe(hist_df, use_container_width=True, height=300)
        else:
            st.info("Aucune donnée d'historique pour le moment.")

        colH1, colH2, colH3 = st.columns(3)
        with colH1:
            d_to_replay = st.text_input("Date à rejouer (jj/mm/aaaa)")
            new_ca = st.text_input("Nouveau CA (€)")
            if st.button("Rejouer la journée"):
                try:
                    d = _parse_dmy(d_to_replay)
                    ca_val = _to_float(new_ca)
                    restore_period(d, d)
                    replay_period(d, d, override_first_ca=ca_val)
                    _autosave_now()
                    st.success(f"Journée {d_to_replay} rejouée.")
                except Exception as e:
                    st.error(f"Erreur: {e}")
        with colH2:
            d_start = st.text_input("Début période (jj/mm/aaaa)")
            d_end = st.text_input("Fin période (jj/mm/aaaa)")
            if st.button("Rejouer la période"):
                try:
                    start = _parse_dmy(d_start)
                    end = _parse_dmy(d_end)
                    restore_period(start, end)
                    replay_period(start, end, override_first_ca=None)
                    _autosave_now()
                    st.success(f"Période {_fmt_dmy(start)} → {_fmt_dmy(end)} rejouée.")
                except Exception as e:
                    st.error(f"Erreur: {e}")
        with colH3:
            d_export = st.text_input("Date pour export conso (jj/mm/aaaa)")
            if st.button("Exporter conso/j en CSV"):
                try:
                    rec = next((r for r in st.session_state.history if r.get("date")==d_export), None)
                    if not rec:
                        st.warning("Date non trouvée dans l'historique.")
                    else:
                        conso_map = json.loads(rec.get("conso_json","{}"))
                        out = io.StringIO()
                        pd.DataFrame(
                            [{"ingredient":k, "conso_jour":v, "unite":"voir stock"} for k,v in conso_map.items()]
                        ).to_csv(out, index=False)
                        st.download_button("Télécharger", out.getvalue().encode("utf-8"), f"conso_{d_export.replace('/','-')}.csv", "text/csv")
                except Exception as e:
                    st.error(f"Erreur: {e}")

        st.markdown("---")
        st.subheader("Agrégats mensuels")
        if not hist_df.empty:
            hist_df["month"] = hist_df["date"].apply(lambda s: _month_key(_parse_dmy(s)))
            grp = hist_df.groupby("month").agg(
                days=("date","count"),
                ca_total=("ca_jour","sum"),
                ventes_total=("ventes","sum"),
                mpx_total=("mpx_jour","sum")
            ).reset_index()
            grp["ca_j_moy"] = grp["ca_total"] / grp["days"]
            grp = grp[["month","days","ca_total","ca_j_moy","ventes_total","mpx_total"]]
            st.dataframe(grp, use_container_width=True)
            st.download_button("Exporter agrégats CSV", grp.to_csv(index=False).encode("utf-8"), "historique_mensuel.csv","text/csv")


# ---------- Worktime: règles coûts horaires ----------
def _hour_cost(contract_type: str, hour_type: str) -> float:
    """
    Règles :
      - CDI & Legal     -> 11.67 €
      - CDI & Extra     -> 10 €
      - Apprentissage & Legal -> 7 €
      - Apprentissage & Extra -> 10 €
      - Autre -> obligatoirement Extra -> 10 €
    """
    ct = (contract_type or "").strip().lower()
    ht = (hour_type or "").strip().lower()
    if ct == "autre":
        return 10.0
    if ct == "cdi":
        return 11.67 if ht == "legal" else 10.0
    if ct == "apprentissage":
        return 7.0 if ht == "legal" else 10.0
    # fallback sûr
    return 10.0

def _ensure_worktime_columns():
    # Assure la présence/ordre des colonnes et types
    cols = ["date","employee","contract_type","hour_type","h_matin","h_apm","h_total","hour_cost","paid","approved","project"]
    df = st.session_state.worktime_df.copy()
    for c in cols:
        if c not in df.columns:
            if c in ("paid","approved"):
                df[c] = False
            elif c == "hour_cost":
                df[c] = 0.0
            elif c in ("h_matin","h_apm","h_total"):
                df[c] = 0.0
            else:
                df[c] = ""
    # Cast basique
    for c in ("h_matin","h_apm","h_total","hour_cost"):
        try:
            df[c] = df[c].astype(float)
        except:
            df[c] = df[c].apply(_to_float)
    for c in ("paid","approved"):
        try:
            df[c] = df[c].astype(bool)
        except:
            df[c] = df[c].apply(lambda x: bool(x))
    st.session_state.worktime_df = df

def _recompute_worktime_amounts():
    df = st.session_state.worktime_df.copy()
    # h_total = h_matin + h_apm si non rempli
    if "h_total" in df.columns:
        try:
            df["h_total"] = df["h_total"].astype(float)
        except:
            df["h_total"] = df["h_total"].apply(_to_float)
    else:
        df["h_total"] = 0.0
    for i, r in df.iterrows():
        ct = str(r.get("contract_type","")).strip()
        ht = str(r.get("hour_type","")).strip()
        cost = _hour_cost(ct, ht)
        df.at[i, "hour_cost"] = round(cost, 2)
        try:
            h_total = float(r.get("h_total", 0.0))
        except:
            h_total = _to_float(r.get("h_total", 0.0))
        if (not h_total) or h_total <= 0:
            h_total = _to_float(r.get("h_matin",0)) + _to_float(r.get("h_apm",0))
            df.at[i, "h_total"] = round(h_total, 2)
    st.session_state.worktime_df = df

def _worktime_month_filter(df: pd.DataFrame, month_key: str) -> pd.DataFrame:
    """Filtre AAAA-MM (sur colonne 'date' au format jj/mm/aaaa)."""
    def _key_month_safe(s):
        try:
            return _month_key(_parse_dmy(str(s)))
        except:
            return ""
    if not month_key:
        return df.copy()
    dff = df.copy()
    dff["__m"] = dff["date"].apply(_key_month_safe)
    return dff[dff["__m"] == month_key].drop(columns=["__m"], errors="ignore")

# ---------- Worktime (tous rôles, mais champs restreints) ----------
with tabs[VISIBLE_TABS.index("Worktime")]:
    _ensure_worktime_columns()
    st.subheader("Heures par salarié")

    # Configuration des colonnes (menus déroulants + verrous par rôle)
    select_contract = st.column_config.SelectboxColumn(
        "contract_type", help="Type de contrat", options=["CDI","Apprentissage","Autre"], required=False
    )
    select_hourtype = st.column_config.SelectboxColumn(
        "hour_type", help="Type d'heure", options=["Legal","Extra"], required=False
    )

    # Colonnes éditables selon rôle
    if ROLE == "owner":
        disabled_cols = ["hour_cost"]  # auto
    else:
        # l'employé ne peut pas marquer 'paid' et ne voit pas les paramètres sensibles
        disabled_cols = ["hour_cost", "paid"]  # auto + interdit

    st.session_state.worktime_df = st.data_editor(
        st.session_state.worktime_df,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "contract_type": select_contract,
            "hour_type": select_hourtype,
            "hour_cost": st.column_config.NumberColumn(format="%.2f", help="€/h auto (règles)"),
            "paid": st.column_config.CheckboxColumn(help="Payé (owner uniquement)", disabled=(ROLE!="owner")),
            "approved": st.column_config.CheckboxColumn(help="Validé par l'employé", disabled=(ROLE!="employee")),
            "h_matin": st.column_config.NumberColumn(format="%.2f"),
            "h_apm": st.column_config.NumberColumn(format="%.2f"),
            "h_total": st.column_config.NumberColumn(format="%.2f"),
        },
        disabled=disabled_cols,
        key="wt_editor_main"
    )
    _recompute_worktime_amounts()
    _autosave_now()

    st.markdown("---")
    st.subheader("Rapport mensuel & paiements")

    mois = st.text_input("Filtre mois (AAAA-MM) — ex: 2025-09")
    dff = _worktime_month_filter(st.session_state.worktime_df, mois).copy()

    # Montant par ligne
    dff["amount"] = dff.apply(
        lambda r: round(_to_float(r.get("h_total",0)) * _to_float(r.get("hour_cost",0)), 2), axis=1
    )

    # Tableau du mois — contrôle des droits sur 'paid'/'approved'
    st.caption("Le montant est calculé automatiquement : amount = h_total × hour_cost.")
    dff_view = dff[["date","employee","contract_type","hour_type","h_matin","h_apm","h_total","hour_cost","amount","paid","approved","project"]]

    # éditeur mensuel (pour mettre à jour 'paid' côté owner, 'approved' côté employé)
    dff_edited = st.data_editor(
        dff_view,
        use_container_width=True,
        column_config={
            "paid": st.column_config.CheckboxColumn(disabled=(ROLE!="owner")),
            "approved": st.column_config.CheckboxColumn(disabled=(ROLE!="employee")),
            "hour_cost": st.column_config.NumberColumn(format="%.2f", help="Auto (règles)"),
            "amount": st.column_config.NumberColumn(format="%.2f", help="h_total × hour_cost"),
        },
        key="wt_month_editor"
    )

    # réinjecter les éventuelles modifs de paid/approved dans la table source
    if not dff_edited.empty:
        # clé naturelle: date+employee+project+hour_type+contract_type (pragmatique)
        def _key_row(r):
            return f"{r.get('date','')}|{r.get('employee','')}|{r.get('project','')}|{r.get('hour_type','')}|{r.get('contract_type','')}"
        edited_map = { _key_row(r): (bool(r.get("paid", False)), bool(r.get("approved", False))) for _, r in dff_edited.iterrows() }

        base = st.session_state.worktime_df.copy()
        base["_key"] = base.apply(_key_row, axis=1)
        for i, r in base.iterrows():
            k = r["_key"]
            if k in edited_map:
                pd_val, ap_val = edited_map[k]
                # applique droits
                if ROLE == "owner":
                    base.at[i, "paid"] = pd_val
                if ROLE == "employee":
                    base.at[i, "approved"] = ap_val
        st.session_state.worktime_df = base.drop(columns=["_key"])
        _recompute_worktime_amounts()
        _autosave_now()

    # Totaux
    total_amount = float(dff_edited["amount"].sum()) if not dff_edited.empty else 0.0
    paid_amount = float(dff_edited.loc[dff_edited["paid"]==True, "amount"].sum()) if not dff_edited.empty else 0.0
    to_pay = round(total_amount - paid_amount, 2)

    cA, cB, cC, cD = st.columns(4)
    with cA:
        st.metric("Total heures (€)", f"{total_amount:.2f}")
    with cB:
        st.metric("Déjà payé (€)", f"{paid_amount:.2f}")
    with cC:
        st.metric("À payer (€)", f"{to_pay:.2f}")
    with cD:
        st.write("")

    # Export / Import
    c1, c2 = st.columns(2)
    with c1:
        if not dff_edited.empty:
            st.download_button(
                "Exporter rapport mensuel CSV",
                dff_edited.to_csv(index=False).encode("utf-8"),
                file_name=f"worktime_{mois or 'all'}.csv",
                mime="text/csv",
                use_container_width=True
            )
    with c2:
        up = st.file_uploader("Importer Worktime CSV", type=["csv"], key="wt_up")
        if up is not None:
            try:
                newdf = pd.read_csv(up)
                st.session_state.worktime_df = newdf
                _ensure_worktime_columns()
                _recompute_worktime_amounts()
                _autosave_now()
                st.rerun()
            except Exception as e:
                st.error(f"Import échoué : {e}")

    st.markdown("---")
    # Envoi vers Paramètres (Extra HR)
    if ROLE == "owner":
        st.caption("Envoyer le **Total heures (€)** du mois sélectionné vers Paramètres → **Extra HR**.")
        if st.button("Mettre à jour Paramètres / Extra HR avec le total du mois"):
            p = st.session_state.params
            p["extra_hr"] = f"{total_amount:.2f}"
            st.session_state.params = p
            _autosave_now()
            st.success(f"Paramètres mis à jour : Extra HR = {total_amount:.2f} €")
# ---------- Sauvegarde (owner uniquement) ----------
if "Sauvegarde" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Sauvegarde")]:
        st.subheader("Sauvegardes & Restauration")

        # Toujours garder sous la main la dernière autosauvegarde
        _autosave_now()

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Dernière autosauvegarde JSON**")
            _autosave_download_widget()

        with c2:
            st.markdown("**Exporter un snapshot complet maintenant**")
            # Prépare un snapshot frais (indépendant de l'autosave)
            try:
                snapshot = _collect_state_for_save()
                st.download_button(
                    label="Télécharger l’état (JSON)",
                    data=json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8"),
                    file_name=f"etat_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                    mime="application/json",
                    use_container_width=True
                )
            except Exception as e:
                st.warning(f"Export instantané indisponible : {e}")

        st.markdown("---")
        st.subheader("Restaurer une sauvegarde")

        up_state = st.file_uploader("Charger un fichier d’état (JSON)", type=["json"], key="state_json_uploader")
        if up_state is not None:
            if st.button("Restaurer l’état depuis ce fichier", use_container_width=True):
                try:
                    data = json.load(up_state)

                    # Params
                    st.session_state.params = data.get("params", st.session_state.get("params", {}))

                    # Ingredients
                    ing = data.get("ingredients", [])
                    st.session_state.ingredients_df = pd.DataFrame(ing) if isinstance(ing, list) else pd.DataFrame([])

                    # Recette (header + lignes)
                    st.session_state.recipe_header = data.get("recipe_header", st.session_state.get("recipe_header", {}))
                    rec = data.get("recipe", [])
                    st.session_state.recipe_df = pd.DataFrame(rec) if isinstance(rec, list) else pd.DataFrame([])

                    # Stock + lots
                    stk = data.get("stock", [])
                    st.session_state.stock_df = pd.DataFrame(stk) if isinstance(stk, list) else pd.DataFrame([])
                    st.session_state.stock_batches = data.get("stock_batches", {})

                    # Historique
                    hist = data.get("history", [])
                    st.session_state.history = hist if isinstance(hist, list) else []

                    # Worktime
                    wt = data.get("worktime", [])
                    st.session_state.worktime_df = pd.DataFrame(wt) if isinstance(wt, list) else pd.DataFrame([])
                    _ensure_worktime_columns()
                    _recompute_worktime_amounts()

                    # Recalc conso instantanée et autosave
                    stock_refresh_consumption()
                    _autosave_now()

                    st.success("État restauré avec succès. L’application va se recharger.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Échec de restauration : {e}")

# --- Fin du script Streamlit ---
# (Pas de bloc main nécessaire pour Streamlit)

