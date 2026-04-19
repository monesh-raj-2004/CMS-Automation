"""
CMS PFS Relative Value (PPRRVU) & Anesthesia — Flask Web Dashboard
Run: python web/app.py
"""
import sys
import os
import threading

# Ensure project root is in path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from flask import Flask, render_template, jsonify, request
from database import (
    init_db, get_all_data, get_stats, get_processing_history,
    get_available_filters, get_all_anes_data, get_anes_stats,
    get_anes_available_filters, get_all_npa_data, get_npa_stats,
    get_npa_available_filters,
)
from processor import run_pipeline
from anes_processor import run_anes_pipeline
from npa_processor import run_npa_pipeline

app = Flask(__name__)

# Pipeline run state
pipeline_state = {
    "running": False,
    "last_result": None,
    "current_source": None,
}


@app.route("/")
def index():
    """Serve the dashboard."""
    return render_template("index.html")


# ── PPRRVU API Endpoints ──────────────────────────────────────────────────────

@app.route("/api/data")
def api_data():
    """Return paginated, filterable PPRRVU data."""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    year = request.args.get("year", None, type=int)
    quarter = request.args.get("quarter", None, type=str)
    status_code = request.args.get("status_code", None, type=str)
    search = request.args.get("search", None, type=str)

    rows, total = get_all_data(
        page=page,
        per_page=per_page,
        year=year,
        quarter=quarter,
        status_code=status_code,
        search=search,
    )

    return jsonify({
        "data": rows,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if per_page > 0 else 0,
    })


@app.route("/api/stats")
def api_stats():
    """Return PPRRVU summary statistics."""
    return jsonify(get_stats())


@app.route("/api/history")
def api_history():
    """Return processing history."""
    source_type = request.args.get("source_type", None, type=str)
    return jsonify(get_processing_history(source_type))


@app.route("/api/filters")
def api_filters():
    """Return available PPRRVU filter values."""
    return jsonify(get_available_filters())


# ── Anesthesia API Endpoints ──────────────────────────────────────────────────

@app.route("/api/anes/data")
def api_anes_data():
    """Return paginated, filterable Anesthesia data."""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    year = request.args.get("year", None, type=int)
    search = request.args.get("search", None, type=str)

    rows, total = get_all_anes_data(
        page=page,
        per_page=per_page,
        year=year,
        search=search,
    )

    return jsonify({
        "data": rows,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if per_page > 0 else 0,
    })


@app.route("/api/anes/stats")
def api_anes_stats():
    """Return Anesthesia summary statistics."""
    return jsonify(get_anes_stats())


@app.route("/api/anes/filters")
def api_anes_filters():
    """Return available Anesthesia filter values."""
    return jsonify(get_anes_available_filters())


# ── NPA API Endpoints ─────────────────────────────────────────────────────────

@app.route("/api/npa/data")
def api_npa_data():
    """Return paginated, filterable NPA data."""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    year = request.args.get("year", None, type=int)
    quarter = request.args.get("quarter", None, type=str)
    search = request.args.get("search", None, type=str)

    rows, total = get_all_npa_data(
        page=page,
        per_page=per_page,
        year=year,
        quarter=quarter,
        search=search,
    )

    return jsonify({
        "data": rows,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page if per_page > 0 else 0,
    })


@app.route("/api/npa/stats")
def api_npa_stats():
    """Return NPA summary statistics."""
    return jsonify(get_npa_stats())


@app.route("/api/npa/filters")
def api_npa_filters():
    """Return available NPA filter values."""
    return jsonify(get_npa_available_filters())


# ── Pipeline Control ──────────────────────────────────────────────────────────

@app.route("/api/run", methods=["POST"])
def api_run():
    """Trigger pipeline run in background thread."""
    if pipeline_state["running"]:
        return jsonify({"status": "error", "message": "Pipeline is already running"}), 409

    source = request.args.get("source", "pprrvu", type=str)

    def run_in_background():
        pipeline_state["running"] = True
        pipeline_state["last_result"] = None
        pipeline_state["current_source"] = source
        try:
            if source == "anesthesia":
                result = run_anes_pipeline()
            elif source == "npa":
                result = run_npa_pipeline()
            else:
                result = run_pipeline()
            pipeline_state["last_result"] = result
        except Exception as e:
            pipeline_state["last_result"] = {
                "status": "error",
                "message": str(e),
            }
        finally:
            pipeline_state["running"] = False

    thread = threading.Thread(target=run_in_background, daemon=True)
    thread.start()

    return jsonify({
        "status": "started",
        "message": f"{source.upper()} pipeline started in background",
    })


@app.route("/api/status")
def api_status():
    """Check pipeline run status."""
    return jsonify({
        "running": pipeline_state["running"],
        "last_result": pipeline_state["last_result"],
        "current_source": pipeline_state["current_source"],
    })


if __name__ == "__main__":
    init_db()
    print("\n" + "=" * 50)
    print("  CMS PPRRVU, Anesthesia & NPA Dashboard")
    print("  http://localhost:5000")
    print("=" * 50 + "\n")
    try:
        app.run(debug=True, port=5000, host="127.0.0.1", threaded=True)
    except Exception as e:
        print(f"  [ERROR] Server failed to start: {e}")
