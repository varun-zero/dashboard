//! Native PyO3 0.22 Python extension bindings for `ytcc_core`.
//!
//! Exposes GIL-released Rust scoring and metadata filtering directly to Python
//! without subprocess or JSON-pipe overhead during large Shorts scans.

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyDict, PyFloat, PyInt, PyList, PyNone, PyString};
use serde_json::{Map, Number, Value};

use crate::scoring;

fn py_to_json(obj: &Bound<'_, PyAny>) -> PyResult<Value> {
    if obj.is_none() {
        return Ok(Value::Null);
    }
    if obj.is_instance_of::<PyBool>() {
        return Ok(Value::Bool(obj.extract::<bool>()?));
    }
    if obj.is_instance_of::<PyInt>() {
        if let Ok(i) = obj.extract::<i64>() {
            return Ok(Value::Number(Number::from(i)));
        }
        if let Ok(u) = obj.extract::<u64>() {
            return Ok(Value::Number(Number::from(u)));
        }
        let f = obj.extract::<f64>()?;
        return Number::from_f64(f)
            .map(Value::Number)
            .ok_or_else(|| PyValueError::new_err("non-finite numeric value"));
    }
    if obj.is_instance_of::<PyFloat>() {
        let f = obj.extract::<f64>()?;
        return Ok(Number::from_f64(f)
            .map(Value::Number)
            .unwrap_or(Value::Null));
    }
    if let Ok(s) = obj.downcast::<PyString>() {
        return Ok(Value::String(s.to_str()?.to_string()));
    }
    if let Ok(list) = obj.downcast::<PyList>() {
        let mut out = Vec::with_capacity(list.len());
        for item in list.iter() {
            out.push(py_to_json(&item)?);
        }
        return Ok(Value::Array(out));
    }
    if let Ok(dict) = obj.downcast::<PyDict>() {
        let mut map = Map::with_capacity(dict.len());
        for (k, v) in dict.iter() {
            let key = k.str()?.to_str()?.to_string();
            map.insert(key, py_to_json(&v)?);
        }
        return Ok(Value::Object(map));
    }
    // Fallback for tuples, sets, or other iterables/stringables.
    if let Ok(iter) = obj.iter() {
        let mut out = Vec::new();
        for item in iter {
            out.push(py_to_json(&item?)?);
        }
        return Ok(Value::Array(out));
    }
    Ok(Value::String(obj.str()?.to_str()?.to_string()))
}

fn json_to_py(py: Python<'_>, val: &Value) -> PyResult<PyObject> {
    match val {
        Value::Null => Ok(PyNone::get_bound(py).into_py(py)),
        Value::Bool(b) => Ok(b.into_py(py)),
        Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                Ok(i.into_py(py))
            } else if let Some(u) = n.as_u64() {
                Ok(u.into_py(py))
            } else if let Some(f) = n.as_f64() {
                Ok(f.into_py(py))
            } else {
                Ok(PyNone::get_bound(py).into_py(py))
            }
        }
        Value::String(s) => Ok(s.into_py(py)),
        Value::Array(arr) => {
            let list = PyList::empty_bound(py);
            for item in arr {
                list.append(json_to_py(py, item)?)?;
            }
            Ok(list.into_py(py))
        }
        Value::Object(map) => {
            let dict = PyDict::new_bound(py);
            for (k, v) in map {
                dict.set_item(k, json_to_py(py, v)?)?;
            }
            Ok(dict.into_py(py))
        }
    }
}

/// Filter, score (velocity-first), and rank hydrated Shorts leads with the Python GIL released.
#[pyfunction]
fn score_leads(py: Python<'_>, payload: &Bound<'_, PyDict>) -> PyResult<PyObject> {
    let val = py_to_json(payload.as_any())?;
    let req: scoring::ScoreLeadsRequest = serde_json::from_value(val)
        .map_err(|e| PyValueError::new_err(format!("invalid score_leads payload: {e}")))?;
    let resp = py.allow_threads(|| scoring::evaluate_and_rank(req));
    let out_val = serde_json::to_value(&resp)
        .map_err(|e| PyValueError::new_err(format!("serialization error: {e}")))?;
    json_to_py(py, &out_val)
}

/// Stage-1 flat-candidate metadata filtering (language, duration, spam, excludes, ratio) with GIL released.
#[pyfunction]
fn filter_stage1_metadata(py: Python<'_>, payload: &Bound<'_, PyDict>) -> PyResult<PyObject> {
    let val = py_to_json(payload.as_any())?;
    let req: scoring::Stage1FilterRequest = serde_json::from_value(val)
        .map_err(|e| PyValueError::new_err(format!("invalid filter_stage1 payload: {e}")))?;
    let resp = py.allow_threads(|| scoring::filter_stage1_metadata(req));
    let out_val = serde_json::to_value(&resp)
        .map_err(|e| PyValueError::new_err(format!("serialization error: {e}")))?;
    json_to_py(py, &out_val)
}

/// Direct zero-JSON PyO3 binding for the velocity-first Perfect Clip Score.
#[pyfunction]
#[pyo3(signature = (views_per_day, outlier_ratio, duration_sec, age_days=None, title="", width=0, height=0, likes=0, views=0))]
fn compute_clip_score(
    views_per_day: f64,
    outlier_ratio: f64,
    duration_sec: i64,
    age_days: Option<f64>,
    title: &str,
    width: i64,
    height: i64,
    likes: i64,
    views: i64,
) -> (f64, Vec<String>) {
    scoring::compute_clip_score(
        views_per_day,
        outlier_ratio,
        duration_sec,
        age_days,
        title,
        width,
        height,
        likes,
        views,
    )
}

/// Generic dispatcher for all `ytcc_core` operations (`score_leads`, `filter_stage1`,
/// `chunk_captions`, `find_clips`, `lint_spec`, `face_crop_expr`) with GIL released.
#[pyfunction]
fn dispatch_op(py: Python<'_>, op: &str, payload: &Bound<'_, PyDict>) -> PyResult<PyObject> {
    let op_owned = op.to_string();
    let val = py_to_json(payload.as_any())?;
    let res = py
        .allow_threads(|| crate::dispatch(&op_owned, val))
        .map_err(PyValueError::new_err)?;
    json_to_py(py, &res)
}

#[pyfunction]
fn engine_info(py: Python<'_>) -> PyResult<PyObject> {
    let dict = PyDict::new_bound(py);
    dict.set_item("engine", "ytcc_core")?;
    dict.set_item("mode", "pyo3")?;
    dict.set_item("version", env!("CARGO_PKG_VERSION"))?;
    Ok(dict.into_py(py))
}

#[pymodule]
fn ytcc_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(score_leads, m)?)?;
    m.add_function(wrap_pyfunction!(filter_stage1_metadata, m)?)?;
    m.add_function(wrap_pyfunction!(compute_clip_score, m)?)?;
    m.add_function(wrap_pyfunction!(dispatch_op, m)?)?;
    m.add_function(wrap_pyfunction!(engine_info, m)?)?;
    Ok(())
}
