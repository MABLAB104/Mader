# app_streamlit_auth.py
# -*- coding: utf-8 -*-

import streamlit as st
import pandas as pd
import json, math, io, re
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
FALAFEL_PCS_PER_SANDWICH = 3  # portion utilisée dans un sandwich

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
# ---------- Conversion "1 pce = XXX g" dans la colonne note ----------
def _parse_piece_to_g(note: str) -> float:
    if not note:
        return 0.0
    s = str(note).lower().replace(",", ".")
    m = re.search(r"1\s*(pce|piece|pièce)?\s*=\s*([\d\.]+)\s*g", s)
    if not m:
        return 0.0
    try:
        grams = float(m.group(2))
        return grams if grams > 0 else 0.0
    except:
        return 0.0
# ================== Stock init helper ==================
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
            "extra_hr": "0", "assurance": "0",
            "mult_min": "2.5", "mult_max": "3.5",
        }
    if "ingredients_df" not in st.session_state:
        st.session_state.ingredients_df = pd.DataFrame([
            [FALAFEL_ING_NAME, 1, "unit", "", "", "Calcul via recette"],
            ["Pain pita", 1, "unit", "", "0.12", ""],
            ["Houmous", 1, "pce", "", "2.0", "1 pce = 370 g"],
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

    _ensure_stock_initialized()

_init_state()
# ================== PATCH: Calcul MPx (fonctions manquantes) ==================
def _euros_for_qty(qty, unit, price_per_kg, price_per_unit, note=""):
    """Retourne le coût en € pour `qty` exprimé dans `unit` (g|unit|pce)."""
    qty = _to_float(qty)
    unit = (unit or "").strip().lower() or "g"
    ppk = _to_float(price_per_kg)
    ppu = _to_float(price_per_unit)
    grams_per_pce = _parse_piece_to_g(note)

    if unit in ("g", "gram", "grams"):
        if ppk > 0:
            return (qty / 1000.0) * ppk
        if ppu > 0 and grams_per_pce > 0:
            return qty * (ppu / grams_per_pce)
        return 0.0

    if unit in ("unit", "u", "pce", "piece", "pièce", "pcs", "pc"):
        if ppu > 0:
            return qty * ppu
        if ppk > 0 and grams_per_pce > 0:
            return (qty * grams_per_pce / 1000.0) * ppk
        return 0.0

    if ppk > 0:
        return (qty / 1000.0) * ppk
    return 0.0
def _recipe_total_cost_and_per_piece():
    """Calcule coût total de la recette de falafels et coût par pièce."""
    df = st.session_state.get("recipe_df", pd.DataFrame())
    header = st.session_state.get("recipe_header", {})
    if df is None or df.empty:
        return 0.0, 0.0
    total = 0.0
    for _, r in df.iterrows():
        q = _to_float(r.get("qty", 0))
        un = str(r.get("unit", "g") or "g").lower()
        ppk = r.get("price_per_kg", 0)
        ppu = r.get("price_per_unit", 0)
        note = r.get("note", "")
        total += _euros_for_qty(q, un, ppk, ppu, note)
    pieces = max(1.0, _to_float(header.get("yield_pieces", 1)))
    return total, (total / pieces)

def _falafel_portion_cost():
    """Coût de 3 pièces (portion sandwich)."""
    _, per_piece = _recipe_total_cost_and_per_piece()
    return per_piece * FALAFEL_PCS_PER_SANDWICH
def mpx_breakdown_detailed():
    """
    Détail €/sandwich par ingrédient à partir de la table 'ingredients_df'.
    'Falafels (3 pcs)' est évalué via la recette.
    """
    out = []
    df = st.session_state.get("ingredients_df", pd.DataFrame())
    if df is None or df.empty:
        return out
    for _, r in df.iterrows():
        name = str(r.get("name","")).strip()
        qty  = _to_float(r.get("qty_per_sandwich", 0))
        unit = str(r.get("unit","g") or "g").lower()
        ppk  = r.get("price_per_kg", 0)
        ppu  = r.get("price_per_unit", 0)
        note = r.get("note", "")

        if name == FALAFEL_ING_NAME:
            cost = _falafel_portion_cost()  # 1 "unit" = portion 3 pcs
        else:
            cost = _euros_for_qty(qty, unit, ppk, ppu, note)

        out.append([name, round(cost, 4)])
    return out

def mpx_total_euros():
    """Somme des coûts €/sandwich sur l'ensemble des ingrédients."""
    return round(sum(v for _, v in mpx_breakdown_detailed()), 4)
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
    mpx_total = mpx_total_euros()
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
        "mpx_total": mpx_total,
        "mpx_detail": mpx_breakdown_detailed(),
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

# ---------- Stock ----------
if "Stock" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Stock")]:
        st.subheader("Gestion du stock")
        st.caption("Saisis prix/kg ou prix/unité. La colonne 'conso_jour' est libre.")
        st.session_state.stock_df = st.data_editor(
            st.session_state.stock_df, num_rows="dynamic", use_container_width=True, key="stock_editor"
        )
        _autosave_now()

# ---------- Résultats ----------
if "Résultats" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Résultats")]:
        if st.button("Calculer (Executive Summary)"):
            compute_all()
            st.success("Calculs effectués ✔")

        k = st.session_state.kpis
        if k:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("MPx / sandwich (€)", f"{k['mpx_total']:.2f}")
                st.metric("Point mort (mensuel)", f"{k['be_mens']:.0f} €")
            with col2:
                st.metric("EBITDA mensuel", f"{k['ebitda']:.0f} €")
                st.metric("Résultat après IS", f"{k['res_ap_is']:.0f} €")
            with col3:
                st.metric("Valo (k€)", f"{k['valo_min_k']:.0f} – {k['valo_max_k']:.0f}")
                st.metric("Net dispo", f"{k['net_salaire']:.0f} €")
            with st.expander("Détail MPx"):
                st.dataframe(pd.DataFrame(k["mpx_detail"], columns=["Ingrédient","€/sandwich"]), use_container_width=True)

# ---------- Historique ----------
if "Historique" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Historique")]:
        st.subheader("Historique des snapshots")

        colH1, colH2 = st.columns(2)
        with colH1:
            st.write("Enregistre un snapshot pour suivre l'évolution.")
            if st.session_state.get("kpis") and st.button("Ajouter le snapshot du moment"):
                # Copie des KPIs SANS la structure non tabulaire 'mpx_detail'
                k = dict(st.session_state.kpis)
                mpx_detail_list = k.pop("mpx_detail", [])

                snap = {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "params": dict(st.session_state.params),
                    "kpis": k,
                    # On conserve le détail sous forme de texte JSON pour consultation/export
                    "mpx_detail_json": json.dumps(mpx_detail_list, ensure_ascii=False),
                }
                st.session_state.history.append(snap)
                _autosave_now()
                st.success("Snapshot ajouté.")

        with colH2:
            if st.session_state.history:
                # Aplatit les snapshots pour affichage
                df_hist = pd.json_normalize(st.session_state.history, sep=".")

                # 1) Colonnes contenant des listes/dicts -> JSON (empêche ArrowTypeError)
                def _is_nested(v):
                    return isinstance(v, (list, dict, tuple, set))
                for col in df_hist.columns:
                    if df_hist[col].map(_is_nested).any():
                        df_hist[col] = df_hist[col].map(
                            lambda v: json.dumps(v, ensure_ascii=False) if _is_nested(v) else v
                        )

                # 2) En dernier recours, on cast les colonnes object restantes en string
                for col in df_hist.select_dtypes(include="object").columns:
                    try:
                        df_hist[col] = df_hist[col].astype(str)
                    except Exception:
                        pass

                st.dataframe(df_hist, use_container_width=True)
                st.download_button(
                    "Exporter l'historique (CSV)",
                    df_hist.to_csv(index=False).encode("utf-8"),
                    "historique.csv",
                    "text/csv",
                    use_container_width=True
                )
            else:
                st.info("Aucun snapshot pour le moment.")
# ---------- Worktime ----------
if "Worktime" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Worktime")]:
        st.subheader("Gestion des heures")
        st.caption("Colonnes : date, employee, contract_type, hour_type, h_matin, h_apm, hour_cost, paid, approved, project.")
        st.session_state.worktime_df = st.data_editor(
            st.session_state.worktime_df, num_rows="dynamic", use_container_width=True, key="worktime_editor"
        )
        df = st.session_state.worktime_df.copy()
        for col in ["h_matin", "h_apm", "hour_cost"]:
            if col not in df.columns:
                df[col] = 0.0
        try:
            df["h_total"] = df.get("h_matin", 0).fillna(0).astype(float) + df.get("h_apm", 0).fillna(0).astype(float)
        except Exception:
            df["h_total"] = 0.0
        try:
            total_cost = float((df["h_total"].astype(float) * df["hour_cost"].astype(float)).sum())
        except Exception:
            total_cost = 0.0
        colW1, colW2, colW3 = st.columns(3)
        with colW1: st.metric("Total heures", f"{df['h_total'].sum():.2f} h")
        with colW2: st.metric("Coût horaire moyen", f"{(df['hour_cost'].replace(0, pd.NA).astype(float).mean(skipna=True) or 0):.2f} €")
        with colW3: st.metric("Coût total période", f"{total_cost:.2f} €")
        if st.button("Sauvegarder les heures"): 
            st.session_state.worktime_df = df; _autosave_now(); st.success("Heures sauvegardées.")

# ---------- Sauvegarde ----------
if "Sauvegarde" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Sauvegarde")]:
        st.subheader("Sauvegardes & Restauration")
        _autosave_now()
        st.markdown("**Dernière autosauvegarde JSON**"); _autosave_download_widget()
        st.markdown("**Exporter un snapshot complet maintenant**")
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
