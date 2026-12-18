"""Service for model evaluation and experiment analysis (read-only, from verified notebook outputs)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "experiment_results.json"
MODEL_META_PATH = Path(__file__).resolve().parents[3] / "bismar_ai_model" / "model_metadata.json"
FEATURES_PATH = Path(__file__).resolve().parents[3] / "bismar_ai_model" / "feature_columns.json"
_SPLIT_ORDER = ["60:40", "65:35", "67:33", "70:30", "73:27", "75:25", "77:23", "80:20"]

def _load() -> dict[str, Any]:
    if not DATA_PATH.is_file():
        return {}
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))

def _load_model_meta() -> dict[str, Any]:
    meta = json.loads(MODEL_META_PATH.read_text(encoding="utf-8")) if MODEL_META_PATH.is_file() else {}
    features = json.loads(FEATURES_PATH.read_text(encoding="utf-8")) if FEATURES_PATH.is_file() else []
    meta["feature_columns"] = features
    return meta

def get_experiments(*, model=None, tuning=None, split=None, sort_by="rmse", sort_dir="asc", q=None) -> dict[str, Any]:
    data=_load(); exps=list(data.get("experiments",[]))
    if model: exps=[e for e in exps if e.get("model")==model]
    if tuning: exps=[e for e in exps if e.get("tuning")==tuning]
    if split: exps=[e for e in exps if e.get("split")==split]
    if q:
        ql=q.lower(); exps=[e for e in exps if ql in str(e.get("experiment_no","")) or ql in e.get("model","").lower() or ql in e.get("tuning","").lower() or ql in e.get("split","").lower()]
    valid={"mae","mse","rmse","r2","wape","mase","experiment_no","split"}
    if sort_by not in valid: sort_by="rmse"
    reverse=sort_dir.lower()=="desc"
    def key(e):
        v=e.get(sort_by)
        if sort_by=="split":
            try: return _SPLIT_ORDER.index(v)
            except Exception: return 99
        return float(v) if isinstance(v,(int,float)) else 1e18
    exps.sort(key=key, reverse=reverse)
    return {"source_notebook":data.get("source_notebook"),"source_note":data.get("source_note"),"total":len(exps),"items":exps}

def get_experiment_summary() -> dict[str, Any]:
    data=_load(); exps=data.get("experiments",[])
    by_model={}; by_tuning={}; by_split={}
    for e in exps:
        by_model[e["model"]]=by_model.get(e["model"],0)+1
        by_tuning[e["tuning"]]=by_tuning.get(e["tuning"],0)+1
        by_split[e["split"]]=by_split.get(e["split"],0)+1
    def best(metric, lower=True):
        vals=[e for e in exps if isinstance(e.get(metric),(int,float))]
        if not vals: return None
        b=min(vals,key=lambda x:x[metric]) if lower else max(vals,key=lambda x:x[metric])
        return {"experiment_no":b["experiment_no"],"model":b["model"],"tuning":b["tuning"],"split":b["split"],"value":b[metric],"metric":metric}
    return {"source_notebook":data.get("source_notebook"),"total_experiments":len(exps),"by_model":by_model,"by_tuning":by_tuning,
            "by_split":{k:by_split.get(k,0) for k in _SPLIT_ORDER},
            "best_by_metric":{"mae":best("mae",True),"rmse":best("rmse",True),"mse":best("mse",True),"wape":best("wape",True),"mase":best("mase",True),"r2":best("r2",False)},
            "notes":data.get("notes",[])}

def get_model_evaluation() -> dict[str, Any]:
    data=_load(); exps=data.get("experiments",[]); meta=_load_model_meta()
    xo=[e for e in exps if e["model"]=="XGBoost" and e["tuning"]=="Optuna"]
    xo.sort(key=lambda e: _SPLIT_ORDER.index(e["split"]) if e["split"] in _SPLIT_ORDER else 99)
    mean_baseline=data.get("baseline_mean_per_split",[])
    comparisons=[]
    for x in xo:
        mb=next((m for m in mean_baseline if m["split"]==x["split"]),None)
        comparisons.append({"split":x["split"],"xgboost_optuna":{k:x.get(k) for k in ["mae","mse","rmse","r2","wape","mase"]},
                            "mean_baseline":({k:mb.get(k) for k in ["mae","mse","rmse","r2","wape","mase"]} if mb else None)})
    def avg(items,key):
        vals=[i[key] for i in items if isinstance(i.get(key),(int,float))]
        return round(sum(vals)/len(vals),6) if vals else None
    xo_avg={k:avg(xo,k) for k in ["mae","mse","rmse","r2","wape","mase"]}
    mean_avg={k:avg(mean_baseline,k) for k in ["mae","mse","rmse"]}
    return {"source_notebook":data.get("source_notebook"),"source_note":data.get("source_note"),
            "model_overview":{"model_name":meta.get("model","XGBoost + Optuna"),"algorithm":meta.get("algorithm","XGBRegressor"),"tuning_method":"Optuna (dipilih dari konfigurasi tuning)",
                              "selected_config_source":"Split 67:33 (Optuna, XGBoost) - lowest CV RMSE among Optuna split-specific runs (sesuai metadata artifact)",
                              "n_features":meta.get("n_features",20),"n_observations":meta.get("n_observations",260),"target":meta.get("target","Target_Qty"),
                              "date_range":meta.get("date_range",{}),"hyperparameters":meta.get("hyperparameters",{}),"artifact_metrics_note":meta.get("metrics",{})},
            "xgboost_optuna_per_split":xo,"mean_baseline_per_split":mean_baseline,"mean_baseline_per_split_note":data.get("baseline_mean_per_split_note"),
            "per_split_comparison":comparisons,"averages":{"xgboost_optuna":xo_avg,"mean_baseline":mean_avg},
            "tradeoff":{"xgboost_wins":["MAE","WAPE","MASE"],"mean_wins":["RMSE"],"note":"XGBoost+Optuna lebih baik pada MAE, WAPE, dan MASE di seluruh 8 split; Mean lebih baik pada RMSE di seluruh 8 split. R2 XGBoost negatif di seluruh split."},
            "bootstrap_ci_width_summary":data.get("bootstrap_ci_width_summary"),"shap_summary":data.get("shap_xgboost_gridsearchcv_80_20"),"notes":data.get("notes",[])}
