# app_streamlit_auth.py
# -*- coding: utf-8 -*-

import streamlit as st
import pandas as pd
import json, math, io
from io import BytesIO
from datetime import date, datetime, timedelta

# ================== Auth (users & roles) ==================
def _login():
    st.session_state.setdefault("_user", None)
    if st.session_state._user:
        return st.session_state._user

        st.set_page_config(page_title="Dashboard-Mader", layout="wide")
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
            "mult_min": "2.5", "mult_max": "3.5",
        }
    if "ingredients_df" not in st.session_state:
        st.session_state.ingredients_df = pd.DataFrame([
            [FALAFEL_ING_NAME, 1, "unit", "", "", "Calcul via recette"],
            ["Pain pita", 1, "unit", "", "0.12", ""],
            ["Houmous", 30, "g", "4.05", "", ""],
            ["Salade iceberg", 30, "g", "2.9", "", ""],
            ["Chou", 34, "g", "1.8", "", ""],
            ["Carottes", 34, "g", "1.8", "", ""],
            ["Tomates", 15, "g", "1.3", "", ""],
            ["Oignons", 14, "g", "0.9", "", ""],
            ["Sauce", 41, "g", "3", "", ""],
            ["Emballage (kraft+serviette)", 1, "unit", "", "0.06", ""],
            ["Olives noires", 15, "g", "1.3", "", ""],
            ["Olives vertes", 15, "g", "1.3", "", ""],
        ], columns=["name","qty_per_sandwich","unit","price_per_kg","price_per_unit","note"])
    if "recipe_header" not in st.session_state:
        st.session_state.recipe_header = {"yield_pieces": DEFAULT_FALAFEL_RECIPE["yield_pieces"], "g_per_piece": DEFAULT_FALAFEL_RECIPE["g_per_piece"]}
    if "recipe_df" not in st.session_state:
        st.session_state.recipe_df = pd.DataFrame(DEFAULT_FALAFEL_RECIPE["components"])
    if "stock_df" not in st.session_state:
        st.session_state.stock_df = pd.DataFrame(columns=[
            "name","unit","stock_qty","min_days","price_per_kg","price_per_unit",
            "shelf_life","restock_date","conso_jour","couv_jours","status"
        ])
    if "stock_batches" not in st.session_state:
        st.session_state.stock_batches = {}  # name -> dict(restock_date, restock_qty, consumed_since_restock)
    if "history" not in st.session_state:
        st.session_state.history = []  # list of dicts
    if "worktime_df" not in st.session_state:
        st.session_state.worktime_df = pd.DataFrame(columns=["date","employee","h_matin","h_apm","h_total","project"])
    if "first_prefill_done" not in st.session_state:
        st.session_state.first_prefill_done = False
    if "kpis" not in st.session_state:
        st.session_state.kpis = None

_init_state()

# ================== Logique métier ==================
def falafel_batch_cost():
    total = 0.0
    for _, c in st.session_state.recipe_df.iterrows():
        unit = str(c.get("unit","g")).strip()
        qty = _to_float(c.get("qty"))
        if unit == "g":
            total += (qty/1000.0) * _to_float(c.get("price_per_kg"))
        else:
            total += qty * _to_float(c.get("price_per_unit"))
    return total

def mpx_breakdown():
    rows = []
    pcs = max(1, int(st.session_state.recipe_header["yield_pieces"]))
    per_pc = falafel_batch_cost()/pcs
    rows.append((FALAFEL_ING_NAME, round(3*per_pc,4)))
    for _, ing in st.session_state.ingredients_df.iterrows():
        name = str(ing["name"]).strip()
        if name == FALAFEL_ING_NAME or not name:
            continue
        unit = str(ing["unit"]).strip()
        qty = _to_float(ing["qty_per_sandwich"])
        if unit == "g":
            cost = (qty/1000.0) * _to_float(ing["price_per_kg"])
        else:
            cost = qty * _to_float(ing["price_per_unit"])
        rows.append((name, round(cost,4)))
    rows.sort(key=lambda x: -x[1])
    return rows

def per_sandwich_consumption():
    cons = {}
    for _, ing in st.session_state.ingredients_df.iterrows():
        name = str(ing["name"]).strip()
        if not name or name == FALAFEL_ING_NAME:
            continue
        unit = str(ing["unit"]).strip()
        qty = _to_float(ing["qty_per_sandwich"])
        if qty <= 0:
            continue
        unit0, acc = cons.get(name, (unit, 0.0))
        cons[name] = (unit, acc + qty)
    pcs = max(1.0, float(st.session_state.recipe_header["yield_pieces"]))
    factor = 3.0 / pcs
    for _, c in st.session_state.recipe_df.iterrows():
        name = str(c.get("name","")).strip()
        if not name: 
            continue
        unit = str(c.get("unit","g")).strip()
        qty = _to_float(c.get("qty")) * factor
        unit0, acc = cons.get(name, (unit, 0.0))
        cons[name] = (unit, acc + qty)
    return cons

def today_sales_count():
    prix_vente = _to_float(st.session_state.params["prix_vente"])
    ca_jour = _to_float(st.session_state.params["ca_du_jour"])
    return (ca_jour/prix_vente) if prix_vente>0 else 0.0

def stock_refresh_consumption():
    ventes_jour = today_sales_count()
    per = per_sandwich_consumption()
    df = st.session_state.stock_df.copy()
    conso_list, cov_list, status_list = [], [], []
    for _, row in df.iterrows():
        name, unit = row.get("name",""), row.get("unit","g")
        stock_qty = _to_float(row.get("stock_qty",0))
        min_days = int(_to_float(row.get("min_days",3)) or 3)
        unit_ps, qty_ps = per.get(name, (unit, 0.0))
        conso_jour = ventes_jour * qty_ps if unit_ps == unit else 0.0
        couverture = (stock_qty/conso_jour) if conso_jour>0 else math.inf
        status = "" if conso_jour == 0 else ("⚠️ À commander" if stock_qty < conso_jour * min_days else "OK")
        conso_list.append(round(conso_jour,2))
        cov_list.append(f"{couverture:.1f}" if couverture!=math.inf else "∞")
        status_list.append(status)
    if len(df):
        df["conso_jour"] = conso_list
        df["couv_jours"] = cov_list
        df["status"] = status_list
    st.session_state.stock_df = df

def stock_check_expired():
    today = date.today()
    df = st.session_state.stock_df.copy()
    for i, row in df.iterrows():
        try:
            shelf = int(_to_float(row.get("shelf_life",0)))
        except:
            shelf = 0
        rs = str(row.get("restock_date","")).strip()
        if not shelf or not rs:
            continue
        try:
            rs_d = _parse_dmy(rs)
        except:
            continue
        age = (today - rs_d).days
        if age < shelf:
            continue
        name = row.get("name","")
        qty = _to_float(row.get("stock_qty",0))
        batch = st.session_state.stock_batches.get(name)
        if not batch:
            df.at[i, "status"] = "⚠️ À commander pour DLC"
            continue
        if not batch.get("consumed_since_restock", False):
            thrown = min(qty, float(batch.get("restock_qty", 0.0) or 0.0))
            df.at[i, "stock_qty"] = round(max(0.0, qty - thrown), 2)
            df.at[i, "restock_date"] = _fmt_dmy(today)
            df.at[i, "status"] = "⚠️ À commander pour DLC"
            st.session_state.stock_batches[name] = {"restock_date": today, "restock_qty": 0.0, "consumed_since_restock": True}
        else:
            cur = str(row.get("status",""))
            if not cur.startswith("⚠️"):
                df.at[i, "status"] = "⚠️ À commander"
    st.session_state.stock_df = df

def apply_consumption(conso_map):
    df = st.session_state.stock_df.copy()
    lows = []
    for i, row in df.iterrows():
        name, unit = row.get("name",""), row.get("unit","g")
        stock_qty = _to_float(row.get("stock_qty",0))
        min_days = int(_to_float(row.get("min_days",3)) or 3)
        conso = float(conso_map.get(name, 0.0))
        if conso > 0 and name in st.session_state.stock_batches:
            st.session_state.stock_batches[name]["consumed_since_restock"] = True
        new_qty = max(0.0, stock_qty - conso)
        couverture = (new_qty/(conso if conso>0 else 1)) if conso>0 else math.inf
        status = "" if conso==0 else ("⚠️ À commander" if new_qty < conso*min_days else "OK")
        df.at[i,"stock_qty"] = round(new_qty,2)
        df.at[i,"conso_jour"] = round(conso,2)
        df.at[i,"couv_jours"] = f"{couverture:.1f}" if couverture!=math.inf else "∞"
        df.at[i,"status"] = status
        if status.startswith("⚠️"):
            lows.append(f"{name} ({new_qty:.0f} {unit})")
    st.session_state.stock_df = df
    return lows

def compute_all(do_prefill_first_run: bool = True):
    if do_prefill_first_run and not st.session_state.first_prefill_done:
        prefill_j1_from_cumulated()
        st.session_state.first_prefill_done = True

    ventes = today_sales_count()
    per = per_sandwich_consumption()
    conso_map = {name: ventes * qty_ps for name,(u,qty_ps) in per.items()}
    low_to_order = apply_consumption(conso_map)
    stock_check_expired()
    stock_refresh_consumption()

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
    mult_min = _to_float(st.session_state.params["mult_min"])
    mult_max = _to_float(st.session_state.params["mult_max"])

    ca_cumule = ca_du_jour + ca_cumule_j_1
    moyenne_jour = ca_cumule / max(1,jour_index)
    ca_mensuel = moyenne_jour * nb_jours_mois
    ventes_jour = ventes
    ventes_mois = (ca_mensuel/prix_vente) if prix_vente>0 else 0.0

    mpx = mpx_breakdown()
    mpx_total = sum(v for _,v in mpx)
    charges_fixes = loyer + salaires + comptable + electricite + autres
    cout_mp_mensuel = ventes_mois * mpx_total
    ebitda = ca_mensuel - cout_mp_mensuel - charges_fixes

    ratio_mpx = (mpx_total/prix_vente) if prix_vente>0 else 0.0
    ratio_salaire = (salaires/ca_mensuel) if ca_mensuel>0 else 0.0
    ratio_ebitda = (ebitda/ca_mensuel) if ca_mensuel>0 else 0.0
    marge_var = 1.0 - ratio_mpx
    be_ca_mensuel = (charges_fixes/marge_var) if marge_var>0 else 0.0
    be_pct = (be_ca_mensuel/ca_mensuel) if ca_mensuel>0 else 0.0

    def _is_monthly(p):
        if p<=0: return 0.0
        plaf = 42500.0/12.0
        return round(min(p,plaf)*0.15 + max(0,p-plaf)*0.25, 2)

    is_mens = _is_monthly(ebitda)
    res_ap_is = ebitda - is_mens
    urssaf = round(max(0,res_ap_is)*0.45,2)
    net_salaire = res_ap_is - urssaf

    multiplicateur = (prix_vente/mpx_total) if mpx_total>0 else 0.0
    marge_brute = 1 - ratio_mpx

    tva_encaissee = ca_mensuel * (TVA_VENTES/(1+TVA_VENTES))
    tva_mpx = cout_mp_mensuel * (TVA_MATIERES/(1+TVA_MATIERES))
    tva_diff = tva_encaissee - tva_mpx

    ebitda_annuel = max(0.0, ebitda)*12.0
    valo_min_k = (ebitda_annuel*mult_min)/1000.0
    valo_max_k = (ebitda_annuel*mult_max)/1000.0

    mpx_jour_estime = ventes_jour * mpx_total

    today_str = _fmt_dmy(date.today())
    st.session_state.history = [r for r in st.session_state.history if r.get("date") != today_str]
    st.session_state.history.append({
        "date": today_str,
        "ca_jour": round(ca_du_jour,2),
        "ventes": round(ventes_jour,2),
        "mpx_jour": round(mpx_jour_estime,2),
        "note": "",
        "stock_low": ", ".join(low_to_order),
        "conso_json": json.dumps(conso_map, ensure_ascii=False)
    })

    st.session_state.kpis = {
        "batch_cost": falafel_batch_cost(),
        "pcs": st.session_state.recipe_header["yield_pieces"],
        "per_pc": (falafel_batch_cost()/max(1,st.session_state.recipe_header["yield_pieces"])),
        "mpx_total": mpx_total,
        "mpx_detail": mpx,
        "marge_brute": marge_brute,
        "coeff": multiplicateur,
        "be_pct": be_pct,
        "be_mens": be_ca_mensuel,
        "moyenne_jour": moyenne_jour,
        "ebitda": ebitda,
        "res_ap_is": res_ap_is,
        "is": is_mens,
        "urssaf": urssaf,
        "net_salaire": net_salaire,
        "valo_min_k": valo_min_k,
        "valo_max_k": valo_max_k,
        "tva_encaissee": tva_encaissee,
        "tva_mpx": tva_mpx,
        "tva_diff": tva_diff,
        "low_to_order": low_to_order
    }
    _autosave_now()  # autosave après calcul

def prefill_j1_from_cumulated():
    today = date.today()
    ca_cum = _to_float(st.session_state.params["ca_cumule_j_1"])
    idx = int(_to_float(st.session_state.params["jour_index"]) or 1)
    prix_vente = _to_float(st.session_state.params["prix_vente"])
    if idx <= 1 or ca_cum <= 0:
        return
    n_days = idx - 1
    ca_per_day = ca_cum / n_days

    ings_mpx = mpx_breakdown()
    mpx_total = sum(v for _,v in ings_mpx)
    for k in range(1, n_days+1):
        d = today - timedelta(days=k)
        ventes = (ca_per_day / prix_vente) if prix_vente > 0 else 0.0
        mpx_jour = ventes * mpx_total
        rec = {
            "date": _fmt_dmy(d),
            "ca_jour": round(ca_per_day,2),
            "ventes": round(ventes,2),
            "mpx_jour": round(mpx_jour,2),
            "note": "pré-remplissage",
            "stock_low": "",
            "conso_json": "{}"
        }
        st.session_state.history = [r for r in st.session_state.history if r.get("date") != rec["date"]] + [rec]
    st.session_state.history.sort(key=lambda r: _parse_dmy(r["date"]))
    start = today - timedelta(days=n_days)
    end = today - timedelta(days=1)
    restore_period(start, end)
    replay_period(start, end, override_first_ca=None)
    _autosave_now()

def restore_day(d: date):
    d_str = _fmt_dmy(d)
    rec = next((r for r in st.session_state.history if r.get("date")==d_str), None)
    if not rec:
        return
    conso_map = json.loads(rec.get("conso_json","{}"))
    df = st.session_state.stock_df.copy()
    for i, row in df.iterrows():
        name = row.get("name","")
        stock_qty = _to_float(row.get("stock_qty",0))
        reinject = float(conso_map.get(name, 0.0))
        df.at[i, "stock_qty"] = round(stock_qty + reinject, 2)
        df.at[i, "conso_jour"] = 0.0
        df.at[i, "couv_jours"] = "∞"
        df.at[i, "status"] = ""
    st.session_state.stock_df = df

def restore_period(start: date, end: date):
    if end < start: return
    dates = sorted([_parse_dmy(r["date"]) for r in st.session_state.history if start <= _parse_dmy(r["date"]) <= end])
    for d in dates:
        restore_day(d)
    _autosave_now()

def replay_period(start: date, end: date, override_first_ca: float|None = None):
    if end < start: return
    recs = sorted([r for r in st.session_state.history if start <= _parse_dmy(r["date"]) <= end],
                  key=lambda r: _parse_dmy(r["date"]))
    per = per_sandwich_consumption()
    prix_vente = _to_float(st.session_state.params["prix_vente"])
    mpx_total = sum(v for _,v in mpx_breakdown())
    for idx, r in enumerate(recs):
        cur_date = _parse_dmy(r["date"])
        if idx == 0 and override_first_ca is not None:
            ca = float(override_first_ca)
        else:
            ca = float(r.get("ca_jour", 0.0) or 0.0)
        ventes = (ca / prix_vente) if prix_vente > 0 else 0.0
        conso_map = {name: ventes * qty_ps for name,(unit_ps, qty_ps) in per.items()}
        low_to_order = apply_consumption(conso_map)
        mpx_jour_estime = ventes * mpx_total
        new_rec = {
            "date": _fmt_dmy(cur_date),
            "ca_jour": round(ca,2),
            "ventes": round(ventes,2),
            "mpx_jour": round(mpx_jour_estime,2),
            "note": r.get("note",""),
            "stock_low": ", ".join(low_to_order),
            "conso_json": json.dumps(conso_map, ensure_ascii=False)
        }
        st.session_state.history = [x for x in st.session_state.history if x.get("date") != new_rec["date"]] + [new_rec]
        st.session_state.history.sort(key=lambda rr: _parse_dmy(rr["date"]))
    stock_refresh_consumption()
    _autosave_now()

# ================== UI ==================
st.set_page_config(page_title="Falafel Exec Summary (Streamlit)", layout="wide")
st.title("DASHBOARD-MADER")

# Sidebar (infos + autosave download + logout)
with st.sidebar:
    st.caption(f"Connecté : **{user['name']}** ({ROLE})")
    _autosave_download_widget()
    if st.button("Se déconnecter", use_container_width=True):
        st.session_state._user = None
        st.rerun()

# Tabs visibles selon le rôle
ALL_TABS = ["Paramètres", "Ingrédients", "Recette", "Stock", "Résultats", "Historique", "Worktime", "Sauvegarde"]
if ROLE == "owner":
    VISIBLE_TABS = ALL_TABS
else:
    VISIBLE_TABS = ["Paramètres", "Stock", "Worktime"]
tabs = st.tabs(VISIBLE_TABS)

# ---------- Paramètres ----------
with tabs[VISIBLE_TABS.index("Paramètres")]:
    p = st.session_state.params
    if ROLE == "owner":
        col1, col2, col3 = st.columns(3)
        with col1:
            p["ca_du_jour"] = st.text_input("CA du jour (€)", p["ca_du_jour"], key="ca_du_jour_input", on_change=_autosave_now)
            p["ca_cumule_j_1"] = st.text_input("CA cumulé J-1 (€)", p["ca_cumule_j_1"], key="ca_cumule_input", on_change=_autosave_now)
            p["jour_index"] = st.text_input("Jour index", p["jour_index"], key="jour_index_input", on_change=_autosave_now)
            p["nb_jours_mois"] = st.text_input("Nb jours/mois", p["nb_jours_mois"], key="nb_jours_input", on_change=_autosave_now)
            p["prix_vente"] = st.text_input("Prix vente TTC (€)", p["prix_vente"], key="prix_vente_input", on_change=_autosave_now)
        with col2:
            p["loyer"] = st.text_input("Loyer (€)", p["loyer"], key="loyer_input", on_change=_autosave_now)
            p["salaires"] = st.text_input("Salaires (€)", p["salaires"], key="salaires_input", on_change=_autosave_now)
            p["comptable"] = st.text_input("Comptable (€)", p["comptable"], key="comptable_input", on_change=_autosave_now)
            p["electricite"] = st.text_input("Électricité (€)", p["electricite"], key="elec_input", on_change=_autosave_now)
            p["autres"] = st.text_input("Autres (€)", p["autres"], key="autres_input", on_change=_autosave_now)
        with col3:
            p["mult_min"] = st.text_input("Multiple EBITDA min (x)", p["mult_min"], key="mult_min_input", on_change=_autosave_now)
            p["mult_max"] = st.text_input("Multiple EBITDA max (x)", p["mult_max"], key="mult_max_input", on_change=_autosave_now)
            if st.button("Pré-remplir J-1 (depuis CA cumulé)"):
                prefill_j1_from_cumulated()
                _autosave_now()
                st.success("Pré-remplissage J-1 effectué.")
        st.caption("Astuce mobile : touche ✓ du clavier pour valider les champs.")
    else:
        st.info("Saisir le **CA du jour** uniquement.")
        st.text_input("CA du jour (€)", p["ca_du_jour"], key="ca_du_jour_emp", on_change=_autosave_now)
        st.session_state.params["ca_du_jour"] = st.session_state["ca_du_jour_emp"]
    st.session_state.params = p

# ---------- Ingrédients (owner) ----------
if "Ingrédients" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Ingrédients")]:
        st.write("Table **éditable** :")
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

# ---------- Recette (owner) ----------
if "Recette" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Recette")]:
        colA, colB = st.columns([1,3])
        with colA:
            st.session_state.recipe_header["yield_pieces"] = int(st.number_input("Pièces par fournée", min_value=1, value=int(st.session_state.recipe_header["yield_pieces"])))
            st.session_state.recipe_header["g_per_piece"] = float(st.number_input("g / pièce (info)", min_value=0.0, value=float(st.session_state.recipe_header["g_per_piece"])))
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
with tabs[VISIBLE_TABS.index("Stock")]:
    st.write("Table **Stock** (éditable) :")
    st.session_state.stock_df = st.data_editor(
        st.session_state.stock_df, num_rows="dynamic", use_container_width=True, key="stock_editor"
    )
    _autosave_now()

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Init depuis Ingrédients+Recette"):
            catalog = {}
            for _, r in st.session_state.ingredients_df.iterrows():
                n = str(r["name"]).strip()
                if n and n != FALAFEL_ING_NAME:
                    catalog[n] = str(r["unit"]).strip()
            for _, r in st.session_state.recipe_df.iterrows():
                nm, un = str(r.get("name","")).strip(), str(r.get("unit","g")).strip()
                if nm: catalog.setdefault(nm, un)
            df = st.session_state.stock_df.copy()
            existing = set(df["name"].tolist() if "name" in df.columns else [])
            today_str = _fmt_dmy(date.today())
            for name, unit in catalog.items():
                if name in existing: 
                    continue
                df.loc[len(df)] = [name, unit, 0, 3, 0, 0, 3, today_str, 0, "∞", ""]
            st.session_state.stock_df = df
            stock_refresh_consumption()
            _autosave_now()
            st.success("Stock initialisé.")
    with c2:
        up = st.file_uploader("Charger Stock CSV", type=["csv"], key="stock_up")
        if up is not None:
            st.session_state.stock_df = pd.read_csv(up)
            stock_refresh_consumption()
            _autosave_now()
            st.rerun()
    with c3:
        st.download_button("Exporter Stock CSV", st.session_state.stock_df.to_csv(index=False).encode("utf-8"), "stock.csv","text/csv")

# ---------- Résultats (owner) ----------
if "Résultats" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Résultats")]:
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

# ---------- Historique (owner) ----------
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

# ---------- Worktime ----------
with tabs[VISIBLE_TABS.index("Worktime")]:
    st.write("Heures par salarié (éditable)")
    st.session_state.worktime_df = st.data_editor(
        st.session_state.worktime_df, num_rows="dynamic", use_container_width=True, key="wt_editor"
    )
    _autosave_now()
    c1, c2 = st.columns(2)
    with c1:
        up = st.file_uploader("Charger Worktime CSV", type=["csv"], key="wt_up")
        if up is not None:
            st.session_state.worktime_df = pd.read_csv(up)
            _autosave_now()
            st.rerun()
    with c2:
        st.download_button("Exporter Worktime CSV",
                           st.session_state.worktime_df.to_csv(index=False).encode("utf-8"),
                           "worktime.csv","text/csv")
    st.markdown("---")
    mois = st.text_input("Filtre mois (AAAA-MM) ou vide")
    wt = st.session_state.worktime_df.copy()
    def _key_month(s):
        try: return _month_key(_parse_dmy(str(s)))
        except: return ""
    if not wt.empty:
        if mois:
            wt = wt[wt["date"].apply(_key_month) == mois]
        if "h_total" in wt.columns:
            try:
                wt["h_total"] = wt["h_total"].astype(float)
            except:
                wt["h_total"] = wt["h_total"].apply(_to_float)
        else:
            wt["h_total"] = 0.0
        totaux = wt.groupby("employee")["h_total"].sum().reset_index().rename(columns={"h_total":"heures"})
        st.subheader("Totaux par salarié")
        st.dataframe(totaux, use_container_width=True)
        st.write("Total mois (tous salariés) :", round(totaux["heures"].sum(), 2), "h")
    else:
        st.info("Ajoute des lignes puis exporte/importe au besoin.")

# ---------- Sauvegarde (owner) ----------
if "Sauvegarde" in VISIBLE_TABS:
    with tabs[VISIBLE_TABS.index("Sauvegarde")]:
        st.subheader("Sauvegarder l’état (JSON)")
        _autosave_now()
        _autosave_download_widget()

        st.markdown("---")
        up_state = st.file_uploader("Charger un état (JSON)", type=["json"])
        if up_state is not None and st.button("Restaurer l’état"):
            try:
                data = json.load(up_state)
                st.session_state.params = data.get("params", st.session_state.params)
                st.session_state.ingredients_df = pd.DataFrame(data.get("ingredients", []))
                st.session_state.recipe_header = data.get("recipe_header", st.session_state.recipe_header)
                st.session_state.recipe_df = pd.DataFrame(data.get("recipe", []))
                st.session_state.stock_df = pd.DataFrame(data.get("stock", []))
                st.session_state.stock_batches = data.get("stock_batches", {})
                st.session_state.history = data.get("history", [])
                st.session_state.worktime_df = pd.DataFrame(data.get("worktime", []))
                stock_refresh_consumption()
                _autosave_now()
                st.success("État restauré.")
                st.rerun()
            except Exception as e:
                st.error(f"Échec de restauration : {e}")
